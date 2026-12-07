from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from fastapi import APIRouter, HTTPException, Depends, status, Request, Query
from app.core.supabase import supabase_admin, supabase_anon
from app.core.security import get_current_user_profile, log_audit_event
from app.core.config import settings
from app.core.qr_security import generate_daily_qr_token, validate_daily_qr_token, get_clinic_today_date
from app.services.notifications.outbox import enqueue_notification_slot
from app.core.rate_limiter import enforce_rate_limit, check_password_lockout, record_password_failure, reset_password_failures
from app.schemas.queue import (
    LiveQueueResponse,
    UpiSettingsRequest,
    FinancialReportResponse,
    RevenueSummary,
    AwaitingPaymentItem,
    NotificationSettingsRequest,
    ClinicProfileSettingsRequest,
    OnboardingStepRequest,
)
from app.schemas.auth import StaffStatusUpdateRequest, StaffPasswordResetRequest
from typing import Optional

router = APIRouter(prefix="/clinics", tags=["Clinics & QR"])

@router.get("/by-slug/{slug}")
async def get_clinic_by_slug(slug: str):
    """
    Public endpoint for patients scanning QR code.
    Reads strictly from public_clinics view to prevent leaking any secrets.
    """
    res = supabase_admin.table("public_clinics").select("*").eq("slug", slug.lower()).execute()
    if not res.data:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Clinic with slug '{slug}' not found."
        )
    return res.data[0]

@router.get("/by-slug/{slug}/validate-qr")
async def validate_qr_token(
    slug: str,
    request: Request,
    t: Optional[str] = Query(None, description="Daily QR token from scanned URL")
):
    """
    Public endpoint: Validates daily QR token with constant-time HMAC check in clinic timezone.
    Lighter rate limit: 120 per 10 min per IP.
    Returns valid: true/false and public clinic details.
    """
    enforce_rate_limit(request, action="validate_qr", max_requests=120, window_seconds=600)

    # 1. Fetch public clinic details
    clinic_res = supabase_admin.table("public_clinics").select("*").eq("slug", slug.lower()).execute()
    if not clinic_res.data:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Clinic '{slug}' not found."
        )
    clinic = clinic_res.data[0]
    clinic_id = clinic["id"]
    tz_name = clinic.get("timezone") or "Asia/Kolkata"

    if not t:
        return {
            "valid": False,
            "reason": "missing_token",
            "clinic": clinic,
        }

    # 2. Fetch qr_secret via Service Role (never exposed to client)
    secret_res = supabase_admin.table("clinic_secrets").select("qr_secret").eq("clinic_id", clinic_id).single().execute()
    if not secret_res.data:
        return {
            "valid": False,
            "reason": "invalid_token",
            "clinic": clinic,
        }
    
    qr_secret = secret_res.data["qr_secret"]
    is_valid = validate_daily_qr_token(clinic_id, qr_secret, tz_name, t)

    return {
        "valid": is_valid,
        "reason": None if is_valid else "expired_or_invalid",
        "clinic": clinic,
    }

@router.get("/by-slug/{slug}/live-queue", response_model=LiveQueueResponse)
async def get_clinic_live_queue(slug: str, request: Request):
    """
    Public live queue endpoint for waiting room TV displays and live tracking:
    - High rate limit: 300 per 10 minutes per IP (supports reception wall displays and clinic WiFi).
    - STRICT PRIVACY: Returns token numbers only, ZERO patient names or phone numbers.
    - Ordered by real queue priority (handles re-queued patients).
    """
    enforce_rate_limit(request, action="live_queue", max_requests=300, window_seconds=600)

    # 1. Lookup clinic
    clinic_res = supabase_admin.table("public_clinics").select("*").eq("slug", slug.lower()).execute()
    if not clinic_res.data:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Clinic '{slug}' not found."
        )
    clinic = clinic_res.data[0]
    clinic_id = clinic["id"]
    tz_name = clinic.get("timezone") or "Asia/Kolkata"
    today = get_clinic_today_date(tz_name)

    # 2. Fetch queue_status
    qs_res = supabase_admin.table("queue_status").select(
        "current_token, total_tokens_issued"
    ).eq("clinic_id", clinic_id).eq("queue_date", today.isoformat()).execute()

    current_token = 0
    total_tokens_issued = 0
    if qs_res.data:
        current_token = qs_res.data[0].get("current_token") or 0
        total_tokens_issued = qs_res.data[0].get("total_tokens_issued") or 0

    # 3. Fetch active waiting tokens in real queue order
    tokens_res = supabase_admin.table("tokens").select(
        "token_number, requeue_order"
    ).eq("clinic_id", clinic_id).eq("token_date", today.isoformat()).eq("status", "waiting").execute()

    # Sort by COALESCE(requeue_order, token_number) ASC
    waiting_tokens = tokens_res.data or []
    waiting_tokens.sort(key=lambda t: t.get("requeue_order") or t.get("token_number") or 0)
    upcoming_tokens = [t["token_number"] for t in waiting_tokens]

    return LiveQueueResponse(
        clinic_id=clinic_id,
        clinic_name=clinic["name"],
        clinic_slug=clinic["slug"],
        clinic_address=clinic.get("address"),
        clinic_timezone=tz_name,
        queue_date=today.isoformat(),
        current_token=current_token,
        total_tokens_issued=total_tokens_issued,
        waiting_count=len(upcoming_tokens),
        upcoming_tokens=upcoming_tokens,
    )

@router.get("/today-qr")
async def get_today_qr(current_profile: dict = Depends(get_current_user_profile)):
    """
    Staff-only endpoint (JWT required): Generates today's QR token and URL for the caller's clinic.
    """
    clinic_id = current_profile["clinic_id"]
    clinic = current_profile.get("clinics")
    if not clinic:
        clinic_res = supabase_admin.table("clinics").select("*").eq("id", clinic_id).single().execute()
        clinic = clinic_res.data
    
    tz_name = clinic.get("timezone") or "Asia/Kolkata"
    today = get_clinic_today_date(tz_name)

    # Fetch qr_secret
    secret_res = supabase_admin.table("clinic_secrets").select("qr_secret").eq("clinic_id", clinic_id).single().execute()
    if not secret_res.data:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Clinic QR secret not configured."
        )
    
    qr_secret = secret_res.data["qr_secret"]
    daily_token = generate_daily_qr_token(clinic_id, qr_secret, tz_name, today)
    
    booking_url = f"{settings.FRONTEND_URL}/c/{clinic['slug']}?t={daily_token}"

    return {
        "clinic_id": clinic_id,
        "clinic_name": clinic["name"],
        "slug": clinic["slug"],
        "date": today.isoformat(),
        "timezone": tz_name,
        "daily_token": daily_token,
        "booking_url": booking_url,
    }

@router.get("/staff")
async def list_clinic_staff(current_profile: dict = Depends(get_current_user_profile)):
    """
    Returns list of staff members for the current clinic with login emails.
    Owner-only endpoint: receptionists are not permitted to inspect clinic staff accounts.
    """
    if current_profile.get("role") != "owner":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access forbidden: Clinic owner role required to view staff list."
        )

    clinic_id = current_profile["clinic_id"]
    res = supabase_admin.table("profiles").select(
        "id, clinic_id, full_name, role, phone, is_active, created_at"
    ).eq("clinic_id", clinic_id).order("created_at").execute()
    
    staff_list = res.data or []
    
    # Fetch login emails server-side from Supabase auth admin API
    for staff in staff_list:
        staff_id = staff["id"]
        try:
            auth_user = supabase_admin.auth.admin.get_user_by_id(staff_id)
            if auth_user and hasattr(auth_user, "user") and auth_user.user:
                staff["email"] = auth_user.user.email
            else:
                staff["email"] = None
        except Exception:
            staff["email"] = None
            
    return staff_list

@router.patch("/staff/{staff_id}/status")
async def update_staff_status(
    staff_id: str,
    req: StaffStatusUpdateRequest,
    request: Request,
    current_profile: dict = Depends(get_current_user_profile)
):
    """
    Owner-only endpoint: Deactivate or reactivate a receptionist.
    - Owner cannot deactivate themselves.
    - Deactivation takes effect immediately: marks is_active=False and bans auth user in Supabase to revoke sessions.
    - Reactivation marks is_active=True and unbans auth user.
    - Fully audit-logged.
    """
    if current_profile.get("role") != "owner":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access forbidden: Clinic owner role required to modify staff status."
        )

    # 1. Prevent owner from deactivating themselves
    if staff_id == current_profile["id"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Clinic owner cannot deactivate their own account."
        )

    clinic_id = current_profile["clinic_id"]

    # 2. Verify target staff exists and belongs to the same clinic
    target_res = supabase_admin.table("profiles").select("*").eq("id", staff_id).eq("clinic_id", clinic_id).execute()
    if not target_res.data:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Staff member not found in your clinic."
        )

    target_profile = target_res.data[0]
    if target_profile.get("role") == "owner":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Clinic owner account status cannot be modified."
        )

    # 3. Update database is_active flag
    supabase_admin.table("profiles").update({
        "is_active": req.is_active,
        "updated_at": "now()",
    }).eq("id", staff_id).execute()

    # 4. Revoke sessions / apply auth ban via Supabase Auth Admin API
    try:
        ban_val = "876000h" if not req.is_active else "none"
        supabase_admin.auth.admin.update_user_by_id(staff_id, {"ban_duration": ban_val})
    except Exception:
        pass

    # 5. Audit log
    action = "staff_reactivated" if req.is_active else "staff_deactivated"
    log_audit_event(
        clinic_id=clinic_id,
        actor_id=current_profile["id"],
        actor_role="owner",
        action=action,
        resource_type="profiles",
        resource_id=staff_id,
        details={
            "target_name": target_profile["full_name"],
            "target_role": target_profile["role"],
            "is_active": req.is_active,
        },
        ip_address=request.client.host if request.client else None
    )

    return {
        "message": f"Staff member {target_profile['full_name']} successfully {'reactivated' if req.is_active else 'deactivated'}.",
        "id": staff_id,
        "is_active": req.is_active
    }

@router.post("/staff/{staff_id}/password")
async def set_staff_password(
    staff_id: str,
    req: StaffPasswordResetRequest,
    request: Request,
    current_profile: dict = Depends(get_current_user_profile)
):
    """
    Owner-only endpoint: Set a new password for a receptionist.
    - Minimum 10 characters (enforced by schema).
    - Requires owner to re-enter their own password for verification.
    - Enforces lockout after 5 failed password attempts in 15 minutes.
    - Fully audit-logged without exposing passwords.
    """
    if current_profile.get("role") != "owner":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access forbidden: Clinic owner role required to reset staff password."
        )

    clinic_id = current_profile["clinic_id"]

    # 1. Verify target staff exists and belongs to the same clinic
    target_res = supabase_admin.table("profiles").select("*").eq("id", staff_id).eq("clinic_id", clinic_id).execute()
    if not target_res.data:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Staff member not found in your clinic."
        )

    target_profile = target_res.data[0]
    if target_profile.get("role") == "owner":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Owner password cannot be modified through staff management."
        )

    owner_id = current_profile["id"]
    owner_email = current_profile.get("email")

    if not owner_email:
        try:
            auth_user_resp = supabase_admin.auth.admin.get_user_by_id(owner_id)
            if auth_user_resp and hasattr(auth_user_resp, "user") and auth_user_resp.user:
                owner_email = auth_user_resp.user.email
        except Exception:
            pass

    if not owner_email:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unable to determine owner email for password verification."
        )

    # 2. Check owner password lockout (same lockout rules as UPI settings: 5 failures / 15 mins)
    check_password_lockout(owner_id, max_failures=5, window_seconds=900)

    # 3. Verify owner password with Supabase Auth
    try:
        auth_res = supabase_anon.auth.sign_in_with_password({
            "email": owner_email,
            "password": req.owner_password,
        })
        if not auth_res or not auth_res.user:
            record_password_failure(owner_id, max_failures=5, window_seconds=900)
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Incorrect owner password. Verification failed."
            )
        reset_password_failures(owner_id)
    except HTTPException:
        raise
    except Exception:
        record_password_failure(owner_id, max_failures=5, window_seconds=900)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect owner password. Verification failed."
        )

    # 4. Set new password for receptionist via Supabase Auth Admin API
    try:
        supabase_admin.auth.admin.update_user_by_id(staff_id, {"password": req.new_password})
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to update staff password: {str(e)}"
        )

    # 5. Audit log (passwords strictly omitted / redacted)
    log_audit_event(
        clinic_id=clinic_id,
        actor_id=owner_id,
        actor_role="owner",
        action="staff_password_changed",
        resource_type="profiles",
        resource_id=staff_id,
        details={
            "target_name": target_profile["full_name"],
            "target_role": target_profile["role"],
        },
        ip_address=request.client.host if request.client else None
    )

    return {
        "message": f"Password for {target_profile['full_name']} successfully updated.",
        "id": staff_id
    }

@router.patch("/settings/upi")
async def update_upi_settings(
    req: UpiSettingsRequest,
    request: Request,
    current_profile: dict = Depends(get_current_user_profile)
):
    """
    Owner-only endpoint: Configures clinic UPI ID, payee name, and toggle.
    - Requires re-entering owner password for verification.
    - Enforces lockout after 5 failed password attempts in 15 minutes.
    - Writes audit log without exposing password or raw full UPI ID.
    """
    if current_profile.get("role") != "owner":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the clinic owner can update UPI payment settings."
        )

    user_id = current_profile["id"]
    email = current_profile.get("email")

    if not email:
        try:
            auth_user_resp = supabase_admin.auth.admin.get_user_by_id(user_id)
            if auth_user_resp and hasattr(auth_user_resp, "user") and auth_user_resp.user:
                email = auth_user_resp.user.email
        except Exception as e:
            logger.error(f"Failed to fetch user email for owner re-verification: {e}")

    if not email:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unable to determine owner email for password verification."
        )

    # 1. Check password lockout
    check_password_lockout(user_id, max_failures=5, window_seconds=900)

    # 2. Verify password with Supabase Auth
    try:
        auth_res = supabase_anon.auth.sign_in_with_password({
            "email": email,
            "password": req.password,
        })
        if not auth_res or not auth_res.user:
            record_password_failure(user_id, max_failures=5, window_seconds=900)
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Incorrect password. Verification failed."
            )
        # Authentication successful: reset failed attempt counter
        reset_password_failures(user_id)
    except HTTPException:
        raise
    except Exception:
        record_password_failure(user_id, max_failures=5, window_seconds=900)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect password. Verification failed."
        )

    clinic_id = current_profile["clinic_id"]

    # 3. Update clinic UPI settings
    supabase_admin.table("clinics").update({
        "upi_id": req.upi_id.strip(),
        "upi_payee_name": req.upi_payee_name.strip(),
        "upi_enabled": req.upi_enabled,
        "updated_at": "now()",
    }).eq("id", clinic_id).execute()

    # 4. Audit log (mask UPI ID in log details)
    masked_upi = req.upi_id.split("@")[0][:3] + "***@" + req.upi_id.split("@")[-1]
    client_ip = request.client.host if request.client else None
    log_audit_event(
        clinic_id=clinic_id,
        actor_id=user_id,
        actor_role="owner",
        action="upi_settings_updated",
        resource_type="clinics",
        resource_id=clinic_id,
        details={
            "upi_enabled": req.upi_enabled,
            "masked_upi": masked_upi,
            "payee_name": req.upi_payee_name.strip(),
        },
        ip_address=client_ip,
    )

    # 5. Security alert notification to owner
    try:
        doctor_phone = current_profile.get("phone")
        if doctor_phone:
            doc_name = (current_profile.get("full_name") or "Doctor").split()[0]
            await enqueue_notification_slot(
                clinic_id=clinic_id,
                appointment_id=None,
                event_type="test_message",
                channel="sms",
                recipient_phone=doctor_phone,
                patient_first_name=doc_name,
            )
    except Exception:
        pass

    return {
        "message": "UPI settings updated successfully.",
        "upi_id": req.upi_id.strip(),
        "upi_payee_name": req.upi_payee_name.strip(),
        "upi_enabled": req.upi_enabled,
    }

@router.get("/reports/financial", response_model=FinancialReportResponse)
async def get_financial_reports(
    current_profile: dict = Depends(get_current_user_profile)
):
    """
    Owner-only endpoint: Calculates clinic revenue today, this week, and this month.
    - Strictly uses payments.marked_at in the clinic's local timezone.
    - Excludes reversed payments.
    - Lists unpaid Done bills (with older days marked).
    """
    if current_profile.get("role") != "owner":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the clinic owner can view financial reports."
        )

    clinic_id = current_profile["clinic_id"]
    clinic = current_profile.get("clinics") or {}
    tz_name = clinic.get("timezone") or "Asia/Kolkata"

    try:
        tz = ZoneInfo(tz_name)
    except Exception:
        tz = ZoneInfo("Asia/Kolkata")

    now_tz = datetime.now(tz)
    today_start = now_tz.replace(hour=0, minute=0, second=0, microsecond=0)
    week_start = (now_tz - timedelta(days=now_tz.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)
    month_start = now_tz.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    today_str = today_start.date().isoformat()

    # 1. Fetch completed payments (exclude reversed)
    pay_res = supabase_admin.table("payments").select(
        "id, amount, method, marked_at, status"
    ).eq("clinic_id", clinic_id).eq("status", "completed").execute()

    payments_data = pay_res.data or []

    today_rev = {"total": 0.0, "cash": 0.0, "upi": 0.0, "count": 0}
    week_rev = {"total": 0.0, "cash": 0.0, "upi": 0.0, "count": 0}
    month_rev = {"total": 0.0, "cash": 0.0, "upi": 0.0, "count": 0}

    for p in payments_data:
        try:
            amt = float(p.get("amount") or 0.0)
            method = p.get("method") or "cash"
            marked_at_str = p.get("marked_at")
            if not marked_at_str:
                continue
            
            p_dt = datetime.fromisoformat(marked_at_str)
            if p_dt.tzinfo is None:
                p_dt = p_dt.replace(tzinfo=ZoneInfo("UTC"))
            p_dt_local = p_dt.astimezone(tz)

            # Month check
            if p_dt_local >= month_start:
                month_rev["total"] += amt
                month_rev[method] = month_rev.get(method, 0.0) + amt
                month_rev["count"] += 1

            # Week check
            if p_dt_local >= week_start:
                week_rev["total"] += amt
                week_rev[method] = week_rev.get(method, 0.0) + amt
                week_rev["count"] += 1

            # Today check
            if p_dt_local >= today_start:
                today_rev["total"] += amt
                today_rev[method] = today_rev.get(method, 0.0) + amt
                today_rev["count"] += 1
        except Exception:
            pass

    # 2. Fetch all unpaid Done appointments (all days)
    unpaid_res = supabase_admin.table("appointments").select(
        "id, patient_name, patient_phone, appointment_date, bill_amount, done_at, "
        "payment_claimed_method, payment_claimed_at, tokens!fk_appointments_token(token_number)"
    ).eq("clinic_id", clinic_id).eq("status", "Done").order("appointment_date", desc=False).execute()

    unpaid_items = []
    for item in (unpaid_res.data or []):
        tok_data = item.get("tokens") or {}
        tok_num = tok_data.get("token_number") if isinstance(tok_data, dict) else None
        app_date = item.get("appointment_date")
        is_older = app_date < today_str if app_date else False
        p_name = item.get("patient_name") or "Patient"

        unpaid_items.append(AwaitingPaymentItem(
            id=item["id"],
            token_number=tok_num,
            patient_name=p_name,
            patient_first_name=p_name.split()[0],
            patient_phone=item.get("patient_phone"),
            masked_phone=item.get("patient_phone")[:5] + "xxxxx" + item.get("patient_phone")[-2:] if item.get("patient_phone") else None,
            bill_amount=float(item.get("bill_amount") or 0.0),
            appointment_date=app_date or today_str,
            done_at=item.get("done_at"),
            payment_claimed_method=item.get("payment_claimed_method"),
            payment_claimed_at=item.get("payment_claimed_at"),
            is_older_day=is_older,
            unpaid_since_text=f"Unpaid since {app_date}" if is_older else None,
        ))

    return FinancialReportResponse(
        clinic_id=clinic_id,
        clinic_name=clinic.get("name") or "Clinic",
        timezone=tz_name,
        today=RevenueSummary(
            total_revenue=round(today_rev["total"], 2),
            cash_revenue=round(today_rev["cash"], 2),
            upi_revenue=round(today_rev["upi"], 2),
            paid_count=today_rev["count"],
        ),
        this_week=RevenueSummary(
            total_revenue=round(week_rev["total"], 2),
            cash_revenue=round(week_rev["cash"], 2),
            upi_revenue=round(week_rev["upi"], 2),
            paid_count=week_rev["count"],
        ),
        this_month=RevenueSummary(
            total_revenue=round(month_rev["total"], 2),
            cash_revenue=round(month_rev["cash"], 2),
            upi_revenue=round(month_rev["upi"], 2),
            paid_count=month_rev["count"],
        ),
        unpaid_bills=unpaid_items,
    )


@router.get("/settings/notifications")
async def get_notification_settings(
    current_profile: dict = Depends(get_current_user_profile)
):
    """
    Staff endpoint: Returns current notification settings for the clinic.
    """
    clinic_id = current_profile["clinic_id"]
    res = supabase_admin.table("clinics").select(
        "id, name, notify_sms_enabled, notify_whatsapp_enabled, notify_threshold_ahead, daily_notification_cap"
    ).eq("id", clinic_id).single().execute()

    if not res.data:
        raise HTTPException(status_code=404, detail="Clinic not found.")

    return res.data


@router.patch("/settings/notifications")
async def update_notification_settings(
    req: NotificationSettingsRequest,
    request: Request,
    current_profile: dict = Depends(get_current_user_profile)
):
    """
    Owner-only endpoint: Updates notification toggles, threshold ahead, and daily cap.
    """
    if current_profile.get("role") != "owner":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only clinic owner can update notification settings."
        )

    clinic_id = current_profile["clinic_id"]

    supabase_admin.table("clinics").update({
        "notify_sms_enabled": req.notify_sms_enabled,
        "notify_whatsapp_enabled": req.notify_whatsapp_enabled,
        "notify_threshold_ahead": req.notify_threshold_ahead,
        "daily_notification_cap": req.daily_notification_cap,
        "updated_at": "now()",
    }).eq("id", clinic_id).execute()

    client_ip = request.client.host if request.client else None
    log_audit_event(
        clinic_id=clinic_id,
        actor_id=current_profile["id"],
        actor_role="owner",
        action="notification_settings_updated",
        resource_type="clinics",
        resource_id=clinic_id,
        details={
            "notify_sms_enabled": req.notify_sms_enabled,
            "notify_whatsapp_enabled": req.notify_whatsapp_enabled,
            "notify_threshold_ahead": req.notify_threshold_ahead,
            "daily_notification_cap": req.daily_notification_cap,
        },
        ip_address=client_ip,
    )

    return {
        "message": "Notification settings updated successfully.",
        "notify_sms_enabled": req.notify_sms_enabled,
        "notify_whatsapp_enabled": req.notify_whatsapp_enabled,
        "notify_threshold_ahead": req.notify_threshold_ahead,
        "daily_notification_cap": req.daily_notification_cap,
    }

@router.get("/audit-logs")
async def get_clinic_audit_logs(
    limit: int = 50,
    current_profile: dict = Depends(get_current_user_profile)
):
    """
    Owner-only endpoint: Returns timeline of audit events for the clinic.
    """
    if current_profile.get("role") != "owner":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the clinic owner can view the audit log."
        )

    clinic_id = current_profile["clinic_id"]
    res = supabase_admin.table("audit_logs").select(
        "id, clinic_id, action, resource_type, resource_id, actor_role, details, created_at, ip_address"
    ).eq("clinic_id", clinic_id).order("created_at", desc=True).limit(min(limit, 100)).execute()

    return res.data or []

@router.delete("/patients/{patient_id}")
async def erase_patient_data(
    patient_id: str,
    request: Request,
    current_profile: dict = Depends(get_current_user_profile)
):
    """
    Owner-only endpoint: GDPR / DPDP Right-to-Erasure.
    Anonymizes patient identity, phone, and reason text across all appointments,
    while preserving financial ledger records.
    """
    if current_profile.get("role") != "owner":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the clinic owner can execute patient data erasure requests."
        )

    clinic_id = current_profile["clinic_id"]
    try:
        rpc_res = supabase_admin.rpc("anonymize_patient_data", {
            "p_patient_id": patient_id,
            "p_clinic_id": clinic_id,
        }).execute()
        result = rpc_res.data or {}
        if not result.get("success"):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=result.get("error") or "Patient erasure failed."
            )

        client_ip = request.client.host if request.client else None
        log_audit_event(
            clinic_id=clinic_id,
            actor_id=current_profile["id"],
            actor_role="owner",
            action="patient_data_erased",
            resource_type="patients",
            resource_id=patient_id,
            details={"appointments_anonymized": result.get("appointments_anonymized", 0)},
            ip_address=client_ip,
        )

        return {
            "message": "Patient data has been permanently anonymized and erased.",
            "appointments_anonymized": result.get("appointments_anonymized", 0)
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Patient erasure failed: {str(e)}"
        )


@router.get("/settings/profile")
async def get_clinic_profile_settings(
    current_profile: dict = Depends(get_current_user_profile)
):
    """
    Owner/Staff endpoint: Retrieves current clinic profile and queue configuration.
    """
    clinic_id = current_profile["clinic_id"]
    res = supabase_admin.table("clinics").select(
        "id, name, slug, phone, email, address, timezone, avg_consultation_mins, receptionist_idle_minutes"
    ).eq("id", clinic_id).single().execute()

    if not res.data:
        raise HTTPException(status_code=404, detail="Clinic not found.")

    return res.data


@router.patch("/settings/profile")
async def update_clinic_profile_settings(
    req: ClinicProfileSettingsRequest,
    request: Request,
    current_profile: dict = Depends(get_current_user_profile)
):
    """
    Owner-only endpoint: Updates clinic profile settings (name, address, phone, timezone, avg_consultation_mins, receptionist_idle_minutes).
    - Slug is read-only.
    - Timezone modification is blocked if active appointments exist today in current timezone.
    - Audit logs old and new configuration.
    """
    if current_profile.get("role") != "owner":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only clinic owner can update clinic profile settings."
        )

    clinic_id = current_profile["clinic_id"]

    # 1. Fetch current clinic state
    c_res = supabase_admin.table("clinics").select(
        "id, name, slug, address, phone, timezone, avg_consultation_mins, receptionist_idle_minutes"
    ).eq("id", clinic_id).single().execute()
    if not c_res.data:
        raise HTTPException(status_code=404, detail="Clinic not found.")
    
    current_clinic = c_res.data
    current_tz = current_clinic.get("timezone") or "Asia/Kolkata"

    # 2. Block timezone modification if active appointments exist today
    if req.timezone != current_tz:
        today_date = get_clinic_today_date(current_tz).isoformat()
        active_res = supabase_admin.table("appointments").select("id", count="exact").eq(
            "clinic_id", clinic_id
        ).eq(
            "appointment_date", today_date
        ).in_(
            "status", ["Pending", "Confirmed", "Waiting", "In consultation"]
        ).execute()

        if (active_res.count or 0) > 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot change clinic timezone while active appointments exist for today. Please wait until today's queue is completed or cancelled."
            )

    # 3. Update clinic profile
    update_payload = {
        "name": req.name,
        "address": req.address,
        "phone": req.phone,
        "timezone": req.timezone,
        "avg_consultation_mins": req.avg_consultation_mins,
        "receptionist_idle_minutes": req.receptionist_idle_minutes,
        "updated_at": "now()",
    }
    supabase_admin.table("clinics").update(update_payload).eq("id", clinic_id).execute()

    # 4. Audit Log old vs new
    client_ip = request.client.host if request.client else None
    log_audit_event(
        clinic_id=clinic_id,
        actor_id=current_profile["id"],
        actor_role="owner",
        action="clinic_profile_settings_updated",
        resource_type="clinics",
        resource_id=clinic_id,
        details={
            "old": {
                "name": current_clinic.get("name"),
                "address": current_clinic.get("address"),
                "phone": current_clinic.get("phone"),
                "timezone": current_tz,
                "avg_consultation_mins": current_clinic.get("avg_consultation_mins"),
                "receptionist_idle_minutes": current_clinic.get("receptionist_idle_minutes"),
            },
            "new": {
                "name": req.name,
                "address": req.address,
                "phone": req.phone,
                "timezone": req.timezone,
                "avg_consultation_mins": req.avg_consultation_mins,
                "receptionist_idle_minutes": req.receptionist_idle_minutes,
            }
        },
        ip_address=client_ip,
    )

    return {
        "message": "Clinic profile settings updated successfully.",
        "slug": current_clinic.get("slug"),
        **req.model_dump(),
    }


@router.get("/onboarding/status")
async def get_onboarding_status(
    current_profile: dict = Depends(get_current_user_profile)
):
    """
    Owner-only endpoint: Computes the 5 onboarding checklist milestones:
    1. Complete clinic details (address and phone configured)
    2. Add receptionist staff member
    3. Set up UPI (optional)
    4. Open QR Poster page
    5. Open TV Display page
    """
    if current_profile.get("role") != "owner":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only clinic owner can view onboarding status."
        )

    clinic_id = current_profile["clinic_id"]
    clinic_res = supabase_admin.table("clinics").select(
        "id, name, slug, phone, address, upi_id, onboarding_qr_opened, onboarding_tv_opened, onboarding_dismissed"
    ).eq("id", clinic_id).single().execute()

    if not clinic_res.data:
        raise HTTPException(status_code=404, detail="Clinic not found.")

    clinic = clinic_res.data

    # Count staff receptionists
    staff_res = supabase_admin.table("profiles").select("id", count="exact").eq(
        "clinic_id", clinic_id
    ).eq("role", "receptionist").execute()
    receptionist_count = staff_res.count or 0

    details_completed = bool(clinic.get("address") and clinic.get("phone") and str(clinic["address"]).strip() and str(clinic["phone"]).strip())
    receptionist_added = receptionist_count > 0
    upi_setup = bool(clinic.get("upi_id") and str(clinic["upi_id"]).strip())
    qr_opened = bool(clinic.get("onboarding_qr_opened"))
    tv_opened = bool(clinic.get("onboarding_tv_opened"))
    dismissed = bool(clinic.get("onboarding_dismissed"))

    all_required_done = details_completed and receptionist_added and qr_opened and tv_opened

    return {
        "details_completed": details_completed,
        "receptionist_added": receptionist_added,
        "upi_setup": upi_setup,
        "qr_opened": qr_opened,
        "tv_opened": tv_opened,
        "dismissed": dismissed,
        "is_all_completed": all_required_done,
        "completed_count": sum([details_completed, receptionist_added, upi_setup, qr_opened, tv_opened]),
        "total_count": 5,
    }


@router.post("/onboarding/mark-step")
async def mark_onboarding_step(
    req: OnboardingStepRequest,
    current_profile: dict = Depends(get_current_user_profile)
):
    """
    Owner-only endpoint: Marks QR poster or TV display step as opened.
    """
    if current_profile.get("role") != "owner":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only clinic owner can update onboarding milestones."
        )

    clinic_id = current_profile["clinic_id"]
    update_col = "onboarding_qr_opened" if req.step == "qr_poster" else "onboarding_tv_opened"

    supabase_admin.table("clinics").update({
        update_col: True,
        "updated_at": "now()",
    }).eq("id", clinic_id).execute()

    return await get_onboarding_status(current_profile)


@router.post("/onboarding/dismiss")
async def dismiss_onboarding(
    current_profile: dict = Depends(get_current_user_profile)
):
    """
    Owner-only endpoint: Dismisses the onboarding checklist card from doctor dashboard.
    """
    if current_profile.get("role") != "owner":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only clinic owner can dismiss onboarding."
        )

    clinic_id = current_profile["clinic_id"]
    supabase_admin.table("clinics").update({
        "onboarding_dismissed": True,
        "updated_at": "now()",
    }).eq("id", clinic_id).execute()

    return {"message": "Onboarding checklist dismissed.", "dismissed": True}
