"""Verification, anonymized transparency dashboard with TTL cache, and audit-log endpoints."""

import time

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth import require_role
from app.database import get_db
from app.models import AuditLog, Offer, User, UserRole, VerificationStatus

router = APIRouter(prefix="/api", tags=["Verification & Transparency"])

CACHE_TTL_SECONDS = 30.0
_TRANSPARENCY_CACHE: dict[tuple[int, int], tuple[float, list[dict]]] = {}


def invalidate_transparency_cache() -> None:
    """Clear the cached transparency dashboard aggregates after offer state changes."""
    _TRANSPARENCY_CACHE.clear()


@router.get("/verify/{offer_code}")
def verify_offer_code(offer_code: str, db: Session = Depends(get_db)) -> dict:
    """Verify whether an offer code is genuine without exposing candidate PII."""
    normalized_code = offer_code.strip().upper()
    offer = db.scalar(select(Offer).where(Offer.offer_code == normalized_code))
    if offer is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Offer code not found",
        )

    return {
        "offer_code": offer.offer_code,
        "verification_status": offer.verification_status,
        "company_name": offer.company_name,
        "role_title": offer.role_title,
        "is_duplicate": offer.is_duplicate,
        "created_at": offer.created_at.isoformat(),
    }


@router.get("/transparency/dashboard")
def get_transparency_dashboard(
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
) -> list[dict]:
    """Return cached anonymized compensation aggregates for all Verified offers."""
    cache_key = (limit, offset)
    now = time.monotonic()
    cached = _TRANSPARENCY_CACHE.get(cache_key)
    if cached is not None and (now - cached[0]) < CACHE_TTL_SECONDS:
        return cached[1]

    rows = db.execute(
        select(
            Offer.company_name,
            Offer.role_title,
            func.avg(Offer.ctc).label("avg_ctc"),
            func.min(Offer.ctc).label("min_ctc"),
            func.max(Offer.ctc).label("max_ctc"),
            func.count(Offer.id).label("offer_count"),
        )
        .where(Offer.verification_status == VerificationStatus.VERIFIED.value)
        .group_by(Offer.company_name, Offer.role_title)
        .order_by(Offer.company_name.asc(), Offer.role_title.asc())
        .limit(limit)
        .offset(offset)
    ).all()

    result = [
        {
            "company_name": row.company_name,
            "role_title": row.role_title,
            "avg_ctc": round(float(row.avg_ctc), 2),
            "min_ctc": round(float(row.min_ctc), 2),
            "max_ctc": round(float(row.max_ctc), 2),
            "offer_count": int(row.offer_count),
        }
        for row in rows
    ]
    _TRANSPARENCY_CACHE[cache_key] = (now, result)
    return result


@router.get("/audit-logs")
def get_audit_logs(
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    current_user: User = Depends(require_role([UserRole.ADMIN.value, UserRole.HR.value])),
    db: Session = Depends(get_db),
) -> list[dict]:
    """Return the paginated immutable audit trail for Admin and HR users."""
    rows = db.execute(
        select(AuditLog, Offer.offer_code, User.email, User.role)
        .join(Offer, AuditLog.offer_id == Offer.id)
        .join(User, AuditLog.actor_id == User.id)
        .order_by(AuditLog.timestamp.desc(), AuditLog.id.desc())
        .limit(limit)
        .offset(offset)
    ).all()

    return [
        {
            "id": log.id,
            "offer_id": log.offer_id,
            "offer_code": offer_code,
            "actor_id": log.actor_id,
            "actor_email": actor_email,
            "actor_role": actor_role,
            "action": log.action,
            "details": log.details,
            "timestamp": log.timestamp.isoformat(),
        }
        for log, offer_code, actor_email, actor_role in rows
    ]
