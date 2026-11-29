"""Shared helper utilities for OfferTrust API routers."""

import secrets
from typing import Any, Optional

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models import AuditLog, Offer


def generate_offer_code(db: Session, max_attempts: int = 20) -> str:
    """Generate a unique OfferTrust code in the format OT-2026-XXXX."""
    for _ in range(max_attempts):
        suffix = f"{secrets.randbelow(9000) + 1000}"
        code = f"OT-2026-{suffix}"
        if db.scalar(select(Offer.id).where(Offer.offer_code == code)) is None:
            return code
    return f"OT-2026-{secrets.token_hex(3).upper()}"


def has_duplicate_offer(
    db: Session,
    candidate_id: int,
    company_name: str,
    role_title: str,
    document_hash: Optional[str] = None,
) -> bool:
    """Check whether an offer already exists for the same hash or candidate/company/role."""
    identity_match = (
        (Offer.candidate_id == candidate_id)
        & (func.lower(Offer.company_name) == company_name.lower())
        & (func.lower(Offer.role_title) == role_title.lower())
    )
    condition = (
        or_(Offer.document_hash == document_hash, identity_match)
        if document_hash is not None
        else identity_match
    )
    return db.scalar(select(Offer.id).where(condition).limit(1)) is not None


def record_audit_log(
    db: Session,
    offer_id: int,
    actor_id: int,
    action: str,
    details: str,
) -> AuditLog:
    """Create and stage an immutable AuditLog entry."""
    entry = AuditLog(
        offer_id=offer_id,
        actor_id=actor_id,
        action=action,
        details=details,
    )
    db.add(entry)
    return entry


def serialize_offer(offer: Offer) -> dict[str, Any]:
    """Serialize an Offer ORM instance into a JSON-friendly dictionary."""
    return {
        "id": offer.id,
        "offer_code": offer.offer_code,
        "candidate_id": offer.candidate_id,
        "hr_id": offer.hr_id,
        "company_name": offer.company_name,
        "role_title": offer.role_title,
        "ctc": offer.ctc,
        "fixed_pay": offer.fixed_pay,
        "variable_pay": offer.variable_pay,
        "candidate_status": offer.candidate_status,
        "verification_status": offer.verification_status,
        "document_hash": offer.document_hash,
        "file_name": offer.file_name,
        "is_duplicate": offer.is_duplicate,
        "created_at": offer.created_at.isoformat(),
    }
