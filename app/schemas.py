"""Shared Pydantic request schemas with strict extra-field rejection."""

from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

from app.models import CandidateStatus, FraudStatus, VerificationStatus


class RegisterRequest(BaseModel):
    """Payload for user registration (restricted to candidate or hr roles)."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(..., min_length=2, max_length=120)
    email: str = Field(..., min_length=5, max_length=255)
    password: str = Field(..., min_length=6, max_length=128)
    role: Literal["candidate", "hr"] = "candidate"
    company_name: Optional[str] = Field(default=None, max_length=255)


class LoginRequest(BaseModel):
    """Payload for user login."""

    model_config = ConfigDict(extra="forbid")

    email: str = Field(..., min_length=3, max_length=255)
    password: str = Field(..., min_length=1, max_length=128)


class CandidateStatusUpdate(BaseModel):
    """Payload to update a candidate's offer acceptance status."""

    model_config = ConfigDict(extra="forbid")

    candidate_status: CandidateStatus


class ConsentUpdate(BaseModel):
    """Optional payload to explicitly set or toggle compensation sharing consent."""

    model_config = ConfigDict(extra="forbid")

    consent_to_share_comp: Optional[bool] = None


class IssueOfferRequest(BaseModel):
    """Payload for HR to issue a verified offer directly to a candidate."""

    model_config = ConfigDict(extra="forbid")

    candidate_email: str = Field(..., min_length=5, max_length=255)
    company_name: Optional[str] = Field(default=None, max_length=255)
    role_title: str = Field(..., min_length=1, max_length=255)
    ctc: float = Field(..., gt=0)
    fixed_pay: float = Field(..., ge=0)
    variable_pay: float = Field(0.0, ge=0)


class VerifyOfferRequest(BaseModel):
    """Payload for HR to verify or reject a candidate-uploaded offer."""

    model_config = ConfigDict(extra="forbid")

    verification_status: Literal[
        VerificationStatus.VERIFIED,
        VerificationStatus.REJECTED,
    ]
    notes: Optional[str] = Field(default=None, max_length=500)


class FraudReportCreate(BaseModel):
    """Payload for submitting a fraud or misrepresentation report."""

    model_config = ConfigDict(extra="forbid")

    offer_id: int
    reason: str = Field(..., min_length=3, max_length=255)
    evidence_text: str = Field(..., min_length=3, max_length=2000)
    target_user_id: Optional[int] = None


class FraudReviewRequest(BaseModel):
    """Payload for Admin review of a fraud report."""

    model_config = ConfigDict(extra="forbid")

    status: Literal[FraudStatus.BLACKLISTED, FraudStatus.DISMISSED]
    admin_decision_reason: str = Field(..., min_length=3, max_length=2000)


class FraudAppealRequest(BaseModel):
    """Payload for a flagged user to appeal a fraud report decision."""

    model_config = ConfigDict(extra="forbid")

    appeal_text: str = Field(..., min_length=3, max_length=2000)
