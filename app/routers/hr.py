"""HR-facing endpoints for issuing offers, verifying uploads, and consent-gated checks."""

import hashlib
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import require_role
from app.database import get_db
from app.models import Offer, User
from app.routers import (
    generate_offer_code,
    has_duplicate_offer,
    record_audit_log,
    serialize_offer,
)

router = APIRouter(prefix="/api/hr", tags=["HR"])

ACTIVE_OFFER_STATUSES = {"Offered", "Accepted", "Joined"}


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

    verification_status: Literal["Verified", "Rejected"]
    notes: Optional[str] = Field(default=None, max_length=500)


@router.post("/offers/issue", status_code=status.HTTP_201_CREATED)
def issue_official_offer(
    payload: IssueOfferRequest,
    current_user: User = Depends(require_role(["hr"])),
    db: Session = Depends(get_db),
) -> dict:
    """Issue an official verified offer directly to a candidate's email."""
    candidate_email = payload.candidate_email.strip().lower()
    candidate = db.scalar(select(User).where(User.email == candidate_email))
    if candidate is None or candidate.role != "candidate":
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Candidate account not found for the provided email",
        )

    company_name = (payload.company_name or current_user.company_name or "").strip()
    if not company_name:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Company name is required to issue an offer",
        )

    clean_role = payload.role_title.strip()
    offer_code = generate_offer_code(db)
    metadata_blob = (
        f"{offer_code}|{candidate.id}|{current_user.id}|"
        f"{company_name}|{clean_role}|{payload.ctc}|{payload.fixed_pay}|{payload.variable_pay}"
    )
    document_hash = hashlib.sha256(metadata_blob.encode("utf-8")).hexdigest()

    is_duplicate = has_duplicate_offer(
        db=db,
        candidate_id=candidate.id,
        company_name=company_name,
        role_title=clean_role,
    )

    offer = Offer(
        offer_code=offer_code,
        candidate_id=candidate.id,
        hr_id=current_user.id,
        company_name=company_name,
        role_title=clean_role,
        ctc=payload.ctc,
        fixed_pay=payload.fixed_pay,
        variable_pay=payload.variable_pay,
        candidate_status="Offered",
        verification_status="Verified",
        document_hash=document_hash,
        file_name=f"{offer_code.lower()}_official.pdf",
        is_duplicate=is_duplicate,
    )
    db.add(offer)
    db.flush()

    record_audit_log(
        db=db,
        offer_id=offer.id,
        actor_id=current_user.id,
        action="OFFER_ISSUED",
        details=(
            f"HR ({current_user.email}) issued verified offer {offer_code} "
            f"to {candidate.email} for {company_name} - {clean_role}."
        ),
    )

    db.commit()
    db.refresh(offer)
    return serialize_offer(offer)


@router.get("/offers/pending")
def list_pending_offers(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    current_user: User = Depends(require_role(["hr"])),
    db: Session = Depends(get_db),
) -> list[dict]:
    """List paginated candidate-uploaded offers awaiting HR verification."""
    rows = db.execute(
        select(Offer, User.name, User.email)
        .join(User, Offer.candidate_id == User.id)
        .where(Offer.verification_status == "Pending Verification")
        .order_by(Offer.created_at.desc())
        .limit(limit)
        .offset(offset)
    ).all()

    results = []
    for offer, candidate_name, candidate_email in rows:
        item = serialize_offer(offer)
        item["candidate_name"] = candidate_name
        item["candidate_email"] = candidate_email
        results.append(item)
    return results


@router.patch("/offers/{offer_id}/verify")
def verify_or_reject_offer(
    offer_id: int,
    payload: VerifyOfferRequest,
    current_user: User = Depends(require_role(["hr"])),
    db: Session = Depends(get_db),
) -> dict:
    """Allow HR to mark a candidate-uploaded offer as Verified or Rejected."""
    offer = db.get(Offer, offer_id)
    if offer is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Offer not found")

    offer.verification_status = payload.verification_status
    offer.hr_id = current_user.id

    action = "OFFER_VERIFIED" if payload.verification_status == "Verified" else "OFFER_REJECTED"
    note_suffix = f" Notes: {payload.notes.strip()}" if payload.notes and payload.notes.strip() else ""
    record_audit_log(
        db=db,
        offer_id=offer.id,
        actor_id=current_user.id,
        action=action,
        details=f"HR ({current_user.email}) set verification status to {payload.verification_status}.{note_suffix}",
    )

    db.commit()
    db.refresh(offer)
    return serialize_offer(offer)


@router.get("/candidate-check")
def check_candidate_offers(
    email: str = Query(..., min_length=5, max_length=255),
    current_user: User = Depends(require_role(["hr"])),
    db: Session = Depends(get_db),
) -> dict:
    """Check if a candidate holds active offers while strictly enforcing compensation consent."""
    candidate_email = email.strip().lower()
    candidate = db.scalar(select(User).where(User.email == candidate_email))
    if candidate is None or candidate.role != "candidate":
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Candidate not found",
        )

    active_offers = db.scalars(
        select(Offer)
        .where(
            (Offer.candidate_id == candidate.id)
            & (Offer.candidate_status.in_(ACTIVE_OFFER_STATUSES))
        )
        .order_by(Offer.created_at.desc())
    ).all()

    offer_count = len(active_offers)
    has_other_offers = offer_count > 0

    if not candidate.consent_to_share_comp:
        return {
            "candidate_email": candidate.email,
            "has_other_offers": has_other_offers,
            "offer_count": offer_count,
            "consent_to_share_comp": False,
            "compensation_status": "Compensation hidden by candidate consent",
            "offers": [
                {
                    "offer_code": offer.offer_code,
                    "company_name": offer.company_name,
                    "role_title": offer.role_title,
                    "candidate_status": offer.candidate_status,
                    "verification_status": offer.verification_status,
                }
                for offer in active_offers
            ],
        }

    return {
        "candidate_email": candidate.email,
        "has_other_offers": has_other_offers,
        "offer_count": offer_count,
        "consent_to_share_comp": True,
        "offers": [
            {
                "offer_code": offer.offer_code,
                "company_name": offer.company_name,
                "role_title": offer.role_title,
                "ctc": offer.ctc,
                "fixed_pay": offer.fixed_pay,
                "variable_pay": offer.variable_pay,
                "candidate_status": offer.candidate_status,
                "verification_status": offer.verification_status,
            }
            for offer in active_offers
        ],
    }
