"""SQLAlchemy ORM models and domain enums for OfferTrust."""

from datetime import datetime, timezone
from enum import Enum
from typing import Optional

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class UserRole(str, Enum):
    """Allowed user roles in OfferTrust."""

    CANDIDATE = "candidate"
    HR = "hr"
    ADMIN = "admin"


class CandidateStatus(str, Enum):
    """Candidate lifecycle states for an offer."""

    OFFERED = "Offered"
    ACCEPTED = "Accepted"
    DECLINED = "Declined"
    WITHDRAWN = "Withdrawn"
    JOINED = "Joined"


class VerificationStatus(str, Enum):
    """Verification states for an offer."""

    PENDING = "Pending Verification"
    VERIFIED = "Verified"
    REJECTED = "Rejected"
    EXPIRED = "Expired"


class FraudStatus(str, Enum):
    """Lifecycle states for a fraud report."""

    PENDING = "Pending"
    BLACKLISTED = "Blacklisted"
    DISMISSED = "Dismissed"
    APPEALED = "Appealed"


class AuditAction(str, Enum):
    """Standardized action identifiers for the immutable audit trail."""

    OFFER_UPLOADED = "OFFER_UPLOADED"
    DUPLICATE_OFFER_DETECTED = "DUPLICATE_OFFER_DETECTED"
    CANDIDATE_STATUS_UPDATED = "CANDIDATE_STATUS_UPDATED"
    OFFER_ISSUED = "OFFER_ISSUED"
    OFFER_VERIFIED = "OFFER_VERIFIED"
    OFFER_REJECTED = "OFFER_REJECTED"
    FRAUD_REPORTED = "FRAUD_REPORTED"
    FRAUD_REPORT_BLACKLISTED = "FRAUD_REPORT_BLACKLISTED"
    FRAUD_REPORT_DISMISSED = "FRAUD_REPORT_DISMISSED"
    FRAUD_APPEAL_SUBMITTED = "FRAUD_APPEAL_SUBMITTED"


class User(Base):
    """Registered portal user (candidate, HR representative, or admin)."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(
        String(32), nullable=False, default=UserRole.CANDIDATE.value
    )
    company_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    is_verified_org: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_blacklisted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    consent_to_share_comp: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    candidate_offers: Mapped[list["Offer"]] = relationship(
        "Offer",
        back_populates="candidate",
        foreign_keys="Offer.candidate_id",
    )
    hr_offers: Mapped[list["Offer"]] = relationship(
        "Offer",
        back_populates="hr",
        foreign_keys="Offer.hr_id",
    )
    audit_logs: Mapped[list["AuditLog"]] = relationship(
        "AuditLog",
        back_populates="actor",
    )
    filed_reports: Mapped[list["FraudReport"]] = relationship(
        "FraudReport",
        back_populates="reporter",
        foreign_keys="FraudReport.reporter_id",
    )
    received_reports: Mapped[list["FraudReport"]] = relationship(
        "FraudReport",
        back_populates="target_user",
        foreign_keys="FraudReport.target_user_id",
    )


class Offer(Base):
    """Employment offer record with verification status and document fingerprint."""

    __tablename__ = "offers"
    __table_args__ = (
        Index("ix_offer_dup_check", "candidate_id", "company_name", "role_title"),
        Index("ix_offers_candidate_status", "candidate_id", "candidate_status"),
        Index(
            "ix_offers_verification_company_role",
            "verification_status",
            "company_name",
            "role_title",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    offer_code: Mapped[str] = mapped_column(String(32), unique=True, index=True, nullable=False)
    candidate_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id"), nullable=False, index=True
    )
    hr_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.id"), nullable=True, index=True
    )
    company_name: Mapped[str] = mapped_column(String(255), nullable=False)
    role_title: Mapped[str] = mapped_column(String(255), nullable=False)
    ctc: Mapped[float] = mapped_column(Float, nullable=False)
    fixed_pay: Mapped[float] = mapped_column(Float, nullable=False)
    variable_pay: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    candidate_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default=CandidateStatus.OFFERED.value
    )
    verification_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default=VerificationStatus.PENDING.value
    )
    document_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    is_duplicate: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    candidate: Mapped["User"] = relationship(
        "User",
        back_populates="candidate_offers",
        foreign_keys=[candidate_id],
    )
    hr: Mapped[Optional["User"]] = relationship(
        "User",
        back_populates="hr_offers",
        foreign_keys=[hr_id],
    )
    audit_logs: Mapped[list["AuditLog"]] = relationship(
        "AuditLog",
        back_populates="offer",
        cascade="all, delete-orphan",
    )
    fraud_reports: Mapped[list["FraudReport"]] = relationship(
        "FraudReport",
        back_populates="offer",
        cascade="all, delete-orphan",
    )


class AuditLog(Base):
    """Immutable audit trail entry for actions performed on an offer."""

    __tablename__ = "audit_logs"
    __table_args__ = (Index("ix_audit_logs_timestamp", "timestamp"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    offer_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("offers.id"), nullable=False, index=True
    )
    actor_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id"), nullable=False, index=True
    )
    action: Mapped[str] = mapped_column(String(100), nullable=False)
    details: Mapped[str] = mapped_column(Text, nullable=False, default="")
    timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    offer: Mapped["Offer"] = relationship("Offer", back_populates="audit_logs")
    actor: Mapped["User"] = relationship("User", back_populates="audit_logs")


class FraudReport(Base):
    """Fraud or misrepresentation report filed against a user for an offer."""

    __tablename__ = "fraud_reports"
    __table_args__ = (Index("ix_fraud_reports_status_created", "status", "created_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    offer_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("offers.id"), nullable=False, index=True
    )
    reporter_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id"), nullable=False, index=True
    )
    target_user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id"), nullable=False, index=True
    )
    reason: Mapped[str] = mapped_column(String(255), nullable=False)
    evidence_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default=FraudStatus.PENDING.value
    )
    admin_decision_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    appeal_text: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    offer: Mapped["Offer"] = relationship("Offer", back_populates="fraud_reports")
    reporter: Mapped["User"] = relationship(
        "User",
        back_populates="filed_reports",
        foreign_keys=[reporter_id],
    )
    target_user: Mapped["User"] = relationship(
        "User",
        back_populates="received_reports",
        foreign_keys=[target_user_id],
    )
