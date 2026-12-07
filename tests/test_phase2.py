import os
import sys
import uuid
from datetime import datetime, timedelta
import zoneinfo
from starlette.testclient import TestClient

# Ensure backend app is on sys.path
sys.path.insert(0, os.path.abspath("backend"))

from app.main import app
from app.core.config import settings
from app.core.supabase import supabase_admin, supabase_anon
from app.core.qr_security import generate_daily_qr_token, get_clinic_today_date

client = TestClient(app)

def test_phase2_complete():
    print("\n=======================================================")
    print("STARTING PHASE 2 AUTOMATED TEST SUITE")
    print("=======================================================\n")

    uid_a = uuid.uuid4().hex[:6]
    clinic_a_slug = f"wellness-{uid_a}"
    doctor_a_email = f"dr.wellness.{uid_a}@clinicq.com"
    password = "TestPassword123!"

    print(f"--- [Setup] Registering Clinic A ({clinic_a_slug}) ---")
    reg_a = client.post("/api/v1/auth/register-clinic", json={
        "clinic_name": "Wellness Care Clinic",
        "slug": clinic_a_slug,
        "doctor_name": "Dr. Vikas Malhotra",
        "email": doctor_a_email,
        "password": password,
        "phone": "+91 99999 00001",
        "address": "202 Marine Drive, Mumbai",
        "timezone": "Asia/Kolkata",
    })
    assert reg_a.status_code == 201, f"Reg failed: {reg_a.text}"
    clinic_a_id = reg_a.json()["clinic"]["id"]

    # Login as Doctor A
    login_a = supabase_anon.auth.sign_in_with_password({
        "email": doctor_a_email,
        "password": password
    })
    doctor_a_token = login_a.session.access_token

    # Setup Clinic B
    uid_b = uuid.uuid4().hex[:6]
    clinic_b_slug = f"lifecare-{uid_b}"
    doctor_b_email = f"dr.lifecare.{uid_b}@clinicq.com"
    reg_b = client.post("/api/v1/auth/register-clinic", json={
        "clinic_name": "LifeCare Clinic",
        "slug": clinic_b_slug,
        "doctor_name": "Dr. Sunita Rao",
        "email": doctor_b_email,
        "password": password,
        "phone": "+91 99999 00002",
        "address": "404 Park Street, Kolkata",
        "timezone": "Asia/Kolkata",
    })
    assert reg_b.status_code == 201
    clinic_b_id = reg_b.json()["clinic"]["id"]

    # Login as Doctor B
    login_b = supabase_anon.auth.sign_in_with_password({
        "email": doctor_b_email,
        "password": password
    })
    doctor_b_token = login_b.session.access_token

    print("\n--- [Test 1] QR Token Acceptance & Rejection Rules ---")
    # Fetch today's QR for Clinic A
    today_qr_res = client.get("/api/v1/clinics/today-qr", headers={"Authorization": f"Bearer {doctor_a_token}"})
    assert today_qr_res.status_code == 200, f"Get today QR failed: {today_qr_res.text}"
    today_qr_data = today_qr_res.json()
    token_today_a = today_qr_data["daily_token"]
    print(f"Generated Today's QR token (len={len(token_today_a)}): {token_today_a[:12]}...")
    assert len(token_today_a) >= 22, f"Token length {len(token_today_a)} must be >= 22"

    # 1a: Today's token MUST be accepted
    val_today = client.get(f"/api/v1/clinics/by-slug/{clinic_a_slug}/validate-qr?t={token_today_a}")
    assert val_today.status_code == 200
    assert val_today.json()["valid"] is True, "Today's valid token was rejected!"
    print("PASS: Today's token accepted.")

    # 1b: Missing token MUST be rejected
    val_missing = client.get(f"/api/v1/clinics/by-slug/{clinic_a_slug}/validate-qr")
    assert val_missing.status_code == 200
    assert val_missing.json()["valid"] is False, "Missing token should be rejected"
    assert val_missing.json()["reason"] == "missing_token"
    print("PASS: Missing token rejected.")

    # 1c: Yesterday's token MUST be rejected
    secret_a_res = supabase_admin.table("clinic_secrets").select("qr_secret").eq("clinic_id", clinic_a_id).single().execute()
    qr_secret_a = secret_a_res.data["qr_secret"]
    yesterday_date = get_clinic_today_date("Asia/Kolkata") - timedelta(days=1)
    yesterday_token = generate_daily_qr_token(clinic_a_id, qr_secret_a, "Asia/Kolkata", yesterday_date)
    val_yesterday = client.get(f"/api/v1/clinics/by-slug/{clinic_a_slug}/validate-qr?t={yesterday_token}")
    assert val_yesterday.status_code == 200
    assert val_yesterday.json()["valid"] is False, "Yesterday's token was erroneously accepted!"
    print("PASS: Yesterday's token rejected.")

    # 1d: Token from Clinic B MUST be rejected on Clinic A
    today_qr_b = client.get("/api/v1/clinics/today-qr", headers={"Authorization": f"Bearer {doctor_b_token}"})
    token_today_b = today_qr_b.json()["daily_token"]
    val_clinic_b_on_a = client.get(f"/api/v1/clinics/by-slug/{clinic_a_slug}/validate-qr?t={token_today_b}")
    assert val_clinic_b_on_a.status_code == 200
    assert val_clinic_b_on_a.json()["valid"] is False, "Token from Clinic B was erroneously accepted on Clinic A!"
    print("PASS: Cross-clinic token rejected.")

    print("\n--- [Test 2] Valid Booking Creates Patient & Pending Appointment ---")
    patient_phone = "9999900003"
    patient_name = "Amitabh Bachchan"
    book_res = client.post("/api/v1/bookings", json={
        "slug": clinic_a_slug,
        "qr_token": token_today_a,
        "name": patient_name,
        "phone": patient_phone,
        "reason": "Routine cardiac consultation"
    })
    assert book_res.status_code == 201, f"Booking failed: {book_res.text}"
    booking_data = book_res.json()
    access_token = booking_data["access_token"]
    print(f"Booking created! Access Token: {access_token[:8]}..., Status URL: {booking_data['status_url']}")
    assert len(access_token) >= 20

    # Verify database state
    app_record = supabase_admin.table("appointments").select("*").eq("access_token", access_token).single().execute()
    assert app_record.data is not None
    assert app_record.data["status"] == "Pending"
    assert app_record.data["patient_name"] == patient_name
    assert app_record.data["patient_phone"] == "+919999900003"
    print("PASS: Patient and Pending appointment verified in database.")

    print("\n--- [Test 3] Duplicate Active Booking Rejected (HTTP 409 & No Access Token) ---")
    dup_res = client.post("/api/v1/bookings", json={
        "slug": clinic_a_slug,
        "qr_token": token_today_a,
        "name": patient_name,
        "phone": patient_phone,
        "reason": "Second booking attempt on same day"
    })
    assert dup_res.status_code == 409, f"Expected 409 Conflict, got {dup_res.status_code}: {dup_res.text}"
    dup_json = dup_res.json()
    print(f"409 Response received: {dup_json}")
    # Verify strict privacy requirements:
    assert "access_token" not in dup_json, "SECURITY LEAK: access_token found in 409 response!"
    assert "status_url" not in dup_json, "SECURITY LEAK: status_url found in 409 response!"
    assert dup_json["detail"] == "A booking already exists for this number. Please ask the receptionist."
    print("PASS: 409 returned with NO access_token and exact requested message.")

    print("\n--- [Test 4] Direct Anonymous Supabase Client Access Denied by RLS ---")
    # Clean anonymous client with zero auth session state
    from supabase import create_client as make_client
    clean_anon = make_client(settings.SUPABASE_URL, settings.SUPABASE_ANON_KEY)

    # Anonymous client directly calling Supabase tables must get 0 rows or permission denied
    def assert_anon_denied(table_name):
        try:
            res = clean_anon.table(table_name).select("*").execute()
            assert len(res.data) == 0, f"RLS LEAK: Anonymous client could read {table_name}! Found: {len(res.data)}"
        except Exception as e:
            # Migration 008 default-deny raises APIError (permission denied)
            assert "permission denied" in str(e).lower() or "42501" in str(e) or "pgrst" in str(e).lower()

    assert_anon_denied("appointments")
    assert_anon_denied("patients")
    assert_anon_denied("tokens")
    assert_anon_denied("payments")
    assert_anon_denied("clinic_secrets")
    print("PASS: Anonymous client cannot read appointments, patients, tokens, payments, or clinic_secrets.")

    print("\n--- [Test 5] Anonymous Client CAN Read queue_status & public_clinics ---")
    anon_pub_clinic = clean_anon.table("public_clinics").select("id, name, slug").eq("slug", clinic_a_slug).execute()
    assert len(anon_pub_clinic.data) == 1, "Anonymous client should be able to read public_clinics"

    anon_queue = clean_anon.table("queue_status").select("*").eq("clinic_id", clinic_a_id).execute()
    assert len(anon_queue.data) >= 1, "Anonymous client should be able to read queue_status"
    print("PASS: Anonymous client can read public_clinics and queue_status.")

    print("\n--- [Test 6] Patient Status Page: Valid vs Invalid Access Token ---")
    # Valid access token
    status_valid = client.get(f"/api/v1/appointments/status/{access_token}")
    assert status_valid.status_code == 200
    status_data = status_valid.json()
    print(f"Status for {status_data['patient_first_name']}: {status_data['status']} ({status_data['friendly_status']})")
    assert status_data["patient_first_name"] == "Amitabh"
    assert status_data["status"] == "Pending"
    assert status_data["friendly_status"] == "Waiting for the receptionist to confirm"

    # Invalid access tokens (non-existent UUID and malformed string)
    fake_token = str(uuid.uuid4())
    status_invalid = client.get(f"/api/v1/appointments/status/{fake_token}")
    assert status_invalid.status_code == 404, f"Expected 404 for non-existent access_token, got {status_invalid.status_code}"

    malformed_token = "not-a-real-uuid-token"
    status_malformed = client.get(f"/api/v1/appointments/status/{malformed_token}")
    assert status_malformed.status_code == 404, f"Expected 404 for malformed access_token, got {status_malformed.status_code}"
    print("PASS: Invalid access_token returns HTTP 404 Not Found.")

    print("\n--- [Test 7] Cross-Tenant Staff QR Isolation ---")
    # Doctor of Clinic B attempts to read Clinic A's QR via their authenticated session
    # GET /api/v1/clinics/today-qr returns strictly the caller's clinic!
    qr_caller_b = client.get("/api/v1/clinics/today-qr", headers={"Authorization": f"Bearer {doctor_b_token}"})
    assert qr_caller_b.status_code == 200
    b_data = qr_caller_b.json()
    assert b_data["clinic_id"] == clinic_b_id
    assert b_data["clinic_id"] != clinic_a_id
    assert b_data["slug"] == clinic_b_slug
    assert b_data["daily_token"] != token_today_a
    print("PASS: Staff of Clinic B cannot get Clinic A's QR.")

    print("\n=======================================================")
    print("ALL 7 PHASE 2 TESTS PASSED WITH 100% SUCCESS!")
    print("=======================================================\n")

if __name__ == "__main__":
    test_phase2_complete()
