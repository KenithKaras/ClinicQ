#!/usr/bin/env python3
"""
ClinicQ Phase 7b: RPC Functions Lockdown Test
Tests that calling public PostgreSQL functions via /rest/v1/rpc as:
- Anonymous
- Receptionist
- Owner (including cross-clinic IDs)
is STRICTLY DENIED for all domain and maintenance functions:
1. generate_next_token
2. call_next_token
3. requeue_noshow_token
4. anonymize_patient_data
5. close_stale_daily_appointments
6. claim_outbox_batch
7. fn_bump_queue_status_version
8. prevent_audit_log_modification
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

def test_rpc_lockdown():
    print("\n=======================================================")
    print("STARTING TEST: POSTGRESQL RPC FUNCTIONS LOCKDOWN")
    print("=======================================================\n")

    # Setup: Register Clinic A and Clinic B
    tag_a = uuid.uuid4().hex[:6]
    clinic_a_slug = f"rpc-clinic-a-{tag_a}"
    doc_a_email = f"doc.a.{tag_a}@test.com"
    recep_a_email = f"recep.a.{tag_a}@test.com"
    password = "StrongPassword123!"

    reg_a = client.post("/api/v1/auth/register-clinic", json={
        "clinic_name": f"RPC Clinic A {tag_a}",
        "slug": clinic_a_slug,
        "doctor_name": "Dr. A",
        "email": doc_a_email,
        "password": password,
        "phone": "+91 99999 00001",
        "timezone": "Asia/Kolkata",
    })
    assert reg_a.status_code in (200, 201)
    clinic_a_id = reg_a.json()["clinic"]["id"]

    # Log in Doctor A
    clean_anon = create_client(settings.SUPABASE_URL, settings.SUPABASE_ANON_KEY)
    doc_a_login = clean_anon.auth.sign_in_with_password({"email": doc_a_email, "password": password})
    doc_a_token = doc_a_login.session.access_token

    # Create Receptionist A
    staff_a = client.post(
        "/api/v1/auth/staff",
        json={
            "full_name": "Recep A",
            "email": recep_a_email,
            "password": password,
            "phone": "+91 99999 00002",
            "role": "receptionist",
        },
        headers={"Authorization": f"Bearer {doc_a_token}"}
    )
    assert staff_a.status_code in (200, 201)

    # Log in Receptionist A
    recep_a_login = clean_anon.auth.sign_in_with_password({"email": recep_a_email, "password": password})
    recep_a_token = recep_a_login.session.access_token

    # Register Clinic B (Target for cross-clinic tests)
    tag_b = uuid.uuid4().hex[:6]
    clinic_b_slug = f"rpc-clinic-b-{tag_b}"
    doc_b_email = f"doc.b.{tag_b}@test.com"

    reg_b = client.post("/api/v1/auth/register-clinic", json={
        "clinic_name": f"RPC Clinic B {tag_b}",
        "slug": clinic_b_slug,
        "doctor_name": "Dr. B",
        "email": doc_b_email,
        "password": password,
        "phone": "+91 99999 00003",
        "timezone": "Asia/Kolkata",
    })
    assert reg_b.status_code in (200, 201)
    clinic_b_id = reg_b.json()["clinic"]["id"]

    # Functions to test via PostgREST /rest/v1/rpc/{func_name}
    locked_functions = [
        ("generate_next_token", {"p_clinic_id": clinic_a_id, "p_token_date": "2026-11-15", "p_appointment_id": str(uuid.uuid4())}),
        ("generate_next_token", {"p_clinic_id": clinic_b_id, "p_token_date": "2026-11-15", "p_appointment_id": str(uuid.uuid4())}), # Cross-clinic
        ("call_next_token", {"p_clinic_id": clinic_a_id}),
        ("call_next_token", {"p_clinic_id": clinic_b_id}), # Cross-clinic
        ("requeue_noshow_token", {"p_clinic_id": clinic_a_id, "p_appointment_id": str(uuid.uuid4())}),
        ("anonymize_patient_data", {"p_patient_id": str(uuid.uuid4()), "p_clinic_id": clinic_a_id}),
        ("anonymize_patient_data", {"p_patient_id": str(uuid.uuid4()), "p_clinic_id": clinic_b_id}), # Cross-clinic
        ("close_stale_daily_appointments", {}),
        ("claim_outbox_batch", {"p_batch_size": 10, "p_timeout_seconds": 300}),
        ("fn_bump_queue_status_version", {}),
        ("prevent_audit_log_modification", {}),
    ]

    rpc_base_url = f"{settings.SUPABASE_URL}/rest/v1/rpc"

    callers = [
        ("Anonymous", None),
        ("Receptionist A", recep_a_token),
        ("Owner A", doc_a_token),
    ]

    total_checks = 0
    passed_checks = 0

    print(f"{'Caller':15} | {'Function':30} | {'Status':8} | {'Outcome'}")
    print("-" * 75)

    with httpx.Client(timeout=10.0) as http_client:
        for caller_name, token in callers:
            headers = {
                "apikey": settings.SUPABASE_ANON_KEY,
                "Content-Type": "application/json",
            }
            if token:
                headers["Authorization"] = f"Bearer {token}"

            for func_name, params in locked_functions:
                total_checks += 1
                url = f"{rpc_base_url}/{func_name}"
                resp = http_client.post(url, json=params, headers=headers)

                # Expect either 401 Unauthorized, 403 Forbidden, or 404 (PGRST202: Not found in schema cache for this role)
                # Any 200/201 response is a CRITICAL SECURITY BREACH!
                is_denied = resp.status_code in (401, 403, 404)
                if is_denied:
                    passed_checks += 1
                    status_desc = f"{resp.status_code} DENIED"
                else:
                    status_desc = f"{resp.status_code} LEAK!"

                print(f"{caller_name:15} | {func_name:30} | {resp.status_code:8} | {status_desc}")
                assert is_denied, f"CRITICAL SECURITY LEAK: Function '{func_name}' callable by {caller_name}! Status {resp.status_code}: {resp.text}"

    print("-" * 75)
    print(f"Total RPC Security Checks: {passed_checks}/{total_checks} DENIED (100% SUCCESS)\n")

if __name__ == "__main__":
    test_rpc_lockdown()
