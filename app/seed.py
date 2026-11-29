"""Idempotent demo data seeder for OfferTrust."""

import hashlib
from datetime import datetime, timedelta, timezone

import bcrypt
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    AuditAction,
    AuditLog,
    CandidateStatus,
    Offer,
    User,
    UserRole,
    VerificationStatus,
)

DEMO_PASSWORD = "Password123!"


def _hash_password(password: str) -> str:
    """Hash a plaintext password using bcrypt."""
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def _sha256_hex(label: str) -> str:
    """Generate a deterministic 64-character SHA-256 hex digest for demo documents."""
    return hashlib.sha256(label.encode("utf-8")).hexdigest()


def seed_demo_data(db: Session) -> None:
    """Populate initial demo users, offers, and audit logs if the database is empty."""
    existing_user = db.scalar(select(User.id).limit(1))
    if existing_user is not None:
        return

    password_hash = _hash_password(DEMO_PASSWORD)

    candidate = User(
        name="Aarav Sharma",
        email="candidate@demo.com",
        password_hash=password_hash,
        role=UserRole.CANDIDATE.value,
        company_name=None,
        is_verified_org=False,
        is_blacklisted=False,
        consent_to_share_comp=True,
    )
    hr = User(
        name="Priya Nair",
        email="hr@demo.com",
        password_hash=password_hash,
        role=UserRole.HR.value,
        company_name="Apex Cloud Systems",
        is_verified_org=True,
        is_blacklisted=False,
        consent_to_share_comp=False,
    )
    admin = User(
        name="Rohan Mehta",
        email="admin@demo.com",
        password_hash=password_hash,
        role=UserRole.ADMIN.value,
        company_name="OfferTrust Governance",
        is_verified_org=True,
        is_blacklisted=False,
        consent_to_share_comp=False,
    )

    db.add_all([candidate, hr, admin])
    db.flush()

    now = datetime.now(timezone.utc)

    offers = [
        Offer(
            offer_code="OT-2026-1001",
            candidate_id=candidate.id,
            hr_id=hr.id,
            company_name="Apex Cloud Systems",
            role_title="Senior Backend Engineer",
            ctc=3200000.0,
            fixed_pay=2800000.0,
            variable_pay=400000.0,
            candidate_status=CandidateStatus.ACCEPTED.value,
            verification_status=VerificationStatus.VERIFIED.value,
            document_hash=_sha256_hex("OT-2026-1001:apex_cloud_offer_2026.pdf"),
            file_name="apex_cloud_offer_2026.pdf",
            is_duplicate=False,
            created_at=now - timedelta(days=10),
        ),
        Offer(
            offer_code="OT-2026-1002",
            candidate_id=candidate.id,
            hr_id=None,
            company_name="NovaFin Technologies",
            role_title="Platform Engineer",
            ctc=2850000.0,
            fixed_pay=2500000.0,
            variable_pay=350000.0,
            candidate_status=CandidateStatus.OFFERED.value,
            verification_status=VerificationStatus.PENDING.value,
            document_hash=_sha256_hex("OT-2026-1002:novafin_offer_letter.pdf"),
            file_name="novafin_offer_letter.pdf",
            is_duplicate=False,
            created_at=now - timedelta(days=5),
        ),
        Offer(
            offer_code="OT-2026-1003",
            candidate_id=candidate.id,
            hr_id=hr.id,
            company_name="Apex Cloud Systems",
            role_title="Staff Software Engineer",
            ctc=4500000.0,
            fixed_pay=3800000.0,
            variable_pay=700000.0,
            candidate_status=CandidateStatus.JOINED.value,
            verification_status=VerificationStatus.VERIFIED.value,
            document_hash=_sha256_hex("OT-2026-1003:apex_staff_offer_signed.pdf"),
            file_name="apex_staff_offer_signed.pdf",
            is_duplicate=False,
            created_at=now - timedelta(days=3),
        ),
        Offer(
            offer_code="OT-2026-1004",
            candidate_id=candidate.id,
            hr_id=None,
            company_name="Vertex AI Labs",
            role_title="ML Infrastructure Engineer",
            ctc=3600000.0,
            fixed_pay=3100000.0,
            variable_pay=500000.0,
            candidate_status=CandidateStatus.OFFERED.value,
            verification_status=VerificationStatus.PENDING.value,
            document_hash=_sha256_hex("OT-2026-1004:vertex_ai_ml_offer.pdf"),
            file_name="vertex_ai_ml_offer.pdf",
            is_duplicate=False,
            created_at=now - timedelta(days=1),
        ),
    ]

    db.add_all(offers)
    db.flush()

    audit_logs = [
        AuditLog(
            offer_id=offers[0].id,
            actor_id=candidate.id,
            action=AuditAction.OFFER_UPLOADED.value,
            details="Candidate uploaded apex_cloud_offer_2026.pdf for verification.",
            timestamp=now - timedelta(days=10),
        ),
        AuditLog(
            offer_id=offers[0].id,
            actor_id=hr.id,
            action=AuditAction.OFFER_VERIFIED.value,
            details="Verified by Apex Cloud Systems HR representative.",
            timestamp=now - timedelta(days=9),
        ),
        AuditLog(
            offer_id=offers[1].id,
            actor_id=candidate.id,
            action=AuditAction.OFFER_UPLOADED.value,
            details="Candidate uploaded novafin_offer_letter.pdf; awaiting HR verification.",
            timestamp=now - timedelta(days=5),
        ),
        AuditLog(
            offer_id=offers[2].id,
            actor_id=hr.id,
            action=AuditAction.OFFER_VERIFIED.value,
            details="Offer issued and verified directly by Apex Cloud Systems HR.",
            timestamp=now - timedelta(days=3),
        ),
        AuditLog(
            offer_id=offers[3].id,
            actor_id=candidate.id,
            action=AuditAction.OFFER_UPLOADED.value,
            details="Candidate uploaded vertex_ai_ml_offer.pdf; awaiting HR verification.",
            timestamp=now - timedelta(days=1),
        ),
    ]

    db.add_all(audit_logs)
    db.commit()
