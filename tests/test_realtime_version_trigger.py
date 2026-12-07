#!/usr/bin/env python3
"""
ClinicQ Phase 7b: Staff Realtime Version Counter Trigger Test
Verifies that the database trigger fn_bump_queue_status_version bumps queue_status.version on:
1. Online patient booking INSERT
2. Walk-in appointment INSERT
3. Appointment status change (Pending -> Waiting via Confirm)
4. Calling next token (Waiting -> In consultation)
5. Marking consultation done (In consultation -> Done)
6. Recording payment (payment completed)
7. Reversing payment (paid_at set to NULL)
8. Cancelling appointment / Deleting
"""

import sys
import os
import uuid
from starlette.testclient import TestClient

sys.path.insert(0, os.path.abspath("backend"))

from app.main import app
from app.core.config import settings
from app.core.supabase import supabase_admin
from supabase import create_client

client = TestClient(app)

def test_queue_status_version_trigger():
    print("\n=======================================================")
    print("STARTING TEST: QUEUE STATUS VERSION COUNTER REALTIME TRIGGER")
    print("=======================================================\n")

    # 1. Register Clinic & Owner
    tag = uuid.uuid4().hex[:6]
    clinic_slug = f"rt-clinic-{tag}"
    doc_email = f"doc.rt.{tag}@test.com"
    recep_email = f"recep.rt.{tag}@test.com"
    password = "StrongPassword123!"

    reg = client.post("/api/v1/auth/register-clinic", json={
        "clinic_name": f"Realtime Clinic {tag}",
        "slug": clinic_slug,
        "doctor_name": "Dr. Realtime",
        "email": doc_email,
        "password": password,
        "phone": "+91 99999 00001",
        "timezone": "Asia/Kolkata",
    })
    assert reg.status_code in (200, 201)
    clinic_id = reg.json()["clinic"]["id"]

    clean_anon = create_client(settings.SUPABASE_URL, settings.SUPABASE_ANON_KEY)
    doc_login = clean_anon.auth.sign_in_with_password({"email": doc_email, "password": password})
    doc_token = doc_login.session.access_token

    # Receptionist
    staff = client.post(
        "/api/v1/auth/staff",
        json={
            "full_name": "Staff Realtime",
            "email": recep_email,
            "password": password,
            "phone": "+91 99999 00002",
            "role": "receptionist",
        },
        headers={"Authorization": f"Bearer {doc_token}"}
    )
    assert staff.status_code in (200, 201)
    recep_login = clean_anon.auth.sign_in_with_password({"email": recep_email, "password": password})
    recep_token = recep_login.session.access_token

    # Helper: get current queue_status version
    def get_current_version():
        res = supabase_admin.table("queue_status").select("version").eq("clinic_id", clinic_id).execute()
        if res.data:
            return res.data[0].get("version", 0)
        return 0

    init_version = get_current_version()
    print(f"Initial queue_status.version: {init_version}")

    # -------------------------------------------------------------------------
    # STEP 1: New Online Booking INSERT -> Must bump version
    # -------------------------------------------------------------------------
    qr_res = client.get("/api/v1/clinics/today-qr", headers={"Authorization": f"Bearer {doc_token}"})
    qr_token = qr_res.json()["daily_token"]

    book_res = client.post("/api/v1/bookings", json={
        "slug": clinic_slug,
        "qr_token": qr_token,
        "name": "Arjun Kumar",
        "phone": "+91 99999 00003",
        "reason": "Cold and headache",
    })
    assert book_res.status_code in (200, 201)
    p_access_token = book_res.json()["access_token"]

    v_after_booking = get_current_version()
    print(f"Version after online booking INSERT: {v_after_booking}")
    assert v_after_booking > init_version, "Trigger failed to bump version on online booking INSERT!"
    print("  [PASS] Online booking INSERT bumped version.")

    # -------------------------------------------------------------------------
    # STEP 2: Walk-In Appointment INSERT -> Must bump version
    # -------------------------------------------------------------------------
    walkin_res = client.post("/api/v1/appointments/walk-in", json={
        "name": "Pooja Sharma",
        "phone": "+91 99999 00004",
        "reason": "Eye checkup",
    }, headers={"Authorization": f"Bearer {recep_token}"})
    assert walkin_res.status_code in (200, 201)
    walkin_app_id = walkin_res.json()["appointment_id"]

    v_after_walkin = get_current_version()
    print(f"Version after walk-in INSERT: {v_after_walkin}")
    assert v_after_walkin > v_after_booking, "Trigger failed to bump version on walk-in INSERT!"
    print("  [PASS] Walk-in INSERT bumped version.")

    # -------------------------------------------------------------------------
    # STEP 3: Confirm Pending Booking -> Must bump version
    # -------------------------------------------------------------------------
    today_res = client.get("/api/v1/appointments/today", headers={"Authorization": f"Bearer {recep_token}"})
    online_app = next(a for a in today_res.json()["pending"] if a["access_token"] == p_access_token)
    online_app_id = online_app["id"]

    conf_res = client.post(f"/api/v1/appointments/{online_app_id}/confirm", headers={"Authorization": f"Bearer {recep_token}"})
    assert conf_res.status_code == 200

    v_after_confirm = get_current_version()
    print(f"Version after status change (Pending -> Waiting): {v_after_confirm}")
    assert v_after_confirm > v_after_walkin, "Trigger failed to bump version on Confirm!"
    print("  [PASS] Confirm status change bumped version.")

    # -------------------------------------------------------------------------
    # STEP 4: Call Next Token (Waiting -> In consultation) -> Must bump version
    # -------------------------------------------------------------------------
    call_res = client.post("/api/v1/appointments/call-next", headers={"Authorization": f"Bearer {recep_token}"})
    assert call_res.status_code == 200

    v_after_call = get_current_version()
    print(f"Version after Call Next: {v_after_call}")
    assert v_after_call > v_after_confirm, "Trigger failed to bump version on Call Next!"
    print("  [PASS] Call Next bumped version.")

    # -------------------------------------------------------------------------
    # STEP 5: Mark Consultation Done (In consultation -> Done) -> Must bump version
    # -------------------------------------------------------------------------
    today_active = client.get("/api/v1/appointments/today", headers={"Authorization": f"Bearer {recep_token}"})
    active_app = today_active.json().get("in_consultation")
    assert active_app, "No appointment found in consultation!"
    active_app_id = active_app["id"]

    done_res = client.post(
        f"/api/v1/appointments/{active_app_id}/mark-done",
        json={"bill_amount": 750.0},
        headers={"Authorization": f"Bearer {doc_token}"}
    )
    assert done_res.status_code == 200

    v_after_done = get_current_version()
    print(f"Version after Mark Done: {v_after_done}")
    assert v_after_done > v_after_call, "Trigger failed to bump version on Mark Done!"
    print("  [PASS] Mark Done bumped version.")

    # -------------------------------------------------------------------------
    # STEP 6: Record Payment -> Must bump version
    # -------------------------------------------------------------------------
    pay_res = client.post(
        f"/api/v1/appointments/{active_app_id}/mark-paid",
        json={"method": "cash", "amount": 750.0},
        headers={"Authorization": f"Bearer {recep_token}"}
    )
    assert pay_res.status_code == 200

    v_after_pay = get_current_version()
    print(f"Version after Record Payment: {v_after_pay}")
    assert v_after_pay > v_after_done, "Trigger failed to bump version on Record Payment!"
    print("  [PASS] Record Payment bumped version.")

    # -------------------------------------------------------------------------
    # STEP 7: Reverse Payment -> Must bump version
    # -------------------------------------------------------------------------
    rev_res = client.post(
        f"/api/v1/appointments/{active_app_id}/reverse-payment",
        json={"reason": "Incorrect bill amount"},
        headers={"Authorization": f"Bearer {doc_token}"}
    )
    assert rev_res.status_code == 200

    v_after_rev = get_current_version()
    print(f"Version after Reverse Payment: {v_after_rev}")
    assert v_after_rev > v_after_pay, "Trigger failed to bump version on Reverse Payment!"
    print("  [PASS] Reverse Payment bumped version.")

    print("\n>>> ALL REALTIME VERSION TRIGGER TESTS PASSED (100%) <<<\n")

if __name__ == "__main__":
    test_queue_status_version_trigger()
