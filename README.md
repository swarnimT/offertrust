# OfferTrust — Transparent & Verified Recruitment Offer Portal

OfferTrust is a full-stack recruitment trust and offer-verification platform designed to eliminate fake offer letters, detect duplicate submissions, enforce candidate compensation privacy, and publish anonymized market pay benchmarks.

## Problem Statement

Modern hiring suffers from two asymmetric trust gaps:
1. **Unverified & Forged Offers**: Employers and recruiters struggle to verify whether competing offers presented by candidates are genuine or altered.
2. **Compensation Opacity & Privacy**: Candidates want verifiable proof of their offers without exposing confidential pay figures to every recruiter unless they explicitly consent.

OfferTrust solves both with cryptographic document hashing (SHA-256), role-based verification workflows, strict consent-gated HR checks, and an immutable audit trail.

## Architecture

- **Backend**: Python 3.11, FastAPI, SQLAlchemy 2.0 ORM, SQLite (`offertrust.db`)
- **Auth & Security**: `bcrypt` password hashing, `PyJWT` Bearer tokens, Role-Based Access Control (`candidate`, `hr`, `admin`)
- **Frontend**: Vanilla JS + Tailwind CSS (CDN) served directly by FastAPI from `app/static/`
- **Deployment**: Single-container Docker image targeting Google Cloud Run (port `8080`)

## Implemented Features

- **Authentication & RBAC (`/api/auth/*`)**: Registration, login, and role-enforced dependencies (`403 Forbidden` on unauthorized role access).
- **Candidate Offer Wallet (`/api/candidate/*`)**:
  - Upload `.pdf`, `.png`, or `.jpg` offer letters (<= 5MB) with SHA-256 document hashing.
  - Automatic duplicate detection by `document_hash` or `(candidate_id, company_name, role_title)` logged to `AuditLog`.
  - Candidate offer status tracking (`Offered`, `Accepted`, `Declined`, `Withdrawn`, `Joined`).
  - Consent toggle (`consent_to_share_comp`) controlling whether HR can view compensation figures.
- **HR Verification Console (`/api/hr/*`)**:
  - Issue official verified offers directly to a candidate's email (`OT-2026-XXXX`).
  - Review and `Verify` / `Reject` candidate-uploaded offers.
  - Consent-gated Candidate Offer Checker (`/api/hr/candidate-check?email=...`) returning offer counts while hiding pay details unless candidate consent is `True`.
- **Public Verification & Transparency (`/api/verify/{offer_code}`, `/api/transparency/dashboard`)**:
  - PII-free offer code verification.
  - Anonymized compensation benchmarks (avg, min, max CTC, offer count) grouped by company and role for all `Verified` offers.
- **Fraud Governance & Audit Trail (`/api/fraud/*`, `/api/audit-logs`)**:
  - Fraud reporting by authenticated users.
  - Admin review (`Blacklisted` or `Dismissed`) with mandatory `admin_decision_reason`.
  - User appeal workflow (`Appealed`) and immutable audit log viewer.

## Demo Credentials

The database is automatically seeded on startup with 3 demo accounts (all sharing password `Password123!`):

| Role | Email | Password |
| :--- | :--- | :--- |
| Candidate | `candidate@demo.com` | `Password123!` |
| HR | `hr@demo.com` | `Password123!` |
| Admin | `admin@demo.com` | `Password123!` |

## Local Development & Testing

```bash
# 1. Create & activate a virtual environment
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate

# 2. Install dependencies
pip install -r requirements.txt

# 3. Run the application on port 8080
uvicorn app.main:app --reload --host 0.0.0.0 --port 8080

# 4. Run the pytest suite
pytest -v
```

Open `http://localhost:8080` in your browser to use the portal (or `http://localhost:8080/docs` for Swagger UI).

## Deploy to Google Cloud Run

```bash
gcloud run deploy offertrust \
  --source . \
  --platform managed \
  --region us-central1 \
  --allow-unauthenticated \
  --port 8080 \
  --set-env-vars SECRET_KEY="replace-with-a-strong-random-secret"
```
