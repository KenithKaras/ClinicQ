import os
import asyncio
import logging
import zoneinfo
from datetime import datetime, timezone, timedelta
from typing import Optional, Dict, Any, List

from app.core.supabase import supabase_admin
from app.services.notifications.provider import get_notification_provider

logger = logging.getLogger("clinicq.notifications.outbox")

FRONTEND_BASE_URL = os.getenv("FRONTEND_URL", "http://localhost:5173")


def mask_phone(phone: Optional[str]) -> str:
    if not phone:
        return "Unknown"
    cleaned = "".join(ch for ch in phone if ch.isdigit() or ch == "+")
    if len(cleaned) <= 6:
        return cleaned[:2] + "***" + cleaned[-2:]
    return cleaned[:4] + "***" + cleaned[-3:]


def sanitize_text(s: Optional[str], max_len: int = 30) -> str:
    """Strips control characters, newlines, and limits string length for notification templates."""
    if not s:
        return ""
    cleaned = "".join(ch for ch in s if ch.isprintable() and ch not in "\r\n\t")
    return cleaned.strip()[:max_len]


def get_clinic_day_start_utc(tz_name: str = "Asia/Kolkata") -> str:
    """Calculates midnight in the clinic's local timezone converted to UTC ISO timestamp."""
    try:
        tz = zoneinfo.ZoneInfo(tz_name)
    except Exception:
        tz = zoneinfo.ZoneInfo("Asia/Kolkata")
    now_local = datetime.now(tz)
    today_local_midnight = now_local.replace(hour=0, minute=0, second=0, microsecond=0)
    return today_local_midnight.astimezone(timezone.utc).isoformat()


def get_real_queue_patients_ahead(
    clinic_id: str,
    app_date: str,
    appointment_id: str,
    token_number: int,
    requeue_order: Optional[int] = None
) -> int:
    """
    Computes patients ahead in REAL queue order, accounting for
    cancelled, no-show, and re-queued patients.
    """
    this_order = requeue_order or token_number or 0
    try:
        waiting_res = supabase_admin.table("appointments").select(
            "id, token_id, tokens!fk_appointments_token(token_number, requeue_order)"
        ).eq("clinic_id", clinic_id).eq("appointment_date", app_date).eq("status", "Waiting").execute()

        patients_ahead = 0
        for w in (waiting_res.data or []):
            if w.get("id") == appointment_id:
                continue
            w_token = w.get("tokens") or {}
            if isinstance(w_token, list) and w_token:
                w_token = w_token[0]
            elif not isinstance(w_token, dict):
                w_token = {}
            w_order = w_token.get("requeue_order") or w_token.get("token_number") or 0
            if w_order < this_order:
                patients_ahead += 1
        return patients_ahead
    except Exception as e:
        logger.error(f"Error computing real queue patients ahead: {e}")
        return 0


async def is_phone_opted_out(phone: str, channel: str) -> bool:
    try:
        res = supabase_admin.table("opt_out_records").select("id, channel").eq("phone", phone.strip()).execute()
        if res.data:
            rec = res.data[0]
            if rec.get("channel") in ("all", channel):
                return True
        return False
    except Exception as e:
        logger.error(f"Error checking opt-out for {mask_phone(phone)}: {e}")
        return False


async def check_daily_phone_cap(phone: str, max_cap: int = 5, tz_name: str = "Asia/Kolkata") -> bool:
    """
    Returns True if phone has reached or exceeded max_cap for today (clinic day in clinic timezone).
    """
    try:
        today_start = get_clinic_day_start_utc(tz_name)
        res = supabase_admin.table("notification_logs").select("id").eq(
            "recipient_phone", phone.strip()
        ).gte("created_at", today_start).in_("status", ["pending", "processing", "sent"]).execute()
        
        count = len(res.data or [])
        return count >= max_cap
    except Exception as e:
        logger.error(f"Error checking daily phone cap for {mask_phone(phone)}: {e}")
        return False


async def check_daily_clinic_cap(clinic_id: str, daily_cap: int = 200, tz_name: str = "Asia/Kolkata") -> bool:
    """
    Returns True if clinic has reached or exceeded its daily cap for today (in clinic timezone).
    """
    try:
        today_start = get_clinic_day_start_utc(tz_name)
        res = supabase_admin.table("notification_logs").select("id").eq(
            "clinic_id", clinic_id
        ).gte("created_at", today_start).in_("status", ["pending", "processing", "sent"]).execute()
        
        count = len(res.data or [])
        return count >= daily_cap
    except Exception as e:
        logger.error(f"Error checking clinic daily cap: {e}")
        return False


async def enqueue_notification_slot(
    clinic_id: str,
    appointment_id: Optional[str],
    event_type: str,
    channel: str,
    recipient_phone: str,
    patient_first_name: str,
    delay_seconds: int = 0
) -> Optional[dict]:
    """
    Claims the notification slot BEFORE sending by inserting a pending row into notification_logs.
    Protected by UNIQUE(appointment_id, event_type, channel).
    Enforces per-phone cap (max 5/day), clinic cap, and opt-out checks.
    """
    if not recipient_phone or not recipient_phone.strip():
        return None

    clean_phone = recipient_phone.strip()
    clean_first_name = sanitize_text(patient_first_name, max_len=30) or "Patient"

    # 1. Opt-out check
    if await is_phone_opted_out(clean_phone, channel):
        logger.info(f"Phone {mask_phone(clean_phone)} is opted-out of {channel}. Skipping.")
        return None

    # Fetch clinic settings (cap & timezone)
    try:
        clinic_res = supabase_admin.table("clinics").select("daily_notification_cap, timezone").eq("id", clinic_id).single().execute()
        cdata = clinic_res.data or {}
        clinic_cap = cdata.get("daily_notification_cap") or 200
        clinic_tz = cdata.get("timezone") or "Asia/Kolkata"
    except Exception:
        clinic_cap = 200
        clinic_tz = "Asia/Kolkata"

    # 2. Per-phone daily cap check (max 5 messages per phone per day in clinic timezone)
    if await check_daily_phone_cap(clean_phone, max_cap=5, tz_name=clinic_tz):
        logger.warning(f"Per-phone daily cap (5) reached for {mask_phone(clean_phone)}. Skipping {event_type}.")
        return None

    # 3. Per-clinic daily cap check
    if await check_daily_clinic_cap(clinic_id, daily_cap=clinic_cap, tz_name=clinic_tz):
        logger.warning(f"Clinic daily notification cap ({clinic_cap}) reached for clinic {clinic_id}. Skipping.")
        return None

    now = datetime.now(timezone.utc)
    next_retry = now + timedelta(seconds=delay_seconds)

    payload = {
        "clinic_id": clinic_id,
        "appointment_id": appointment_id,
        "event_type": event_type,
        "channel": channel,
        "recipient_phone": clean_phone,
        "recipient_phone_masked": mask_phone(clean_phone),
        "patient_first_name": clean_first_name,
        "status": "pending",
        "attempts": 0,
        "max_attempts": 3,
        "next_retry_at": next_retry.isoformat(),
        "created_at": now.isoformat(),
        "updated_at": now.isoformat(),
    }

    try:
        # Atomic claim via insert. If conflict on unique slot, database ignores or raises 23505
        res = supabase_admin.table("notification_logs").insert(payload).execute()
        if res.data:
            return res.data[0]
        return None
    except Exception as e:
        err_str = str(e)
        if "uq_notification_slot" in err_str or "23505" in err_str:
            # Slot already claimed! Idempotency success.
            logger.info(f"Notification slot already claimed: ({appointment_id}, {event_type}, {channel})")
            return None
        logger.error(f"Failed to enqueue notification slot: {e}")
        return None


async def evaluate_and_enqueue_approaching_turn_alerts(clinic_id: str, app_date: str):
    """
    Evaluates real queue order for all Waiting appointments of today.
    Enqueues 'turn_approaching' alert if patients_ahead <= notify_threshold_ahead.
    Unique constraint ensures it triggers at most ONCE per appointment.
    """
    try:
        # Fetch clinic settings
        clinic_res = supabase_admin.table("clinics").select(
            "name, notify_sms_enabled, notify_whatsapp_enabled, notify_threshold_ahead"
        ).eq("id", clinic_id).single().execute()

        if not clinic_res.data:
            return

        cdata = clinic_res.data
        sms_enabled = cdata.get("notify_sms_enabled", False)
        wa_enabled = cdata.get("notify_whatsapp_enabled", True)
        threshold = cdata.get("notify_threshold_ahead") or 2

        if not sms_enabled and not wa_enabled:
            return

        # Fetch all waiting appointments
        waiting_res = supabase_admin.table("appointments").select(
            "id, patient_name, patient_phone, whatsapp_opt_in, tokens!fk_appointments_token(token_number, requeue_order)"
        ).eq("clinic_id", clinic_id).eq("appointment_date", app_date).eq("status", "Waiting").execute()

        for app in (waiting_res.data or []):
            tok_data = app.get("tokens") or {}
            if isinstance(tok_data, list) and tok_data:
                tok_data = tok_data[0]
            elif not isinstance(tok_data, dict):
                tok_data = {}
            tok_num = tok_data.get("token_number") or 0
            req_order = tok_data.get("requeue_order")
            ahead = get_real_queue_patients_ahead(clinic_id, app_date, app["id"], tok_num, req_order)

            if ahead <= threshold:
                # If patient was confirmed with <= 2 ahead, they already received the combined confirmed_ready message
                ready_check = supabase_admin.table("notification_logs").select("id").eq("appointment_id", app["id"]).eq("event_type", "confirmed_ready").execute()
                if ready_check.data:
                    continue

                phone = app.get("patient_phone")
                first_name = (app.get("patient_name") or "Patient").split()[0]
                wa_opt_in = bool(app.get("whatsapp_opt_in"))

                # Enqueue WhatsApp if opted in
                if wa_enabled and wa_opt_in:
                    await enqueue_notification_slot(
                        clinic_id=clinic_id,
                        appointment_id=app["id"],
                        event_type="turn_approaching",
                        channel="whatsapp",
                        recipient_phone=phone,
                        patient_first_name=first_name,
                    )
                # Enqueue SMS if enabled
                if sms_enabled:
                    await enqueue_notification_slot(
                        clinic_id=clinic_id,
                        appointment_id=app["id"],
                        event_type="turn_approaching",
                        channel="sms",
                        recipient_phone=phone,
                        patient_first_name=first_name,
                    )
    except Exception as e:
        logger.error(f"Error in evaluate_and_enqueue_approaching_turn_alerts: {e}")


def construct_dynamic_message_text(
    event_type: str,
    first_name: str,
    clinic_name: str,
    token_num: Optional[int],
    access_token: Optional[str],
    patients_ahead: Optional[int] = None,
    bill_amount: Optional[float] = None,
    payment_method: Optional[str] = None,
) -> str:
    """
    Constructs dynamic message text on-the-fly at delivery time.
    First name only. No clock time. No message body saved in DB.
    """
    safe_first_name = sanitize_text(first_name, max_len=30) or "Patient"
    safe_clinic_name = sanitize_text(clinic_name, max_len=30) or "ClinicQ"
    status_url = f"{FRONTEND_BASE_URL}/status/{access_token}" if access_token else FRONTEND_BASE_URL
    tok_str = f"#{token_num}" if token_num else ""
    ahead_str = f"about {patients_ahead} patients ahead of you" if patients_ahead is not None else ""

    if event_type == "confirmed":
        return f"Namaste {safe_first_name}, your token for {safe_clinic_name} is {tok_str} ({ahead_str}). Track live: {status_url}"

    elif event_type == "confirmed_ready":
        count_str = f"Only {patients_ahead} patients ahead" if patients_ahead is not None else "You are next"
        return f"Namaste {safe_first_name}, your token for {safe_clinic_name} is {tok_str}. {count_str}—please head to the clinic! Track live: {status_url}"

    elif event_type == "turn_approaching":
        count_str = f"about {patients_ahead} patients ahead" if patients_ahead is not None else "very soon"
        return f"Namaste {safe_first_name}, your turn is approaching at {safe_clinic_name} ({count_str}). Please be in the waiting area. Track live: {status_url}"

    elif event_type == "called_in":
        return f"Namaste {safe_first_name}, Token {tok_str} is called into the doctor's room at {safe_clinic_name}!"

    elif event_type == "receipt":
        amt_str = f"₹{bill_amount:.2f}" if bill_amount is not None else "fee"
        m_str = (payment_method or "cash").upper()
        return f"Namaste {safe_first_name}, thank you for visiting {safe_clinic_name}. Payment of {amt_str} received via {m_str}. View receipt: {status_url}"

    elif event_type == "cancelled":
        return f"Namaste {safe_first_name}, your appointment at {safe_clinic_name} ({tok_str}) has been cancelled."

    elif event_type.startswith("manual_resend"):
        return f"Namaste {safe_first_name}, your queue status at {safe_clinic_name}: Token {tok_str} ({ahead_str}). Track live: {status_url}"

    elif event_type == "test_message":
        return f"Namaste {safe_first_name}, this is a test notification from {safe_clinic_name}. System is operational."

    return f"Namaste {safe_first_name}, update from {safe_clinic_name} regarding Token {tok_str}. Track live: {status_url}"


async def process_single_outbox_item(item: dict, already_claimed: bool = False) -> bool:
    """
    Processes a single outbox item:
    1. If not already claimed, marks processing and increments attempts.
    2. Builds dynamic message.
    3. Calls provider.
    4. On success: marks sent.
    5. On error: schedules retry or marks failed after 3 attempts.
    """
    item_id = item["id"]
    attempts = item.get("attempts", 1) if already_claimed else (item.get("attempts", 0) + 1)
    max_attempts = item.get("max_attempts", 3)
    channel = item["channel"]
    event_type = item["event_type"]
    to_phone = item["recipient_phone"]
    first_name = item.get("patient_first_name") or "Patient"
    clinic_id = item["clinic_id"]
    app_id = item.get("appointment_id")

    now_iso = datetime.now(timezone.utc).isoformat()

    # Mark as processing if not already claimed via claim_outbox_batch RPC
    if not already_claimed:
        supabase_admin.table("notification_logs").update({
            "status": "processing",
            "attempts": attempts,
            "last_attempt_at": now_iso,
            "updated_at": now_iso,
        }).eq("id", item_id).execute()

    # Fetch appointment & clinic context for dynamic message rendering
    clinic_name = "ClinicQ"
    token_num = None
    access_token = None
    patients_ahead = None
    bill_amount = None
    payment_method = None

    try:
        c_res = supabase_admin.table("clinics").select("name").eq("id", clinic_id).single().execute()
        if c_res.data:
            clinic_name = c_res.data.get("name") or "ClinicQ"

        if app_id:
            a_res = supabase_admin.table("appointments").select(
                "appointment_date, access_token, bill_amount, tokens!fk_appointments_token(token_number, requeue_order)"
            ).eq("id", app_id).single().execute()
            if a_res.data:
                app_data = a_res.data
                access_token = app_data.get("access_token")
                bill_amount = float(app_data.get("bill_amount") or 0.0)
                tok_data = app_data.get("tokens") or {}
                if isinstance(tok_data, list) and tok_data:
                    tok_data = tok_data[0]
                elif not isinstance(tok_data, dict):
                    tok_data = {}
                token_num = tok_data.get("token_number")
                req_order = tok_data.get("requeue_order")
                app_date = app_data.get("appointment_date")
                if app_date and token_num:
                    patients_ahead = get_real_queue_patients_ahead(clinic_id, app_date, app_id, token_num, req_order)
    except Exception as e:
        logger.error(f"Error fetching notification context for {item_id}: {e}")

    # Build dynamic text (never saved in DB)
    message_text = construct_dynamic_message_text(
        event_type=event_type,
        first_name=first_name,
        clinic_name=clinic_name,
        token_num=token_num,
        access_token=access_token,
        patients_ahead=patients_ahead,
        bill_amount=bill_amount,
        payment_method=payment_method,
    )

    provider = get_notification_provider()
    result = await provider.send_message(
        to_phone=to_phone,
        channel=channel,
        text=message_text,
        recipient_first_name=first_name,
    )

    now_after = datetime.now(timezone.utc)
    if result.get("success"):
        supabase_admin.table("notification_logs").update({
            "status": "sent",
            "sent_at": now_after.isoformat(),
            "error_message": None,
            "updated_at": now_after.isoformat(),
        }).eq("id", item_id).execute()
        return True
    else:
        err = result.get("error") or "Delivery failed"
        if attempts < max_attempts:
            # Exponential backoff delay (e.g. 2s, 4s)
            delay_sec = 2 ** attempts
            next_retry = now_after + timedelta(seconds=delay_sec)
            supabase_admin.table("notification_logs").update({
                "status": "pending",
                "next_retry_at": next_retry.isoformat(),
                "error_message": err,
                "updated_at": now_after.isoformat(),
            }).eq("id", item_id).execute()
        else:
            supabase_admin.table("notification_logs").update({
                "status": "failed",
                "error_message": f"Failed after {attempts} attempts: {err}",
                "updated_at": now_after.isoformat(),
            }).eq("id", item_id).execute()
        return False


async def process_outbox_batch(batch_size: int = 15, timeout_seconds: int = 300) -> int:
    """
    Polls and processes ready pending outbox items.
    Uses PostgreSQL claim_outbox_batch RPC (FOR UPDATE SKIP LOCKED and crash recovery)
    with a fallback for environments where RPC is pending migration.
    """
    try:
        res = supabase_admin.rpc("claim_outbox_batch", {
            "p_batch_size": batch_size,
            "p_timeout_seconds": timeout_seconds,
        }).execute()
        items = res.data or []
        for item in items:
            await process_single_outbox_item(item, already_claimed=True)
        return len(items)
    except Exception as rpc_err:
        logger.debug(f"claim_outbox_batch RPC unavailable or error ({rpc_err}), falling back to direct query")
        try:
            now_iso = datetime.now(timezone.utc).isoformat()
            res = supabase_admin.table("notification_logs").select("*").eq(
                "status", "pending"
            ).lte("next_retry_at", now_iso).order("created_at").limit(batch_size).execute()

            items = res.data or []
            for item in items:
                await process_single_outbox_item(item, already_claimed=False)
            return len(items)
        except Exception as e:
            logger.error(f"Error in process_outbox_batch: {e}")
            return 0


async def flush_outbox():
    """
    Helper for tests and instant trigger: processes all ready pending items in outbox.
    """
    processed = 0
    while True:
        count = await process_outbox_batch(batch_size=20)
        processed += count
        if count == 0:
            break
    return processed


# Background worker loop
_worker_running = False

async def outbox_worker_loop():
    global _worker_running
    _worker_running = True
    logger.info("Outbox worker background loop started.")
    while _worker_running:
        try:
            await process_outbox_batch(batch_size=10)
        except Exception as e:
            logger.error(f"Error in outbox background loop: {e}")
        await asyncio.sleep(1.5)

def stop_outbox_worker():
    global _worker_running
    _worker_running = False
