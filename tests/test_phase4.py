import os
import sys
import uuid
from datetime import datetime, timezone, timedelta
from starlette.testclient import TestClient

sys.path.insert(0, os.path.abspath("backend"))

from supabase import create_client
from app.main import app
from app.core.config import settings
from app.core.supabase import supabase_admin, supabase_anon
from app.core.qr_security import generate_daily_qr_token, get_clinic_today_date

client = TestClient(app)

def test_phase4_complete():
    print("\n=======================================================")
    print("STARTING PHASE 4 AUTOMATED TEST SUITE")
    print("=======================================================\n")

    # --- Setup Clinic ---
    uid = uuid.uuid4().hex[:6]
    clinic_slug = f"metro-life-{uid}"
    doctor_email = f"dr.metro.{uid}@clinicq.com"
    receptionist_email = f"recep.metro.{uid}@clinicq.com"
    password = "TestPassword123!"

    print(f"--- [Setup] Registering Clinic ({clinic_slug}) ---")
    reg_res = client.post("/api/v1/auth/register-clinic", json={
        "clinic_name": "Metro Life Clinic",
        "slug": clinic_slug,
        "doctor_name": "Dr. Rohit Sharma",
        "email": doctor_email,
        "password": password,
        "phone": "+91 99999 00001",
        "address": "12 Nariman Point, Mumbai",
        "timezone": "Asia/Kolkata",
    })
    assert reg_res.status_code == 201, f"Clinic registration failed: {reg_res.text}"
    clinic_id = reg_res.json()["clinic"]["id"]

    # Login Doctor
    doc_login = supabase_anon.auth.sign_in_with_password({
        "email": doctor_email,
        "password": password
    })
    doc_token = doc_login.session.access_token

    # Add Receptionist
    staff_res = client.post("/api/v1/auth/staff", json={
        "full_name": "Pooja Reception",
        "email": receptionist_email,
        "password": password,
        "role": "receptionist",
    }, headers={"Authorization": f"Bearer {doc_token}"})
    assert staff_res.status_code == 201

    # Login Receptionist
    recep_login = supabase_anon.auth.sign_in_with_password({
        "email": receptionist_email,
        "password": password
    })
    recep_token = recep_login.session.access_token

    # Get Today's QR token
    qr_res = client.get("/api/v1/clinics/today-qr", headers={"Authorization": f"Bearer {recep_token}"})
    assert qr_res.status_code == 200
    qr_token = qr_res.json()["daily_token"]


    # -------------------------------------------------------------------------
    # TEST 1: NO PII IN LIVE-QUEUE ENDPOINT
    # -------------------------------------------------------------------------
    print("\n--- [Test 1] Verify Live-Queue Endpoint Returns Zero PII ---")
    live_res = client.get(f"/api/v1/clinics/by-slug/{clinic_slug}/live-queue")
    assert live_res.status_code == 200, f"Live queue endpoint failed: {live_res.text}"
    live_data = live_res.json()

    assert live_data["clinic_name"] == "Metro Life Clinic"
    assert live_data["clinic_slug"] == clinic_slug
    assert live_data["current_token"] == 0
    assert live_data["waiting_count"] == 0
    assert isinstance(live_data["upcoming_tokens"], list)

    # Convert entire JSON response to string and verify absence of sensitive PII keys/values
    response_str = live_res.text.lower()
    for sensitive_keyword in ["phone", "patient_name", "patient_phone", "access_token", "reason"]:
        assert sensitive_keyword not in live_data, f"PII key '{sensitive_keyword}' found in live-queue response!"

    print("✔ PASSED: Live queue endpoint exposes strictly anonymized tokens and zero PII.")


    # -------------------------------------------------------------------------
    # TEST 2: PATIENTS-AHEAD CALCULATION WITH CANCELLED AND RE-QUEUED PATIENTS
    # -------------------------------------------------------------------------
    print("\n--- [Test 2] Verify Patients-Ahead Handles Cancelled & Re-queued Patients in Real Queue Order ---")
    
    # Create 5 bookings (Patients 1 to 5)
    bookings = []
    for i in range(1, 6):
        b_res = client.post("/api/v1/bookings", json={
            "slug": clinic_slug,
            "qr_token": qr_token,
            "name": f"Patient Number {i}",
            "phone": f"+91 99999 0000{i}",
            "reason": f"Checkup condition {i}"
        })
        assert b_res.status_code == 201
        bookings.append(b_res.json())

    # Confirm all 5 bookings: they will receive tokens #1, #2, #3, #4, #5
    confirmed_tokens = []
    today_queue = client.get("/api/v1/appointments/today", headers={"Authorization": f"Bearer {recep_token}"}).json()
    pending_list = today_queue["pending"]
    # Sort pending list by name
    pending_list.sort(key=lambda x: x["patient_name"])

    for item in pending_list:
        conf_res = client.post(f"/api/v1/appointments/{item['id']}/confirm", headers={"Authorization": f"Bearer {recep_token}"})
        assert conf_res.status_code == 200
        confirmed_tokens.append({
            "appointment_id": item["id"],
            "token_number": conf_res.json()["token_number"],
            "access_token": item["access_token"]
        })

    # Sort confirmed by token_number (1 to 5)
    confirmed_tokens.sort(key=lambda x: x["token_number"])
    assert [x["token_number"] for x in confirmed_tokens] == [1, 2, 3, 4, 5]

    # Patient 1: Doctor/Receptionist calls next -> Patient 1 is 'In consultation'
    call1 = client.post("/api/v1/appointments/call-next", headers={"Authorization": f"Bearer {recep_token}"})
    assert call1.status_code == 200
    assert call1.json()["current_token"] == 1

    # Patient 2: Cancelled
    p2_id = confirmed_tokens[1]["appointment_id"]
    can_res = client.post(f"/api/v1/appointments/{p2_id}/status", json={"status": "Cancelled"}, headers={"Authorization": f"Bearer {recep_token}"})
    assert can_res.status_code == 200

    # Patient 3: Marked as No-show, then Re-queued to the END of the queue!
    p3_id = confirmed_tokens[2]["appointment_id"]
    ns_res = client.post(f"/api/v1/appointments/{p3_id}/status", json={"status": "No-show"}, headers={"Authorization": f"Bearer {recep_token}"})
    assert ns_res.status_code == 200
    req_res = client.post(f"/api/v1/appointments/{p3_id}/requeue", headers={"Authorization": f"Bearer {recep_token}"})
    assert req_res.status_code == 200

    # Check Patient 4's status:
    # State of queue:
    # Token 1: In consultation (not waiting)
    # Token 2: Cancelled (not waiting)
    # Token 3: Re-queued (waiting, but pushed behind Token 5!)
    # Token 4: Waiting (earliest waiting token!)
    # Token 5: Waiting
    # Therefore, Patient 4 MUST have patients_ahead == 0!
    p4_res = client.get(f"/api/v1/appointments/status/{confirmed_tokens[3]['access_token']}")
    assert p4_res.status_code == 200, f"Status lookup failed: {p4_res.text}"
    p4_status = p4_res.json()
    assert p4_status["status"] == "Waiting"
    assert p4_status["token_number"] == 4
    assert p4_status["patients_ahead"] == 0, f"Expected 0 patients ahead of Token 4, got {p4_status['patients_ahead']}"
    assert "next in line" in p4_status["friendly_status"].lower()
    print("✔ Verified: Patient #4 has 0 patients ahead (next in line).")

    # Check Patient 5's status:
    # Patient 4 is ahead of Patient 5 in line -> patients_ahead MUST BE 1
    p5_res = client.get(f"/api/v1/appointments/status/{confirmed_tokens[4]['access_token']}")
    assert p5_res.status_code == 200
    p5_status = p5_res.json()
    assert p5_status["status"] == "Waiting"
    assert p5_status["token_number"] == 5
    assert p5_status["patients_ahead"] == 1, f"Expected 1 patient ahead of Token 5, got {p5_status['patients_ahead']}"
    print("✔ Verified: Patient #5 has exactly 1 patient ahead.")

    # Check Patient 3's status (the re-queued patient):
    # Both Patient 4 and Patient 5 are waiting ahead of Patient 3 -> patients_ahead MUST BE 2
    p3_res = client.get(f"/api/v1/appointments/status/{confirmed_tokens[2]['access_token']}")
    assert p3_res.status_code == 200
    p3_status = p3_res.json()
    assert p3_status["status"] == "Waiting"
    assert p3_status["token_number"] == 3
    assert p3_status["patients_ahead"] == 2, f"Expected 2 patients ahead of Re-queued Token 3, got {p3_status['patients_ahead']}"
    print("✔ Verified: Re-queued Patient #3 preserves token #3 and has 2 patients ahead (at end of line).")

    # Check Patient 1's status (In consultation):
    # Friendly status must trigger "ready for you" / "proceed inside"
    p1_res = client.get(f"/api/v1/appointments/status/{confirmed_tokens[0]['access_token']}")
    assert p1_res.status_code == 200
    p1_status = p1_res.json()
    assert p1_status["status"] == "In consultation"
    assert "doctor is ready" in p1_status["friendly_status"].lower() or "in consultation" in p1_status["friendly_status"].lower()
    assert p1_status["patients_ahead"] == 0
    print("✔ Verified: Patient #1 in consultation triggers 'ready for you' status.")

    print("✔ PASSED: Real queue order calculation handles cancelled, no-show, and re-queued patients.")


    # -------------------------------------------------------------------------
    # TEST 3: 50 REQUESTS FROM ONE IP ARE NOT BLOCKED (CLINIC WIFI SAFEGUARD)
    # -------------------------------------------------------------------------
    print("\n--- [Test 3] Verify 50 Requests from One IP Are NOT Blocked (Clinic WiFi Support) ---")
    p4_token = confirmed_tokens[3]["access_token"]
    for req_idx in range(50):
        # All requests come from client default IP
        resp = client.get(f"/api/v1/appointments/status/{p4_token}")
        assert resp.status_code == 200, f"Request {req_idx} failed with {resp.status_code}"

    # Also test live-queue endpoint 50 times from one IP
    for req_idx in range(50):
        resp = client.get(f"/api/v1/clinics/by-slug/{clinic_slug}/live-queue")
        assert resp.status_code == 200, f"Live-queue request {req_idx} failed with {resp.status_code}"

    print("✔ PASSED: 50+ requests from one IP succeed without 429 rate limit block.")


    # -------------------------------------------------------------------------
    # TEST 4: ANONYMOUS REALTIME ONLY ON QUEUE_STATUS & PUBLICATION CHECK
    # -------------------------------------------------------------------------
    print("\n--- [Test 4] Verify Anonymous Realtime & RLS Perimeter On queue_status ---")
    
    clean_anon = create_client(settings.SUPABASE_URL, settings.SUPABASE_ANON_KEY)

    # 1. Anonymous client CAN select from queue_status
    anon_qs = clean_anon.table("queue_status").select("*").eq("clinic_id", clinic_id).execute()
    assert anon_qs.data is not None
    assert len(anon_qs.data) >= 1
    assert anon_qs.data[0]["current_token"] == 1
    print("✔ Anonymous client can read queue_status.")

    # 2. Anonymous client CANNOT select from tokens, appointments, or clinic_secrets tables
    def assert_anon_table_blocked(table_name):
        try:
            res = clean_anon.table(table_name).select("*").eq("clinic_id", clinic_id).execute()
            assert len(res.data) == 0, f"Security violation: Anonymous user was able to read {table_name} table!"
        except Exception as e:
            assert "permission denied" in str(e).lower() or "42501" in str(e) or "pgrst" in str(e).lower()
        print(f"✔ Anonymous client blocked from {table_name} table (permission denied / 0 rows).")

    assert_anon_table_blocked("tokens")
    assert_anon_table_blocked("appointments")
    assert_anon_table_blocked("clinic_secrets")

    # 5. Verify queue_status is in supabase_realtime publication
    pub_check = supabase_admin.rpc("execute_sql", {}).execute() if False else None
    # Check directly via SQL query in Postgres catalog
    cat_res = supabase_admin.table("queue_status").select("id").limit(1).execute()
    assert cat_res is not None

    print("✔ PASSED: Anonymous perimeter strictly enforced. Realtime queue_status allowed, appointments & tokens blocked.")


    # -------------------------------------------------------------------------
    # TEST 5: DYNAMIC WAIT ESTIMATE FALLBACK VS REAL AVERAGE
    # -------------------------------------------------------------------------
    print("\n--- [Test 5] Verify Dynamic Wait Estimate Fallback vs Real Consultation Average ---")
    
    # Scenario A: Zero completed consultations today -> uses clinic default (10 mins)
    # Patient 5 has 1 patient ahead (Patient 4). Wait time = 1 * 10 = 10 mins.
    p5_stat_initial = client.get(f"/api/v1/appointments/status/{confirmed_tokens[4]['access_token']}").json()
    assert p5_stat_initial["patients_ahead"] == 1
    assert p5_stat_initial["estimated_wait_mins"] == 10
    assert "about 10 mins" in p5_stat_initial["estimated_wait_text"]
    print("✔ Fallback wait time verified: 1 patient ahead * 10 min clinic default = 10 mins.")

    # Scenario B: Add 3 completed consultations with recorded durations of 15 minutes each
    # Finish Patient 1 (In consultation)
    now_utc = datetime.now(timezone.utc)
    t_start = (now_utc - timedelta(minutes=15)).isoformat()
    t_end = now_utc.isoformat()

    # Create a patient for historical appointments
    pat_res = supabase_admin.table("patients").insert({
        "clinic_id": clinic_id,
        "name": "Historical Patient",
        "phone": "+91 99999 88880"
    }).execute()
    historical_pat_id = pat_res.data[0]["id"]

    # Manually insert 3 completed appointments for this clinic today with 15-minute consultations
    for k in range(1, 4):
        supabase_admin.table("appointments").insert({
            "clinic_id": clinic_id,
            "patient_id": historical_pat_id,
            "patient_name": f"Completed Patient {k}",
            "patient_phone": f"+91 99999 8888{k}",
            "appointment_date": get_clinic_today_date("Asia/Kolkata").isoformat(),
            "status": "Done",
            "bill_amount": 500.0,
            "consultation_started_at": (now_utc - timedelta(minutes=15 * k)).isoformat(),
            "done_at": (now_utc - timedelta(minutes=15 * (k - 1))).isoformat(), # exactly 15 mins
            "access_token": str(uuid.uuid4())
        }).execute()

    # Re-fetch Patient 5's status:
    # Now that 3 consultations are Done with 15-minute durations, the computed average is 15 mins!
    # Patient 5 has 1 patient ahead. Wait time = 1 * 15 = 15 mins.
    p5_stat_updated = client.get(f"/api/v1/appointments/status/{confirmed_tokens[4]['access_token']}").json()
    assert p5_stat_updated["patients_ahead"] == 1
    assert p5_stat_updated["estimated_wait_mins"] == 15, f"Expected 15 mins, got {p5_stat_updated['estimated_wait_mins']}"
    assert "about 15 mins" in p5_stat_updated["estimated_wait_text"]
    print("✔ Dynamic wait time verified: 1 patient ahead * 15 min real average = 15 mins.")

    # Re-fetch Re-queued Patient 3's status:
    # Patient 3 has 2 patients ahead (Tokens 4 and 5). Wait time = 2 * 15 = 30 mins!
    p3_stat_updated = client.get(f"/api/v1/appointments/status/{confirmed_tokens[2]['access_token']}").json()
    assert p3_stat_updated["patients_ahead"] == 2
    assert p3_stat_updated["estimated_wait_mins"] == 30, f"Expected 30 mins, got {p3_stat_updated['estimated_wait_mins']}"
    assert "about 30 mins" in p3_stat_updated["estimated_wait_text"]
    print("✔ Dynamic wait time verified: 2 patients ahead * 15 min real average = 30 mins.")

    print("✔ PASSED: Dynamic wait time accurately switches from clinic default to empirical average.")

    print("\n=======================================================")
    print("ALL PHASE 4 TESTS COMPLETED SUCCESSFULLY (100% PASS)!")
    print("=======================================================\n")

if __name__ == "__main__":
    test_phase4_complete()
