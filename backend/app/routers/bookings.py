import uuid
import urllib.parse
from datetime import datetime, timezone
from fastapi import APIRouter, HTTPException, status, Request
from app.schemas.bookings import BookingCreateRequest, BookingResponse, AppointmentStatusResponse
from app.schemas.queue import ClaimPaymentRequest
from app.core.supabase import supabase_admin
from app.core.qr_security import validate_daily_qr_token, get_clinic_today_date
from app.core.rate_limiter import enforce_rate_limit
from app.core.security import log_audit_event, check_rate_limit, get_trusted_client_ip

router = APIRouter(prefix="", tags=["Bookings"])

FRIENDLY_STATUS_MAP = {
    "Pending": "Waiting for the receptionist to confirm",
    "Confirmed": "Booking confirmed! You have been assigned a token",
    "Waiting": "Please be ready, you are in the waiting queue",
    "In consultation": "Currently in consultation with the doctor",
    "Done": "Consultation completed",
    "Paid": "Consultation & payment completed",
    "Cancelled": "Booking has been cancelled",
    "No-show": "Marked as no-show",
}

def is_clinic_subscription_active(clinic: dict) -> bool:
    status_val = clinic.get("subscription_status") or "trial"
    if status_val == "active":
        return True
    if status_val in ("expired", "canceled", "past_due"):
        return False
    if status_val == "trial":
        trial_ends = clinic.get("trial_ends_at")
        if trial_ends:
            try:
                ends_dt = datetime.fromisoformat(trial_ends.replace("Z", "+00:00"))
                if datetime.now(timezone.utc) > ends_dt:
                    return False
            except Exception:
                pass
        return True
    return False

@router.post("/bookings", response_model=BookingResponse, status_code=status.HTTP_201_CREATED)
async def create_booking(req: BookingCreateRequest, request: Request):
    """
    Public booking endpoint:
    - Enforces IP rate limiting: 40 requests per 10 minutes per IP (supports clinic WiFi).
    - Validates daily QR token with constant-time comparison in clinic timezone.
    - Finds or creates patient by (clinic_id, phone).
    - Creates Pending appointment with random unguessable access_token.
    - On duplicate active booking today, returns HTTP 409 without access_token.
    - PRIVACY: Never logs phone numbers or reason text.
    """
    # 1. IP Rate Limiting (40 per 10 minutes)
    enforce_rate_limit(request, action="create_booking", max_requests=40, window_seconds=600)

    # 2. Lookup clinic by slug
    clinic_res = supabase_admin.table("clinics").select("id, name, slug, timezone, subscription_status, trial_ends_at").eq("slug", req.slug.lower()).execute()
    if not clinic_res.data:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Clinic '{req.slug}' not found."
        )
    clinic = clinic_res.data[0]
    clinic_id = clinic["id"]
    tz_name = clinic.get("timezone") or "Asia/Kolkata"

    # Enforce subscription state (trial / active vs expired)
    if not is_clinic_subscription_active(clinic):
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail="This clinic's trial period has ended. Online bookings are temporarily paused. Please contact reception."
        )

    # 3. Validate daily QR token
    secret_res = supabase_admin.table("clinic_secrets").select("qr_secret").eq("clinic_id", clinic_id).single().execute()
    if not secret_res.data:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Clinic QR configuration error."
        )
    
    is_valid_token = validate_daily_qr_token(clinic_id, secret_res.data["qr_secret"], tz_name, req.qr_token)
    if not is_valid_token:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Please scan today's QR code at the clinic. This QR token is expired or invalid."
        )

    # 4. Compute today's date in clinic's timezone
    today_date = get_clinic_today_date(tz_name)
    today_str = today_date.isoformat()

    # Multi-tenant quota: Max 500 daily bookings per clinic
    daily_count = supabase_admin.table("appointments").select("id", count="exact").eq(
        "clinic_id", clinic_id
    ).eq("appointment_date", today_str).execute()
    if (daily_count.count or 0) >= 500:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Clinic has reached maximum daily patient capacity (500). Please visit reception directly."
        )

    # 5. Check if patient already has an active booking today for this clinic
    # Query with status IN ('Pending', 'Confirmed', 'Waiting', 'In consultation')
    existing_active = supabase_admin.table("appointments").select("id").eq(
        "clinic_id", clinic_id
    ).eq(
        "patient_phone", req.phone
    ).eq(
        "appointment_date", today_str
    ).in_(
        "status", ["Pending", "Confirmed", "Waiting", "In consultation"]
    ).execute()

    if existing_active.data:
        # Return 409 with NO access_token and no status link (Privacy & security requirement)
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A booking already exists for this number. Please ask the receptionist."
        )

    # 6. Find or create patient record
    patient_res = supabase_admin.table("patients").select("id").eq(
        "clinic_id", clinic_id
    ).eq(
        "phone", req.phone
    ).execute()

    if patient_res.data:
        patient_id = patient_res.data[0]["id"]
        # Update name if changed
        supabase_admin.table("patients").update({"name": req.name}).eq("id", patient_id).execute()
    else:
        new_patient = supabase_admin.table("patients").insert({
            "clinic_id": clinic_id,
            "name": req.name,
            "phone": req.phone,
        }).execute()
        patient_id = new_patient.data[0]["id"]

    # 7. Generate random, long unguessable access_token (valid UUID)
    access_token = str(uuid.uuid4())

    # 8. Insert appointment
    try:
        app_res = supabase_admin.table("appointments").insert({
            "clinic_id": clinic_id,
            "patient_id": patient_id,
            "patient_name": req.name,
            "patient_phone": req.phone,
            "appointment_date": today_str,
            "status": "Pending",
            "reason": req.reason or "",
            "access_token": access_token,
            "whatsapp_opt_in": req.whatsapp_opt_in,
        }).execute()

        appointment = app_res.data[0]

        # Audit log (WITHOUT phone number or reason text for patient privacy)
        client_ip = request.client.host if request.client else None
        log_audit_event(
            clinic_id=clinic_id,
            actor_id=None,
            actor_role="patient",
            action="booking_created",
            resource_type="appointments",
            resource_id=appointment["id"],
            details={"status": "Pending", "appointment_date": today_str},
            ip_address=client_ip,
        )

        return BookingResponse(
            message="Booking sent! Please wait for the receptionist to confirm.",
            access_token=access_token,
            status_url=f"/status/{access_token}"
        )

    except Exception as e:
        err_msg = str(e)
        if "idx_unique_active_booking_per_phone_per_day" in err_msg or "23505" in err_msg:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="A booking already exists for this number. Please ask the receptionist."
            )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create booking. Please try again."
        )


def handle_failed_booking_lookup(request: Request):
    """
    SEC-02: Tracks failed lookups per client IP (404 / invalid UUID).
    If an IP exceeds 15 failures within 300 seconds (5 minutes), raises HTTP 429.
    Otherwise raises HTTP 404.
    Valid lookups never call this and are therefore never throttled by IP (protecting clinic WiFi).
    """
    client_ip = get_trusted_client_ip(request)
    is_allowed = check_rate_limit(f"failed_status_{client_ip}", max_requests=15, window_seconds=300)
    if not is_allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many invalid booking lookups from this network. Please try again later."
        )
    raise HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail="Booking not found. Please verify your status link."
    )


@router.get("/appointments/status/{access_token}", response_model=AppointmentStatusResponse)
async def get_booking_status(access_token: str, request: Request):
    """
    Public status tracking endpoint:
    - Fetches booking using access_token via Service Role.
    - SEC-02: Per-IP failure throttling: 15 invalid lookups in 5m yields 429.
    - Valid lookups are never throttled by IP, ensuring clinic WiFi shared IPs are never locked out.
    - Rate limit keyed by access_token (not IP) to support clinic WiFi shared IPs.
    - PRIVACY: Access token is never logged.
    - Calculates real queue order (patients_ahead) ignoring cancelled/no-show patients.
    - Calculates dynamic wait time: real average when 3+ completed today, else doctor default.
    - Returns only first name, clinic details, queue metrics, and friendly status.
    """
    if not access_token or not access_token.strip():
        handle_failed_booking_lookup(request)

    # Validate UUID syntax
    try:
        uuid_obj = uuid.UUID(access_token)
        clean_uuid = str(uuid_obj)
    except (ValueError, AttributeError):
        handle_failed_booking_lookup(request)

    # Fetch appointment with clinic details and token info
    app_res = supabase_admin.table("appointments").select(
        "id, clinic_id, patient_name, appointment_date, status, token_id, bill_amount, "
        "payment_claimed_method, payment_claimed_at, paid_at, "
        "clinics(id, name, address, timezone, avg_consultation_mins, upi_id, upi_payee_name, upi_enabled), "
        "tokens!fk_appointments_token(token_number, requeue_order)"
    ).eq("access_token", clean_uuid).execute()

    if not app_res.data:
        handle_failed_booking_lookup(request)

    # Rate limiting keyed by access_token: 120 requests per 10 minutes per booking link
    enforce_rate_limit(
        request,
        action="patient_status",
        max_requests=120,
        window_seconds=600,
        key_override=f"status:{clean_uuid}"
    )

    appointment = app_res.data[0]
    clinic_id = appointment.get("clinic_id")
    clinic_data = appointment.get("clinics") or {}
    token_data = appointment.get("tokens") or {}

    patient_full_name = appointment.get("patient_name") or "Patient"
    patient_first_name = patient_full_name.split()[0]
    status_str = appointment.get("status", "Pending")
    token_num = token_data.get("token_number") if isinstance(token_data, dict) else None
    app_date = appointment.get("appointment_date")

    # Fetch today's queue_status for current_token
    qs_res = supabase_admin.table("queue_status").select(
        "current_token, total_tokens_issued"
    ).eq("clinic_id", clinic_id).eq("queue_date", app_date).execute()

    current_token = 0
    if qs_res.data:
        current_token = qs_res.data[0].get("current_token") or 0

    # Calculate patients ahead in REAL queue order
    patients_ahead = 0
    if status_str == "Waiting" and token_data:
        this_order = token_data.get("requeue_order") or token_num or 0
        waiting_res = supabase_admin.table("appointments").select(
            "id, token_id, tokens!fk_appointments_token(token_number, requeue_order)"
        ).eq("clinic_id", clinic_id).eq("appointment_date", app_date).eq("status", "Waiting").execute()

        for w in (waiting_res.data or []):
            if w.get("id") == appointment.get("id"):
                continue
            w_token = w.get("tokens") or {}
            w_order = w_token.get("requeue_order") or w_token.get("token_number") or 0
            if w_order < this_order:
                patients_ahead += 1

    # Dynamic wait time calculation
    durations = []
    done_res = supabase_admin.table("appointments").select(
        "consultation_started_at, done_at"
    ).eq("clinic_id", clinic_id).eq("appointment_date", app_date).eq("status", "Done").not_.is_("consultation_started_at", "null").not_.is_("done_at", "null").execute()

    for row in (done_res.data or []):
        try:
            t_start = datetime.fromisoformat(row["consultation_started_at"])
            t_end = datetime.fromisoformat(row["done_at"])
            diff_mins = (t_end - t_start).total_seconds() / 60.0
            if 1.0 <= diff_mins <= 180.0:
                durations.append(diff_mins)
        except Exception:
            pass

    clinic_default_mins = clinic_data.get("avg_consultation_mins") or 10
    if len(durations) >= 3:
        avg_mins = round(sum(durations) / len(durations))
        if avg_mins < 1:
            avg_mins = 1
    else:
        avg_mins = clinic_default_mins

    if status_str == "Waiting":
        estimated_wait_mins = patients_ahead * avg_mins
        if patients_ahead == 0:
            estimated_wait_text = "about < 5 mins (You are next!)"
        else:
            estimated_wait_text = f"about {estimated_wait_mins} mins"
    elif status_str == "In consultation":
        estimated_wait_mins = 0
        estimated_wait_text = "Now in consultation"
    else:
        estimated_wait_mins = 0
        estimated_wait_text = ""

    # Phase 5 Billing & Receipt Logic
    bill_amount = None
    upi_id = None
    upi_payee_name = None
    upi_intent_url = None
    upi_enabled = False
    payment_claimed_method = appointment.get("payment_claimed_method")
    payment_claimed_at = appointment.get("payment_claimed_at")
    paid_at = appointment.get("paid_at")
    payment_method = None
    payment_reference = None

    if status_str == "Done":
        raw_bill = appointment.get("bill_amount")
        bill_amount = float(raw_bill) if raw_bill is not None else 0.0

        # UPI details ONLY returned when Done and unpaid
        c_upi_id = clinic_data.get("upi_id")
        c_payee = clinic_data.get("upi_payee_name") or clinic_data.get("name") or "Clinic"
        c_enabled = bool(clinic_data.get("upi_enabled"))

        if c_enabled and c_upi_id and bill_amount > 0:
            upi_id = c_upi_id
            upi_payee_name = c_payee
            upi_enabled = True
            
            # Format and URL-encode all UPI parameters
            pa_enc = urllib.parse.quote(c_upi_id)
            pn_enc = urllib.parse.quote(c_payee)
            am_enc = f"{bill_amount:.2f}"
            tn_text = f"ClinicQ #{token_num or 0}"
            tn_enc = urllib.parse.quote(tn_text)
            upi_intent_url = f"upi://pay?pa={pa_enc}&pn={pn_enc}&am={am_enc}&cu=INR&tn={tn_enc}"
        elif c_enabled and c_upi_id and bill_amount == 0:
            upi_enabled = True
            upi_id = c_upi_id
            upi_payee_name = c_payee

    elif status_str == "Paid":
        raw_bill = appointment.get("bill_amount")
        bill_amount = float(raw_bill) if raw_bill is not None else 0.0

        # Fetch completed payment record for receipt details
        p_res = supabase_admin.table("payments").select(
            "method, reference_note, marked_at"
        ).eq("appointment_id", appointment["id"]).eq("status", "completed").execute()

        if p_res.data:
            payment_record = p_res.data[0]
            payment_method = payment_record.get("method")
            payment_reference = payment_record.get("reference_note")
            if not paid_at:
                paid_at = payment_record.get("marked_at")

    # Status text mappings
    if status_str == "Pending":
        friendly_status = "Waiting for the receptionist to confirm"
    elif status_str in ("Waiting", "Confirmed"):
        if token_num:
            if patients_ahead == 0:
                friendly_status = f"You are next in line! Token #{token_num}"
            else:
                friendly_status = f"You are in the waiting queue. Token #{token_num} ({patients_ahead} ahead)"
        else:
            friendly_status = "You are in the waiting queue."
    elif status_str == "In consultation":
        friendly_status = "The doctor is ready for you! Please proceed inside."
    elif status_str == "Done":
        if bill_amount == 0.0:
            friendly_status = "Consultation completed. No payment needed (Free consultation)."
        elif payment_claimed_method == "upi":
            friendly_status = "You claimed payment via UPI. Please wait for receptionist verification."
        elif payment_claimed_method == "cash":
            friendly_status = "You chose to pay cash. Please pay at the reception desk."
        else:
            friendly_status = f"Consultation completed. Please settle the bill of ₹{bill_amount:.2f}."
    elif status_str == "Paid":
        method_str = (payment_method or "CASH").upper()
        friendly_status = f"Payment verified via {method_str}. Your receipt is ready below."
    elif status_str == "Cancelled":
        friendly_status = "This booking has been cancelled."
    elif status_str == "No-show":
        friendly_status = "You were marked as no-show. Please speak with reception."
    else:
        friendly_status = status_str

    return AppointmentStatusResponse(
        clinic_id=clinic_id,
        patient_first_name=patient_first_name,
        clinic_name=clinic_data.get("name") or "Clinic",
        clinic_address=clinic_data.get("address"),
        clinic_timezone=clinic_data.get("timezone") or "Asia/Kolkata",
        status=status_str,
        appointment_date=app_date,
        friendly_status=friendly_status,
        token_number=token_num,
        current_token=current_token,
        patients_ahead=patients_ahead,
        estimated_wait_mins=estimated_wait_mins,
        estimated_wait_text=estimated_wait_text,
        bill_amount=bill_amount,
        upi_id=upi_id,
        upi_payee_name=upi_payee_name,
        upi_intent_url=upi_intent_url,
        upi_enabled=upi_enabled,
        payment_claimed_method=payment_claimed_method,
        payment_claimed_at=payment_claimed_at,
        paid_at=paid_at,
        payment_method=payment_method,
        payment_reference=payment_reference,
    )

@router.post("/appointments/claim-payment/{access_token}")
async def claim_payment_method(access_token: str, req: ClaimPaymentRequest, request: Request):
    """
    Patient endpoint to indicate intended payment method ('upi' or 'cash').
    - Only flags payment_claimed_method and payment_claimed_at.
    - NEVER marks the appointment Paid.
    - Rate limited per access token.
    """
    if not access_token:
        raise HTTPException(status_code=404, detail="Booking not found.")

    try:
        uuid_obj = uuid.UUID(access_token)
        clean_uuid = str(uuid_obj)
    except (ValueError, AttributeError):
        raise HTTPException(status_code=404, detail="Booking not found.")

    enforce_rate_limit(request, action="claim_payment", max_requests=30, window_seconds=600, key_override=f"claim:{clean_uuid}")

    app_res = supabase_admin.table("appointments").select("id, status, clinic_id").eq("access_token", clean_uuid).execute()
    if not app_res.data:
        raise HTTPException(status_code=404, detail="Booking not found.")

    app = app_res.data[0]
    if app["status"] != "Done":
        raise HTTPException(
            status_code=400,
            detail=f"Cannot claim payment for appointment in status '{app['status']}', expected 'Done'."
        )

    # Update appointment claim flags only
    now_iso = datetime.now(timezone.utc).isoformat()
    supabase_admin.table("appointments").update({
        "payment_claimed_method": req.method,
        "payment_claimed_at": now_iso,
        "updated_at": now_iso,
    }).eq("id", app["id"]).execute()

    return {
        "message": f"Payment method '{req.method.upper()}' recorded. Receptionist will verify.",
        "payment_claimed_method": req.method,
        "payment_claimed_at": now_iso,
    }


@router.post("/bookings/cancel/{access_token}")
async def cancel_patient_booking(access_token: str, request: Request):
    """
    Patient self-cancellation endpoint:
    - Keyed by access_token, rate limited.
    - Allowed ONLY for Pending or Waiting.
    - Idempotent: returns 200 if already Cancelled.
    - Bumps live queue, cancels pending notifications.
    - Strictly ZERO cancellation SMS/WhatsApp sent.
    - Writes immutable audit log (actor_role: patient).
    """
    if not access_token or not access_token.strip():
        handle_failed_booking_lookup(request)

    try:
        uuid_obj = uuid.UUID(access_token)
        clean_uuid = str(uuid_obj)
    except (ValueError, AttributeError):
        handle_failed_booking_lookup(request)

    enforce_rate_limit(
        request,
        action="patient_cancel",
        max_requests=30,
        window_seconds=600,
        key_override=f"cancel:{clean_uuid}"
    )

    app_res = supabase_admin.table("appointments").select(
        "id, clinic_id, status, token_id, appointment_date, patient_name"
    ).eq("access_token", clean_uuid).execute()

    if not app_res.data:
        handle_failed_booking_lookup(request)

    app = app_res.data[0]
    curr_status = app.get("status")

    if curr_status == "Cancelled":
        return {
            "message": "Your booking is already cancelled.",
            "status": "Cancelled"
        }

    if curr_status not in ("Pending", "Waiting"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot cancel appointment with status '{curr_status}'. Once consultation begins or concludes, appointments cannot be cancelled."
        )

    now_iso = datetime.now(timezone.utc).isoformat()

    # 1. Update appointment to Cancelled
    supabase_admin.table("appointments").update({
        "status": "Cancelled",
        "updated_at": now_iso,
    }).eq("id", app["id"]).execute()

    # 2. If token assigned, cancel token
    if app.get("token_id"):
        supabase_admin.table("tokens").update({
            "status": "cancelled",
            "updated_at": now_iso,
        }).eq("id", app["token_id"]).execute()

    # 3. Bump live queue status
    supabase_admin.table("queue_status").update({
        "updated_at": now_iso
    }).eq("clinic_id", app["clinic_id"]).eq("queue_date", app["appointment_date"]).execute()

    # 4. Cancel pending notification outbox items for this appointment
    supabase_admin.table("notification_logs").update({
        "status": "cancelled",
        "updated_at": now_iso,
    }).eq("appointment_id", app["id"]).eq("status", "pending").execute()

    # 5. Audit Log (actor_role = 'patient')
    client_ip = request.client.host if request.client else None
    log_audit_event(
        clinic_id=app["clinic_id"],
        actor_id=None,
        actor_role="patient",
        action="booking_cancelled_by_patient",
        resource_type="appointments",
        resource_id=app["id"],
        details={"previous_status": curr_status},
        ip_address=client_ip,
    )

    return {
        "message": "Your booking and token have been cancelled successfully.",
        "status": "Cancelled"
    }
