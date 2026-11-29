"""Fraud reporting, admin review/blacklisting, and appeal endpoints."""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import get_current_user, require_role
from app.database import get_db
from app.models import AuditAction, FraudReport, FraudStatus, Offer, User, UserRole
from app.routers import record_audit_log
from app.schemas import FraudAppealRequest, FraudReportCreate, FraudReviewRequest

router = APIRouter(prefix="/api/fraud", tags=["Fraud & Governance"])


def _serialize_report(report: FraudReport) -> dict:
    """Serialize a FraudReport ORM instance."""
    return {
        "id": report.id,
        "offer_id": report.offer_id,
        "reporter_id": report.reporter_id,
        "target_user_id": report.target_user_id,
        "reason": report.reason,
        "evidence_text": report.evidence_text,
        "status": report.status,
        "admin_decision_reason": report.admin_decision_reason,
        "appeal_text": report.appeal_text,
        "created_at": report.created_at.isoformat(),
    }


@router.post("/report", status_code=status.HTTP_201_CREATED)
def submit_fraud_report(
    payload: FraudReportCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Allow any authenticated user to report a suspected fake or misleading offer."""
    offer = db.get(Offer, payload.offer_id)
    if offer is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Offer not found")

    if payload.target_user_id is not None:
        target_user = db.get(User, payload.target_user_id)
        if target_user is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Target user not found",
            )
        target_user_id = target_user.id
    elif current_user.role == UserRole.HR.value:
        target_user_id = offer.candidate_id
    else:
        target_user_id = offer.hr_id if offer.hr_id is not None else offer.candidate_id

    report = FraudReport(
        offer_id=offer.id,
        reporter_id=current_user.id,
        target_user_id=target_user_id,
        reason=payload.reason.strip(),
        evidence_text=payload.evidence_text.strip(),
        status=FraudStatus.PENDING.value,
    )
    db.add(report)
    db.flush()

    record_audit_log(
        db=db,
        offer_id=offer.id,
        actor_id=current_user.id,
        action=AuditAction.FRAUD_REPORTED.value,
        details=f"Fraud report #{report.id} filed by {current_user.email}: {report.reason}",
    )

    db.commit()
    db.refresh(report)
    return _serialize_report(report)


@router.get("/reports")
def list_fraud_reports(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    current_user: User = Depends(require_role([UserRole.ADMIN.value])),
    db: Session = Depends(get_db),
) -> list[dict]:
    """Return paginated fraud reports for Admin review."""
    reports = db.scalars(
        select(FraudReport)
        .order_by(FraudReport.created_at.desc(), FraudReport.id.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    return [_serialize_report(report) for report in reports]


@router.patch("/reports/{report_id}/review")
def review_fraud_report(
    report_id: int,
    payload: FraudReviewRequest,
    current_user: User = Depends(require_role([UserRole.ADMIN.value])),
    db: Session = Depends(get_db),
) -> dict:
    """Admin-only endpoint to blacklist a target user or dismiss a fraud report."""
    decision_reason = payload.admin_decision_reason.strip()
    if not decision_reason:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="admin_decision_reason is mandatory",
        )

    report = db.get(FraudReport, report_id)
    if report is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Fraud report not found")

    report.status = payload.status.value
    report.admin_decision_reason = decision_reason

    if payload.status == FraudStatus.BLACKLISTED:
        target_user = db.get(User, report.target_user_id)
        if target_user is not None:
            target_user.is_blacklisted = True

    action = (
        AuditAction.FRAUD_REPORT_BLACKLISTED.value
        if payload.status == FraudStatus.BLACKLISTED
        else AuditAction.FRAUD_REPORT_DISMISSED.value
    )
    record_audit_log(
        db=db,
        offer_id=report.offer_id,
        actor_id=current_user.id,
        action=action,
        details=f"Admin ({current_user.email}) marked report #{report.id} as {report.status}: {decision_reason}",
    )

    db.commit()
    db.refresh(report)
    return _serialize_report(report)


@router.post("/reports/{report_id}/appeal")
def appeal_fraud_report(
    report_id: int,
    payload: FraudAppealRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Allow a flagged user to submit an appeal against a fraud report."""
    report = db.get(FraudReport, report_id)
    if report is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Fraud report not found")
    if report.target_user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the flagged user may appeal this report",
        )

    appeal_text = payload.appeal_text.strip()
    if not appeal_text:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Appeal text cannot be empty",
        )

    report.appeal_text = appeal_text
    report.status = FraudStatus.APPEALED.value

    record_audit_log(
        db=db,
        offer_id=report.offer_id,
        actor_id=current_user.id,
        action=AuditAction.FRAUD_APPEAL_SUBMITTED.value,
        details=f"User ({current_user.email}) submitted an appeal for report #{report.id}.",
    )

    db.commit()
    db.refresh(report)
    return _serialize_report(report)
