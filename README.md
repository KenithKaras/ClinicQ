# ClinicQ

ClinicQ is a multi-tenant clinic queue and appointment management web application designed for Indian outpatient clinics. It replaces crowded paper queues with daily rotating QR code booking, live token tracking, reception billing records, and a waiting-room TV display.

---

## Main Features

- **Daily QR Code Booking**: Each clinic generates a daily HMAC-SHA256 QR poster (`/doctor/qr`, `/reception/qr`). Patients scan to request an appointment without installing an app or creating an account.
- **Token Queue & Consultation Flow**: Receptionists confirm online bookings or register walk-ins, assign atomic sequential token numbers per clinic timezone, print 80mm / A4 token slips, correct patient name/phone, and call the next patient. Doctors mark consultations as done and set bill amounts.
- **Live Waiting-Room TV Display & Patient Status Page**: Real-time queue updates via Supabase Realtime (with version-counter refetching), patients-ahead count, estimated wait time based on `avg_consultation_mins`, and self-cancellation for `Pending` / `Waiting` bookings.
- **Billing Records & UPI Intent**: Reception records cash/UPI payments, clears or reverses payments (owner-only), and generates patient receipts; patients can trigger a UPI deep-link from their status page when enabled by the clinic owner.
- **Transactional Notification Outbox**: Queues confirmation and turn-approaching notifications with opt-out support, per-phone/per-clinic daily caps, and a mock provider mode for local development.
- **Staff Management & Clinic Settings**: Owners can view/add/deactivate receptionists, reset staff passwords (with owner password verification and lockout), configure clinic profile, IANA timezone (blocked while active appointments exist today), consultation duration, and receptionist idle timeout.
- **Offline Banner & Paper Fallback**: Detects connectivity loss, disables mutating actions while offline, marks stale data after 60 seconds, and provides an emergency desk runbook ([docs/PAPER_FALLBACK.md](docs/PAPER_FALLBACK.md)).

---

## Tech Stack

- **Backend**: Python 3.12+, FastAPI, Uvicorn, Pydantic v2, `supabase-py`, `cryptography` (AES-256-GCM)
- **Frontend**: React 18, TypeScript, Vite, Tailwind CSS, React Router, Lucide Icons, `qrcode.react`
- **Database, Auth & Realtime**: Supabase (PostgreSQL, Supabase Auth, Supabase Realtime, Row Level Security)
- **Testing & Tooling**: Python integration/unit scripts, Playwright (E2E browser tests), GitHub Actions CI

---

## Architecture Overview

```text
ClinicQ/
├── backend/app/
│   ├── core/          # Settings, JWT/session security, HMAC QR tokens, rate limiter, Supabase admin client
│   ├── routers/       # auth, clinics, bookings, appointments, notifications
│   ├── schemas/       # Pydantic request/response validation
│   ├── services/      # Transactional notification outbox & provider abstraction
│   └── main.py        # FastAPI entrypoint, security headers, CORS, request size limit
├── frontend/src/
│   ├── components/    # Navbar, ProtectedRoute, OfflineBanner, InactivityModal, PrintableTokenSlip, OnboardingCard, EditPatientModal
│   ├── context/       # AuthContext (Supabase Auth session + /auth/session-started audit)
│   ├── lib/           # Supabase client, FastAPI HTTP client
│   └── pages/         # Landing, SignupClinic, Login, DoctorDashboard, ReceptionistDashboard, TodayQrPage, WaitingRoomDisplayPage, PatientBookingPage, PatientStatusPage
├── supabase/
│   └── migrations/    # SQL migrations 001 through 009
├── docs/              # DEPLOYMENT_GUIDE.md, BACKUP_AND_RESTORE.md, PAPER_FALLBACK.md
└── tests/             # Unit, security lockdown, authorization matrix, and Playwright E2E suites
```

- **Write Perimeter**: Browser clients use the Supabase `anon` key and user JWT strictly for Supabase Auth sign-in and allowed Realtime/read flows. All state mutations go through FastAPI using the server-side `SUPABASE_SERVICE_ROLE_KEY`.
- **Realtime Sync**: A database trigger bumps a queue version counter on appointment status changes so dashboards, TV displays, and patient status pages refresh immediately.

---

## Security Overview (Implemented Controls)

- **Database Lockdown (Migrations 008 & 009)**: Direct table writes and direct `EXECUTE` grants on `public` functions are revoked from `PUBLIC`, `anon`, and `authenticated`. Sensitive clinic settings, onboarding flags, `profiles.sessions_revoked_at`, and `clinic_secrets` are inaccessible to `anon` and write-protected at the database layer.
- **Multi-Tenant Isolation & Role Checks**: Every protected FastAPI endpoint validates the caller's Supabase JWT, checks `profiles.is_active`, enforces `owner` vs `receptionist` roles, and scopes queries to `current_profile["clinic_id"]`.
- **Immediate Session Revocation & Idle Logout**: `POST /api/v1/auth/logout-all` sets `profiles.sessions_revoked_at` and revokes Supabase refresh tokens; the backend rejects any JWT whose `iat` precedes `sessions_revoked_at`. Staff dashboards also enforce inactivity auto-logout (60 min for owners, owner-configurable 15–480 min for receptionists) with a 60-second warning modal.
- **Cryptographic Daily QR & Secret Encryption**: Daily QR tokens are HMAC-SHA256 signed per clinic and clinic-timezone date. Clinic secrets (`qr_secret` etc.) reside in `clinic_secrets` encrypted with AES-256-GCM using `ENCRYPTION_KEY`.
- **Rate Limiting & Anti-PII Logging**: In-memory sliding-window rate limits protect booking, failed status lookups, login/password verification, and clinic registration (requires single backend instance unless shared store is added). Raw phone numbers, access tokens, and visit reasons are excluded from application logs and printable token slips; phone numbers in staff views and audit logs are masked.
- **HTTP Security Headers**: FastAPI attaches `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, and `1 MB` request body limits; Nginx uses `nginx.conf.template` (`envsubst`) for strict `Content-Security-Policy` with exact `${SUPABASE_HOST}` origins (no wildcards). Swagger/OpenAPI docs are disabled when `ENVIRONMENT=production`.

---

## Local Setup (Windows PowerShell)

### Prerequisites

- **Python** 3.12+
- **Node.js** 20+ and **npm**
- A **dedicated TEST Supabase project** (free tier works for local dev/testing)

### 1. Configure Environment Variables

Copy `.env.example` to `.env` in the repository root (and optionally `frontend/.env.example` to `frontend/.env`; if `frontend/.env` does not exist, `vite.config.ts` reads `VITE_*` variables from the root `.env`):

```powershell
Copy-Item .env.example .env
```

Required variables in `.env` (see `.env.example` for full list):

- `ENVIRONMENT=development` (backend defaults to `production`, which disables `/docs` and local-network CORS)
- `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY`
- `SECRET_KEY`, `ENCRYPTION_KEY` (unique 32+ character strings)
- `CORS_ORIGINS=http://localhost:5173,http://localhost:3000,http://127.0.0.1:5173`
- `FRONTEND_URL=http://localhost:5173`
- `MOCK_NOTIFICATION_PROVIDER=true`
- `VITE_SUPABASE_URL`, `VITE_SUPABASE_ANON_KEY`, `VITE_API_BASE_URL=http://localhost:8000/api/v1`

### 2. Apply Supabase Migrations (In Order)

Apply every SQL file in `supabase/migrations/` sequentially (`001` through `009`) in your **TEST** Supabase SQL Editor, or via `scripts/migrate.py`:

1. `001_initial_schema.sql`
2. `002_rls_and_functions.sql`
3. `003_phase3_queue_enhancements.sql`
4. `004_phase4_realtime_replica.sql`
5. `005_phase5_billing_upi.sql`
6. `006_phase6_notifications.sql`
7. `007_phase7_hardening.sql`
8. `008_phase7b_lockdown.sql`
9. `009_pilot_readiness.sql`

### 3. Install Dependencies & Start Servers

**Terminal 1 — Backend (FastAPI):**

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r backend/requirements.txt
$env:PYTHONPATH="backend"
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

- Health check: `http://localhost:8000/api/v1/health`
- API docs (dev only): `http://localhost:8000/docs`

**Terminal 2 — Frontend (React + Vite):**

```powershell
cd frontend
npm ci
npm run dev
```

- App URL: `http://localhost:5173`

---

## Running Tests

> **WARNING**: All database-backed test suites (`test_phase*.py`, `test_authorization_matrix.py`, `test_direct_db_writes.py`, `test_staff_management.py`, `test_pilot_readiness.py`, `*.mjs`) create real records and auth users via your configured `SUPABASE_URL` / `SUPABASE_SERVICE_ROLE_KEY`. **Always run tests against a dedicated TEST Supabase project — NEVER against production.**

### DB-Free Unit Test (Safe Offline / CI)

```powershell
$env:PYTHONPATH="backend"
python tests/test_midnight_rollover.py
```

### Secret Scanner & Frontend Build Check

```powershell
cd frontend
npm run build
cd ..
python scripts/scan_secrets.py
```

### Live TEST-Database & E2E Suites (Requires Backend + Dedicated TEST Supabase Project)

```powershell
$env:PYTHONPATH="backend"
python tests/test_pilot_readiness.py
python tests/test_authorization_matrix.py
python tests/test_direct_db_writes.py
python tests/test_staff_management.py
python tests/test_final_quality_security.py

# Playwright E2E (requires backend on :8000 and frontend on :5173)
npm ci
npx playwright install chromium
node tests/test_logged_in_e2e.mjs
node tests/test_clinical_journey_e2e.mjs
```

---

Proprietary, all rights reserved.
