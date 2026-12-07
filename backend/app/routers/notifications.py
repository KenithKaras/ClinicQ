import logging
from typing import Optional, List
from fastapi import APIRouter, Depends, HTTPException, status, Request
from pydantic import BaseModel, Field

from app.core.supabase import supabase_admin
from app.routers.auth import get_current_user_profile
from app.services.notifications.outbox import (
    enqueue_notification_slot,
    process_single_outbox_item,
    mask_phone,
)

logger = logging.getLogger("clinicq.routers.notifications")
router = APIRouter(prefix="/notifications", tags=["Notifications"])


class ResendNotificationRequest(BaseModel):
    channel: str = Field(default="whatsapp", pattern="^(whatsapp|sms)$")


class OptOutRequest(BaseModel):
    access_token: str
    channel: str = Field(default="all", pattern="^(all|whatsapp|sms)$")
    reason: Optional[str] = "Patient requested opt-out"


class TestNotificationRequest(BaseModel):
    phone: str
    channel: str = Field(default="whatsapp", pattern="^(whatsapp|sms)$")


class NotificationLogItem(BaseModel):
    id: str
    appointment_id: Optional[str] = None
    event_type: str
    channel: str
    recipient_phone_masked: str
    patient_first_name: str
    status: str
    attempts: int
    sent_at: Optional[str] = None
    error_message: Optional[str] = None
    created_at: str


@router.get("/appointments/{appointment_id}", response_model=List[NotificationLogItem])
async def get_appointment_notifications(
    appointment_id: str,
    current_profile: dict = Depends(get_current_user_profile)
):
    """
    Staff endpoint: View notification delivery history for a specific appointment.
    """
    clinic_id = current_profile["clinic_id"]

    # Verify appointment belongs to caller's clinic
    app_check = supabase_admin.table("appointments").select("clinic_id").eq("id", appointment_id).execute()
    if not app_check.data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Appointment not found.")
    if app_check.data[0].get("clinic_id") != clinic_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied: appointment belongs to another clinic.")

    res = supabase_admin.table("notification_logs").select(
        "id, appointment_id, event_type, channel, recipient_phone_masked, "
        "patient_first_name, status, attempts, sent_at, error_message, created_at"
    ).eq("clinic_id", clinic_id).eq("appointment_id", appointment_id).order("created_at", desc=True).execute()

    return res.data or []


@router.get("/failed", response_model=List[NotificationLogItem])
async def get_failed_notifications(
    current_profile: dict = Depends(get_current_user_profile)
):
    """
    Staff endpoint: Returns failed delivery notifications for the clinic
    so receptionists can see errors clearly and take action.
    """
    clinic_id = current_profile["clinic_id"]

    res = supabase_admin.table("notification_logs").select(
        "id, appointment_id, event_type, channel, recipient_phone_masked, "
        "patient_first_name, status, attempts, sent_at, error_message, created_at"
    ).eq("clinic_id", clinic_id).eq("status", "failed").order("created_at", desc=True).limit(50).execute()

    return res.data or []


@router.post("/resend/{appointment_id}")
async def manual_resend_notification(
    appointment_id: str,
    req: ResendNotificationRequest,
    current_profile: dict = Depends(get_current_user_profile)
):
    """
    Staff endpoint: Manually resend queue notification for an appointment.
    - Limits to max 3 manual resends per appointment.
    - Claims unique slot 'manual_resend_{count}'.
    """
    clinic_id = current_profile["clinic_id"]

    app_res = supabase_admin.table("appointments").select(
        "id, clinic_id, patient_name, patient_phone, manual_resends_count, whatsapp_opt_in"
    ).eq("id", appointment_id).single().execute()

    if not app_res.data:
        raise HTTPException(status_code=404, detail="Appointment not found.")

    app = app_res.data
    if app["clinic_id"] != clinic_id:
        raise HTTPException(status_code=403, detail="Unauthorized for this clinic.")

    current_count = app.get("manual_resends_count") or 0
    if current_count >= 3:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Maximum of 3 manual resends reached for this appointment."
        )

    if req.channel == "whatsapp" and not app.get("whatsapp_opt_in"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Patient has not opted in to WhatsApp notifications. Please send via SMS or obtain consent."
        )

    phone = app.get("patient_phone")
    if not phone:
        raise HTTPException(status_code=400, detail="Appointment has no patient phone number.")

    next_count = current_count + 1
    event_type = f"manual_resend_{next_count}"
    first_name = (app.get("patient_name") or "Patient").split()[0]

    # Enqueue slot
    slot = await enqueue_notification_slot(
        clinic_id=clinic_id,
        appointment_id=appointment_id,
        event_type=event_type,
        channel=req.channel,
        recipient_phone=phone,
        patient_first_name=first_name,
    )

    if not slot:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Could not enqueue notification: daily cap reached or phone opted out."
        )

    # Increment manual_resends_count in appointment
    supabase_admin.table("appointments").update({
        "manual_resends_count": next_count,
        "updated_at": "now()",
    }).eq("id", appointment_id).execute()

    # Dispatch immediately
    await process_single_outbox_item(slot)

    return {
        "message": f"Manual resend #{next_count} enqueued via {req.channel.upper()}.",
        "resends_remaining": 3 - next_count,
    }


@router.post("/opt-out")
async def opt_out_phone(req: OptOutRequest):
    """
    Patient opt-out endpoint: requires valid appointment access_token.
    Prevents unauthorized opt-out of arbitrary phone numbers.
    """
    token = req.access_token.strip()
    if not token:
        raise HTTPException(status_code=400, detail="Appointment access_token is required.")

    app_res = supabase_admin.table("appointments").select("id, clinic_id, patient_phone").eq("access_token", token).execute()
    if not app_res.data:
        raise HTTPException(status_code=404, detail="Appointment not found or invalid access token.")

    clean_phone = app_res.data[0].get("patient_phone")
    if not clean_phone:
        raise HTTPException(status_code=400, detail="Appointment has no patient phone number to opt out.")

    try:
        supabase_admin.table("opt_out_records").upsert({
            "phone": clean_phone,
            "channel": req.channel,
            "reason": req.reason or "Patient opt-out via appointment status",
        }, on_conflict="phone").execute()

        return {
            "message": f"Phone {mask_phone(clean_phone)} successfully opted out from {req.channel}."
        }
    except Exception as e:
        logger.error(f"Failed to opt out phone: {e}")
        raise HTTPException(status_code=500, detail="Failed to record opt-out.")


@router.post("/test")
async def send_test_notification(
    req: TestNotificationRequest,
    current_profile: dict = Depends(get_current_user_profile)
):
    """
    Owner-only endpoint: Sends a test notification to verify channel connectivity.
    """
    if current_profile.get("role") != "owner":
        raise HTTPException(status_code=403, detail="Only clinic owner can send test notifications.")

    clinic_id = current_profile["clinic_id"]
    first_name = (current_profile.get("full_name") or "Doctor").split()[0]

    slot = await enqueue_notification_slot(
        clinic_id=clinic_id,
        appointment_id=None,
        event_type="test_message",
        channel=req.channel,
        recipient_phone=req.phone,
        patient_first_name=first_name,
    )

    if not slot:
        raise HTTPException(
            status_code=400,
            detail="Could not send test notification. Check phone number, opt-out status, or daily cap."
        )

    success = await process_single_outbox_item(slot)
    if success:
        return {"message": f"Test notification sent successfully via {req.channel.upper()}!"}
    else:
        raise HTTPException(
            status_code=502,
            detail=f"Test notification delivery failed via {req.channel.upper()}. Check provider status."
        )
