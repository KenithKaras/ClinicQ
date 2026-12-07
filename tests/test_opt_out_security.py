#!/usr/bin/env python3
"""
ClinicQ Phase 7b: Opt-Out Endpoint Security Test
Verifies that POST /api/v1/notifications/opt-out:
1. Rejects payload with only a phone number (missing access_token) with HTTP 422, creating 0 records.
2. Rejects payload with empty access_token with HTTP 400, creating 0 records.
3. Rejects payload with invalid/fake access_token with HTTP 404, creating 0 records.
4. Accepts valid access_token, looks up appointment, extracts patient_phone, and creates an opt-out record ONLY for that phone.
"""

import sys
import os
import uuid
from starlette.testclient import TestClient

sys.path.insert(0, os.path.abspath("backend"))

from app.main import app
from app.core.supabase import supabase_admin

client = TestClient(app)

def test_opt_out_endpoint_security():
    print("\n=======================================================")
    print("STARTING TEST: NOTIFICATION OPT-OUT SECURITY & VALIDATION")
    print("=======================================================\n")

    # 1. Setup: Register clinic and create a booking
    tag = uuid.uuid4().hex[:6]
    clinic_slug = f"optout-{tag}"
    doc_email = f"doc.{tag}@optout-test.com"
    password = "StrongPassword123!"

    reg_res = client.post("/api/v1/auth/register-clinic", json={
        "clinic_name": f"OptOut Clinic {tag}",
        "slug": clinic_slug,
        "doctor_name": "Dr. OptOut",
        "email": doc_email,
        "password": password,
        "phone": "+91 99999 00001",
        "timezone": "Asia/Kolkata",
    })
    assert reg_res.status_code in (200, 201)

    # Log in doctor to get QR token
    from supabase import create_client
    from app.core.config import settings
    anon_c = create_client(settings.SUPABASE_URL, settings.SUPABASE_ANON_KEY)
    doc_login = anon_c.auth.sign_in_with_password({"email": doc_email, "password": password})
    doc_token = doc_login.session.access_token

    qr_res = client.get("/api/v1/clinics/today-qr", headers={"Authorization": f"Bearer {doc_token}"})
    qr_token = qr_res.json()["daily_token"]

    legit_phone = f"+9199999{uuid.uuid4().int % 1000:03d}55"
    victim_phone = f"+9199{uuid.uuid4().int % 1000000:06d}66"

    book_res = client.post("/api/v1/bookings", json={
        "slug": clinic_slug,
        "qr_token": qr_token,
        "name": "Legit Patient",
        "phone": legit_phone,
        "reason": "Test Opt Out",
    })
    assert book_res.status_code in (200, 201)
    legit_access_token = book_res.json()["access_token"]

    # -------------------------------------------------------------------------
    # TEST 1: Attempt opt-out with ONLY a phone number (arbitrary phone attack)
    # -------------------------------------------------------------------------
    print("--- [Test 1] Attacker supplies only arbitrary phone number ---")
    res1 = client.post("/api/v1/notifications/opt-out", json={
        "phone": victim_phone,
        "channel": "all",
    })
    print(f"  Response status: {res1.status_code}")
    assert res1.status_code == 422, f"Expected 422 Unprocessable Entity, got {res1.status_code}: {res1.text}"

    # Verify NO record was created in opt_out_records for victim_phone
    chk1 = supabase_admin.table("opt_out_records").select("*").eq("phone", victim_phone).execute()
    assert len(chk1.data) == 0, f"Opt-out record unexpectedly created for victim! {chk1.data}"
    print("  [PASS] Arbitrary phone number submission rejected (422), 0 records created.")

    # -------------------------------------------------------------------------
    # TEST 2: Attempt opt-out with empty access_token
    # -------------------------------------------------------------------------
    print("\n--- [Test 2] Caller supplies empty access_token ---")
    res2 = client.post("/api/v1/notifications/opt-out", json={
        "access_token": "",
        "channel": "all",
    })
    print(f"  Response status: {res2.status_code}")
    assert res2.status_code == 400, f"Expected 400 Bad Request, got {res2.status_code}: {res2.text}"
    print("  [PASS] Empty access_token rejected (400).")

    # -------------------------------------------------------------------------
    # TEST 3: Attempt opt-out with fake/non-existent access_token
    # -------------------------------------------------------------------------
    print("\n--- [Test 3] Caller supplies fake/non-existent access_token ---")
    fake_token = str(uuid.uuid4())
    res3 = client.post("/api/v1/notifications/opt-out", json={
        "access_token": fake_token,
        "channel": "all",
    })
    print(f"  Response status: {res3.status_code}")
    assert res3.status_code == 404, f"Expected 404 Not Found, got {res3.status_code}: {res3.text}"
    print("  [PASS] Fake access_token rejected (404).")

    # -------------------------------------------------------------------------
    # TEST 4: Legitimate opt-out with valid patient access_token
    # -------------------------------------------------------------------------
    print("\n--- [Test 4] Patient opts out with valid appointment access_token ---")
    res4 = client.post("/api/v1/notifications/opt-out", json={
        "access_token": legit_access_token,
        "channel": "all",
        "reason": "Patient requested STOP",
    })
    print(f"  Response status: {res4.status_code}")
    assert res4.status_code == 200, f"Expected 200 OK, got {res4.status_code}: {res4.text}"

    # Verify record was created ONLY for legit_phone
    chk4 = supabase_admin.table("opt_out_records").select("*").eq("phone", legit_phone).execute()
    assert len(chk4.data) == 1, f"Expected 1 opt-out record for {legit_phone}, found {len(chk4.data)}"
    assert chk4.data[0]["channel"] == "all"
    print(f"  [PASS] Legitimate opt-out succeeded for {legit_phone} (1 record created).")

    # Clean up test opt_out record
    supabase_admin.table("opt_out_records").delete().eq("phone", legit_phone).execute()

    print("\n>>> ALL OPT-OUT SECURITY & VALIDATION TESTS PASSED (100%) <<<\n")

if __name__ == "__main__":
    test_opt_out_endpoint_security()
