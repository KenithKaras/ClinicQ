import re
import uuid
import logging
from datetime import datetime, timezone
from typing import Optional, List, Dict, Any
from fastapi import APIRouter, HTTPException, Depends, status, Request
from app.core.supabase import supabase_admin
from app.core.security import get_current_user_profile, log_audit_event
from app.core.qr_security import get_clinic_today_date
from app.schemas.queue import (
    StatusChangeRequest,
    MarkDoneRequest,
    UpdateBillRequest,
    WalkInRequest,
    TodayQueueResponse,
    AppointmentSummaryItem,
    MarkPaidRequest,
    ReversePaymentRequest,
    AwaitingPaymentItem,
    PatientDetailsUpdateRequest,
)
from app.services.notifications.outbox import (
    enqueue_notification_slot,
    evaluate_and_enqueue_approaching_turn_alerts,
    get_real_queue_patients_ahead,
)

logger = logging.getLogger("clinicq.appointments")

def extract_clean_error(e: Exception, default_message: str = "Operation failed") -> str:
    """Extracts human-readable message from PostgREST / psycopg error without leaking internal details."""
    err_str = str(e)
    if "ERROR:" in err_str:
        return err_str.split("ERROR:")[-1].split("\n")[0].strip()
    if "'message':" in err_str:
        m = re.search(r"'message':\s*'([^']+)'", err_str)
        if m:
            return m.group(1)
    return default_message

router = APIRouter(prefix="/appointments", tags=["Queue & Appointments"])

def mask_phone(phone: Optional[str]) -> str:
    """Masks Indian mobile numbers: +919999900010 -> +91 99xxxxxx10"""
    if not phone:
        return "—"
    clean = re.sub(r"[^\d+]", "", phone)
    if clean.startswith("+91") and len(clean) == 13:
        prefix = clean[3:5]
        suffix = clean[-2:]
        return f"+91 {prefix}xxxxxx{suffix}"
    elif len(clean) == 10:
        return f"+91 {clean[:2]}xxxxxx{clean[-2:]}"
    return "xxxxxx" + clean[-2:] if len(clean) > 4 else "—"


@router.get("/today", response_model=TodayQueueResponse)
async def get_today_queue(current_profile: dict = Depends(get_current_user_profile)):
    """
    Returns today's appointments for the caller's clinic (in clinic timezone).
    Categorized into pending, waiting, in_consultation, done, no_show with masked phone numbers.
    """
    clinic_id = current_profile["clinic_id"]
    clinic = current_profile.get("clinics") or {}
    tz_name = clinic.get("timezone") or "Asia/Kolkata"
    today = get_clinic_today_date(tz_name).isoformat()

    # 1. Fetch Queue Status for today
    qs_res = supabase_admin.table("queue_status").select("*").eq(
        "clinic_id", clinic_id
    ).eq(
        "queue_date", today
    ).execute()

    current_token = 0
    total_tokens_issued = 0
    if qs_res.data:
        current_token = qs_res.data[0].get("current_token", 0)
        total_tokens_issued = qs_res.data[0].get("total_tokens_issued", 0)

    # 2. Fetch Appointments for today
    app_res = supabase_admin.table("appointments").select(
        "id, patient_id, patient_name, patient_phone, status, reason, bill_amount, access_token, token_id, created_at, whatsapp_opt_in, manual_resends_count, tokens!fk_appointments_token(token_number, status, requeue_order)"
    ).eq("clinic_id", clinic_id).eq("appointment_date", today).order("created_at").execute()

    # Fetch failed notifications for this clinic
    failed_apps_set = set()
    try:
        failed_res = supabase_admin.table("notification_logs").select("appointment_id").eq(
            "clinic_id", clinic_id
        ).eq("status", "failed").not_.is_("appointment_id", "null").execute()
        for f in (failed_res.data or []):
            if f.get("appointment_id"):
                failed_apps_set.add(f["appointment_id"])
    except Exception:
        pass

    pending_list: List[AppointmentSummaryItem] = []
    waiting_list: List[AppointmentSummaryItem] = []
    in_consultation_item: Optional[AppointmentSummaryItem] = None
    done_list: List[AppointmentSummaryItem] = []
    no_show_list: List[AppointmentSummaryItem] = []

    total_earnings = 0.0

    for row in (app_res.data or []):
        tok_data = row.get("tokens") or {}
        tok_num = tok_data.get("token_number") if isinstance(tok_data, dict) else None
        req_order = tok_data.get("requeue_order") if isinstance(tok_data, dict) else None
        raw_phone = row.get("patient_phone")
        bill_amt = float(row.get("bill_amount") or 0.0)
        app_id = row["id"]

        item = AppointmentSummaryItem(
            id=app_id,
            patient_id=row["patient_id"],
            patient_name=row["patient_name"],
            patient_phone=raw_phone,
            masked_phone=mask_phone(raw_phone),
            status=row["status"],
            reason=row.get("reason"),
            bill_amount=bill_amt,
            access_token=row["access_token"],
            token_id=row.get("token_id"),
            token_number=tok_num,
            requeue_order=req_order,
            whatsapp_opt_in=bool(row.get("whatsapp_opt_in")),
            manual_resends_count=row.get("manual_resends_count") or 0,
            has_failed_notification=(app_id in failed_apps_set),
            created_at=row["created_at"],
        )

        st = row["status"]
        if st == "Pending":
            pending_list.append(item)
        elif st == "Waiting":
            waiting_list.append(item)
        elif st == "In consultation":
            in_consultation_item = item
        elif st in ("Done", "Paid"):
            done_list.append(item)
            total_earnings += bill_amt
        elif st == "No-show":
            no_show_list.append(item)

    # Sort waiting list: normal tokens by token_number, re-queued tokens placed at the end
    waiting_list.sort(key=lambda x: (x.requeue_order or x.token_number or 999999))

    return TodayQueueResponse(
        clinic_id=clinic_id,
        clinic_name=clinic.get("name", "Clinic"),
        date=today,
        current_token=current_token,
        total_tokens_issued=total_tokens_issued,
        pending=pending_list,
        waiting=waiting_list,
        in_consultation=in_consultation_item,
        done=done_list,
        no_show=no_show_list,
        stats={
            "pending_count": len(pending_list),
            "waiting_count": len(waiting_list) + (1 if in_consultation_item else 0),
            "done_count": len(done_list),
            "total_earnings": total_earnings,
            "current_token": current_token,
        }
    )


@router.post("/{appointment_id}/confirm")
async def confirm_appointment(
    appointment_id: str,
    request: Request,
    current_profile: dict = Depends(get_current_user_profile)
):
    """
    Staff confirms a pending booking.
    Calls atomic generate_next_token function which issues token and sets status straight to 'Waiting'.
    Idempotent: if already confirmed, returns the existing token.
    """
    clinic_id = current_profile["clinic_id"]

    # Verify appointment belongs to this clinic
    app_res = supabase_admin.table("appointments").select("id, status, clinic_id").eq("id", appointment_id).single().execute()
    if not app_res.data:
        raise HTTPException(status_code=404, detail="Appointment not found.")
    
    app_record = app_res.data
    if app_record["clinic_id"] != clinic_id:
        raise HTTPException(status_code=403, detail="Unauthorized for this clinic.")

    # Call atomic PostgreSQL function generate_next_token
    try:
        rpc_res = supabase_admin.rpc("generate_next_token", {
            "p_clinic_id": clinic_id,
            "p_appointment_id": appointment_id
        }).execute()

        token_number = rpc_res.data

        # Enqueue notification in transactional outbox
        try:
            app_details = supabase_admin.table("appointments").select(
                "patient_name, patient_phone, appointment_date, whatsapp_opt_in"
            ).eq("id", appointment_id).single().execute()
            
            if app_details.data:
                app_d = app_details.data
                phone = app_d.get("patient_phone")
                p_first_name = (app_d.get("patient_name") or "Patient").split()[0]
                app_date = app_d.get("appointment_date")
                wa_opt_in = bool(app_d.get("whatsapp_opt_in"))

                c_res = supabase_admin.table("clinics").select(
                    "notify_sms_enabled, notify_whatsapp_enabled"
                ).eq("id", clinic_id).single().execute()
                c_data = c_res.data or {}
                sms_enabled = c_data.get("notify_sms_enabled", False)
                wa_enabled = c_data.get("notify_whatsapp_enabled", True)

                ahead = get_real_queue_patients_ahead(clinic_id, app_date, appointment_id, token_number)
                event = "confirmed_ready" if ahead <= 2 else "confirmed"

                if phone:
                    if wa_enabled and wa_opt_in:
                        await enqueue_notification_slot(clinic_id, appointment_id, event, "whatsapp", phone, p_first_name)
                    if sms_enabled:
                        await enqueue_notification_slot(clinic_id, appointment_id, event, "sms", phone, p_first_name)

                await evaluate_and_enqueue_approaching_turn_alerts(clinic_id, app_date)
        except Exception:
            pass

        client_ip = request.client.host if request.client else None
        log_audit_event(
            clinic_id=clinic_id,
            actor_id=current_profile["id"],
            actor_role=current_profile["role"],
            action="appointment_confirmed",
            resource_type="appointments",
            resource_id=appointment_id,
            details={"token_number": token_number, "status": "Waiting"},
            ip_address=client_ip,
        )

        return {
            "message": "Appointment confirmed and token issued.",
            "token_number": token_number,
            "status": "Waiting"
        }
    except Exception as e:
        logger.error(f"Failed to confirm appointment {appointment_id}: {e}")
        clean_msg = extract_clean_error(e, "Failed to confirm appointment.")
        raise HTTPException(status_code=500, detail=f"Failed to confirm appointment: {clean_msg}")


@router.post("/{appointment_id}/reject")
async def reject_appointment(
    appointment_id: str,
    request: Request,
    current_profile: dict = Depends(get_current_user_profile)
):
    """Staff rejects a pending booking (sets status to 'Cancelled')."""
    clinic_id = current_profile["clinic_id"]

    app_res = supabase_admin.table("appointments").select("id, status, clinic_id").eq("id", appointment_id).single().execute()
    if not app_res.data:
        raise HTTPException(status_code=404, detail="Appointment not found.")
    
    app_record = app_res.data
    if app_record["clinic_id"] != clinic_id:
        raise HTTPException(status_code=403, detail="Unauthorized for this clinic.")
    
    if app_record["status"] != "Pending":
        raise HTTPException(status_code=400, detail=f"Cannot reject appointment in status '{app_record['status']}'.")

    supabase_admin.table("appointments").update({
        "status": "Cancelled",
        "updated_at": "now()",
    }).eq("id", appointment_id).execute()

    # Outbox notifications
    try:
        app_dt = supabase_admin.table("appointments").select(
            "patient_name, patient_phone, appointment_date, whatsapp_opt_in"
        ).eq("id", appointment_id).single().execute()
        if app_dt.data:
            ad = app_dt.data
            ph = ad.get("patient_phone")
            fn = (ad.get("patient_name") or "Patient").split()[0]
            ad_date = ad.get("appointment_date")
            wa_opt = bool(ad.get("whatsapp_opt_in"))

            c_res = supabase_admin.table("clinics").select("notify_sms_enabled, notify_whatsapp_enabled").eq("id", clinic_id).single().execute()
            cd = c_res.data or {}
            if ph:
                if cd.get("notify_whatsapp_enabled") and wa_opt:
                    await enqueue_notification_slot(clinic_id, appointment_id, "cancelled", "whatsapp", ph, fn)
                if cd.get("notify_sms_enabled"):
                    await enqueue_notification_slot(clinic_id, appointment_id, "cancelled", "sms", ph, fn)
            if ad_date:
                await evaluate_and_enqueue_approaching_turn_alerts(clinic_id, ad_date)
    except Exception:
        pass

    client_ip = request.client.host if request.client else None
    log_audit_event(
        clinic_id=clinic_id,
        actor_id=current_profile["id"],
        actor_role=current_profile["role"],
        action="appointment_rejected",
        resource_type="appointments",
        resource_id=appointment_id,
        details={"status": "Cancelled"},
        ip_address=client_ip,
    )

    return {"message": "Booking rejected and marked Cancelled."}


@router.post("/{appointment_id}/status")
async def update_appointment_status(
    appointment_id: str,
    req: StatusChangeRequest,
    request: Request,
    current_profile: dict = Depends(get_current_user_profile)
):
    """
    Updates status to 'No-show' or 'Cancelled'.
    Allowed from 'Waiting' or 'Confirmed'.
    """
    clinic_id = current_profile["clinic_id"]

    app_res = supabase_admin.table("appointments").select("id, status, clinic_id, token_id").eq("id", appointment_id).single().execute()
    if not app_res.data:
        raise HTTPException(status_code=404, detail="Appointment not found.")
    
    app_record = app_res.data
    if app_record["clinic_id"] != clinic_id:
        raise HTTPException(status_code=403, detail="Unauthorized for this clinic.")

    current_status = app_record["status"]
    target_status = req.status

    # Validate allowed target statuses (LOG-01)
    if target_status not in ("No-show", "Cancelled"):
        raise HTTPException(
            status_code=400,
            detail="Only 'No-show' and 'Cancelled' are allowed via this endpoint. Re-queueing is performed via /{id}/requeue."
        )

    # Validate transition
    if current_status not in ("Waiting", "Confirmed", "In consultation"):
        raise HTTPException(
            status_code=400,
            detail=f"Cannot change status from '{current_status}' to '{target_status}'."
        )

    supabase_admin.table("appointments").update({
        "status": target_status,
        "updated_at": "now()",
    }).eq("id", appointment_id).execute()

    if app_record.get("token_id"):
        supabase_admin.table("tokens").update({
            "status": "cancelled" if target_status == "Cancelled" else "skipped",
            "updated_at": "now()",
        }).eq("id", app_record["token_id"]).execute()

    # Outbox notifications
    try:
        app_dt = supabase_admin.table("appointments").select(
            "patient_name, patient_phone, appointment_date, whatsapp_opt_in"
        ).eq("id", appointment_id).single().execute()
        if app_dt.data:
            ad = app_dt.data
            ph = ad.get("patient_phone")
            fn = (ad.get("patient_name") or "Patient").split()[0]
            ad_date = ad.get("appointment_date")
            wa_opt = bool(ad.get("whatsapp_opt_in"))

            c_res = supabase_admin.table("clinics").select("notify_sms_enabled, notify_whatsapp_enabled").eq("id", clinic_id).single().execute()
            cd = c_res.data or {}

            if target_status == "Cancelled" and ph:
                if cd.get("notify_whatsapp_enabled") and wa_opt:
                    await enqueue_notification_slot(clinic_id, appointment_id, "cancelled", "whatsapp", ph, fn)
                if cd.get("notify_sms_enabled"):
                    await enqueue_notification_slot(clinic_id, appointment_id, "cancelled", "sms", ph, fn)

            # Any queue change that moves patients up triggers approaching-turn alerts
            if ad_date:
                await evaluate_and_enqueue_approaching_turn_alerts(clinic_id, ad_date)
    except Exception:
        pass

    client_ip = request.client.host if request.client else None
    log_audit_event(
        clinic_id=clinic_id,
        actor_id=current_profile["id"],
        actor_role=current_profile["role"],
        action="status_changed",
        resource_type="appointments",
        resource_id=appointment_id,
        details={"from_status": current_status, "to_status": target_status},
        ip_address=client_ip,
    )

    return {"message": f"Appointment marked as {target_status}."}


@router.post("/{appointment_id}/requeue")
async def requeue_appointment(
    appointment_id: str,
    request: Request,
    current_profile: dict = Depends(get_current_user_profile)
):
    """
    Re-queues a No-show appointment back to Waiting at the END of the queue.
    Uses atomic requeue_noshow_token function.
    """
    clinic_id = current_profile["clinic_id"]

    app_res = supabase_admin.table("appointments").select("id, status, clinic_id").eq("id", appointment_id).single().execute()
    if not app_res.data:
        raise HTTPException(status_code=404, detail="Appointment not found.")
    
    app_record = app_res.data
    if app_record["clinic_id"] != clinic_id:
        raise HTTPException(status_code=403, detail="Unauthorized for this clinic.")

    if app_record["status"] != "No-show":
        raise HTTPException(status_code=400, detail=f"Only No-show appointments can be re-queued. Current status is '{app_record['status']}'.")

    try:
        rpc_res = supabase_admin.rpc("requeue_noshow_token", {
            "p_clinic_id": clinic_id,
            "p_appointment_id": appointment_id
        }).execute()

        token_num = rpc_res.data

        # Outbox notification check: evaluate approaching turn alerts since queue reordered
        try:
            app_dt = supabase_admin.table("appointments").select("appointment_date").eq("id", appointment_id).single().execute()
            if app_dt.data and app_dt.data.get("appointment_date"):
                await evaluate_and_enqueue_approaching_turn_alerts(clinic_id, app_dt.data["appointment_date"])
        except Exception:
            pass

        client_ip = request.client.host if request.client else None
        log_audit_event(
            clinic_id=clinic_id,
            actor_id=current_profile["id"],
            actor_role=current_profile["role"],
            action="patient_requeued",
            resource_type="appointments",
            resource_id=appointment_id,
            details={"token_number": token_num, "status": "Waiting", "position": "end_of_queue"},
            ip_address=client_ip,
        )

        return {
            "message": f"Token #{token_num} re-queued to the end of the waiting queue.",
            "token_number": token_num,
            "status": "Waiting"
        }
    except Exception as e:
        logger.error(f"Failed to re-queue patient {appointment_id}: {e}")
        clean_msg = extract_clean_error(e, "Failed to re-queue patient.")
        raise HTTPException(status_code=500, detail=f"Failed to re-queue patient: {clean_msg}")


@router.post("/call-next")
async def call_next_patient(
    request: Request,
    current_profile: dict = Depends(get_current_user_profile)
):
    """
    Calls the next patient in line.
    - If someone is currently in consultation, refuses to skip them.
    - Takes lowest waiting token (respecting re-queued order).
    - Sets token and appointment straight to 'In consultation'.
    - Updates queue_status.current_token.
    """
    clinic_id = current_profile["clinic_id"]

    try:
        rpc_res = supabase_admin.rpc("call_next_token", {
            "p_clinic_id": clinic_id
        }).execute()

        called_token = rpc_res.data
        if called_token == 0:
            return {
                "message": "No patients are currently waiting in the queue.",
                "called_token": 0,
            }

        # Outbox notification dispatch: called_in + trigger approaching alerts for waiting patients
        try:
            clinic = current_profile.get("clinics") or {}
            tz_name = clinic.get("timezone") or "Asia/Kolkata"
            today_str = get_clinic_today_date(tz_name).isoformat()

            # Find called appointment
            called_app_res = supabase_admin.table("appointments").select(
                "id, patient_name, patient_phone, whatsapp_opt_in"
            ).eq("clinic_id", clinic_id).eq("appointment_date", today_str).eq("status", "In consultation").execute()

            if called_app_res.data:
                c_app = called_app_res.data[0]
                c_phone = c_app.get("patient_phone")
                c_first_name = (c_app.get("patient_name") or "Patient").split()[0]
                c_wa_opt = bool(c_app.get("whatsapp_opt_in"))

                c_res = supabase_admin.table("clinics").select(
                    "notify_sms_enabled, notify_whatsapp_enabled"
                ).eq("id", clinic_id).single().execute()
                c_data = c_res.data or {}
                sms_enabled = c_data.get("notify_sms_enabled", False)
                wa_enabled = c_data.get("notify_whatsapp_enabled", True)

                if c_phone:
                    if wa_enabled and c_wa_opt:
                        await enqueue_notification_slot(clinic_id, c_app["id"], "called_in", "whatsapp", c_phone, c_first_name)
                    if sms_enabled:
                        await enqueue_notification_slot(clinic_id, c_app["id"], "called_in", "sms", c_phone, c_first_name)

            # Move queue forward: evaluate approaching turn alerts for remaining waiting patients
            await evaluate_and_enqueue_approaching_turn_alerts(clinic_id, today_str)
        except Exception:
            pass

        client_ip = request.client.host if request.client else None
        log_audit_event(
            clinic_id=clinic_id,
            actor_id=current_profile["id"],
            actor_role=current_profile["role"],
            action="call_next_patient",
            resource_type="queue_status",
            resource_id=None,
            details={"called_token": called_token},
            ip_address=client_ip,
        )

        return {
            "message": f"Called Token #{called_token} into consultation.",
            "called_token": called_token,
            "current_token": called_token,
        }
    except Exception as e:
        err_msg = str(e)
        if "already in consultation" in err_msg:
            clean_text = extract_clean_error(e, "A patient is already in consultation.")
            raise HTTPException(status_code=400, detail=clean_text)
        logger.error(f"Call next failed: {e}")
        clean_text = extract_clean_error(e, "Failed to call next patient.")
        raise HTTPException(status_code=500, detail=f"Call next failed: {clean_text}")


@router.post("/{appointment_id}/mark-done")
async def mark_consultation_done(
    appointment_id: str,
    req: MarkDoneRequest,
    request: Request,
    current_profile: dict = Depends(get_current_user_profile)
):
    """
    Doctor-only endpoint: Marks consultation 'Done' and records required bill amount.
    """
    if current_profile.get("role") != "owner":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the doctor can complete consultation and set the bill amount."
        )

    clinic_id = current_profile["clinic_id"]

    app_res = supabase_admin.table("appointments").select("id, status, clinic_id, token_id").eq("id", appointment_id).single().execute()
    if not app_res.data:
        raise HTTPException(status_code=404, detail="Appointment not found.")
    
    app_record = app_res.data
    if app_record["clinic_id"] != clinic_id:
        raise HTTPException(status_code=403, detail="Unauthorized for this clinic.")

    if app_record["status"] != "In consultation":
        raise HTTPException(
            status_code=400,
            detail=f"Cannot mark Done: patient is in status '{app_record['status']}', expected 'In consultation'."
        )

    # Update appointment to Done + bill amount + done_at
    now_iso = datetime.now(timezone.utc).isoformat()
    supabase_admin.table("appointments").update({
        "status": "Done",
        "bill_amount": req.bill_amount,
        "done_at": now_iso,
        "updated_at": now_iso,
    }).eq("id", appointment_id).execute()

    if app_record.get("token_id"):
        supabase_admin.table("tokens").update({
            "status": "done",
            "updated_at": "now()",
        }).eq("id", app_record["token_id"]).execute()

    client_ip = request.client.host if request.client else None
    log_audit_event(
        clinic_id=clinic_id,
        actor_id=current_profile["id"],
        actor_role="owner",
        action="consultation_completed",
        resource_type="appointments",
        resource_id=appointment_id,
        details={"bill_amount": req.bill_amount, "status": "Done"},
        ip_address=client_ip,
    )

    return {
        "message": f"Consultation marked as Done. Bill amount: ₹{req.bill_amount:.2f}",
        "bill_amount": req.bill_amount,
        "status": "Done"
    }


@router.patch("/{appointment_id}/bill-amount")
async def update_bill_amount(
    appointment_id: str,
    req: UpdateBillRequest,
    request: Request,
    current_profile: dict = Depends(get_current_user_profile)
):
    """
    Doctor can edit bill amount until payment.
    """
    if current_profile.get("role") != "owner":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the doctor can edit the bill amount."
        )

    clinic_id = current_profile["clinic_id"]

    app_res = supabase_admin.table("appointments").select("id, status, clinic_id, bill_amount").eq("id", appointment_id).single().execute()
    if not app_res.data:
        raise HTTPException(status_code=404, detail="Appointment not found.")
    
    app_record = app_res.data
    if app_record["clinic_id"] != clinic_id:
        raise HTTPException(status_code=403, detail="Unauthorized for this clinic.")

    if app_record["status"] == "Paid":
        raise HTTPException(
            status_code=400,
            detail="Cannot edit bill amount after payment has been marked Paid. Please reverse the payment first."
        )

    if app_record["status"] not in ("In consultation", "Done"):
        raise HTTPException(
            status_code=400,
            detail=f"Cannot edit bill amount for appointment in '{app_record['status']}' status."
        )

    old_amount = float(app_record.get("bill_amount") or 0.0)

    supabase_admin.table("appointments").update({
        "bill_amount": req.bill_amount,
        "updated_at": "now()",
    }).eq("id", appointment_id).execute()

    client_ip = request.client.host if request.client else None
    log_audit_event(
        clinic_id=clinic_id,
        actor_id=current_profile["id"],
        actor_role="owner",
        action="bill_amount_updated",
        resource_type="appointments",
        resource_id=appointment_id,
        details={"old_amount": old_amount, "new_amount": req.bill_amount},
        ip_address=client_ip,
    )

    return {
        "message": f"Bill amount updated to ₹{req.bill_amount:.2f}",
        "bill_amount": req.bill_amount
    }


@router.get("/awaiting-payment", response_model=List[AwaitingPaymentItem])
async def get_awaiting_payment(
    current_profile: dict = Depends(get_current_user_profile)
):
    """
    Staff endpoint: Returns ALL unpaid Done appointments (not just today's).
    - Older days marked 'Unpaid since <date>' and sorted first.
    - Flagged payments ('Paid by UPI' or 'Paying cash') sorted next.
    - Today's unflagged sorted last.
    """
    clinic_id = current_profile["clinic_id"]
    clinic = current_profile.get("clinics") or {}
    tz_name = clinic.get("timezone") or "Asia/Kolkata"
    today_str = get_clinic_today_date(tz_name).isoformat()

    res = supabase_admin.table("appointments").select(
        "id, patient_name, patient_phone, appointment_date, bill_amount, done_at, "
        "payment_claimed_method, payment_claimed_at, tokens!fk_appointments_token(token_number)"
    ).eq("clinic_id", clinic_id).eq("status", "Done").execute()

    items = []
    for r in (res.data or []):
        tok_data = r.get("tokens") or {}
        tok_num = tok_data.get("token_number") if isinstance(tok_data, dict) else None
        app_date = r.get("appointment_date")
        is_older = app_date < today_str if app_date else False
        p_name = r.get("patient_name") or "Patient"

        items.append(AwaitingPaymentItem(
            id=r["id"],
            token_number=tok_num,
            patient_name=p_name,
            patient_first_name=p_name.split()[0],
            patient_phone=r.get("patient_phone"),
            masked_phone=mask_phone(r.get("patient_phone")),
            bill_amount=float(r.get("bill_amount") or 0.0),
            appointment_date=app_date or today_str,
            done_at=r.get("done_at"),
            payment_claimed_method=r.get("payment_claimed_method"),
            payment_claimed_at=r.get("payment_claimed_at"),
            is_older_day=is_older,
            unpaid_since_text=f"Unpaid since {app_date}" if is_older else None,
        ))

    # Sort order: Older days first, then flagged claims, then today
    def sort_key(item: AwaitingPaymentItem):
        older_rank = 0 if item.is_older_day else 1
        date_rank = item.appointment_date
        flagged_rank = 0 if item.payment_claimed_at else 1
        done_rank = item.done_at or ""
        return (older_rank, date_rank, flagged_rank, done_rank)

    items.sort(key=sort_key)
    return items


@router.post("/{appointment_id}/mark-paid")
async def mark_appointment_paid(
    appointment_id: str,
    req: MarkPaidRequest,
    request: Request,
    current_profile: dict = Depends(get_current_user_profile)
):
    """
    Staff endpoint: Marks a Done appointment as Paid.
    - Validates appointment is in status 'Done'.
    - Cannot mark Paid twice (database partial unique index).
    - Creates payments record with method ('cash' or 'upi') and reference_note.
    - Sets appointment status to 'Paid' and paid_at = NOW().
    - Writes audit log.
    """
    clinic_id = current_profile["clinic_id"]

    app_res = supabase_admin.table("appointments").select(
        "id, status, clinic_id, bill_amount, patient_name"
    ).eq("id", appointment_id).single().execute()

    if not app_res.data:
        raise HTTPException(status_code=404, detail="Appointment not found.")

    app = app_res.data
    if app["clinic_id"] != clinic_id:
        raise HTTPException(status_code=403, detail="Unauthorized for this clinic.")

    if app["status"] == "Paid":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Appointment is already marked as Paid."
        )

    if app["status"] != "Done":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot mark Paid: appointment is in status '{app['status']}', expected 'Done'."
        )

    bill_amount = float(app.get("bill_amount") or 0.0)
    now_iso = datetime.now(timezone.utc).isoformat()

    # 1. Atomic payment insert
    try:
        supabase_admin.table("payments").insert({
            "clinic_id": clinic_id,
            "appointment_id": appointment_id,
            "amount": bill_amount,
            "method": req.method,
            "reference_note": req.reference_note.strip() if req.reference_note else None,
            "marked_by": current_profile["id"],
            "marked_at": now_iso,
            "status": "completed",
        }).execute()
    except Exception as e:
        err_str = str(e)
        if "uq_active_payment_per_appointment" in err_str or "23505" in err_str:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Appointment has already been marked as Paid."
            )
        raise HTTPException(status_code=500, detail=f"Failed to record payment: {err_str}")

    # 2. Update appointment to Paid
    supabase_admin.table("appointments").update({
        "status": "Paid",
        "paid_at": now_iso,
        "updated_at": now_iso,
    }).eq("id", appointment_id).execute()

    # 3. Audit log (sensitive masking: never log full reference notes)
    client_ip = request.client.host if request.client else None
    ref_masked = req.reference_note[-4:] if req.reference_note else None
    log_audit_event(
        clinic_id=clinic_id,
        actor_id=current_profile["id"],
        actor_role=current_profile["role"],
        action="payment_marked_paid",
        resource_type="appointments",
        resource_id=appointment_id,
        details={
            "amount": bill_amount,
            "method": req.method,
            "reference_masked": ref_masked,
            "status": "Paid",
        },
        ip_address=client_ip,
    )

    # 4. Outbox notification dispatch: digital receipt
    try:
        app_dt = supabase_admin.table("appointments").select(
            "patient_name, patient_phone, whatsapp_opt_in"
        ).eq("id", appointment_id).single().execute()
        if app_dt.data:
            ad = app_dt.data
            ph = ad.get("patient_phone")
            fn = (ad.get("patient_name") or "Patient").split()[0]
            wa_opt = bool(ad.get("whatsapp_opt_in"))

            c_res = supabase_admin.table("clinics").select("notify_sms_enabled, notify_whatsapp_enabled").eq("id", clinic_id).single().execute()
            cd = c_res.data or {}

            if ph:
                if cd.get("notify_whatsapp_enabled") and wa_opt:
                    await enqueue_notification_slot(clinic_id, appointment_id, "receipt", "whatsapp", ph, fn)
                if cd.get("notify_sms_enabled"):
                    await enqueue_notification_slot(clinic_id, appointment_id, "receipt", "sms", ph, fn)
    except Exception:
        pass

    return {
        "message": f"Payment of ₹{bill_amount:.2f} marked as Paid via {req.method.upper()}.",
        "appointment_id": appointment_id,
        "status": "Paid",
        "amount": bill_amount,
        "method": req.method,
        "paid_at": now_iso,
    }


@router.post("/{appointment_id}/clear-payment-claim")
async def clear_payment_claim(
    appointment_id: str,
    request: Request,
    current_profile: dict = Depends(get_current_user_profile)
):
    """
    Staff endpoint: 'Payment not received' action.
    - Clears payment_claimed_method and payment_claimed_at.
    - Patient status page updates and shows payment not received notice.
    """
    clinic_id = current_profile["clinic_id"]

    app_res = supabase_admin.table("appointments").select("id, status, clinic_id").eq("id", appointment_id).single().execute()
    if not app_res.data:
        raise HTTPException(status_code=404, detail="Appointment not found.")

    app = app_res.data
    if app["clinic_id"] != clinic_id:
        raise HTTPException(status_code=403, detail="Unauthorized for this clinic.")

    now_iso = datetime.now(timezone.utc).isoformat()
    supabase_admin.table("appointments").update({
        "payment_claimed_method": None,
        "payment_claimed_at": None,
        "updated_at": now_iso,
    }).eq("id", appointment_id).execute()

    client_ip = request.client.host if request.client else None
    log_audit_event(
        clinic_id=clinic_id,
        actor_id=current_profile["id"],
        actor_role=current_profile["role"],
        action="payment_claim_cleared",
        resource_type="appointments",
        resource_id=appointment_id,
        details={"reason": "payment_not_received_by_reception"},
        ip_address=client_ip,
    )

    return {"message": "Payment claim cleared. Patient will be notified."}


@router.post("/{appointment_id}/reverse-payment")
async def reverse_payment(
    appointment_id: str,
    req: ReversePaymentRequest,
    request: Request,
    current_profile: dict = Depends(get_current_user_profile)
):
    """
    Owner-only endpoint: Reverses a mistaken Paid payment.
    - Requires reason (min 5 chars).
    - Updates payments record: status='reversed', reversed_at, reversed_by, reversal_reason.
    - Reverts appointment status to 'Done' and clears paid_at.
    - Audit logged.
    """
    if current_profile.get("role") != "owner":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the doctor/owner can reverse a completed payment."
        )

    clinic_id = current_profile["clinic_id"]

    app_res = supabase_admin.table("appointments").select("id, status, clinic_id, bill_amount").eq("id", appointment_id).single().execute()
    if not app_res.data:
        raise HTTPException(status_code=404, detail="Appointment not found.")

    app = app_res.data
    if app["clinic_id"] != clinic_id:
        raise HTTPException(status_code=403, detail="Unauthorized for this clinic.")

    if app["status"] != "Paid":
        raise HTTPException(
            status_code=400,
            detail=f"Cannot reverse payment: appointment status is '{app['status']}', expected 'Paid'."
        )

    now_iso = datetime.now(timezone.utc).isoformat()

    # 1. Mark payment as reversed
    supabase_admin.table("payments").update({
        "status": "reversed",
        "reversed_at": now_iso,
        "reversed_by": current_profile["id"],
        "reversal_reason": req.reason.strip(),
        "updated_at": now_iso,
    }).eq("appointment_id", appointment_id).eq("status", "completed").execute()

    # 2. Revert appointment back to Done
    supabase_admin.table("appointments").update({
        "status": "Done",
        "paid_at": None,
        "payment_claimed_method": None,
        "payment_claimed_at": None,
        "updated_at": now_iso,
    }).eq("id", appointment_id).execute()

    # 3. Audit log
    client_ip = request.client.host if request.client else None
    log_audit_event(
        clinic_id=clinic_id,
        actor_id=current_profile["id"],
        actor_role="owner",
        action="payment_reversed",
        resource_type="appointments",
        resource_id=appointment_id,
        details={"reason": req.reason.strip(), "reverted_status": "Done"},
        ip_address=client_ip,
    )

    return {
        "message": "Payment reversed successfully. Appointment returned to Done status.",
        "appointment_id": appointment_id,
        "status": "Done",
        "reason": req.reason.strip(),
    }


@router.post("/walk-in")
async def create_walk_in_patient(
    req: WalkInRequest,
    request: Request,
    current_profile: dict = Depends(get_current_user_profile)
):
    """
    Staff creates a walk-in appointment:
    - Phone is optional.
    - If phone provided and already has an active booking today: returns existing token instead of an error!
    - Otherwise, creates patient, creates appointment, and confirms with token straight to 'Waiting'.
    """
    clinic_id = current_profile["clinic_id"]
    clinic = current_profile.get("clinics") or {}
    tz_name = clinic.get("timezone") or "Asia/Kolkata"
    today = get_clinic_today_date(tz_name).isoformat()

    # Enforce subscription state for new walk-in patient creation
    c_sub = supabase_admin.table("clinics").select("subscription_status, trial_ends_at").eq("id", clinic_id).single().execute()
    c_sub_data = c_sub.data or {}
    sub_status = c_sub_data.get("subscription_status") or "trial"
    if sub_status in ("expired", "canceled", "past_due"):
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail="Clinic subscription has expired. Please upgrade or renew subscription to register new patients."
        )
    if sub_status == "trial":
        trial_ends = c_sub_data.get("trial_ends_at")
        if trial_ends:
            try:
                ends_dt = datetime.fromisoformat(trial_ends.replace("Z", "+00:00"))
                if datetime.now(timezone.utc) > ends_dt:
                    raise HTTPException(
                        status_code=status.HTTP_402_PAYMENT_REQUIRED,
                        detail="Clinic trial has ended. Please upgrade subscription to register new patients."
                    )
            except Exception:
                pass

    # Multi-tenant daily quota (500)
    daily_count = supabase_admin.table("appointments").select("id", count="exact").eq(
        "clinic_id", clinic_id
    ).eq("appointment_date", today).execute()
    if (daily_count.count or 0) >= 500:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Clinic has reached maximum daily patient capacity (500)."
        )

    normalized_phone = None
    if req.phone and req.phone.strip():
        # Validate/clean phone
        clean = re.sub(r"[^\d+]", "", req.phone.strip())
        if clean.startswith("+91") and len(clean) == 13:
            normalized_phone = clean
        elif len(clean) == 10:
            normalized_phone = f"+91{clean}"
        else:
            normalized_phone = clean

    # If phone is provided, check if patient already has an active booking today
    if normalized_phone:
        existing_app = supabase_admin.table("appointments").select(
            "id, status, token_id, tokens!fk_appointments_token(token_number)"
        ).eq(
            "clinic_id", clinic_id
        ).eq(
            "patient_phone", normalized_phone
        ).eq(
            "appointment_date", today
        ).in_(
            "status", ["Pending", "Waiting", "In consultation"]
        ).execute()

        if existing_app.data:
            existing = existing_app.data[0]
            tok = existing.get("tokens") or {}
            tok_num = tok.get("token_number") if isinstance(tok, dict) else None
            return {
                "message": f"Patient already has an active booking today (Token #{tok_num or '—'}).",
                "existing": True,
                "appointment_id": existing["id"],
                "token_number": tok_num,
                "status": existing["status"]
            }

    # Find or create patient
    patient_id = None
    if normalized_phone:
        pat_res = supabase_admin.table("patients").select("id").eq("clinic_id", clinic_id).eq("phone", normalized_phone).execute()
        if pat_res.data:
            patient_id = pat_res.data[0]["id"]
            supabase_admin.table("patients").update({"name": req.name.strip()}).eq("id", patient_id).execute()

    if not patient_id:
        new_pat = supabase_admin.table("patients").insert({
            "clinic_id": clinic_id,
            "name": req.name.strip(),
            "phone": normalized_phone,
        }).execute()
        patient_id = new_pat.data[0]["id"]

    # Insert appointment with status Pending
    access_token = str(uuid.uuid4())
    app_insert = supabase_admin.table("appointments").insert({
        "clinic_id": clinic_id,
        "patient_id": patient_id,
        "patient_name": req.name.strip(),
        "patient_phone": normalized_phone,
        "appointment_date": today,
        "status": "Pending",
        "reason": req.reason.strip() if req.reason else "Walk-in consultation",
        "access_token": access_token,
        "whatsapp_opt_in": req.whatsapp_opt_in,
    }).execute()

    appointment_id = app_insert.data[0]["id"]

    # Atomically issue token and move straight to Waiting
    rpc_res = supabase_admin.rpc("generate_next_token", {
        "p_clinic_id": clinic_id,
        "p_appointment_id": appointment_id
    }).execute()

    token_number = rpc_res.data

    # Outbox notifications
    try:
        c_res = supabase_admin.table("clinics").select("notify_sms_enabled, notify_whatsapp_enabled").eq("id", clinic_id).single().execute()
        cd = c_res.data or {}
        first_name = req.name.strip().split()[0]
        ahead = get_real_queue_patients_ahead(clinic_id, today, appointment_id, token_number)
        event = "confirmed_ready" if ahead <= 2 else "confirmed"

        if normalized_phone:
            if cd.get("notify_whatsapp_enabled") and req.whatsapp_opt_in:
                await enqueue_notification_slot(clinic_id, appointment_id, event, "whatsapp", normalized_phone, first_name)
            if cd.get("notify_sms_enabled"):
                await enqueue_notification_slot(clinic_id, appointment_id, event, "sms", normalized_phone, first_name)

        await evaluate_and_enqueue_approaching_turn_alerts(clinic_id, today)
    except Exception:
        pass

    client_ip = request.client.host if request.client else None
    log_audit_event(
        clinic_id=clinic_id,
        actor_id=current_profile["id"],
        actor_role=current_profile["role"],
        action="walkin_registered",
        resource_type="appointments",
        resource_id=appointment_id,
        details={"token_number": token_number, "status": "Waiting"},
        ip_address=client_ip,
    )

    return {
        "message": f"Walk-in registered successfully! Assigned Token #{token_number}.",
        "existing": False,
        "appointment_id": appointment_id,
        "token_number": token_number,
        "status": "Waiting",
        "access_token": access_token,
    }


@router.patch("/{appointment_id}/patient-details")
async def update_patient_details(
    appointment_id: str,
    req: PatientDetailsUpdateRequest,
    request: Request,
    current_profile: dict = Depends(get_current_user_profile)
):
    """
    Staff endpoint (Receptionist or Owner): Corrects a patient's name and phone number.
    - Blocked if appointment is Paid or Cancelled.
    - Validates phone and enforces unique active booking rule per phone per day.
    - Handles shared patients row safely without overwriting other visits.
    - Cancels pending outbox notifications for old number.
    - If Confirmed/Waiting, re-enqueues confirmation notification to new number.
    - Audit logs the change with masked phone numbers.
    """
    clinic_id = current_profile["clinic_id"]

    # 1. Fetch appointment within caller's clinic
    app_res = supabase_admin.table("appointments").select(
        "id, clinic_id, patient_id, patient_name, patient_phone, status, appointment_date, whatsapp_opt_in"
    ).eq("id", appointment_id).eq("clinic_id", clinic_id).execute()

    if not app_res.data:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Appointment not found."
        )

    app = app_res.data[0]
    curr_status = app.get("status")

    # 2. Status guard: Not allowed on Paid or Cancelled
    if curr_status in ("Paid", "Cancelled"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot edit patient details for an appointment that is {curr_status}."
        )

    old_name = app.get("patient_name") or ""
    old_phone = app.get("patient_phone") or ""
    new_name = req.name.strip()
    new_phone = req.phone.strip()
    phone_changed = (new_phone != old_phone)

    # 3. If phone changed, check unique active booking constraint for today
    if phone_changed:
        conflict_res = supabase_admin.table("appointments").select("id").eq(
            "clinic_id", clinic_id
        ).eq(
            "patient_phone", new_phone
        ).eq(
            "appointment_date", app["appointment_date"]
        ).neq(
            "id", appointment_id
        ).in_(
            "status", ["Pending", "Confirmed", "Waiting", "In consultation"]
        ).execute()

        if conflict_res.data:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Another active appointment already exists for this phone number today."
            )

    # 4. Resolve shared patients record
    patient_id = app.get("patient_id")
    if phone_changed:
        # Check if new phone already has a record in patients table for this clinic
        existing_pat = supabase_admin.table("patients").select("id").eq(
            "clinic_id", clinic_id
        ).eq("phone", new_phone).execute()

        if existing_pat.data:
            patient_id = existing_pat.data[0]["id"]
        else:
            # Create a new patient record to prevent rewriting prior historical records of other patients
            new_pat_res = supabase_admin.table("patients").insert({
                "clinic_id": clinic_id,
                "name": new_name,
                "phone": new_phone,
            }).execute()
            if new_pat_res.data:
                patient_id = new_pat_res.data[0]["id"]
    else:
        # Only name changed: update current patient record name
        if patient_id:
            try:
                supabase_admin.table("patients").update({"name": new_name}).eq("id", patient_id).execute()
            except Exception:
                pass

    now_iso = datetime.now(timezone.utc).isoformat()

    # 5. Update appointment record
    update_data = {
        "patient_name": new_name,
        "patient_phone": new_phone,
        "patient_id": patient_id,
        "updated_at": now_iso,
    }
    supabase_admin.table("appointments").update(update_data).eq("id", appointment_id).execute()

    # 6. Notification management on phone change
    if phone_changed:
        # Cancel old pending notifications
        try:
            supabase_admin.table("notification_logs").update({
                "status": "cancelled",
                "updated_at": now_iso,
            }).eq("appointment_id", appointment_id).eq("status", "pending").execute()
        except Exception as e:
            logger.warning(f"Failed to cancel old notifications: {e}")

        # If Confirmed or Waiting, re-enqueue confirmation alert to new number
        if curr_status in ("Confirmed", "Waiting"):
            try:
                c_res = supabase_admin.table("clinics").select("notify_sms_enabled, notify_whatsapp_enabled").eq("id", clinic_id).single().execute()
                cd = c_res.data or {}
                first_name = new_name.split()[0] if new_name else "Patient"
                if cd.get("notify_whatsapp_enabled") and app.get("whatsapp_opt_in"):
                    await enqueue_notification_slot(clinic_id, appointment_id, "confirmed", "whatsapp", new_phone, first_name)
                if cd.get("notify_sms_enabled"):
                    await enqueue_notification_slot(clinic_id, appointment_id, "confirmed", "sms", new_phone, first_name)
            except Exception as e:
                logger.warning(f"Failed to re-enqueue notification for corrected phone: {e}")

    # 7. Audit Log with masked phone numbers
    client_ip = request.client.host if request.client else None
    log_audit_event(
        clinic_id=clinic_id,
        actor_id=current_profile["id"],
        actor_role=current_profile["role"],
        action="patient_details_corrected",
        resource_type="appointments",
        resource_id=appointment_id,
        details={
            "old_name": old_name,
            "new_name": new_name,
            "old_phone": mask_phone(old_phone),
            "new_phone": mask_phone(new_phone),
            "phone_changed": phone_changed,
        },
        ip_address=client_ip,
    )

    return {
        "message": "Patient details corrected successfully.",
        "appointment_id": appointment_id,
        "patient_name": new_name,
        "patient_phone": new_phone,
        "masked_phone": mask_phone(new_phone),
    }
