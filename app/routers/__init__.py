"""Shared helper utilities for OfferTrust API routers."""

import secrets
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AuditLog, Offer


def generate_offer_code(db: Session) -> str:
    """Generate a unique OfferTrust code in the format OT-2026-XXXX."""
    while True:
        suffix = f"{secrets.randbelow(9000) + 1000}"
        code = f"OT-2026-{suffix}"
        exists = db.scalar(select(Offer.id).where(Offer.offer_code == code))
        if exists is None:
            return code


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
