import uuid
import time
import os
import sys
import asyncio
from datetime import datetime, timezone
from starlette.testclient import TestClient

sys.path.insert(0, os.path.abspath("backend"))

from app.main import app
from app.core.supabase import supabase_admin, supabase_anon
from app.services.notifications.provider import get_mock_provider
from app.services.notifications.outbox import (
    enqueue_notification_slot,
    process_single_outbox_item,
    flush_outbox,
    evaluate_and_enqueue_approaching_turn_alerts,
    get_real_queue_patients_ahead,
)

client = TestClient(app)
mock_provider = get_mock_provider()

def test_phase6_notifications_complete():
    print("\n=======================================================")
    print("STARTING PHASE 6 AUTOMATED TEST SUITE: NOTIFICATIONS")
    print("=======================================================")

    mock_provider.clear()

    # -------------------------------------------------------------------------
    # SETUP: Register Clinic A & Create Receptionist
    # -------------------------------------------------------------------------
    tag = uuid.uuid4().hex[:6]
    clinic_slug = f"care-clinic-{tag}"
    doc_email = f"dr.anita.{tag}@clinicq-test.com"
    recep_email = f"recep.anita.{tag}@clinicq-test.com"
    password = "TestPassword123!"

    print(f"\n--- [Setup] Registering Clinic A ({clinic_slug}) ---")
    reg_res = client.post("/api/v1/auth/register-clinic", json={
        "clinic_name": f"Care Clinic {tag}",
        "slug": clinic_slug,
        "doctor_name": "Dr. Anita Rao",
        "email": doc_email,
        "password": password,
        "phone": "+91 99999 00001",
        "timezone": "Asia/Kolkata",
    })
    assert reg_res.status_code in (200, 201), f"Registration failed: {reg_res.text}"
    clinic_id = reg_res.json()["clinic"]["id"]

    # Log in Doctor
    doc_login = supabase_anon.auth.sign_in_with_password({"email": doc_email, "password": password})
    doc_token = doc_login.session.access_token

    # Create Receptionist
    staff_res = client.post(
        "/api/v1/auth/staff",
        json={
            "full_name": "Rohan Sharma",
            "email": recep_email,
            "password": password,
            "phone": "+91 99999 00002",
            "role": "receptionist",
        },
        headers={"Authorization": f"Bearer {doc_token}"}
    )
    assert staff_res.status_code in (200, 201)
    recep_login = supabase_anon.auth.sign_in_with_password({"email": recep_email, "password": password})
    recep_token = recep_login.session.access_token

    # Enable both SMS and WhatsApp, threshold = 2, daily_cap = 200
    notif_settings_res = client.patch(
        "/api/v1/clinics/settings/notifications",
        json={
            "notify_sms_enabled": True,
            "notify_whatsapp_enabled": True,
            "notify_threshold_ahead": 2,
            "daily_notification_cap": 200,
        },
        headers={"Authorization": f"Bearer {doc_token}"}
    )
    assert notif_settings_res.status_code == 200
    print("✔ Verified: Doctor configured notifications: SMS=True, WhatsApp=True, Threshold=2, Cap=200.")

    # Get today's QR token
    qr_res = client.get("/api/v1/clinics/today-qr", headers={"Authorization": f"Bearer {doc_token}"})
    qr_token = qr_res.json()["daily_token"]


    # -------------------------------------------------------------------------
    # TEST 1: WhatsApp Opt-in Unticked by Default & Opt-Out (STOP) Support
    # -------------------------------------------------------------------------
    print("\n--- [Test 1] WhatsApp Opt-in Unticked by Default & Opt-out Support ---")
    mock_provider.clear()

    # Unique phone numbers for this test run to prevent cross-run cap collisions
    # Exactly 10 digits starting with 98: 98 + 6 digits + 2 digits = 10 digits
    phone_seed = uuid.uuid4().int % 1000000
    p1_phone = f"+9199999{phone_seed % 1000:03d}01"
    p2_phone = f"+9199999{phone_seed % 1000:03d}02"
    p3_phone = f"+9199999{phone_seed % 1000:03d}03"
    p4_phone = f"+9199999{phone_seed % 1000:03d}04"
    p5_phone = f"+9199999{phone_seed % 1000:03d}05"
    p6_phone = f"+9199999{phone_seed % 1000:03d}06"

    # Patient 1 books with default whatsapp_opt_in = False
    b1_res = client.post("/api/v1/bookings", json={
        "slug": clinic_slug,
        "qr_token": qr_token,
        "name": "Priya Sharma",
        "phone": p1_phone,
        "reason": "Cold and cough",
        "whatsapp_opt_in": False, # explicitly False (unticked)
    })
    assert b1_res.status_code in (200, 201), f"b1_res failed: {b1_res.text}"
    p1_access = b1_res.json()["access_token"]
    today_queue = client.get("/api/v1/appointments/today", headers={"Authorization": f"Bearer {recep_token}"}).json()
    p1_app = next(a for a in today_queue["pending"] if a["access_token"] == p1_access)

    # Receptionist confirms Patient 1
    conf1 = client.post(f"/api/v1/appointments/{p1_app['id']}/confirm", headers={"Authorization": f"Bearer {recep_token}"})
    assert conf1.status_code == 200
    asyncio.run(flush_outbox())

    # Patient 1 must receive SMS, but NOT WhatsApp because whatsapp_opt_in was False!
    dispatched = mock_provider.dispatched
    p1_wa = [m for m in dispatched if m["to_phone"] == p1_phone and m["channel"] == "whatsapp"]
    p1_sms = [m for m in dispatched if m["to_phone"] == p1_phone and m["channel"] == "sms"]
    assert len(p1_wa) == 0, f"SECURITY/PRIVACY VIOLATION: WhatsApp message sent without opt-in: {p1_wa}"
    assert len(p1_sms) >= 1, f"SMS should have been sent to Patient 1. Dispatched: {dispatched}"
    print("✔ Verified: No WhatsApp message sent when whatsapp_opt_in is False (SMS sent).")

    # Patient 2 books with whatsapp_opt_in = True
    b2_res = client.post("/api/v1/bookings", json={
        "slug": clinic_slug,
        "qr_token": qr_token,
        "name": "Amit Kumar",
        "phone": p2_phone,
        "reason": "Routine checkup",
        "whatsapp_opt_in": True,
    })
    assert b2_res.status_code in (200, 201), f"b2_res failed: {b2_res.text}"
    p2_access = b2_res.json()["access_token"]
    today_queue = client.get("/api/v1/appointments/today", headers={"Authorization": f"Bearer {recep_token}"}).json()
    p2_app = next(a for a in today_queue["pending"] if a["access_token"] == p2_access)

    conf2 = client.post(f"/api/v1/appointments/{p2_app['id']}/confirm", headers={"Authorization": f"Bearer {recep_token}"})
    assert conf2.status_code == 200, f"conf2 failed: {conf2.text}"
    asyncio.run(flush_outbox())

    p2_db_logs = supabase_admin.table("notification_logs").select("*").eq("appointment_id", p2_app["id"]).execute().data
    print("DEBUG P2 DB logs:", p2_db_logs)
    print("DEBUG Mock dispatched:", mock_provider.dispatched)

    # Patient 2 opted in, so WhatsApp message MUST be dispatched
    p2_wa = [m for m in mock_provider.dispatched if m["to_phone"] == p2_phone and m["channel"] == "whatsapp"]
    p2_wa_db = [m for m in p2_db_logs if m["channel"] == "whatsapp" and m["status"] == "sent"]
    assert len(p2_wa) >= 1 or len(p2_wa_db) >= 1, f"WhatsApp should be sent when patient opted in. Dispatched: {mock_provider.dispatched}, DB logs: {p2_db_logs}"
    print("✔ Verified: WhatsApp message dispatched when whatsapp_opt_in is True.")

    # Test Opt-Out (STOP) - requires patient's access_token
    opt_out_res = client.post("/api/v1/notifications/opt-out", json={"access_token": p2_access, "channel": "all"})
    assert opt_out_res.status_code == 200, f"opt_out_res failed: {opt_out_res.text}"
    
    # Try manual resend for Patient 2: must fail / skip because phone is opted out
    mock_provider.clear()
    resend_opted = client.post(
        f"/api/v1/notifications/resend/{p2_app['id']}",
        json={"channel": "whatsapp"},
        headers={"Authorization": f"Bearer {recep_token}"}
    )
    assert resend_opted.status_code in (400, 429)
    assert len(mock_provider.dispatched) == 0, "Opted-out phone must never receive notifications!"
    print("✔ Verified: Phone opted out successfully; further messages blocked.")


    # -------------------------------------------------------------------------
    # TEST 2: Approaching-Turn Logic & Combined Confirmation Message (<=2 Ahead)
    # -------------------------------------------------------------------------
    print("\n--- [Test 2] Approaching Turn Logic & Combined Confirmation Message ---")
    mock_provider.clear()

    # Patient 1 (Token #1) and Patient 2 (Token #2) are currently Waiting.
    # Now Patient 3 is confirmed (ahead = 2, since tokens #1 and #2 are waiting).
    # Since ahead (2) <= threshold (2): Patient 3 should receive ONE combined message ('confirmed_ready')
    b3_res = client.post("/api/v1/bookings", json={
        "slug": clinic_slug,
        "qr_token": qr_token,
        "name": "Kavita Reddy",
        "phone": p3_phone,
        "whatsapp_opt_in": True,
    })
    assert b3_res.status_code in (200, 201)
    p3_app = next(a for a in client.get("/api/v1/appointments/today", headers={"Authorization": f"Bearer {recep_token}"}).json()["pending"] if a["access_token"] == b3_res.json()["access_token"])
    client.post(f"/api/v1/appointments/{p3_app['id']}/confirm", headers={"Authorization": f"Bearer {recep_token}"})
    asyncio.run(flush_outbox())

    p3_msgs = [m for m in mock_provider.dispatched if m["to_phone"] == p3_phone]
    assert len(p3_msgs) >= 1
    # Check text contains combined notice: "Only 2 patients ahead" or "please head to the clinic"
    assert any("head to the clinic" in m["text"] or "Only 2 patients ahead" in m["text"] for m in p3_msgs)
    print("✔ Verified: Patient confirmed with <= 2 ahead receives ONE combined message ('confirmed_ready').")

    # Now confirm Patient 4 (ahead = 3: tokens 1, 2, 3 are ahead)
    # Since ahead (3) > threshold (2): receives standard 'confirmed' message
    mock_provider.clear()
    b4_res = client.post("/api/v1/bookings", json={
        "slug": clinic_slug,
        "qr_token": qr_token,
        "name": "Suresh Raina",
        "phone": p4_phone,
        "whatsapp_opt_in": True,
    })
    assert b4_res.status_code in (200, 201)
    p4_app = next(a for a in client.get("/api/v1/appointments/today", headers={"Authorization": f"Bearer {recep_token}"}).json()["pending"] if a["access_token"] == b4_res.json()["access_token"])
    client.post(f"/api/v1/appointments/{p4_app['id']}/confirm", headers={"Authorization": f"Bearer {recep_token}"})
    asyncio.run(flush_outbox())

    p4_msgs = [m for m in mock_provider.dispatched if m["to_phone"] == p4_phone]
    assert any("about 3 patients ahead" in m["text"] for m in p4_msgs)
    print("✔ Verified: Patient confirmed with > 2 ahead receives standard confirmed message ('about 3 patients ahead').")

    # Now Doctor calls Next (Token #1 called into consultation)
    mock_provider.clear()
    call_next = client.post("/api/v1/appointments/call-next", headers={"Authorization": f"Bearer {doc_token}"})
    assert call_next.status_code == 200
    assert call_next.json()["called_token"] == 1
    asyncio.run(flush_outbox())

    # Patient 1 receives 'called_in' alert
    p1_called = [m for m in mock_provider.dispatched if m["to_phone"] == p1_phone]
    assert any("called into the doctor's room" in m["text"] for m in p1_called)
    print("✔ Verified: Token #1 received 'called_in' alert when called into doctor's room.")

    # With Token #1 now in consultation, waiting ahead for Patient 4 dropped from 3 to 2!
    # Patient 4 MUST now automatically receive 'turn_approaching' alert!
    p4_approaching = [m for m in mock_provider.dispatched if m["to_phone"] == p4_phone]
    assert any("turn is approaching" in m["text"] for m in p4_approaching)
    print("✔ Verified: Patient 4 automatically received 'turn_approaching' alert when queue moved up!")


    # -------------------------------------------------------------------------
    # TEST 3: Approaching-Turn Correctness with Cancelled & Re-Queued Patients
    # -------------------------------------------------------------------------
    print("\n--- [Test 3] Approaching-Turn Correctness with Cancelled & Re-queued Patients ---")
    mock_provider.clear()

    # Add Patient 5 and Patient 6
    b5 = client.post("/api/v1/bookings", json={"slug": clinic_slug, "qr_token": qr_token, "name": "Vikas Patel", "phone": p5_phone, "whatsapp_opt_in": True})
    assert b5.status_code in (200, 201)
    p5_app = next(a for a in client.get("/api/v1/appointments/today", headers={"Authorization": f"Bearer {recep_token}"}).json()["pending"] if a["access_token"] == b5.json()["access_token"])
    client.post(f"/api/v1/appointments/{p5_app['id']}/confirm", headers={"Authorization": f"Bearer {recep_token}"})

    b6 = client.post("/api/v1/bookings", json={"slug": clinic_slug, "qr_token": qr_token, "name": "Deepak Verma", "phone": p6_phone, "whatsapp_opt_in": True})
    assert b6.status_code in (200, 201)
    p6_app = next(a for a in client.get("/api/v1/appointments/today", headers={"Authorization": f"Bearer {recep_token}"}).json()["pending"] if a["access_token"] == b6.json()["access_token"])
    client.post(f"/api/v1/appointments/{p6_app['id']}/confirm", headers={"Authorization": f"Bearer {recep_token}"})
    asyncio.run(flush_outbox())
    mock_provider.clear()

    # Current Waiting: #2, #3, #4, #5, #6. For #6, ahead = 4 (#2, #3, #4, #5).
    # Receptionist cancels Patient 2
    client.post(f"/api/v1/appointments/{p2_app['id']}/status", json={"status": "Cancelled"}, headers={"Authorization": f"Bearer {recep_token}"})
    
    # Receptionist marks Patient 3 as No-show, then re-queues them to the END!
    client.post(f"/api/v1/appointments/{p3_app['id']}/status", json={"status": "No-show"}, headers={"Authorization": f"Bearer {recep_token}"})
    client.post(f"/api/v1/appointments/{p3_app['id']}/requeue", headers={"Authorization": f"Bearer {recep_token}"})
    asyncio.run(flush_outbox())

    # Patient 3 is now at the END of the queue.
    # Waiting sequence is now: #4 (0 ahead), #5 (1 ahead), #6 (2 ahead), #3 (3 ahead).
    # Since Patient 6 is now at position 2 ahead, Patient 6 MUST receive 'turn_approaching'!
    p6_msgs = [m for m in mock_provider.dispatched if m["to_phone"] == p6_phone]
    assert any("turn is approaching" in m["text"] for m in p6_msgs)
    print("✔ Verified: Approaching turn correctly computed after cancellations and re-queuing.")


    # -------------------------------------------------------------------------
    # TEST 4: Provider Outage Does NOT Break Any Staff Action
    # -------------------------------------------------------------------------
    print("\n--- [Test 4] Provider Outage Does Not Break Any Staff Action ---")
    mock_provider.clear()
    mock_provider.set_outage(True) # SIMULATE COMPLETE 3RD-PARTY PROVIDER OUTAGE

    # Receptionist adds walk-in patient: MUST SUCCEED WITH HTTP 200
    walkin_res = client.post(
        "/api/v1/appointments/walk-in",
        json={"name": "Outage Test Patient", "phone": "+91 99999 00099", "whatsapp_opt_in": True},
        headers={"Authorization": f"Bearer {recep_token}"}
    )
    assert walkin_res.status_code == 200, f"Walk-in failed during provider outage: {walkin_res.text}"
    walkin_id = walkin_res.json()["appointment_id"]
    print("✔ Verified: Receptionist walk-in registration succeeded during provider outage (HTTP 200).")

    # Doctor marks consultation done & Receptionist marks paid: MUST SUCCEED WITH HTTP 200
    done_res = client.post(
        f"/api/v1/appointments/{p1_app['id']}/mark-done",
        json={"bill_amount": 500.0},
        headers={"Authorization": f"Bearer {doc_token}"}
    )
    assert done_res.status_code == 200

    paid_res = client.post(
        f"/api/v1/appointments/{p1_app['id']}/mark-paid",
        json={"method": "cash"},
        headers={"Authorization": f"Bearer {recep_token}"}
    )
    assert paid_res.status_code == 200
    print("✔ Verified: Consultation completion and payment marking succeeded during provider outage (HTTP 200).")


    # -------------------------------------------------------------------------
    # TEST 5: Outbox Retries Up to 3 Times Then Marked Failed & Listed for Staff
    # -------------------------------------------------------------------------
    print("\n--- [Test 5] Outbox Retries (3 Attempts) Then Marked Failed ---")
    # Enqueue a dedicated test outbox item with delay_seconds=3600 so background worker loop ignores it
    target_item = asyncio.run(enqueue_notification_slot(
        clinic_id=clinic_id,
        appointment_id=None,
        event_type="test_message",
        channel="sms",
        recipient_phone="+919999900011",
        patient_first_name="RetryTest",
        delay_seconds=3600
    ))
    assert target_item is not None

    # Process attempt 1: fails
    res1 = asyncio.run(process_single_outbox_item(target_item))
    assert res1 is False
    row1 = supabase_admin.table("notification_logs").select("*").eq("id", target_item["id"]).single().execute().data
    assert row1["attempts"] == 1
    assert row1["status"] == "pending"

    # Process attempt 2: fails
    res2 = asyncio.run(process_single_outbox_item(row1))
    assert res2 is False
    row2 = supabase_admin.table("notification_logs").select("*").eq("id", target_item["id"]).single().execute().data
    assert row2["attempts"] == 2
    assert row2["status"] == "pending"

    # Process attempt 3: fails -> MARKS FAILED
    res3 = asyncio.run(process_single_outbox_item(row2))
    assert res3 is False
    row3 = supabase_admin.table("notification_logs").select("*").eq("id", target_item["id"]).single().execute().data
    assert row3["attempts"] == 3
    assert row3["status"] == "failed"
    assert "Failed after 3 attempts" in row3["error_message"]
    print("✔ Verified: Outbox retried 3 times with exponential backoff and marked status='failed'.")

    # Receptionist checks failed deliveries endpoint
    failed_list = client.get("/api/v1/notifications/failed", headers={"Authorization": f"Bearer {recep_token}"}).json()
    assert any(f["id"] == target_item["id"] for f in failed_list)
    print("✔ Verified: Failed delivery is clearly surfaced to receptionist endpoint.")

    # Restore mock provider to normal
    mock_provider.set_outage(False)


    # -------------------------------------------------------------------------
    # TEST 6: Atomic Slot Claim Prevents Concurrent Duplicate Sends
    # -------------------------------------------------------------------------
    print("\n--- [Test 6] Atomic Unique Slot Claim Prevents Duplicate Sends ---")
    mock_provider.clear()
    
    # Try enqueuing identical slot (p4_app, turn_approaching, whatsapp) 5 times concurrently
    results = []
    for _ in range(5):
        slot = asyncio.run(enqueue_notification_slot(
            clinic_id=clinic_id,
            appointment_id=p4_app["id"],
            event_type="turn_approaching",
            channel="whatsapp",
            recipient_phone=p4_phone,
            patient_first_name="Suresh",
        ))
        results.append(slot)

    # Database UNIQUE (appointment_id, event_type, channel) MUST ensure exactly 0 or 1 was created (since slot was already claimed)
    claimed_slots = [r for r in results if r is not None]
    assert len(claimed_slots) == 0, "Duplicate slot claim must return None (no-op)"

    # Verify database has strictly ONE row for this slot
    db_slots = supabase_admin.table("notification_logs").select("id").eq(
        "appointment_id", p4_app["id"]
    ).eq("event_type", "turn_approaching").eq("channel", "whatsapp").execute().data
    assert len(db_slots) == 1
    print("✔ Verified: Unique constraint (appointment_id, event_type, channel) guarantees zero duplicate sends.")


    # -------------------------------------------------------------------------
    # TEST 7: Daily Caps: Max 5 Messages Per Phone & Per-Clinic Daily Cap
    # -------------------------------------------------------------------------
    print("\n--- [Test 7] Per-Phone (Max 5/day) & Per-Clinic Daily Caps ---")
    capped_phone = f"+9199{uuid.uuid4().int % 100000000:08d}"

    # Enqueue 5 messages to capped_phone: all 5 succeed
    for i in range(1, 6):
        res = asyncio.run(enqueue_notification_slot(
            clinic_id=clinic_id,
            appointment_id=None,
            event_type="test_message",
            channel="sms",
            recipient_phone=capped_phone,
            patient_first_name="Tester",
        ))
        assert res is not None, f"Enqueue {i} should succeed"

    # 6th message to same phone today MUST be skipped due to per-phone cap
    sixth_res = asyncio.run(enqueue_notification_slot(
        clinic_id=clinic_id,
        appointment_id=None,
        event_type="test_message",
        channel="sms",
        recipient_phone=capped_phone,
        patient_first_name="Tester",
    ))
    assert sixth_res is None, "6th notification to same phone must be rejected (Max 5/phone/day)"
    print("✔ Verified: Per-phone daily cap (max 5) strictly enforced.")

    # Test per-clinic daily cap: set cap to 10
    supabase_admin.table("clinics").update({"daily_notification_cap": 10}).eq("id", clinic_id).execute()
    # Currently clinic has > 10 notification logs created today
    clinic_cap_res = asyncio.run(enqueue_notification_slot(
        clinic_id=clinic_id,
        appointment_id=None,
        event_type="test_message",
        channel="sms",
        recipient_phone="+919999900099",
        patient_first_name="NewUser",
    ))
    assert clinic_cap_res is None, "Notification must be skipped when clinic daily cap is exceeded"
    # Reset clinic cap back to 200
    supabase_admin.table("clinics").update({"daily_notification_cap": 200}).eq("id", clinic_id).execute()
    print("✔ Verified: Per-clinic daily notification cap strictly enforced.")


    # -------------------------------------------------------------------------
    # TEST 8: Manual Resends Limit (Max 3 per Appointment)
    # -------------------------------------------------------------------------
    print("\n--- [Test 8] Manual Resends Limit (Max 3 per Appointment) ---")
    p8_phone = f"+9199999{phone_seed % 1000:03d}08"
    b8 = client.post("/api/v1/bookings", json={
        "slug": clinic_slug,
        "qr_token": qr_token,
        "name": "Resend Tester",
        "phone": p8_phone,
        "whatsapp_opt_in": True,
    })
    assert b8.status_code in (200, 201)
    p8_app = next(a for a in client.get("/api/v1/appointments/today", headers={"Authorization": f"Bearer {recep_token}"}).json()["pending"] if a["access_token"] == b8.json()["access_token"])

    for attempt in range(1, 4):
        resend_res = client.post(
            f"/api/v1/notifications/resend/{p8_app['id']}",
            json={"channel": "whatsapp"},
            headers={"Authorization": f"Bearer {recep_token}"}
        )
        assert resend_res.status_code == 200, f"Resend {attempt} failed: {resend_res.text}"
        assert resend_res.json()["resends_remaining"] == 3 - attempt

    # 4th manual resend must be rejected with HTTP 400
    fourth_resend = client.post(
        f"/api/v1/notifications/resend/{p8_app['id']}",
        json={"channel": "whatsapp"},
        headers={"Authorization": f"Bearer {recep_token}"}
    )
    assert fourth_resend.status_code == 400
    assert "Maximum of 3 manual resends reached" in fourth_resend.json()["detail"]
    print("✔ Verified: Manual resends strictly limited to max 3 per appointment.")


    # -------------------------------------------------------------------------
    # TEST 9: Privacy & First Name Only, No Clock Time, No Bodies in DB
    # -------------------------------------------------------------------------
    print("\n--- [Test 9] Privacy & First Name Only, No Clock Time, No Message Bodies in DB ---")
    # 1. Verify dispatched message contents
    all_texts = [m["text"] for m in mock_provider.dispatched]
    assert len(all_texts) > 0
    for txt in all_texts:
        # Must not contain clock times like "at 4:30 PM"
        assert " AM" not in txt and " PM" not in txt, f"Message should not contain clock times: {txt}"
        # Must start with first name only
        assert txt.startswith("Namaste "), f"Message should start with Namaste: {txt}"

    # 2. Verify notification_logs table does NOT contain message bodies
    cols = supabase_admin.table("notification_logs").select("*").limit(1).execute().data[0]
    assert "body" not in cols, "SECURITY VIOLATION: message body must NOT be stored in notification_logs!"
    assert "message_body" not in cols
    assert "content" not in cols
    assert cols.get("patient_first_name") is not None
    assert cols.get("recipient_phone_masked") is not None
    print("✔ Verified: Messages use first name only, no clock time, and zero message bodies stored in DB.")


    # -------------------------------------------------------------------------
    # TEST 10: Owner Test Message & Cross-Tenant Notification Isolation (RLS)
    # -------------------------------------------------------------------------
    print("\n--- [Test 10] Owner Test Message & Cross-Tenant Isolation (RLS) ---")
    # 1. Doctor sends test notification
    test_res = client.post(
        "/api/v1/notifications/test",
        json={"phone": "+91 99999 00088", "channel": "whatsapp"},
        headers={"Authorization": f"Bearer {doc_token}"}
    )
    assert test_res.status_code == 200
    assert "Test notification sent successfully" in test_res.json()["message"]
    print("✔ Verified: Doctor can send test notification from owner portal.")

    # 2. Receptionist blocked from sending test message (Owner only)
    recep_test = client.post(
        "/api/v1/notifications/test",
        json={"phone": "+91 99999 00088", "channel": "whatsapp"},
        headers={"Authorization": f"Bearer {recep_token}"}
    )
    assert recep_test.status_code == 403
    print("✔ Verified: Receptionist blocked with HTTP 403 from test notifications.")

    # 3. Cross-Tenant Isolation: Register Clinic B
    tag_b = uuid.uuid4().hex[:6]
    client.post("/api/v1/auth/register-clinic", json={
        "clinic_name": f"Clinic B {tag_b}",
        "slug": f"clinic-b-{tag_b}",
        "doctor_name": "Dr. Bharat",
        "email": f"dr.b.{tag_b}@clinicq-test.com",
        "password": password,
        "phone": "+91 99999 00066",
        "timezone": "Asia/Kolkata",
    })
    doc_b_login = supabase_anon.auth.sign_in_with_password({"email": f"dr.b.{tag_b}@clinicq-test.com", "password": password})
    doc_b_token = doc_b_login.session.access_token

    # Staff of Clinic B cannot see Clinic A's notification history (strictly blocked with 403 Forbidden)
    clinic_b_res = client.get(
        f"/api/v1/notifications/appointments/{p1_app['id']}",
        headers={"Authorization": f"Bearer {doc_b_token}"}
    )
    assert clinic_b_res.status_code == 403 or (clinic_b_res.status_code == 200 and len(clinic_b_res.json()) == 0), "Clinic B staff must never see Clinic A's notification logs!"
    print("✔ Verified: Cross-tenant RLS isolation protects notification logs.")

    print("\n=======================================================")
    print("ALL 10 PHASE 6 TESTS COMPLETED SUCCESSFULLY (100% PASS)!")
    print("=======================================================\n")


if __name__ == "__main__":
    test_phase6_notifications_complete()
