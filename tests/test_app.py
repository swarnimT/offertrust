"""Pytest integration suite for OfferTrust API."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base, get_db
from app.main import app
from app.seed import DEMO_PASSWORD, seed_demo_data


@pytest.fixture()
def client(tmp_path: Path):
    """Provide a FastAPI TestClient backed by an isolated temporary SQLite database."""
    db_file = tmp_path / "test_offertrust.db"
    engine = create_engine(
        f"sqlite:///{db_file}",
        connect_args={"check_same_thread": False},
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    db = TestingSessionLocal()
    try:
        seed_demo_data(db)
    finally:
        db.close()

    def override_get_db():
        session = TestingSessionLocal()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def _login(client: TestClient, email: str, password: str = DEMO_PASSWORD) -> str:
    """Authenticate a user and return their Bearer JWT token."""
    resp = client.post("/api/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


def _auth_headers(token: str) -> dict[str, str]:
    """Build Authorization headers for a Bearer token."""
    return {"Authorization": f"Bearer {token}"}


def test_auth_and_rbac_enforcement(client: TestClient):
    """Candidates are blocked from HR and Admin routes with 403 Forbidden."""
    unauth_resp = client.get("/api/candidate/offers")
    assert unauth_resp.status_code == 401

    candidate_token = _login(client, "candidate@demo.com")
    hr_route_resp = client.get("/api/hr/offers/pending", headers=_auth_headers(candidate_token))
    assert hr_route_resp.status_code == 403

    admin_route_resp = client.get("/api/fraud/reports", headers=_auth_headers(candidate_token))
    assert admin_route_resp.status_code == 403


def test_hr_issue_official_offer_and_verify_code(client: TestClient):
    """HR can issue a verified offer with a unique OT-2026-XXXX code and SHA-256 hash."""
    hr_token = _login(client, "hr@demo.com")
    resp = client.post(
        "/api/hr/offers/issue",
        headers=_auth_headers(hr_token),
        json={
            "candidate_email": "candidate@demo.com",
            "company_name": "Apex Cloud Systems",
            "role_title": "Principal Architect",
            "ctc": 5200000,
            "fixed_pay": 4400000,
            "variable_pay": 800000,
        },
    )
    assert resp.status_code == 201, resp.text
    data = resp.json()
    assert data["offer_code"].startswith("OT-2026-")
    assert data["verification_status"] == "Verified"
    assert len(data["document_hash"]) == 64

    verify_resp = client.get(f"/api/verify/{data['offer_code']}")
    assert verify_resp.status_code == 200
    verify_data = verify_resp.json()
    assert verify_data["verification_status"] == "Verified"
    assert verify_data["company_name"] == "Apex Cloud Systems"
    assert "candidate_id" not in verify_data
    assert "email" not in verify_data


def test_candidate_upload_and_duplicate_detection(client: TestClient):
    """Uploading the same offer twice flags is_duplicate=True and writes an AuditLog."""
    candidate_token = _login(client, "candidate@demo.com")
    file_bytes = b"%PDF-1.4\n%OfferTrust test offer document\n"

    first = client.post(
        "/api/candidate/offers/upload",
        headers=_auth_headers(candidate_token),
        data={
            "company_name": "CloudScale Inc",
            "role_title": "Site Reliability Engineer",
            "ctc": "3100000",
            "fixed_pay": "2700000",
            "variable_pay": "400000",
        },
        files={"file": ("cloudscale_offer.pdf", file_bytes, "application/pdf")},
    )
    assert first.status_code == 201, first.text
    assert first.json()["is_duplicate"] is False

    second = client.post(
        "/api/candidate/offers/upload",
        headers=_auth_headers(candidate_token),
        data={
            "company_name": "CloudScale Inc",
            "role_title": "Site Reliability Engineer",
            "ctc": "3100000",
            "fixed_pay": "2700000",
            "variable_pay": "400000",
        },
        files={"file": ("cloudscale_offer.pdf", file_bytes, "application/pdf")},
    )
    assert second.status_code == 201, second.text
    second_data = second.json()
    assert second_data["is_duplicate"] is True

    hr_token = _login(client, "hr@demo.com")
    logs_resp = client.get("/api/audit-logs", headers=_auth_headers(hr_token))
    assert logs_resp.status_code == 200
    actions = [
        log["action"]
        for log in logs_resp.json()
        if log["offer_code"] == second_data["offer_code"]
    ]
    assert "DUPLICATE_OFFER_DETECTED" in actions


def test_consent_enforcement_for_hr_candidate_check(client: TestClient):
    """HR sees compensation only when candidate consent_to_share_comp is True."""
    candidate_token = _login(client, "candidate@demo.com")
    hr_token = _login(client, "hr@demo.com")

    # Disable consent
    off_resp = client.patch(
        "/api/candidate/consent",
        headers=_auth_headers(candidate_token),
        json={"consent_to_share_comp": False},
    )
    assert off_resp.status_code == 200
    assert off_resp.json()["consent_to_share_comp"] is False

    hidden_check = client.get(
        "/api/hr/candidate-check?email=candidate@demo.com",
        headers=_auth_headers(hr_token),
    )
    assert hidden_check.status_code == 200
    hidden_data = hidden_check.json()
    assert hidden_data["has_other_offers"] is True
    assert hidden_data["offer_count"] >= 1
    assert hidden_data["compensation_status"] == "Compensation hidden by candidate consent"
    for offer in hidden_data["offers"]:
        assert "ctc" not in offer
        assert "fixed_pay" not in offer
        assert "variable_pay" not in offer

    # Enable consent
    on_resp = client.patch(
        "/api/candidate/consent",
        headers=_auth_headers(candidate_token),
        json={"consent_to_share_comp": True},
    )
    assert on_resp.status_code == 200
    assert on_resp.json()["consent_to_share_comp"] is True

    visible_check = client.get(
        "/api/hr/candidate-check?email=candidate@demo.com",
        headers=_auth_headers(hr_token),
    )
    assert visible_check.status_code == 200
    visible_data = visible_check.json()
    assert visible_data["consent_to_share_comp"] is True
    assert len(visible_data["offers"]) >= 1
    assert "ctc" in visible_data["offers"][0]
    assert "fixed_pay" in visible_data["offers"][0]
    assert "variable_pay" in visible_data["offers"][0]


def test_transparency_dashboard_zero_pii(client: TestClient):
    """Transparency dashboard aggregates Verified offers with zero candidate PII."""
    resp = client.get("/api/transparency/dashboard")
    assert resp.status_code == 200
    rows = resp.json()
    assert len(rows) >= 1
    for row in rows:
        assert {"company_name", "role_title", "avg_ctc", "min_ctc", "max_ctc", "offer_count"} <= set(
            row.keys()
        )
        assert "candidate_id" not in row
        assert "email" not in row
        assert "name" not in row


def test_fraud_report_admin_blacklist_and_appeal_flow(client: TestClient):
    """Full lifecycle: user reports fraud, Admin blacklists with reason, target user appeals."""
    candidate_token = _login(client, "candidate@demo.com")
    hr_token = _login(client, "hr@demo.com")
    admin_token = _login(client, "admin@demo.com")

    offers_resp = client.get("/api/candidate/offers", headers=_auth_headers(candidate_token))
    assert offers_resp.status_code == 200
    offer_id = offers_resp.json()[0]["id"]

    # HR files a fraud report against the candidate's offer
    report_resp = client.post(
        "/api/fraud/report",
        headers=_auth_headers(hr_token),
        json={
            "offer_id": offer_id,
            "reason": "Altered compensation figure",
            "evidence_text": "Uploaded PDF CTC does not match HR issuance record.",
        },
    )
    assert report_resp.status_code == 201, report_resp.text
    report = report_resp.json()
    assert report["status"] == "Pending"

    # Admin blacklists the target user with a mandatory reason
    review_resp = client.patch(
        f"/api/fraud/reports/{report['id']}/review",
        headers=_auth_headers(admin_token),
        json={
            "status": "Blacklisted",
            "admin_decision_reason": "Verified mismatch between official offer and uploaded PDF.",
        },
    )
    assert review_resp.status_code == 200, review_resp.text
    assert review_resp.json()["status"] == "Blacklisted"

    # Confirm target user is now marked blacklisted
    me_resp = client.get("/api/auth/me", headers=_auth_headers(candidate_token))
    assert me_resp.status_code == 200
    assert me_resp.json()["is_blacklisted"] is True

    # Flagged candidate submits an appeal
    appeal_resp = client.post(
        f"/api/fraud/reports/{report['id']}/appeal",
        headers=_auth_headers(candidate_token),
        json={"appeal_text": "I uploaded an earlier revision by mistake; attaching revised letter."},
    )
    assert appeal_resp.status_code == 200, appeal_resp.text
    assert appeal_resp.json()["status"] == "Appealed"
