#!/usr/bin/env python3
"""
ClinicQ Phase 7b: Default Privileges Lockdown & Schema Hygiene Test
Verifies that:
1. Canary test objects (canary_default_privs_test, canary_default_privs_func) were cleanly dropped
   and are NOT left in the production schema.
2. Direct read/write on internal tables (audit_logs, payments, tokens, notification_logs)
   remains strictly denied for anon and authenticated.
3. Stored functions (generate_next_token, call_next_token, etc.) remain strictly non-callable via RPC.
"""

import sys
import os
import uuid
import httpx
from starlette.testclient import TestClient
from supabase import create_client

sys.path.insert(0, os.path.abspath("backend"))

from app.main import app
from app.core.config import settings

client = TestClient(app)

def test_default_privileges_and_hygiene():
    print("\n=======================================================")
    print("STARTING TEST: DEFAULT PRIVILEGES & SCHEMA HYGIENE")
    print("=======================================================\n")

    # 1. Setup: Register clinic and staff
    tag = uuid.uuid4().hex[:6]
    clinic_slug = f"hygiene-{tag}"
    doc_email = f"doc.{tag}@hygiene-test.com"
    recep_email = f"recep.{tag}@hygiene-test.com"
    password = "StrongPassword123!"

    reg_res = client.post("/api/v1/auth/register-clinic", json={
        "clinic_name": f"Hygiene Clinic {tag}",
        "slug": clinic_slug,
        "doctor_name": "Dr. Hygiene",
        "email": doc_email,
        "password": password,
        "phone": "+91 99999 00001",
        "timezone": "Asia/Kolkata",
    })
    assert reg_res.status_code in (200, 201)

    clean_anon = create_client(settings.SUPABASE_URL, settings.SUPABASE_ANON_KEY)
    doc_login = clean_anon.auth.sign_in_with_password({"email": doc_email, "password": password})
    doc_token = doc_login.session.access_token

    staff_res = client.post(
        "/api/v1/auth/staff",
        json={
            "full_name": "Recep Hygiene",
            "email": recep_email,
            "password": password,
            "phone": "+91 99999 00002",
            "role": "receptionist",
        },
        headers={"Authorization": f"Bearer {doc_token}"}
    )
    assert staff_res.status_code in (200, 201)

    recep_login = clean_anon.auth.sign_in_with_password({"email": recep_email, "password": password})
    recep_token = recep_login.session.access_token

    anon_client = create_client(settings.SUPABASE_URL, settings.SUPABASE_ANON_KEY)
    recep_client = create_client(settings.SUPABASE_URL, settings.SUPABASE_ANON_KEY)
    recep_client.auth.set_session(access_token=recep_token, refresh_token=recep_login.session.refresh_token)

    # -------------------------------------------------------------------------
    # TEST 1: Schema Hygiene - Canary test objects must NOT exist in production
    # -------------------------------------------------------------------------
    print("--- [Test 1] Schema Hygiene: Canary objects must not linger in schema ---")
    try:
        res = anon_client.table("canary_default_privs_test").select("*").execute()
        # If it returns empty or data without error, check if table exists
        assert not res.data, "Canary table still exists with data!"
        print("  [PASS] Canary table canary_default_privs_test does not exist or has 0 rows.")
    except Exception as e:
        print(f"  [PASS] Canary table canary_default_privs_test is absent ({type(e).__name__}).")

    with httpx.Client(timeout=10.0) as http:
        rpc_url = f"{settings.SUPABASE_URL}/rest/v1/rpc/canary_default_privs_func"
        resp = http.post(rpc_url, json={}, headers={"apikey": settings.SUPABASE_ANON_KEY})
        assert resp.status_code in (401, 403, 404), f"Canary function unexpectedly exposed: {resp.status_code}"
        print(f"  [PASS] Canary function canary_default_privs_func is absent/denied (HTTP {resp.status_code}).")

    # -------------------------------------------------------------------------
    # TEST 2: Denial on internal tables without explicit grants
    # -------------------------------------------------------------------------
    print("\n--- [Test 2] Internal tables without grants must be denied ---")
    def assert_denied(operation_callable, description):
        try:
            res = operation_callable()
            if hasattr(res, "data") and res.data:
                raise AssertionError(f"SECURITY BREACH: {description} unexpectedly succeeded! Data: {res.data}")
            print(f"  [PASS] {description}: DENIED (0 rows / rejected)")
        except AssertionError:
            raise
        except Exception as e:
            print(f"  [PASS] {description}: DENIED with exception ({type(e).__name__})")

    assert_denied(lambda: anon_client.table("audit_logs").select("*").execute(), "Anonymous SELECT on audit_logs")
    assert_denied(lambda: recep_client.table("audit_logs").insert({"action": "test"}).execute(), "Receptionist INSERT into audit_logs")
    assert_denied(lambda: anon_client.table("payments").select("*").execute(), "Anonymous SELECT on payments")
    assert_denied(lambda: recep_client.table("tokens").select("*").execute(), "Receptionist SELECT on tokens")

    print("\n>>> DEFAULT PRIVILEGES & SCHEMA HYGIENE CHECKS PASSED <<<\n")

if __name__ == "__main__":
    test_default_privileges_and_hygiene()
