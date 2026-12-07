import os
import sys
import uuid
from concurrent.futures import ThreadPoolExecutor
from starlette.testclient import TestClient

sys.path.insert(0, os.path.abspath("backend"))

from app.main import app
from app.core.supabase import supabase_admin, supabase_anon
from app.core.qr_security import generate_daily_qr_token, get_clinic_today_date

client = TestClient(app)

def test_phase3_complete():
    print("\n=======================================================")
    print("STARTING PHASE 3 AUTOMATED TEST SUITE")
    print("=======================================================\n")

    # --- Setup Clinic A (Doctor A + Receptionist A) ---
    uid_a = uuid.uuid4().hex[:6]
    clinic_a_slug = f"city-health-{uid_a}"
    doctor_a_email = f"dr.city.{uid_a}@clinicq.com"
    receptionist_a_email = f"recep.city.{uid_a}@clinicq.com"
    password = "TestPassword123!"

    print(f"--- [Setup] Registering Clinic A ({clinic_a_slug}) ---")
    reg_a = client.post("/api/v1/auth/register-clinic", json={
        "clinic_name": "City Health Hospital",
        "slug": clinic_a_slug,
        "doctor_name": "Dr. Dev Anand",
        "email": doctor_a_email,
        "password": password,
        "phone": "+91 99999 00001",
        "address": "505 Linking Road, Mumbai",
        "timezone": "Asia/Kolkata",
    })
    assert reg_a.status_code == 201
    clinic_a_id = reg_a.json()["clinic"]["id"]

    # Login Doctor A
    login_doc_a = supabase_anon.auth.sign_in_with_password({
        "email": doctor_a_email,
        "password": password
    })
    doc_a_token = login_doc_a.session.access_token

    # Add Receptionist A
    staff_a = client.post("/api/v1/auth/staff", json={
        "full_name": "Simran Receptionist",
        "email": receptionist_a_email,
        "password": password,
        "role": "receptionist",
    }, headers={"Authorization": f"Bearer {doc_a_token}"})
    assert staff_a.status_code == 201

    # Login Receptionist A
    login_recep_a = supabase_anon.auth.sign_in_with_password({
        "email": receptionist_a_email,
        "password": password
    })
    recep_a_token = login_recep_a.session.access_token

    # --- Setup Clinic B (Doctor B) for cross-tenant checks ---
    uid_b = uuid.uuid4().hex[:6]
    clinic_b_slug = f"metro-health-{uid_b}"
    doctor_b_email = f"dr.metro.{uid_b}@clinicq.com"
    reg_b = client.post("/api/v1/auth/register-clinic", json={
        "clinic_name": "Metro Clinic",
        "slug": clinic_b_slug,
        "doctor_name": "Dr. Madhuri Dixit",
        "email": doctor_b_email,
        "password": password,
        "timezone": "Asia/Kolkata",
    })
    assert reg_b.status_code == 201
    clinic_b_id = reg_b.json()["clinic"]["id"]

    login_doc_b = supabase_anon.auth.sign_in_with_password({
        "email": doctor_b_email,
        "password": password
    })
    doc_b_token = login_doc_b.session.access_token

    # Get Clinic A's QR token
    qr_res = client.get("/api/v1/clinics/today-qr", headers={"Authorization": f"Bearer {doc_a_token}"})
    qr_token_a = qr_res.json()["daily_token"]

    print("\n--- [Test 1] Confirm Creates Sequential Tokens (1, 2, 3) Straight to Waiting ---")
    # Create 3 bookings for Clinic A
    booking_ids = []
    for i in range(1, 4):
        b_res = client.post("/api/v1/bookings", json={
            "slug": clinic_a_slug,
            "qr_token": qr_token_a,
            "name": f"Patient {i}",
            "phone": f"987654321{i}",
            "reason": f"Symptom {i}"
        })
        assert b_res.status_code == 201
        # Retrieve appointment ID from access_token
        acc_tok = b_res.json()["access_token"]
        row = supabase_admin.table("appointments").select("id").eq("access_token", acc_tok).single().execute()
        booking_ids.append(row.data["id"])

    # Confirm all 3 in order
    tokens_issued = []
    for idx, app_id in enumerate(booking_ids):
        conf_res = client.post(
            f"/api/v1/appointments/{app_id}/confirm",
            headers={"Authorization": f"Bearer {recep_a_token}"}
        )
        assert conf_res.status_code == 200, f"Confirm failed: {conf_res.text}"
        tok_num = conf_res.json()["token_number"]
        tokens_issued.append(tok_num)
        print(f"Appointment {idx+1} confirmed! Token: #{tok_num}, Status: {conf_res.json()['status']}")
        assert conf_res.json()["status"] == "Waiting", "Confirm must move status straight to Waiting"

    assert tokens_issued == [1, 2, 3], f"Expected sequential tokens [1, 2, 3], got {tokens_issued}"
    print("PASS: Sequential daily tokens 1, 2, 3 verified.")

    print("\n--- [Test 2] Truly Concurrent Double-Confirm Idempotency Test ---")
    # Create a 4th booking
    b4_res = client.post("/api/v1/bookings", json={
        "slug": clinic_a_slug,
        "qr_token": qr_token_a,
        "name": "Concurrent Patient",
        "phone": "9999900019",
        "reason": "Concurrency test"
    })
    b4_acc = b4_res.json()["access_token"]
    app4_id = supabase_admin.table("appointments").select("id").eq("access_token", b4_acc).single().execute().data["id"]

    # Execute simultaneous confirms on separate threads
    def call_confirm():
        c = TestClient(app)
        return c.post(
            f"/api/v1/appointments/{app4_id}/confirm",
            headers={"Authorization": f"Bearer {recep_a_token}"}
        )

    with ThreadPoolExecutor(max_workers=2) as executor:
        f1 = executor.submit(call_confirm)
        f2 = executor.submit(call_confirm)
        res1 = f1.result()
        res2 = f2.result()

    assert res1.status_code == 200
    assert res2.status_code == 200
    token1 = res1.json()["token_number"]
    token2 = res2.json()["token_number"]
    print(f"Concurrent responses: Thread 1 => Token #{token1}, Thread 2 => Token #{token2}")
    assert token1 == token2 == 4, f"Double confirm produced mismatched tokens! {token1} vs {token2}"

    # Verify only ONE token row exists for appointment 4 in database
    token_rows = supabase_admin.table("tokens").select("*").eq("appointment_id", app4_id).execute()
    assert len(token_rows.data) == 1, f"Expected exactly 1 token record, found {len(token_rows.data)}"
    print("PASS: Truly concurrent confirms produced exactly one token (#4) with zero duplicates.")

    print("\n--- [Test 3] Invalid State Transitions are Rejected ---")
    # Create new Pending booking
    pending_app_res = client.post("/api/v1/bookings", json={
        "slug": clinic_a_slug,
        "qr_token": qr_token_a,
        "name": "Invalid Transition Patient",
        "phone": "9999900029",
    })
    pending_id = supabase_admin.table("appointments").select("id").eq("access_token", pending_app_res.json()["access_token"]).single().execute().data["id"]

    # Attempt Pending -> Done directly (must be rejected)
    inv_done = client.post(
        f"/api/v1/appointments/{pending_id}/mark-done",
        json={"bill_amount": 500.0},
        headers={"Authorization": f"Bearer {doc_a_token}"}
    )
    assert inv_done.status_code == 400, f"Expected 400 Bad Request for Pending -> Done, got {inv_done.status_code}"
    print(f"PASS: Direct Pending -> Done rejected: {inv_done.json()['detail']}")

    # Attempt updating status to invalid state
    inv_status = client.post(
        f"/api/v1/appointments/{pending_id}/status",
        json={"status": "No-show"},
        headers={"Authorization": f"Bearer {recep_a_token}"}
    )
    assert inv_status.status_code == 400
    print("PASS: Pending -> No-show directly rejected.")

    print("\n--- [Test 4] Call Next Advances Queue & Refuses to Skip Active Patient ---")
    # Call Next: should take Token #1 and move to 'In consultation'
    call_1 = client.post("/api/v1/appointments/call-next", headers={"Authorization": f"Bearer {recep_a_token}"})
    assert call_1.status_code == 200
    assert call_1.json()["called_token"] == 1
    print("PASS: Call Next called Token #1 into consultation.")

    # Call Next AGAIN while Token #1 is still in consultation: MUST BE REFUSED!
    call_blocked = client.post("/api/v1/appointments/call-next", headers={"Authorization": f"Bearer {doc_a_token}"})
    assert call_blocked.status_code == 400, f"Expected 400 for skipping active patient, got {call_blocked.status_code}"
    print(f"PASS: Call next refused to skip active patient: {call_blocked.json()['detail']}")

    print("\n--- [Test 5] Receptionist Cannot Mark Done (Doctor Only) & Bill Amount Editing ---")
    # Appointment for Token #1
    app1_id = booking_ids[0]

    # Receptionist attempts to mark done -> 403 Forbidden
    recep_done = client.post(
        f"/api/v1/appointments/{app1_id}/mark-done",
        json={"bill_amount": 500.0},
        headers={"Authorization": f"Bearer {recep_a_token}"}
    )
    assert recep_done.status_code == 403, f"Expected 403 Forbidden for receptionist mark-done, got {recep_done.status_code}"
    print("PASS: Receptionist blocked from marking Done with HTTP 403.")

    # Doctor marks done with bill amount ₹750.00
    doc_done = client.post(
        f"/api/v1/appointments/{app1_id}/mark-done",
        json={"bill_amount": 750.0},
        headers={"Authorization": f"Bearer {doc_a_token}"}
    )
    assert doc_done.status_code == 200
    assert doc_done.json()["status"] == "Done"
    print("PASS: Doctor marked Token #1 Done with bill ₹750.00.")

    # Doctor edits bill amount to ₹800.00
    edit_bill = client.patch(
        f"/api/v1/appointments/{app1_id}/bill-amount",
        json={"bill_amount": 800.0},
        headers={"Authorization": f"Bearer {doc_a_token}"}
    )
    assert edit_bill.status_code == 200
    assert edit_bill.json()["bill_amount"] == 800.0
    print("PASS: Doctor edited bill amount to ₹800.00 successfully.")

    print("\n--- [Test 6] Re-queued No-Show Goes to the END of the Line ---")
    # Mark Token #2 as No-show
    app2_id = booking_ids[1]
    noshow_res = client.post(
        f"/api/v1/appointments/{app2_id}/status",
        json={"status": "No-show"},
        headers={"Authorization": f"Bearer {recep_a_token}"}
    )
    assert noshow_res.status_code == 200

    # Re-queue Token #2: should go to the END of the line (after Token #3 and Token #4)
    requeue_res = client.post(
        f"/api/v1/appointments/{app2_id}/requeue",
        headers={"Authorization": f"Bearer {recep_a_token}"}
    )
    assert requeue_res.status_code == 200
    print(f"Re-queued: {requeue_res.json()['message']}")

    # Now call next: consultation room is empty. Next waiting should be Token #3 (NOT the re-queued Token #2)!
    call_next_3 = client.post("/api/v1/appointments/call-next", headers={"Authorization": f"Bearer {recep_a_token}"})
    assert call_next_3.status_code == 200
    assert call_next_3.json()["called_token"] == 3, f"Expected Token #3 to be called before re-queued token, got Token #{call_next_3.json()['called_token']}"
    print("PASS: Token #3 called next; re-queued Token #2 waited behind it.")

    # Doctor marks Token #3 Done
    app3_id = booking_ids[2]
    client.post(f"/api/v1/appointments/{app3_id}/mark-done", json={"bill_amount": 600.0}, headers={"Authorization": f"Bearer {doc_a_token}"})

    # Next call: should be Token #4
    call_next_4 = client.post("/api/v1/appointments/call-next", headers={"Authorization": f"Bearer {recep_a_token}"})
    assert call_next_4.status_code == 200
    assert call_next_4.json()["called_token"] == 4
    print("PASS: Token #4 called next.")

    # Doctor marks Token #4 Done
    client.post(f"/api/v1/appointments/{app4_id}/mark-done", json={"bill_amount": 600.0}, headers={"Authorization": f"Bearer {doc_a_token}"})

    # Finally, call next: should be the re-queued Token #2 at the end of the line!
    call_requeued = client.post("/api/v1/appointments/call-next", headers={"Authorization": f"Bearer {recep_a_token}"})
    assert call_requeued.status_code == 200
    assert call_requeued.json()["called_token"] == 2
    print("PASS: Re-queued Token #2 was called at the END of the queue! Re-queue ordering verified.")

    # Clean up by marking done
    client.post(f"/api/v1/appointments/{app2_id}/mark-done", json={"bill_amount": 500.0}, headers={"Authorization": f"Bearer {doc_a_token}"})

    print("\n--- [Test 7] Cross-Tenant Authorization Isolation ---")
    # Staff of Clinic B attempts to view or confirm Clinic A's appointments
    b_cross_confirm = client.post(
        f"/api/v1/appointments/{app1_id}/confirm",
        headers={"Authorization": f"Bearer {doc_b_token}"}
    )
    assert b_cross_confirm.status_code == 403, f"Expected 403 Forbidden for cross-clinic confirm, got {b_cross_confirm.status_code}"
    print("PASS: Staff of Clinic B strictly blocked from confirming Clinic A's appointments.")

    print("\n--- [Test 8] Walk-in Patient Registration & Existing Active Booking Retrieval ---")
    # 8a: Walk-in without a phone number
    walkin_no_phone = client.post("/api/v1/appointments/walk-in", json={
        "name": "Walk-in Elderly Patient",
        "reason": "Blood pressure check"
    }, headers={"Authorization": f"Bearer {recep_a_token}"})
    assert walkin_no_phone.status_code == 200
    walkin_tok1 = walkin_no_phone.json()["token_number"]
    print(f"PASS: Walk-in without phone registered! Assigned Token #{walkin_tok1}.")

    # 8b: Walk-in with a phone number
    walkin_phone = "9999900099"
    walkin_with_phone = client.post("/api/v1/appointments/walk-in", json={
        "name": "Walk-in Young Patient",
        "phone": walkin_phone,
        "reason": "Headache"
    }, headers={"Authorization": f"Bearer {recep_a_token}"})
    assert walkin_with_phone.status_code == 200
    walkin_tok2 = walkin_with_phone.json()["token_number"]
    print(f"PASS: Walk-in with phone registered! Assigned Token #{walkin_tok2}.")

    # 8c: Walk-in with same phone that ALREADY has an active booking today (Requirement #9)
    # Should retrieve existing token instead of throwing an error!
    walkin_dup = client.post("/api/v1/appointments/walk-in", json={
        "name": "Walk-in Young Patient Again",
        "phone": walkin_phone,
        "reason": "Checking token status"
    }, headers={"Authorization": f"Bearer {recep_a_token}"})
    assert walkin_dup.status_code == 200
    dup_data = walkin_dup.json()
    assert dup_data["existing"] is True
    assert dup_data["token_number"] == walkin_tok2
    print(f"PASS: Walk-in with existing active phone returned existing Token #{dup_data['token_number']} gracefully.")

    print("\n--- [Test 9] Audit Log Entries Verification ---")
    audit_res = supabase_admin.table("audit_logs").select("*").eq("clinic_id", clinic_a_id).execute()
    actions_logged = {log["action"] for log in audit_res.data}
    print(f"Audit actions logged for Clinic A: {actions_logged}")
    assert "appointment_confirmed" in actions_logged
    assert "call_next_patient" in actions_logged
    assert "consultation_completed" in actions_logged
    assert "walkin_registered" in actions_logged
    print("PASS: Audit log entries verified for confirm, call next, consultation completed, and walk-in.")

    print("\n=======================================================")
    print("ALL 9 PHASE 3 TESTS PASSED WITH 100% SUCCESS!")
    print("=======================================================\n")

if __name__ == "__main__":
    test_phase3_complete()
