"""Candidate-facing endpoints for offer uploads, status updates, and consent."""

import hashlib
from pathlib import Path
from typing import Literal, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from pydantic import BaseModel, ConfigDict
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.auth import require_role
from app.database import get_db
from app.models import Offer, User
from app.routers import generate_offer_code, record_audit_log, serialize_offer

router = APIRouter(prefix="/api/candidate", tags=["Candidate"])

ALLOWED_EXTENSIONS = {".pdf", ".png", ".jpg"}
MAX_FILE_SIZE_BYTES = 5 * 1024 * 1024  # 5 MB


class CandidateStatusUpdate(BaseModel):
    """Payload to update a candidate's offer acceptance status."""

    model_config = ConfigDict(extra="forbid")

    candidate_status: Literal["Offered", "Accepted", "Declined", "Withdrawn", "Joined"]


class ConsentUpdate(BaseModel):
    """Optional payload to explicitly set or toggle compensation sharing consent."""

    model_config = ConfigDict(extra="forbid")

    consent_to_share_comp: Optional[bool] = None


@router.post("/offers/upload", status_code=status.HTTP_201_CREATED)
async def upload_offer(
    company_name: str = Form(..., min_length=1, max_length=255),
    role_title: str = Form(..., min_length=1, max_length=255),
    ctc: float = Form(..., gt=0),
    fixed_pay: float = Form(..., ge=0),
    variable_pay: float = Form(0.0, ge=0),
    file: UploadFile = File(...),
    current_user: User = Depends(require_role(["candidate"])),
    db: Session = Depends(get_db),
) -> dict:
    """Upload an offer document, compute SHA-256 hash, and detect duplicates."""
    original_name = file.filename or "offer_document"
    ext = Path(original_name).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only .pdf, .png, and .jpg files are supported",
        )

    content = await file.read()
    if not content:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty",
        )
    if len(content) > MAX_FILE_SIZE_BYTES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File size exceeds the 5MB limit",
        )

    document_hash = hashlib.sha256(content).hexdigest()
    clean_company = company_name.strip()
    clean_role = role_title.strip()

    duplicate_match = db.scalar(
        select(Offer.id).where(
            or_(
                Offer.document_hash == document_hash,
                (
                    (Offer.candidate_id == current_user.id)
                    & (func.lower(Offer.company_name) == clean_company.lower())
                    & (func.lower(Offer.role_title) == clean_role.lower())
                ),
            )
        )
    )
    is_duplicate = duplicate_match is not None

    offer = Offer(
        offer_code=generate_offer_code(db),
        candidate_id=current_user.id,
        hr_id=None,
        company_name=clean_company,
        role_title=clean_role,
        ctc=ctc,
        fixed_pay=fixed_pay,
        variable_pay=variable_pay,
        candidate_status="Offered",
        verification_status="Pending Verification",
        document_hash=document_hash,
        file_name=Path(original_name).name,
        is_duplicate=is_duplicate,
    )
    db.add(offer)
    db.flush()

    if is_duplicate:
        record_audit_log(
            db=db,
            offer_id=offer.id,
            actor_id=current_user.id,
            action="DUPLICATE_OFFER_DETECTED",
            details=(
                f"Duplicate offer flagged on upload of {offer.file_name} "
                f"(hash {document_hash[:12]}...) for {clean_company} - {clean_role}."
            ),
        )
    else:
        record_audit_log(
            db=db,
            offer_id=offer.id,
            actor_id=current_user.id,
            action="OFFER_UPLOADED",
            details=f"Candidate uploaded {offer.file_name} for {clean_company} - {clean_role}.",
        )

    db.commit()
    db.refresh(offer)
    return serialize_offer(offer)


@router.get("/offers")
def list_candidate_offers(
    current_user: User = Depends(require_role(["candidate"])),
    db: Session = Depends(get_db),
) -> list[dict]:
    """Return all offers belonging to the logged-in candidate."""
    offers = db.scalars(
        select(Offer)
        .where(Offer.candidate_id == current_user.id)
        .order_by(Offer.created_at.desc())
    ).all()
    return [serialize_offer(offer) for offer in offers]


@router.patch("/offers/{offer_id}/status")
def update_candidate_offer_status(
    offer_id: int,
    payload: CandidateStatusUpdate,
    current_user: User = Depends(require_role(["candidate"])),
    db: Session = Depends(get_db),
) -> dict:
    """Update the candidate's status for one of their own offers."""
    offer = db.get(Offer, offer_id)
    if offer is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Offer not found")
    if offer.candidate_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only update your own offers",
        )

    previous_status = offer.candidate_status
    offer.candidate_status = payload.candidate_status

    record_audit_log(
        db=db,
        offer_id=offer.id,
        actor_id=current_user.id,
        action="CANDIDATE_STATUS_UPDATED",
        details=f"Candidate status changed from '{previous_status}' to '{payload.candidate_status}'.",
    )

    db.commit()
    db.refresh(offer)
    return serialize_offer(offer)


@router.patch("/consent")
def toggle_compensation_consent(
    payload: Optional[ConsentUpdate] = None,
    current_user: User = Depends(require_role(["candidate"])),
    db: Session = Depends(get_db),
) -> dict:
    """Toggle or explicitly set the candidate's compensation sharing consent."""
    if payload is not None and payload.consent_to_share_comp is not None:
        current_user.consent_to_share_comp = payload.consent_to_share_comp
    else:
        current_user.consent_to_share_comp = not current_user.consent_to_share_comp

    db.commit()
    db.refresh(current_user)
    return {"consent_to_share_comp": current_user.consent_to_share_comp}
