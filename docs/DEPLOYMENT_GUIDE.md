# ClinicQ Production Deployment Guide (Render & Railway)

This guide provides end-to-end instructions for deploying ClinicQ to production targeting **Render** (primary) and **Railway** (alternative) backed by a managed Supabase PostgreSQL database.

---

## 1. System Architecture & Topology

```
                       [ Patient Mobile / Staff Web Browsers ]
                                          │
                                 HTTPS    │ (Strict CSP, HSTS, frame-ancestors 'none')
                                          ▼
                ┌────────────────────────────────────────────────────────┐
                │             Frontend Service (app.clinicq.com)          │
                │  Render Web Service (Docker Nginx) or Static Site SPA  │
                │  • Same-Origin /api Reverse Proxy or URL Rewrite       │
                └─────────────────────────┬──────────────────────────────┘
                                          │ Proxied /api/v1 calls (Same-Origin)
                                          ▼
                ┌────────────────────────────────────────────────────────┐
                │             Backend Service (api.clinicq.com)          │
                │  Render Web Service (FastAPI / python:3.12-slim)       │
                │  • Pinned to EXACTLY ONE INSTANCE (numInstances: 1)     │
                │  • Non-root container (clinicq:clinicq, UID 10001)     │
                │  • In-Memory Sliding-Window Rate Limiters              │
                │  • Transactional Outbox Background Worker Loop         │
                └─────────────────────────┬──────────────────────────────┘
                                          │ Service Role Key (Server-Only)
                                          ▼
                ┌────────────────────────────────────────────────────────┐
                │          Supabase Platform (Region: ap-south-1)        │
                │  • PostgreSQL 17 with PostGIS/Crypto Extensions        │
                │  • Default-Deny RLS & REVOKE ALL on public schema (008)│
                │  • Atomic Token Stored Procedures & Triggers           │
                │  • Point-in-Time Recovery (PITR) & Daily Snapshots     │
                └────────────────────────────────────────────────────────┘
```

---

## 2. Complete Environment Variables Reference

### A. Backend Service Environment Variables

All backend variables must be configured in your server dashboard (Render Environment or Railway Variables). **Never** bake these into container images or commit them to Git.

| Variable | Type | Required | Default / Example | Purpose / Security Notes |
|---|---|:---:|---|---|
| `ENVIRONMENT` | String | **Yes** | `production` | Enables strict production mode: disables Swagger `/docs`, `/redoc`, and deactivates localhost CORS wildcards. Local development must set `development`. |
| `DEBUG` | Boolean | **Yes** | `false` | When `false`, suppresses internal traceback dumps in HTTP 500 error responses to prevent information leakage. |
| `PORT` | Integer | **Yes** | `8000` | Port on which Uvicorn binds (`0.0.0.0:8000`). Automatically set by Render. |
| `SUPABASE_URL` | URL | **Yes** | `https://YOUR-PROJECT.supabase.co` | REST and Auth API endpoint for your Supabase project. |
| `SUPABASE_ANON_KEY` | JWT | **Yes** | `<your-supabase-anon-key>` | Anonymous client key for Supabase client initialization. |
| `SUPABASE_SERVICE_ROLE_KEY` | JWT | **Yes** | `<your-supabase-service-role-key>` | **High Privilege**: Service role secret key used exclusively by FastAPI backend. Bypasses RLS to execute transactional writes. **NEVER expose to frontend.** |
| `SECRET_KEY` | String | **Yes** | `openssl rand -hex 32` | 256-bit cryptographically secure key used for signing session tokens and scoped patient access tokens. |
| `ENCRYPTION_KEY` | String | **Yes** | `openssl rand -hex 32` | 256-bit symmetric encryption key used for field-level database encryption (AES-256-GCM). |
| `CORS_ORIGINS` | Comma-list | **Yes** | `https://app.clinicq.com` | Comma-separated list of exact allowed browser origins. Do not use wildcards (`*`). If using same-origin `/api` proxying, include the frontend origin. |
| `FRONTEND_URL` | URL | **Yes** | `https://app.clinicq.com` | Canonical frontend origin used when constructing booking QR codes and patient queue status SMS/WhatsApp links. |
| `TRUSTED_PROXY_IPS` | Comma-list | **Yes** | `127.0.0.1,10.0.0.0/8` | Trusted reverse proxy IPs/CIDRs. Used by rate limiters to resolve client IPs from `X-Forwarded-For` without spoofing vulnerabilities. |
| `TRUSTED_PROXY_HOPS` | Integer | **Yes** | `1` | Number of trusted proxy hops (typically `1` behind Render/Cloudflare). |
| `MOCK_NOTIFICATION_PROVIDER`| Boolean | **Yes** | `false` | Set to `false` in production to deliver real WhatsApp and SMS notifications. |
| `WHATSAPP_CLOUD_API_TOKEN` | Secret | Optional | `EAA...` | Meta WhatsApp Cloud API permanent system user token. |
| `WHATSAPP_PHONE_NUMBER_ID` | String | Optional | `1029384756` | Meta WhatsApp Cloud API registered sender phone number ID. |
| `FAST2SMS_API_KEY` | Secret | Optional | `your_sms_key` | Fast2SMS / SMS Gateway API key for transactional SMS delivery. |
| `CLOUDFLARE_TURNSTILE_SECRET_KEY` | Secret | Optional | `0x4AAAA...` | Cloudflare Turnstile bot verification secret key for public clinic registration. |
| `SENTRY_DSN` | URL | Optional | `https://...@sentry.io/...` | Application error tracking and performance telemetry DSN. |

---

### B. Frontend Service Environment Variables

#### For Docker Nginx Web Service (Recommended):
| Variable | Stage | Required | Default / Example | Purpose |
|---|---|:---:|---|---|
| `BACKEND_URL` | Runtime | **Yes** | `https://clinicq-api.onrender.com` | Backend address used by Nginx's `location /api/ { proxy_pass ${BACKEND_URL}/api/; }`. On Render Private Network, use `http://clinicq-api:8000`. |
| `SUPABASE_HOST` | Runtime | **Yes** | `YOUR-PROJECT.supabase.co` | Exact Supabase host injected via `nginx.conf.template` `envsubst` into CSP `connect-src` (`https://${SUPABASE_HOST} wss://${SUPABASE_HOST}`). |
| `VITE_API_BASE_URL` | Build-time | Optional | `/api/v1` | Base API URL for frontend fetch calls. Defaults to relative `/api/v1` for same-origin proxying. |
| `VITE_SUPABASE_URL` | Build-time | **Yes** | `https://YOUR-PROJECT.supabase.co` | Supabase URL for Realtime websocket connection. |
| `VITE_SUPABASE_ANON_KEY` | Build-time | **Yes** | `<your-supabase-anon-key>` | Supabase Anon public key for Realtime channel subscriptions. |
| `VITE_TURNSTILE_SITE_KEY` | Build-time | Optional | `0x4AAAA...` | Cloudflare Turnstile public site key. |

#### For Render Static Site:
| Variable | Stage | Required | Default / Example | Purpose |
|---|---|:---:|---|---|
| `VITE_API_BASE_URL` | Build-time | **Yes** | `/api/v1` | Must remain relative `/api/v1` so requests route through Render's rewrite rule. |
| `VITE_SUPABASE_URL` | Build-time | **Yes** | `https://YOUR-PROJECT.supabase.co` | Supabase URL. |
| `VITE_SUPABASE_ANON_KEY` | Build-time | **Yes** | `<your-supabase-anon-key>` | Supabase Anon key. |
| `VITE_TURNSTILE_SITE_KEY` | Build-time | Optional | `0x4AAAA...` | Cloudflare Turnstile public site key. |

---

## 3. Deployment on Render (Step-by-Step)

Deploying frontend and backend as two separate services on Render guarantees isolated resource allocation, independent deployment cadences, and optimal caching while maintaining **same-origin `/api` security**.

---

### Step 1: Deploy Backend Web Service (Render)

1. Navigate to your [Render Dashboard](https://dashboard.render.com/) and click **New +** -> **Web Service**.
2. Connect your GitHub repository (`CliciQ`).
3. Configure the service parameters:
   - **Name**: `clinicq-backend`
   - **Region**: `Singapore (ap-southeast-1)` or closest to your Supabase Mumbai (`ap-south-1`) region.
   - **Branch**: `master` (or `main`)
   - **Root Directory**: Leave blank (monorepo root).
   - **Runtime**: `Docker`
   - **Dockerfile Path**: `backend/Dockerfile`
   - **Docker Context**: `.` (monorepo root)
   - **Plan Type**: `Starter` ($7/mo) or higher.
4. **Enforce Single-Instance Constraint**:
   - In **Scaling** settings, ensure **Autoscaling is OFF**.
   - Set **Instances** to **`1`**.
5. Configure Health Check:
   - **Health Check Path**: `/api/v1/health`
6. Under **Environment Variables**, add every variable from [Section 2.A](#a-backend-service-environment-variables).
7. Click **Create Web Service**. Note the assigned URL: `https://clinicq-backend.onrender.com` (or your internal service name `clinicq-backend:8000`).

---

### Step 2: Deploy Frontend Service (Render)

You can deploy the frontend using either of two recommended patterns:

#### Approach A: Docker Nginx Web Service (Recommended for Custom Headers & Reverse Proxy)
1. In Render Dashboard, click **New +** -> **Web Service**.
2. Connect the same repository.
3. Configure parameters:
   - **Name**: `clinicq-frontend`
   - **Root Directory**: `frontend`
   - **Runtime**: `Docker`
   - **Dockerfile Path**: `Dockerfile`
   - **Docker Context**: `frontend`
   - **Plan Type**: `Starter`
4. Add Environment Variables:
   - `BACKEND_URL`: `https://clinicq-backend.onrender.com` (or internal network `http://clinicq-backend:8000`).
   - `SUPABASE_HOST`: `YOUR-PROJECT.supabase.co`
   - `VITE_SUPABASE_URL`: `https://YOUR-PROJECT.supabase.co`
   - `VITE_SUPABASE_ANON_KEY`: `<anon-key>`
   - `VITE_API_BASE_URL`: `/api/v1`
5. The container starts Nginx, automatically executes `20-envsubst-on-templates.sh` to inject `${BACKEND_URL}` and `${SUPABASE_HOST}` into `/etc/nginx/conf.d/default.conf`, and reverse-proxies `/api/` to the backend.

#### Approach B: Render Static Site (with Render Rewrite Rule)
1. In Render Dashboard, click **New +** -> **Static Site**.
2. Configure parameters:
   - **Name**: `clinicq-frontend`
   - **Root Directory**: `frontend`
   - **Build Command**: `npm ci && npm run build`
   - **Publish Directory**: `dist`
3. Add Build Environment Variables:
   - `VITE_API_BASE_URL`: `/api/v1`
   - `VITE_SUPABASE_URL`: `https://YOUR-PROJECT.supabase.co`
   - `VITE_SUPABASE_ANON_KEY`: `<anon-key>`
4. Set Up Same-Origin Rewrite:
   - Go to your Static Site **Settings** -> **Redirects / Rewrites**.
   - Click **Add Rule**:
     - **Type**: `Rewrite`
     - **Source**: `/api/*`
     - **Destination**: `https://clinicq-backend.onrender.com/api/*`
   - Save the rule.

---

### Step 3: Configure Custom Domains & Same-Origin Advantages

- Set custom domain for the frontend: `https://app.clinicq.com`.
- **Why Same-Origin `/api` is Vital**:
  1. **Zero Preflight Latency**: All browser requests to `/api/v1/...` go to the same origin (`https://app.clinicq.com/api/v1/...`), eliminating `OPTIONS` preflight round-trips.
  2. **Tightest CSP**: The frontend Content-Security-Policy `connect-src` only requires `'self'` and the exact configured Supabase origin (`https://${SUPABASE_HOST} wss://${SUPABASE_HOST}`), preventing domain leakage.
  3. **HttpOnly Cookie Compatibility**: Cookies and headers travel seamlessly without third-party cookie restrictions.

---

## 4. Multi-Instance Architecture & Scaling Safety Warnings

> [!CAUTION]
> ### STRICT REQUIREMENT: EXACTLY ONE BACKEND INSTANCE
> The ClinicQ backend **MUST** be deployed with `numInstances: 1` unless you integrate a centralized cache (Redis):
>
> 1. **In-Memory Rate Limiting**:
>    The FastAPI security middleware (`check_rate_limit`) uses an in-memory sliding-window bucket algorithm (`defaultdict(list)`). If multiple backend instances are deployed behind a round-robin load balancer, a client's requests are distributed across instances, effectively multiplying their allowed request rate by the number of instances.
>
> 2. **Transactional Outbox Background Poller**:
>    The notification outbox worker (`claim_outbox_batch`) runs inside the FastAPI lifespan (`asyncio.create_task(outbox_worker_loop())`).
>    - While PostgreSQL `FOR UPDATE SKIP LOCKED` guarantees that two concurrent workers will never claim the same notification row (preventing duplicate SMS/WhatsApp messages), multiple backend instances polling the database every 2 seconds creates redundant database connections and query load on Supabase.
>    - Running exactly one backend instance ensures optimal resource efficiency, clean FIFO processing, and accurate rate limiting.

---

## 5. Alternative: Deployment on Railway

Railway natively detects `backend/Dockerfile` and provides automatic HTTPS, private networking, and instant rollbacks.

### Backend on Railway:
1. Create New Project -> Deploy from GitHub repo (`CliciQ`).
2. Service Settings:
   - **Root Directory**: Monorepo root.
   - **Dockerfile Path**: `backend/Dockerfile`.
   - **Healthcheck Path**: `/api/v1/health`.
   - Set all production environment variables from [Section 2.A](#a-backend-service-environment-variables).
   - Set Replicas to `1`.

### Frontend on Railway:
1. In the same project, add a second service from the same repo.
2. Service Settings:
   - **Root Directory**: `frontend`.
   - **Dockerfile Path**: `Dockerfile`.
   - Under Variables, set `BACKEND_URL` to the backend service's internal domain (e.g. `http://${{backend.RAILWAY_PRIVATE_DOMAIN}}:8000`).
3. Connect custom domain `app.clinicq.com`.

---

## 6. Database Migration Process (Supabase)

All migrations from `001_initial_schema.sql` through `009_pilot_readiness.sql` must be applied sequentially to your production Supabase database.

### Running Migrations:
```bash
# 1. Export Supabase credentials
export SUPABASE_PROJECT_REF="YOUR-PROJECT-REF"
export SUPABASE_ACCESS_TOKEN="your_supabase_management_token"

# 2. Execute migration runner
python scripts/migrate.py
```

### Verification Checklist:
- Run `tests/test_rpc_lockdown.py` to confirm anon and authenticated roles have 0 direct execute grants on internal database functions.
- Run `tests/test_direct_db_writes.py` to confirm direct database writes via the Supabase Data API are completely denied.
- Run `tests/test_default_privileges.py` to verify future tables and functions automatically default to deny.

---

## 7. Staging & Production Verification Checklist

Before opening clinic queues to live patients:

- [ ] **Database Grants Locked**: Migration 008 verified; `anon` and `authenticated` roles have read-only access to `public_clinics` and `queue_status` only.
- [ ] **Single Backend Instance Verified**: Backend scaling is set to exactly 1 container.
- [ ] **Health Endpoint Operational**: `GET https://app.clinicq.com/api/v1/health` returns `{"status":"healthy","database":"connected"}`.
- [ ] **Security Headers Verified**: Running `curl -I https://app.clinicq.com` confirms `Content-Security-Policy`, `X-Frame-Options: DENY`, `Strict-Transport-Security`, and `X-Content-Type-Options: nosniff`.
- [ ] **Secret Scan Clean**: Run `python scripts/scan_secrets.py` to confirm zero hardcoded secrets or API keys.
- [ ] **Full Test Suite Passing**: All 14 test suites pass against the staging environment (`pytest`).
- [ ] **End-to-End Real Device Verification**:
  1. Scan daily clinic QR code on a mobile phone.
  2. Confirm booking receipt and real-time status page updates.
  3. Verify UPI deep-link opens UPI payment app with exact bill amount and merchant VPA.
  4. Verify WhatsApp / SMS notifications arrive via transactional outbox.

---

## 8. Incident Response & Rollback Procedures

If an issue arises post-deployment:

### A. Application Rollback
- In Render: Go to Service -> **Deploys** -> select previous successful deploy -> click **Rollback to this deploy**. Rollback completes in < 60 seconds with zero downtime.

### B. Database Rollback
- Supabase provides **Point-In-Time Recovery (PITR)**. If an unrecoverable database state occurs, navigate to Supabase Dashboard -> **Database** -> **Backups** -> restore to a timestamp 1 minute prior to the incident.
- For individual table cleanups during staging/testing, run `scripts/cleanup_dev_database.sql` with Supabase Service Role credentials.
