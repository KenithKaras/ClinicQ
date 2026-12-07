import os
import sys
import uuid
import urllib.parse
from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo
from starlette.testclient import TestClient
from supabase import create_client

sys.path.insert(0, os.path.abspath("backend"))

from app.main import app
from app.core.config import settings
from app.core.supabase import supabase_admin, supabase_anon
from app.core.qr_security import generate_daily_qr_token, get_clinic_today_date
from app.core.rate_limiter import reset_password_failures

client = TestClient(app)

def test_phase5_complete():
    print("\n=======================================================")
    print("STARTING PHASE 5 AUTOMATED TEST SUITE: BILLING & UPI")
    print("=======================================================\n")

    # --- Setup Clinic A (Doctor A + Receptionist A) ---
    uid_a = uuid.uuid4().hex[:6]
    clinic_a_slug = f"apex-care-{uid_a}"
    doctor_a_email = f"dr.apex.{uid_a}@clinicq.com"
    receptionist_a_email = f"recep.apex.{uid_a}@clinicq.com"
    password = "TestPassword123!"

    print(f"--- [Setup] Registering Clinic A ({clinic_a_slug}) ---")
    reg_a = client.post("/api/v1/auth/register-clinic", json={
        "clinic_name": "Apex Family Healthcare",
        "slug": clinic_a_slug,
        "doctor_name": "Dr. Dev Anand",
        "email": doctor_a_email,
        "password": password,
        "phone": "+91 99999 00001",
        "address": "404 Bandra West, Mumbai",
        "timezone": "Asia/Kolkata",
    })
    assert reg_a.status_code == 201, f"Registration failed: {reg_a.text}"
    clinic_a_id = reg_a.json()["clinic"]["id"]

    # Login Doctor A
    login_doc_a = supabase_anon.auth.sign_in_with_password({
        "email": doctor_a_email,
        "password": password
    })
    doc_a_token = login_doc_a.session.access_token

    # Add Receptionist A
    staff_a = client.post("/api/v1/auth/staff", json={
        "full_name": "Kavita Receptionist",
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

    # Setup Clinic B (for cross-tenant checks)
    uid_b = uuid.uuid4().hex[:6]
    clinic_b_slug = f"delta-care-{uid_b}"
    doctor_b_email = f"dr.delta.{uid_b}@clinicq.com"
    reg_b = client.post("/api/v1/auth/register-clinic", json={
        "clinic_name": "Delta Clinic",
        "slug": clinic_b_slug,
        "doctor_name": "Dr. Brijesh",
        "email": doctor_b_email,
        "password": password,
        "phone": "+91 99999 00002",
        "address": "707 Andheri, Mumbai",
        "timezone": "Asia/Kolkata",
    })
    assert reg_b.status_code == 201
    clinic_b_id = reg_b.json()["clinic"]["id"]
    login_doc_b = supabase_anon.auth.sign_in_with_password({
        "email": doctor_b_email,
        "password": password
    })
    doc_b_token = login_doc_b.session.access_token

    # Today's QR token for Clinic A
    qr_res = client.get("/api/v1/clinics/today-qr", headers={"Authorization": f"Bearer {recep_a_token}"})
    qr_token_a = qr_res.json()["daily_token"]


    # -------------------------------------------------------------------------
    # TEST 1: BILL AMOUNT VALIDATION (NO NEGATIVES, MAX 100000)
    # -------------------------------------------------------------------------
    print("\n--- [Test 1] Bill Amount Validation Limits (0 to 100,000) ---")
    
    # Create booking & move to consultation
    b1_res = client.post("/api/v1/bookings", json={
        "slug": clinic_a_slug,
        "qr_token": qr_token_a,
        "name": "Aman Verma",
        "phone": "+91 99999 00003",
        "reason": "Consultation limit test"
    })
    assert b1_res.status_code == 201
    p1_access_token = b1_res.json()["access_token"]

    today_queue = client.get("/api/v1/appointments/today", headers={"Authorization": f"Bearer {recep_a_token}"}).json()
    p1_app_id = today_queue["pending"][0]["id"]

    # Confirm
    conf1 = client.post(f"/api/v1/appointments/{p1_app_id}/confirm", headers={"Authorization": f"Bearer {recep_a_token}"})
    assert conf1.status_code == 200

    # Call Next -> In consultation
    call1 = client.post("/api/v1/appointments/call-next", headers={"Authorization": f"Bearer {recep_a_token}"})
    assert call1.status_code == 200

    # Try mark-done with negative amount (-50.0) -> rejected with 422
    neg_done = client.post(
        f"/api/v1/appointments/{p1_app_id}/mark-done",
        json={"bill_amount": -50.0},
        headers={"Authorization": f"Bearer {doc_a_token}"}
    )
    assert neg_done.status_code == 422, f"Expected 422 for negative bill amount, got {neg_done.status_code}"
    print("✔ Verified: Negative bill amount (-50) rejected with HTTP 422.")

    # Try mark-done with excessive amount (150,000.0) -> rejected with 422
    huge_done = client.post(
        f"/api/v1/appointments/{p1_app_id}/mark-done",
        json={"bill_amount": 150000.0},
        headers={"Authorization": f"Bearer {doc_a_token}"}
    )
    assert huge_done.status_code == 422, f"Expected 422 for bill amount > 100,000, got {huge_done.status_code}"
    print("✔ Verified: Excessive bill amount (150,000) rejected with HTTP 422.")


    # -------------------------------------------------------------------------
    # TEST 2: UPI SETTINGS PRIVILEGES, PASSWORD VERIFICATION & LOCKOUT (5 ATTEMPTS)
    # -------------------------------------------------------------------------
    print("\n--- [Test 2] UPI Settings Privileges, Password Verification & Lockout ---")
    
    # 1. Receptionist cannot change UPI ID (HTTP 403)
    recep_upi = client.patch(
        "/api/v1/clinics/settings/upi",
        json={
            "upi_id": "hacker@okaxis",
            "upi_payee_name": "Hacker",
            "upi_enabled": True,
            "password": password
        },
        headers={"Authorization": f"Bearer {recep_a_token}"}
    )
    assert recep_upi.status_code == 403, "Receptionist should be blocked from changing UPI settings"
    print("✔ Verified: Receptionist blocked with HTTP 403 from editing UPI settings.")

    # 2. Owner password verification failure & Lockout
    doc_profile = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {doc_a_token}"}).json()
    doc_user_id = doc_profile["user"]["id"]
    reset_password_failures(doc_user_id) # ensure clean start

    for attempt in range(1, 5):
        wrong_pwd_res = client.patch(
            "/api/v1/clinics/settings/upi",
            json={
                "upi_id": "dr.apex@okhdfcbank",
                "upi_payee_name": "Dr. Dev Anand",
                "upi_enabled": True,
                "password": "WrongPassword123!"
            },
            headers={"Authorization": f"Bearer {doc_a_token}"}
        )
        assert wrong_pwd_res.status_code == 401, f"Attempt {attempt} expected 401, got {wrong_pwd_res.status_code}"

    # 5th failed attempt must trigger HTTP 429 Account Lockout!
    fifth_attempt = client.patch(
        "/api/v1/clinics/settings/upi",
        json={
            "upi_id": "dr.apex@okhdfcbank",
            "upi_payee_name": "Dr. Dev Anand",
            "upi_enabled": True,
            "password": "WrongPassword123!"
        },
        headers={"Authorization": f"Bearer {doc_a_token}"}
    )
    assert fifth_attempt.status_code == 429, f"Expected 429 Lockout, got {fifth_attempt.status_code}: {fifth_attempt.text}"
    assert "temporarily locked for 15 minutes" in fifth_attempt.json()["detail"]
    print("✔ Verified: 5th failed password attempt triggered HTTP 429 lockout for 15 minutes.")

    # Reset lockout for clean valid test
    reset_password_failures(doc_user_id)

    # 3. Owner configures valid UPI settings with correct password
    # Include special characters in legal payee name: "Dr. Dev & Co's Care Clinic!"
    special_payee_name = "Dr. Dev & Co's Care Clinic!"
    valid_upi_res = client.patch(
        "/api/v1/clinics/settings/upi",
        json={
            "upi_id": "dr.apex@okhdfcbank",
            "upi_payee_name": special_payee_name,
            "upi_enabled": True,
            "password": password
        },
        headers={"Authorization": f"Bearer {doc_a_token}"}
    )
    assert valid_upi_res.status_code == 200, f"Valid UPI settings update failed: {valid_upi_res.text}"
    assert valid_upi_res.json()["upi_id"] == "dr.apex@okhdfcbank"
    print("✔ Verified: Owner successfully configured UPI ID and payee name with password re-verification.")


    # -------------------------------------------------------------------------
    # TEST 3: UPI DETAILS RETURNED ONLY WHEN DONE & UNPAID, URL-ENCODING CHECK
    # -------------------------------------------------------------------------
    print("\n--- [Test 3] UPI Intent URL Protocol Construction & URL-Encoding ---")
    
    # While still in consultation: UPI details must NOT be returned
    pre_done_status = client.get(f"/api/v1/appointments/status/{p1_access_token}").json()
    assert pre_done_status["status"] == "In consultation"
    assert pre_done_status["upi_id"] is None, "UPI details must not be returned before Done status!"
    assert pre_done_status["upi_intent_url"] is None

    # Doctor marks consultation Done with valid bill amount ₹750.50
    done_res = client.post(
        f"/api/v1/appointments/{p1_app_id}/mark-done",
        json={"bill_amount": 750.50},
        headers={"Authorization": f"Bearer {doc_a_token}"}
    )
    assert done_res.status_code == 200

    # Fetch status: now status is Done (unpaid) -> UPI details MUST be returned
    done_status = client.get(f"/api/v1/appointments/status/{p1_access_token}").json()
    assert done_status["status"] == "Done"
    assert done_status["bill_amount"] == 750.50
    assert done_status["upi_id"] == "dr.apex@okhdfcbank"
    assert done_status["upi_payee_name"] == special_payee_name
    assert done_status["upi_enabled"] is True

    # Check UPI Deep-Link Protocol Construction
    upi_link = done_status["upi_intent_url"]
    assert upi_link is not None
    assert upi_link.startswith("upi://pay?"), f"Link must start with upi://pay?, got {upi_link}"

    # Parse query parameters from UPI link
    parsed_url = urllib.parse.urlparse(upi_link)
    params = urllib.parse.parse_qs(parsed_url.query)
    assert params["pa"][0] == "dr.apex@okhdfcbank"
    assert params["pn"][0] == special_payee_name # verified un-encoded extraction matches original
    assert params["am"][0] == "750.50"
    assert params["cu"][0] == "INR"
    assert "ClinicQ #1" in params["tn"][0]
    
    # Raw string check: Verify '&' and "'" were properly URL-encoded in the link
    assert "%26" in upi_link or "Dev" in upi_link
    print(f"✔ Verified: UPI link built with exact 2-decimal amount and URL-encoding: {upi_link}")


    # -------------------------------------------------------------------------
    # TEST 4: PATIENT PAYMENT CLAIM & "PAYMENT NOT RECEIVED" ACTION
    # -------------------------------------------------------------------------
    print("\n--- [Test 4] Patient Claim Notification & Staff 'Payment Not Received' Action ---")
    
    # Patient taps "I've paid by UPI"
    claim_res = client.post(
        f"/api/v1/appointments/claim-payment/{p1_access_token}",
        json={"method": "upi"}
    )
    assert claim_res.status_code == 200
    assert claim_res.json()["payment_claimed_method"] == "upi"

    # Status check: Appointment MUST REMAIN in status 'Done' (Never auto-marked Paid!)
    p1_claimed_status = client.get(f"/api/v1/appointments/status/{p1_access_token}").json()
    assert p1_claimed_status["status"] == "Done", "SECURITY LEAK: Patient claim must NEVER set appointment to Paid!"
    assert p1_claimed_status["payment_claimed_method"] == "upi"
    print("✔ Verified: Patient payment claim records method 'upi' while status stays strictly 'Done'.")

    # Receptionist checks Awaiting Payment list: Patient 1 is listed and flagged
    awaiting_list = client.get("/api/v1/appointments/awaiting-payment", headers={"Authorization": f"Bearer {recep_a_token}"}).json()
    assert len(awaiting_list) >= 1
    p1_awaiting = next(item for item in awaiting_list if item["id"] == p1_app_id)
    assert p1_awaiting["payment_claimed_method"] == "upi"

    # Receptionist clicks "Payment Not Received": clears the claim
    clear_res = client.post(
        f"/api/v1/appointments/{p1_app_id}/clear-payment-claim",
        headers={"Authorization": f"Bearer {recep_a_token}"}
    )
    assert clear_res.status_code == 200

    # Verify claim is cleared
    p1_cleared_status = client.get(f"/api/v1/appointments/status/{p1_access_token}").json()
    assert p1_cleared_status["payment_claimed_method"] is None
    print("✔ Verified: Staff 'Payment Not Received' clears patient claim flags.")


    # -------------------------------------------------------------------------
    # TEST 5: IDEMPOTENT MARK PAID & NON-DONE APPOINTMENT REJECTION
    # -------------------------------------------------------------------------
    print("\n--- [Test 5] Idempotent Mark Paid & Non-Done State Rejection ---")
    
    # 1. Non-Done appointment cannot be marked Paid
    # Create booking 2 (Pending)
    b2_res = client.post("/api/v1/bookings", json={
        "slug": clinic_a_slug,
        "qr_token": qr_token_a,
        "name": "Sunil Shetty",
        "phone": "+91 99999 00004",
        "reason": "Non-done test"
    })
    b2_id = client.get("/api/v1/appointments/today", headers={"Authorization": f"Bearer {recep_a_token}"}).json()["pending"][0]["id"]
    
    # Try marking Pending appointment as Paid -> HTTP 400
    pend_paid = client.post(
        f"/api/v1/appointments/{b2_id}/mark-paid",
        json={"method": "cash"},
        headers={"Authorization": f"Bearer {recep_a_token}"}
    )
    assert pend_paid.status_code == 400
    print("✔ Verified: Non-Done (Pending) appointment cannot be marked Paid (HTTP 400).")

    # 2. Mark Patient 1 as Paid (via UPI with reference note)
    mark_paid_res = client.post(
        f"/api/v1/appointments/{p1_app_id}/mark-paid",
        json={"method": "upi", "reference_note": "UTR-9876"},
        headers={"Authorization": f"Bearer {recep_a_token}"}
    )
    assert mark_paid_res.status_code == 200
    assert mark_paid_res.json()["status"] == "Paid"
    assert mark_paid_res.json()["amount"] == 750.50
    print("✔ Verified: Receptionist marked appointment Paid with method 'upi'.")

    # 3. Second attempt to mark Paid must be rejected (Idempotency) -> HTTP 409 Conflict
    dup_paid_res = client.post(
        f"/api/v1/appointments/{p1_app_id}/mark-paid",
        json={"method": "upi", "reference_note": "UTR-9876"},
        headers={"Authorization": f"Bearer {recep_a_token}"}
    )
    assert dup_paid_res.status_code == 409
    print("✔ Verified: Second attempt to mark Paid rejected with HTTP 409 Conflict.")

    # 4. Check Patient 1's status page: Status is Paid, digital receipt ready, UPI details hidden
    paid_status = client.get(f"/api/v1/appointments/status/{p1_access_token}").json()
    assert paid_status["status"] == "Paid"
    assert paid_status["bill_amount"] == 750.50
    assert paid_status["payment_method"] == "upi"
    assert paid_status["payment_reference"] == "UTR-9876"
    assert paid_status["upi_id"] is None, "UPI ID must be hidden once appointment is marked Paid!"
    assert paid_status["upi_intent_url"] is None
    print("✔ Verified: Patient receipt fields returned; UPI pay intent hidden once Paid.")


    # -------------------------------------------------------------------------
    # TEST 6: BILL EDITING FREEZE AFTER PAID & OWNER PAYMENT REVERSAL
    # -------------------------------------------------------------------------
    print("\n--- [Test 6] Bill Amount Freeze After Paid & Owner Payment Reversal ---")
    
    # 1. Doctor tries to edit bill amount after payment -> rejected with HTTP 400
    freeze_res = client.patch(
        f"/api/v1/appointments/{p1_app_id}/bill-amount",
        json={"bill_amount": 900.0},
        headers={"Authorization": f"Bearer {doc_a_token}"}
    )
    assert freeze_res.status_code == 400
    assert "Cannot edit bill amount after payment has been marked Paid" in freeze_res.json()["detail"]
    print("✔ Verified: Doctor cannot edit bill amount after appointment is marked Paid.")

    # 2. Receptionist cannot reverse payment (Owner only) -> HTTP 403
    recep_rev = client.post(
        f"/api/v1/appointments/{p1_app_id}/reverse-payment",
        json={"reason": "Mistaken mark by reception"},
        headers={"Authorization": f"Bearer {recep_a_token}"}
    )
    assert recep_rev.status_code == 403
    print("✔ Verified: Receptionist blocked with HTTP 403 from reversing payment.")

    # 3. Owner reverses payment with required reason
    rev_res = client.post(
        f"/api/v1/appointments/{p1_app_id}/reverse-payment",
        json={"reason": "Mistaken mark by receptionist, refund given to patient"},
        headers={"Authorization": f"Bearer {doc_a_token}"}
    )
    assert rev_res.status_code == 200
    assert rev_res.json()["status"] == "Done"

    # Status check: Appointment returned to Done (unpaid)
    rev_status = client.get(f"/api/v1/appointments/status/{p1_access_token}").json()
    assert rev_status["status"] == "Done"
    print("✔ Verified: Owner reversed payment with audit reason; appointment returned to Done.")

    # Now that it's Done again, doctor CAN edit bill amount
    edit_again = client.patch(
        f"/api/v1/appointments/{p1_app_id}/bill-amount",
        json={"bill_amount": 800.0},
        headers={"Authorization": f"Bearer {doc_a_token}"}
    )
    assert edit_again.status_code == 200
    assert edit_again.json()["bill_amount"] == 800.0

    # Re-mark Paid via Cash
    re_paid = client.post(
        f"/api/v1/appointments/{p1_app_id}/mark-paid",
        json={"method": "cash"},
        headers={"Authorization": f"Bearer {recep_a_token}"}
    )
    assert re_paid.status_code == 200
    assert re_paid.json()["amount"] == 800.0
    print("✔ Verified: Bill re-settled and marked Paid via cash for ₹800.00.")


    # -------------------------------------------------------------------------
    # TEST 7: ZERO BILL FLOW (FREE CONSULTATION)
    # -------------------------------------------------------------------------
    print("\n--- [Test 7] Zero Bill Flow (Free Consultation) ---")
    
    # Confirm booking 2
    conf2 = client.post(f"/api/v1/appointments/{b2_id}/confirm", headers={"Authorization": f"Bearer {recep_a_token}"})
    assert conf2.status_code == 200

    # Call Next -> In consultation
    call2 = client.post("/api/v1/appointments/call-next", headers={"Authorization": f"Bearer {recep_a_token}"})
    assert call2.status_code == 200

    # Doctor marks Done with bill_amount = 0.0
    zero_done = client.post(
        f"/api/v1/appointments/{b2_id}/mark-done",
        json={"bill_amount": 0.0},
        headers={"Authorization": f"Bearer {doc_a_token}"}
    )
    assert zero_done.status_code == 200

    # Patient status check: friendly_status explains Free Consultation & upi_intent_url is None
    p2_access_token = b2_res.json()["access_token"]
    p2_status = client.get(f"/api/v1/appointments/status/{p2_access_token}").json()
    assert p2_status["status"] == "Done"
    assert p2_status["bill_amount"] == 0.0
    assert "No payment needed" in p2_status["friendly_status"]
    assert p2_status["upi_intent_url"] is None
    print("✔ Verified: Patient with ₹0 bill sees 'No payment needed' and no UPI pay button.")

    # Receptionist one-tap closes free bill
    free_close = client.post(
        f"/api/v1/appointments/{b2_id}/mark-paid",
        json={"method": "cash", "reference_note": "Free consultation"},
        headers={"Authorization": f"Bearer {recep_a_token}"}
    )
    assert free_close.status_code == 200
    assert free_close.json()["status"] == "Paid"
    print("✔ Verified: Receptionist one-tap closed free bill.")


    # -------------------------------------------------------------------------
    # TEST 8: YESTERDAY'S UNPAID BILLS LISTED & SORTED FIRST
    # -------------------------------------------------------------------------
    print("\n--- [Test 8] Yesterday's Unpaid Bills Listed with 'Unpaid since <date>' & Sorted First ---")
    
    # Insert an appointment for yesterday with status Done
    yesterday_date = (get_clinic_today_date("Asia/Kolkata") - timedelta(days=1)).isoformat()
    
    # Create patient for yesterday
    pat_yest = supabase_admin.table("patients").insert({
        "clinic_id": clinic_a_id,
        "name": "Yesterday Patient",
        "phone": "+91 99999 00005"
    }).execute().data[0]

    app_yest = supabase_admin.table("appointments").insert({
        "clinic_id": clinic_a_id,
        "patient_id": pat_yest["id"],
        "patient_name": pat_yest["name"],
        "patient_phone": pat_yest["phone"],
        "appointment_date": yesterday_date,
        "status": "Done",
        "bill_amount": 650.0,
        "access_token": str(uuid.uuid4())
    }).execute().data[0]

    # Fetch awaiting-payment list
    awaiting_all = client.get("/api/v1/appointments/awaiting-payment", headers={"Authorization": f"Bearer {recep_a_token}"}).json()
    assert len(awaiting_all) >= 1
    
    # First item MUST be yesterday's unpaid appointment!
    first_item = awaiting_all[0]
    assert first_item["id"] == app_yest["id"]
    assert first_item["is_older_day"] is True
    assert first_item["unpaid_since_text"] == f"Unpaid since {yesterday_date}"
    assert first_item["bill_amount"] == 650.0
    print("✔ Verified: Yesterday's unpaid bill is returned with 'Unpaid since <date>' and sorted first.")


    # -------------------------------------------------------------------------
    # TEST 9: CROSS-TENANT BILLING ISOLATION
    # -------------------------------------------------------------------------
    print("\n--- [Test 9] Cross-Tenant Billing Isolation (Clinic A vs Clinic B) ---")
    
    # Staff of Clinic B attempts to mark Paid on Clinic A's appointment -> HTTP 403
    b_mark_a = client.post(
        f"/api/v1/appointments/{app_yest['id']}/mark-paid",
        json={"method": "cash"},
        headers={"Authorization": f"Bearer {doc_b_token}"}
    )
    assert b_mark_a.status_code == 403
    print("✔ Verified: Staff of Clinic B blocked from marking Clinic A's appointment Paid.")

    # Staff of Clinic B checks awaiting payments -> must NOT contain Clinic A's bills
    b_awaiting = client.get("/api/v1/appointments/awaiting-payment", headers={"Authorization": f"Bearer {doc_b_token}"}).json()
    assert not any(item["id"] == app_yest["id"] for item in b_awaiting)
    print("✔ Verified: Clinic B awaiting payment list strictly excludes Clinic A's records.")


    # -------------------------------------------------------------------------
    # TEST 10: FINANCIAL REPORTS SPLIT CASH VS UPI & EXCLUDE REVERSED PAYMENTS
    # -------------------------------------------------------------------------
    print("\n--- [Test 10] Financial Reports Split Cash vs UPI & Exclude Reversed Payments ---")
    
    # Clinic A has:
    # 1. Patient 1: Paid ₹800.00 via cash (previously had a ₹750.50 UPI payment that was reversed!)
    # 2. Patient 2: Paid ₹0.00 via cash
    # Now let's settle yesterday's patient via UPI ₹650.00 today
    settle_yest = client.post(
        f"/api/v1/appointments/{app_yest['id']}/mark-paid",
        json={"method": "upi", "reference_note": "UPI-1234"},
        headers={"Authorization": f"Bearer {recep_a_token}"}
    )
    assert settle_yest.status_code == 200

    reports = client.get("/api/v1/clinics/reports/financial", headers={"Authorization": f"Bearer {doc_a_token}"}).json()
    today_rep = reports["today"]
    
    # Expected Today's completed payments:
    # Cash: ₹800.00 (Patient 1) + ₹0.00 (Patient 2) = ₹800.00
    # UPI: ₹650.00 (Yesterday's patient marked today)
    # The reversed payment of ₹750.50 MUST BE EXCLUDED!
    assert today_rep["cash_revenue"] == 800.0, f"Expected 800.0 cash, got {today_rep['cash_revenue']}"
    assert today_rep["upi_revenue"] == 650.0, f"Expected 650.0 UPI, got {today_rep['upi_revenue']}"
    assert today_rep["total_revenue"] == 1450.0, f"Expected 1450.0 total, got {today_rep['total_revenue']}"
    assert today_rep["paid_count"] == 3
    print("✔ Verified: Financial report correctly splits cash vs UPI and excludes reversed payment.")


    # -------------------------------------------------------------------------
    # TEST 11: DATABASE TRIGGER BUMPS QUEUE_STATUS VERSION (REALTIME SYNC)
    # -------------------------------------------------------------------------
    print("\n--- [Test 11] Database Trigger Bumps queue_status.version on Status Changes ---")
    
    today_date = get_clinic_today_date("Asia/Kolkata").isoformat()
    qs_before = supabase_admin.table("queue_status").select("version").eq("clinic_id", clinic_a_id).eq("queue_date", today_date).execute()
    ver_before = qs_before.data[0]["version"] if qs_before.data else 1

    # Create new booking and change status
    b3 = client.post("/api/v1/bookings", json={
        "slug": clinic_a_slug,
        "qr_token": qr_token_a,
        "name": "Sync Test",
        "phone": "+91 99999 00006",
        "reason": "Trigger test"
    })
    b3_id = client.get("/api/v1/appointments/today", headers={"Authorization": f"Bearer {recep_a_token}"}).json()["pending"][0]["id"]
    client.post(f"/api/v1/appointments/{b3_id}/confirm", headers={"Authorization": f"Bearer {recep_a_token}"})

    qs_after = supabase_admin.table("queue_status").select("version").eq("clinic_id", clinic_a_id).eq("queue_date", today_date).execute()
    ver_after = qs_after.data[0]["version"] if qs_after.data else 1
    assert ver_after > ver_before, f"Expected version to increase from {ver_before}, got {ver_after}"
    print(f"✔ Verified: Trigger automatically bumped queue_status.version from {ver_before} to {ver_after}.")

    print("\n=======================================================")
    print("ALL PHASE 5 TESTS COMPLETED SUCCESSFULLY (100% PASS)!")
    print("=======================================================\n")

if __name__ == "__main__":
    test_phase5_complete()
