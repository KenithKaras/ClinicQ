import logging
from typing import Optional
from fastapi import APIRouter, HTTPException, Depends, status, Request
from app.schemas.auth import (
    ClinicRegisterRequest,
    StaffCreateRequest,
    RegisterResponse,
    ClinicResponse,
    ProfileResponse,
    SessionStartedRequest,
)
from app.core.config import settings
from app.core.supabase import supabase_admin
from app.core.security import (
    get_current_user_profile, 
    log_audit_event,
    get_trusted_client_ip,
    get_coarse_ip,
    parse_user_agent,
    check_rate_limit,
    verify_cloudflare_turnstile,
)
from datetime import datetime, timezone, timedelta
import zoneinfo

logger = logging.getLogger("clinicq.auth")

router = APIRouter(prefix="/auth", tags=["Authentication & Staff"])

@router.post("/register-clinic", response_model=RegisterResponse, status_code=status.HTTP_201_CREATED)
async def register_clinic(req: ClinicRegisterRequest, request: Request):
    """
    Onboards a new clinic and creates the owner (Doctor) account.
    Enforces uniqueness of clinic slug and 1 owner per clinic.
    Rate limited to 5 registrations per hour per IP.
    """
    client_ip = get_trusted_client_ip(request)

    # 1. IP Rate Limiting (5 registrations / hour)
    if not check_rate_limit(f"reg_ip_{client_ip}", max_requests=5, window_seconds=3600):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many clinic registration attempts from this IP. Please try again later."
        )

    # 2. Cloudflare Turnstile Bot Verification (fail closed in production)
    if settings.is_production and not settings.CF_TURNSTILE_SECRET_KEY:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Registration service temporarily unavailable: bot protection is unconfigured in production."
        )

    if not await verify_cloudflare_turnstile(req.turnstile_token, client_ip):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cloudflare Turnstile bot verification required and failed. Please try again."
        )

    # 3. Check slug uniqueness
    existing_slug = supabase_admin.table("clinics").select("id").eq("slug", req.slug).execute()
    if existing_slug.data:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Clinic slug '{req.slug}' is already taken. Please choose another."
        )

    # 2. Check if email is already registered in auth
    try:
        user_create_res = supabase_admin.auth.admin.create_user({
            "email": req.email,
            "password": req.password,
            "email_confirm": True,
            "user_metadata": {
                "full_name": req.doctor_name,
                "role": "owner"
            }
        })
        if not user_create_res or not user_create_res.user:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Failed to create auth user account."
            )
        auth_user_id = user_create_res.user.id
    except Exception as e:
        err_msg = str(e)
        if "already registered" in err_msg.lower() or "unique" in err_msg.lower():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Unable to register clinic. Please verify your details or sign in."
            )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Registration failed. Please verify your inputs or contact support."
        )

    # 3. Create Clinic
    try:
        clinic_insert = supabase_admin.table("clinics").insert({
            "name": req.clinic_name,
            "slug": req.slug.lower(),
            "phone": req.phone,
            "email": req.email,
            "address": req.address,
            "timezone": req.timezone or "Asia/Kolkata",
        }).execute()

        if not clinic_insert.data:
            raise Exception("Failed to insert clinic record.")
        
        clinic_data = clinic_insert.data[0]
        clinic_id = clinic_data["id"]

        # 4. Create Clinic Secrets (isolated, service role only)
        supabase_admin.table("clinic_secrets").insert({
            "clinic_id": clinic_id,
        }).execute()

        # 5. Create Owner Profile
        profile_insert = supabase_admin.table("profiles").insert({
            "id": auth_user_id,
            "clinic_id": clinic_id,
            "role": "owner",
            "full_name": req.doctor_name,
            "phone": req.phone,
            "is_active": True,
        }).execute()
        
        profile_data = profile_insert.data[0]

        # 6. Initialize Subscription (30 days trial)
        supabase_admin.table("subscriptions").insert({
            "clinic_id": clinic_id,
            "plan": "trial",
            "status": "active",
        }).execute()

        # 7. Initialize today's queue status in clinic's timezone
        try:
            tz = zoneinfo.ZoneInfo(req.timezone or "Asia/Kolkata")
        except Exception:
            tz = zoneinfo.ZoneInfo("Asia/Kolkata")
        today = datetime.now(tz).date().isoformat()

        supabase_admin.table("queue_status").insert({
            "clinic_id": clinic_id,
            "queue_date": today,
            "current_token": 0,
            "total_tokens_issued": 0,
        }).execute()

        # 8. Record Immutable Audit Log
        client_ip = request.client.host if request.client else None
        log_audit_event(
            clinic_id=clinic_id,
            actor_id=auth_user_id,
            actor_role="owner",
            action="clinic_registered",
            resource_type="clinics",
            resource_id=clinic_id,
            details={"clinic_name": req.clinic_name, "slug": req.slug},
            ip_address=client_ip,
        )

        return RegisterResponse(
            message="Clinic successfully registered.",
            clinic=ClinicResponse(**clinic_data),
            user=ProfileResponse(**profile_data),
        )

    except Exception as e:
        # Cleanup auth user if database insertion failed
        try:
            supabase_admin.auth.admin.delete_user(auth_user_id)
        except Exception:
            pass
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Registration failed: {str(e)}"
        )


@router.post("/staff", response_model=ProfileResponse, status_code=status.HTTP_201_CREATED)
async def create_staff_member(
    req: StaffCreateRequest,
    request: Request,
    current_profile: dict = Depends(get_current_user_profile)
):
    """
    Allows the clinic owner (doctor) to create a receptionist account.
    """
    if current_profile.get("role") != "owner":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the clinic owner can add staff members."
        )

    clinic_id = current_profile["clinic_id"]

    # Create Supabase Auth user
    try:
        user_create_res = supabase_admin.auth.admin.create_user({
            "email": req.email,
            "password": req.password,
            "email_confirm": True,
            "user_metadata": {
                "full_name": req.full_name,
                "role": req.role,
                "clinic_id": clinic_id,
            }
        })
        if not user_create_res or not user_create_res.user:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Failed to create staff auth account."
            )
        staff_user_id = user_create_res.user.id
    except Exception as e:
        err_msg = str(e)
        if "already registered" in err_msg.lower():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="A user with this email already exists."
            )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Auth creation error: {err_msg}"
        )

    # Insert Profile
    try:
        profile_insert = supabase_admin.table("profiles").insert({
            "id": staff_user_id,
            "clinic_id": clinic_id,
            "role": req.role,
            "full_name": req.full_name,
            "phone": req.phone,
            "is_active": True,
        }).execute()

        staff_profile = profile_insert.data[0]

        client_ip = request.client.host if request.client else None
        log_audit_event(
            clinic_id=clinic_id,
            actor_id=current_profile["id"],
            actor_role="owner",
            action="staff_created",
            resource_type="profiles",
            resource_id=staff_user_id,
            details={"email": req.email, "role": req.role, "full_name": req.full_name},
            ip_address=client_ip,
        )

        return ProfileResponse(**staff_profile)
    except Exception as e:
        try:
            supabase_admin.auth.admin.delete_user(staff_user_id)
        except Exception:
            pass
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Staff profile creation failed: {str(e)}"
        )


@router.get("/me")
async def get_my_info(current_profile: dict = Depends(get_current_user_profile)):
    """
    Returns current staff/doctor profile and role-scoped clinic details.
    - Owner: gets full operational & configuration fields plus subscription status.
    - Receptionist: gets minimal clinic identity and read_only boolean (no sensitive UPI/caps/sub details).
    """
    role = current_profile.get("role", "receptionist")
    clinic_raw = current_profile.get("clinics") or {}

    # Calculate read_only status from subscription / trial
    is_read_only = False
    sub_status = clinic_raw.get("subscription_status", "trial")
    if sub_status in ("expired", "canceled", "past_due"):
        is_read_only = True
    elif sub_status == "trial":
        trial_ends = clinic_raw.get("trial_ends_at")
        if trial_ends:
            try:
                from datetime import datetime, timezone
                if isinstance(trial_ends, str):
                    t_dt = datetime.fromisoformat(trial_ends.replace("Z", "+00:00"))
                else:
                    t_dt = trial_ends
                if datetime.now(timezone.utc) > t_dt:
                    is_read_only = True
            except Exception:
                pass

    if role == "owner":
        scoped_clinic = {
            "id": clinic_raw.get("id"),
            "name": clinic_raw.get("name"),
            "slug": clinic_raw.get("slug"),
            "phone": clinic_raw.get("phone"),
            "email": clinic_raw.get("email"),
            "address": clinic_raw.get("address"),
            "timezone": clinic_raw.get("timezone", "Asia/Kolkata"),
            "read_only": is_read_only,
            "subscription_status": sub_status,
            "trial_ends_at": clinic_raw.get("trial_ends_at"),
            "upi_id": clinic_raw.get("upi_id"),
            "upi_payee_name": clinic_raw.get("upi_payee_name"),
            "upi_enabled": clinic_raw.get("upi_enabled", False),
            "notify_sms_enabled": clinic_raw.get("notify_sms_enabled", False),
            "notify_whatsapp_enabled": clinic_raw.get("notify_whatsapp_enabled", True),
            "notify_threshold_ahead": clinic_raw.get("notify_threshold_ahead", 2),
            "daily_notification_cap": clinic_raw.get("daily_notification_cap", 200),
        }
    else:  # receptionist
        scoped_clinic = {
            "id": clinic_raw.get("id"),
            "name": clinic_raw.get("name"),
            "slug": clinic_raw.get("slug"),
            "phone": clinic_raw.get("phone"),
            "email": clinic_raw.get("email"),
            "address": clinic_raw.get("address"),
            "timezone": clinic_raw.get("timezone", "Asia/Kolkata"),
            "read_only": is_read_only,
        }

    return {
        "user": {
            "id": current_profile["id"],
            "full_name": current_profile["full_name"],
            "role": current_profile["role"],
            "phone": current_profile.get("phone"),
            "clinic_id": current_profile["clinic_id"],
            "is_active": current_profile.get("is_active", True),
        },
        "clinic": scoped_clinic,
    }


@router.post("/session-started")
async def report_session_started(
    request: Request,
    body: Optional[SessionStartedRequest] = None,
    current_profile: dict = Depends(get_current_user_profile)
):
    """
    Called by frontend immediately after successful Supabase Auth sign-in.
    - Idempotent per session, rate-limited per user.
    - Recognizes device based on browser family + OS family (30-day window).
    - Extracts coarse IP prefix (/24 for IPv4, /48 for IPv6) for informative privacy logging.
    - Notes that Supabase Auth logs remain authoritative record.
    - Writes immutable audit log event.
    """
    user_id = current_profile["id"]
    clinic_id = current_profile["clinic_id"]

    # Rate limiting: 20 calls per 10 minutes per user
    if not check_rate_limit(f"sess_start_{user_id}", max_requests=20, window_seconds=600):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many session notification requests. Please slow down."
        )

    ua_header = request.headers.get("User-Agent")
    browser_family, os_family = parse_user_agent(ua_header)

    client_ip = get_trusted_client_ip(request)
    coarse_ip = get_coarse_ip(client_ip)

    # Check past 30 days of audit logs for this user to determine if device is new
    thirty_days_ago = (datetime.now(timezone.utc) - timedelta(days=30)).isoformat()
    past_logs = supabase_admin.table("audit_logs").select("details").eq(
        "actor_id", user_id
    ).eq(
        "action", "session_started"
    ).gte(
        "created_at", thirty_days_ago
    ).execute()

    is_new_device = True
    for log in (past_logs.data or []):
        details = log.get("details") or {}
        if details.get("browser_family") == browser_family and details.get("os_family") == os_family:
            is_new_device = False
            break

    log_audit_event(
        clinic_id=clinic_id,
        actor_id=user_id,
        actor_role=current_profile["role"],
        action="session_started",
        resource_type="profiles",
        resource_id=user_id,
        details={
            "browser_family": browser_family,
            "os_family": os_family,
            "coarse_ip": coarse_ip,
            "is_new_device": is_new_device,
            "authoritative_record_note": "Supabase Auth logs remain authoritative record",
        },
        ip_address=None,
    )

    return {
        "status": "ok",
        "is_new_device": is_new_device,
        "browser": browser_family,
        "os": os_family,
        "coarse_ip": coarse_ip,
    }


@router.post("/logout-all")
async def logout_all_sessions(
    request: Request,
    current_profile: dict = Depends(get_current_user_profile)
):
    """
    Revokes all active sessions for the current authenticated user:
    - Sets profiles.sessions_revoked_at = NOW() (in UTC)
    - Signals Supabase Admin to revoke refresh tokens globally
    - Any existing JWT with iat < sessions_revoked_at will be rejected immediately with HTTP 401
    - Writes immutable audit log event
    """
    user_id = current_profile["id"]
    clinic_id = current_profile["clinic_id"]

    now_iso = datetime.now(timezone.utc).isoformat()

    # 1. Update profiles table with sessions_revoked_at
    supabase_admin.table("profiles").update({
        "sessions_revoked_at": now_iso,
    }).eq("id", user_id).execute()

    # 2. Revoke active refresh tokens via Supabase Auth Admin
    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        token = auth_header.split(" ")[1]
        try:
            supabase_admin.auth.admin.sign_out(token, scope="global")
        except Exception as e:
            logger.warning(f"Supabase admin global sign_out warning: {e}")

    # 3. Write immutable audit log
    log_audit_event(
        clinic_id=clinic_id,
        actor_id=user_id,
        actor_role=current_profile["role"],
        action="logout_all_sessions",
        resource_type="profiles",
        resource_id=user_id,
        details={
            "sessions_revoked_at": now_iso,
            "role": current_profile["role"],
        },
        ip_address=None,
    )

    return {
        "message": "All sessions have been revoked successfully. Please sign in again.",
        "sessions_revoked_at": now_iso,
    }
