"""Security-focused pytest suite for OfferTrust API.

Covers privilege escalation, mass assignment, unauthenticated access,
broken RBAC, tampered JWTs, SQL injection, and malicious file uploads.
"""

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
    db_file = tmp_path / "test_security.db"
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
    """Authenticate and return the Bearer token."""
    resp = client.post("/api/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


# ── 1. Privilege Escalation Block ──────────────────────────────────────


class TestPrivilegeEscalation:
    """Attempting to register with role='admin' or any non-allowed role must be rejected."""

    def test_register_as_admin_blocked(self, client: TestClient):
        """role='admin' must be rejected (422 from Literal validation or 403 from guard)."""
        resp = client.post(
            "/api/auth/register",
            json={
                "name": "Evil Admin",
                "email": "evil@admin.com",
                "password": "Password123!",
                "role": "admin",
            },
        )
        assert resp.status_code in (403, 422), f"Expected 403/422, got {resp.status_code}"

    def test_register_as_superuser_blocked(self, client: TestClient):
        """Completely fabricated roles must also be rejected."""
        resp = client.post(
            "/api/auth/register",
            json={
                "name": "Super User",
                "email": "super@user.com",
                "password": "Password123!",
                "role": "superuser",
            },
        )
        assert resp.status_code in (403, 422)


# ── 2. Mass Assignment Block ──────────────────────────────────────────


class TestMassAssignment:
    """Extra/hidden fields must be rejected with 422 (extra='forbid')."""

    def test_register_extra_is_blacklisted_rejected(self, client: TestClient):
        resp = client.post(
            "/api/auth/register",
            json={
                "name": "Inject User",
                "email": "inject@test.com",
                "password": "Password123!",
                "role": "candidate",
                "is_blacklisted": False,
            },
        )
        assert resp.status_code == 422

    def test_register_extra_is_verified_org_rejected(self, client: TestClient):
        resp = client.post(
            "/api/auth/register",
            json={
                "name": "Inject User",
                "email": "inject2@test.com",
                "password": "Password123!",
                "role": "hr",
                "company_name": "Fake Corp",
                "is_verified_org": True,
            },
        )
        assert resp.status_code == 422

    def test_login_extra_fields_rejected(self, client: TestClient):
        resp = client.post(
            "/api/auth/login",
            json={
                "email": "candidate@demo.com",
                "password": DEMO_PASSWORD,
                "role": "admin",
            },
        )
        assert resp.status_code == 422

    def test_candidate_status_extra_fields_rejected(self, client: TestClient):
        token = _login(client, "candidate@demo.com")
        offers = client.get("/api/candidate/offers", headers=_auth(token)).json()
        assert len(offers) > 0
        resp = client.patch(
            f"/api/candidate/offers/{offers[0]['id']}/status",
            headers=_auth(token),
            json={
                "candidate_status": "Accepted",
                "verification_status": "Verified",
            },
        )
        assert resp.status_code == 422

    def test_hr_issue_extra_fields_rejected(self, client: TestClient):
        token = _login(client, "hr@demo.com")
        resp = client.post(
            "/api/hr/offers/issue",
            headers=_auth(token),
            json={
                "candidate_email": "candidate@demo.com",
                "role_title": "Engineer",
                "ctc": 1000000,
                "fixed_pay": 900000,
                "is_duplicate": True,
            },
        )
        assert resp.status_code == 422

    def test_hr_verify_extra_fields_rejected(self, client: TestClient):
        token = _login(client, "hr@demo.com")
        pending = client.get("/api/hr/offers/pending", headers=_auth(token)).json()
        if pending:
            resp = client.patch(
                f"/api/hr/offers/{pending[0]['id']}/verify",
                headers=_auth(token),
                json={
                    "verification_status": "Verified",
                    "candidate_status": "Joined",
                },
            )
            assert resp.status_code == 422

    def test_fraud_report_extra_fields_rejected(self, client: TestClient):
        token = _login(client, "candidate@demo.com")
        offers = client.get("/api/candidate/offers", headers=_auth(token)).json()
        resp = client.post(
            "/api/fraud/report",
            headers=_auth(token),
            json={
                "offer_id": offers[0]["id"],
                "reason": "Fake offer",
                "evidence_text": "Details here",
                "status": "Blacklisted",
            },
        )
        assert resp.status_code == 422

    def test_fraud_review_extra_fields_rejected(self, client: TestClient):
        token = _login(client, "admin@demo.com")
        resp = client.patch(
            "/api/fraud/reports/1/review",
            headers=_auth(token),
            json={
                "status": "Dismissed",
                "admin_decision_reason": "No evidence found",
                "is_blacklisted": True,
            },
        )
        assert resp.status_code in (404, 422)

    def test_fraud_appeal_extra_fields_rejected(self, client: TestClient):
        token = _login(client, "candidate@demo.com")
        resp = client.post(
            "/api/fraud/reports/1/appeal",
            headers=_auth(token),
            json={
                "appeal_text": "I appeal this decision",
                "status": "Dismissed",
            },
        )
        assert resp.status_code in (404, 422)


# ── 3. Unauthenticated Access ─────────────────────────────────────────


class TestUnauthenticatedAccess:
    """Protected endpoints must return 401 without a JWT token."""

    def test_candidate_offers_unauthenticated(self, client: TestClient):
        assert client.get("/api/candidate/offers").status_code == 401

    def test_hr_pending_unauthenticated(self, client: TestClient):
        assert client.get("/api/hr/offers/pending").status_code == 401

    def test_fraud_reports_unauthenticated(self, client: TestClient):
        assert client.get("/api/fraud/reports").status_code == 401

    def test_fraud_review_unauthenticated(self, client: TestClient):
        resp = client.patch(
            "/api/fraud/reports/1/review",
            json={"status": "Dismissed", "admin_decision_reason": "test"},
        )
        assert resp.status_code == 401

    def test_audit_logs_unauthenticated(self, client: TestClient):
        assert client.get("/api/audit-logs").status_code == 401


# ── 4. Broken Access Control (RBAC) ───────────────────────────────────


class TestBrokenAccessControl:
    """Non-admin roles must be blocked from admin-only endpoints with 403."""

    def test_candidate_cannot_list_fraud_reports(self, client: TestClient):
        token = _login(client, "candidate@demo.com")
        assert client.get("/api/fraud/reports", headers=_auth(token)).status_code == 403

    def test_hr_cannot_list_fraud_reports(self, client: TestClient):
        token = _login(client, "hr@demo.com")
        assert client.get("/api/fraud/reports", headers=_auth(token)).status_code == 403

    def test_candidate_cannot_review_fraud_report(self, client: TestClient):
        token = _login(client, "candidate@demo.com")
        resp = client.patch(
            "/api/fraud/reports/1/review",
            headers=_auth(token),
            json={"status": "Blacklisted", "admin_decision_reason": "test"},
        )
        assert resp.status_code == 403

    def test_hr_cannot_review_fraud_report(self, client: TestClient):
        token = _login(client, "hr@demo.com")
        resp = client.patch(
            "/api/fraud/reports/1/review",
            headers=_auth(token),
            json={"status": "Blacklisted", "admin_decision_reason": "test"},
        )
        assert resp.status_code == 403

    def test_candidate_cannot_access_hr_pending(self, client: TestClient):
        token = _login(client, "candidate@demo.com")
        assert client.get("/api/hr/offers/pending", headers=_auth(token)).status_code == 403

    def test_hr_cannot_access_candidate_offers(self, client: TestClient):
        token = _login(client, "hr@demo.com")
        assert client.get("/api/candidate/offers", headers=_auth(token)).status_code == 403

    def test_candidate_cannot_access_audit_logs(self, client: TestClient):
        token = _login(client, "candidate@demo.com")
        assert client.get("/api/audit-logs", headers=_auth(token)).status_code == 403


# ── 5. Tampered JWT ───────────────────────────────────────────────────


class TestTamperedJWT:
    """Fake, malformed, or wrong-secret tokens must return 401."""

    def test_completely_fake_token(self, client: TestClient):
        resp = client.get(
            "/api/candidate/offers",
            headers={"Authorization": "Bearer totallyFakeToken123"},
        )
        assert resp.status_code == 401

    def test_malformed_header(self, client: TestClient):
        resp = client.get(
            "/api/candidate/offers",
            headers={"Authorization": "NotBearer abc.def.ghi"},
        )
        assert resp.status_code in (401, 403)

    def test_wrong_secret_jwt(self, client: TestClient):
        import jwt as pyjwt
        from datetime import datetime, timedelta, timezone

        fake_payload = {
            "sub": "1",
            "email": "candidate@demo.com",
            "role": "admin",
            "exp": datetime.now(timezone.utc) + timedelta(hours=1),
        }
        fake_token = pyjwt.encode(fake_payload, "wrong-secret-key", algorithm="HS256")
        resp = client.get(
            "/api/fraud/reports",
            headers={"Authorization": f"Bearer {fake_token}"},
        )
        assert resp.status_code == 401

    def test_empty_bearer(self, client: TestClient):
        resp = client.get(
            "/api/candidate/offers",
            headers={"Authorization": "Bearer "},
        )
        assert resp.status_code == 401


# ── 6. SQL Injection Check ────────────────────────────────────────────


class TestSQLInjection:
    """SQL injection payloads must not leak data or crash the server."""

    def test_login_sqli_email(self, client: TestClient):
        resp = client.post(
            "/api/auth/login",
            json={"email": "' OR '1'='1", "password": "anything"},
        )
        assert resp.status_code == 401
        assert "Invalid email or password" in resp.json().get("detail", "")

    def test_login_sqli_password(self, client: TestClient):
        resp = client.post(
            "/api/auth/login",
            json={"email": "candidate@demo.com", "password": "' OR '1'='1"},
        )
        assert resp.status_code == 401

    def test_hr_candidate_check_sqli(self, client: TestClient):
        token = _login(client, "hr@demo.com")
        resp = client.get(
            "/api/hr/candidate-check",
            params={"email": "' OR '1'='1' --"},
            headers=_auth(token),
        )
        assert resp.status_code in (404, 422)
        if resp.status_code == 404:
            assert "Candidate not found" in resp.json().get("detail", "")

    def test_verify_code_sqli(self, client: TestClient):
        resp = client.get("/api/verify/' OR '1'='1")
        assert resp.status_code == 404


# ── 7. Malicious File Upload Block ────────────────────────────────────


class TestMaliciousFileUpload:
    """Only .pdf, .png, and .jpg files are allowed; all other extensions must be rejected."""

    def test_exe_upload_blocked(self, client: TestClient):
        token = _login(client, "candidate@demo.com")
        resp = client.post(
            "/api/candidate/offers/upload",
            headers=_auth(token),
            data={
                "company_name": "Evil Corp",
                "role_title": "Hacker",
                "ctc": "1000000",
                "fixed_pay": "900000",
                "variable_pay": "100000",
            },
            files={"file": ("payload.exe", b"MZ\x90\x00evil", "application/octet-stream")},
        )
        assert resp.status_code == 400
        assert "Only .pdf, .png, and .jpg" in resp.json()["detail"]

    def test_py_upload_blocked(self, client: TestClient):
        token = _login(client, "candidate@demo.com")
        resp = client.post(
            "/api/candidate/offers/upload",
            headers=_auth(token),
            data={
                "company_name": "Script Corp",
                "role_title": "Dev",
                "ctc": "1000000",
                "fixed_pay": "900000",
                "variable_pay": "100000",
            },
            files={"file": ("shell.py", b"import os; os.system('rm -rf /')", "text/x-python")},
        )
        assert resp.status_code == 400

    def test_html_upload_blocked(self, client: TestClient):
        token = _login(client, "candidate@demo.com")
        resp = client.post(
            "/api/candidate/offers/upload",
            headers=_auth(token),
            data={
                "company_name": "XSS Corp",
                "role_title": "Frontend",
                "ctc": "1000000",
                "fixed_pay": "900000",
                "variable_pay": "100000",
            },
            files={"file": ("xss.html", b"<script>alert(1)</script>", "text/html")},
        )
        assert resp.status_code == 400

    def test_double_extension_blocked(self, client: TestClient):
        """Files like 'offer.pdf.exe' must be rejected (extension is .exe)."""
        token = _login(client, "candidate@demo.com")
        resp = client.post(
            "/api/candidate/offers/upload",
            headers=_auth(token),
            data={
                "company_name": "Tricky Corp",
                "role_title": "Ninja",
                "ctc": "1000000",
                "fixed_pay": "900000",
                "variable_pay": "100000",
            },
            files={"file": ("offer.pdf.exe", b"MZ\x90fake", "application/octet-stream")},
        )
        assert resp.status_code == 400


# ── 8. Security Headers ──────────────────────────────────────────────


class TestSecurityHeaders:
    """Every response must carry hardening headers."""

    def test_health_has_security_headers(self, client: TestClient):
        resp = client.get("/health")
        assert resp.headers["X-Content-Type-Options"] == "nosniff"
        assert resp.headers["X-Frame-Options"] == "DENY"
        assert resp.headers["X-XSS-Protection"] == "1; mode=block"

    def test_api_response_has_security_headers(self, client: TestClient):
        resp = client.get("/api/transparency/dashboard")
        assert resp.headers["X-Content-Type-Options"] == "nosniff"
        assert resp.headers["X-Frame-Options"] == "DENY"
        assert resp.headers["X-XSS-Protection"] == "1; mode=block"
