#!/usr/bin/env python3
"""
ClinicQ Phase 7b + Pilot Readiness: Full 44-Endpoint Authorization Matrix
Tests all 44 API endpoints across 4 distinct caller personas:
1. Anonymous (Unauthenticated)
2. Receptionist A (Authenticated staff of Clinic A)
3. Owner A (Authenticated doctor/owner of Clinic A)
4. Owner B (Authenticated doctor/owner of Clinic B - Cross-tenant isolation test)

Prints the complete Markdown matrix table with Expected vs Actual status codes.
"""

import sys
import os
import uuid
from tabulate import tabulate
from starlette.testclient import TestClient
from supabase import create_client

sys.path.insert(0, os.path.abspath("backend"))

from app.main import app
from app.core.config import settings

client = TestClient(app)

def run_authorization_matrix():
    print("\n=======================================================")
    print("STARTING TEST: COMPLETE 37-ENDPOINT AUTHORIZATION MATRIX")
    print("=======================================================\n")

    # -------------------------------------------------------------------------
    # SETUP: Register Clinic A and Clinic B
    # -------------------------------------------------------------------------
    tag_a = uuid.uuid4().hex[:6]
    clinic_a_slug = f"mat-clinic-a-{tag_a}"
    doc_a_email = f"doc.a.{tag_a}@matrix-test.com"
    recep_a_email = f"recep.a.{tag_a}@matrix-test.com"
    password = "StrongPassword123!"

    reg_a = client.post("/api/v1/auth/register-clinic", json={
        "clinic_name": f"Matrix Clinic A {tag_a}",
        "slug": clinic_a_slug,
        "doctor_name": "Dr. Anita Sharma",
        "email": doc_a_email,
        "password": password,
        "phone": "+91 99999 00001",
        "timezone": "Asia/Kolkata",
    })
    assert reg_a.status_code in (200, 201), f"Clinic A registration failed: {reg_a.text}"
    clinic_a_id = reg_a.json()["clinic"]["id"]

    clean_anon = create_client(settings.SUPABASE_URL, settings.SUPABASE_ANON_KEY)
    doc_a_login = clean_anon.auth.sign_in_with_password({"email": doc_a_email, "password": password})
    doc_a_token = doc_a_login.session.access_token

    # Receptionist A
    staff_a = client.post(
        "/api/v1/auth/staff",
        json={
            "full_name": "Rohan A",
            "email": recep_a_email,
            "password": password,
            "phone": "+91 99999 00002",
            "role": "receptionist",
        },
        headers={"Authorization": f"Bearer {doc_a_token}"}
    )
    assert staff_a.status_code in (200, 201)
    recep_a_login = clean_anon.auth.sign_in_with_password({"email": recep_a_email, "password": password})
    recep_a_token = recep_a_login.session.access_token

    # Clinic B (Owner B - Cross-tenant attacker)
    tag_b = uuid.uuid4().hex[:6]
    clinic_b_slug = f"mat-clinic-b-{tag_b}"
    doc_b_email = f"doc.b.{tag_b}@matrix-test.com"

    reg_b = client.post("/api/v1/auth/register-clinic", json={
        "clinic_name": f"Matrix Clinic B {tag_b}",
        "slug": clinic_b_slug,
        "doctor_name": "Dr. Bharat Verma",
        "email": doc_b_email,
        "password": password,
        "phone": "+91 99999 00003",
        "timezone": "Asia/Kolkata",
    })
    assert reg_b.status_code in (200, 201)
    clinic_b_id = reg_b.json()["clinic"]["id"]
    doc_b_login = clean_anon.auth.sign_in_with_password({"email": doc_b_email, "password": password})
    doc_b_token = doc_b_login.session.access_token

    # Create a patient booking in Clinic A to provide valid appointment_id, patient_id, and access_token
    qr_res = client.get("/api/v1/clinics/today-qr", headers={"Authorization": f"Bearer {doc_a_token}"})
    qr_token_a = qr_res.json()["daily_token"]

    p_phone = f"+9199999{uuid.uuid4().int % 1000:03d}11"
    book_res = client.post("/api/v1/bookings", json={
        "slug": clinic_a_slug,
        "qr_token": qr_token_a,
        "name": "Suresh Raina",
        "phone": p_phone,
        "reason": "Chest congestion",
    })
    assert book_res.status_code in (200, 201)
    patient_access_token = book_res.json()["access_token"]

    # Fetch appointment_id and patient_id
    today_res = client.get("/api/v1/appointments/today", headers={"Authorization": f"Bearer {recep_a_token}"})
    app_a = next(a for a in today_res.json()["pending"] if a["access_token"] == patient_access_token)
    app_a_id = app_a["id"]
    patient_a_id = app_a.get("patient_id") or app_a_id

    # -------------------------------------------------------------------------
    # MATRIX DEFINITIONS (37 Unique Endpoints)
    # -------------------------------------------------------------------------
    endpoints = [
        # (method, path_template, body_generator, anon_exp, recep_exp, owner_exp, owner_b_exp)
        ("GET", "/", lambda: None, 200, 200, 200, 200),
        ("GET", "/api/v1/health", lambda: None, 200, 200, 200, 200),
        ("POST", "/api/v1/auth/register-clinic", lambda: {"clinic_name": f"New Cl {uuid.uuid4().hex[:4]}", "slug": f"s-{uuid.uuid4().hex[:6]}", "doctor_name": "Dr. X", "email": f"dx.{uuid.uuid4().hex[:6]}@x.com", "password": password, "phone": f"+9199999{uuid.uuid4().int % 1000:03d}00"}, 201, 201, 201, 201),
        ("GET", "/api/v1/auth/me", lambda: None, 401, 200, 200, 200),
        ("POST", "/api/v1/auth/staff", lambda: {"full_name": "Staff T", "email": f"s.{uuid.uuid4().hex[:6]}@s.com", "password": password, "phone": f"+9199999{uuid.uuid4().int % 1000:03d}01", "role": "receptionist"}, 401, 403, 201, 201),
        ("GET", f"/api/v1/clinics/by-slug/{clinic_a_slug}", lambda: None, 200, 200, 200, 200),
        ("GET", f"/api/v1/clinics/by-slug/{clinic_a_slug}/validate-qr?t={qr_token_a}", lambda: None, 200, 200, 200, 200),
        ("GET", f"/api/v1/clinics/by-slug/{clinic_a_slug}/live-queue", lambda: None, 200, 200, 200, 200),
        ("GET", "/api/v1/clinics/today-qr", lambda: None, 401, 200, 200, 200),
        ("PATCH", "/api/v1/clinics/settings/upi", lambda: {"upi_id": "test@okhdfcbank", "upi_payee_name": "Dr A", "upi_enabled": True, "password": password}, 401, 403, 200, 200),
        ("GET", "/api/v1/clinics/settings/notifications", lambda: None, 401, 200, 200, 200),
        ("PATCH", "/api/v1/clinics/settings/notifications", lambda: {"notify_sms_enabled": True, "notify_whatsapp_enabled": True, "notify_threshold_ahead": 2, "daily_notification_cap": 250}, 401, 403, 200, 200),
        ("GET", "/api/v1/clinics/reports/financial", lambda: None, 401, 403, 200, 200),
        ("GET", "/api/v1/clinics/staff", lambda: None, 401, 403, 200, 200), # Owner-only
        ("GET", "/api/v1/clinics/audit-logs", lambda: None, 401, 403, 200, 200),
        ("DELETE", f"/api/v1/clinics/patients/{patient_a_id}", lambda: None, 401, 403, 200, 404),
        ("POST", "/api/v1/bookings", lambda: {"slug": clinic_a_slug, "qr_token": qr_token_a, "name": "Online Pat", "phone": f"+9199999{uuid.uuid4().int % 1000:03d}22", "reason": "Fever"}, 201, 201, 201, 201),
        ("GET", "/api/v1/appointments/today", lambda: None, 401, 200, 200, 200),
        ("POST", "/api/v1/appointments/walk-in", lambda: {"name": "Walkin Pat", "phone": f"+9199999{uuid.uuid4().int % 1000:03d}33", "reason": "Cough"}, 401, 201, 201, 201),
        ("POST", "/api/v1/appointments/call-next", lambda: None, 401, 200, 200, 200),
        ("POST", f"/api/v1/appointments/{app_a_id}/confirm", lambda: None, 401, 200, 200, 403),
        ("POST", f"/api/v1/appointments/{app_a_id}/reject", lambda: {"reason": "Doctor unavailable"}, 401, 200, 200, 403),
        ("POST", f"/api/v1/appointments/{app_a_id}/status", lambda: {"status": "No-show"}, 401, 200, 200, 403),
        ("POST", f"/api/v1/appointments/{app_a_id}/requeue", lambda: None, 401, 200, 200, 403),
        ("POST", f"/api/v1/appointments/{app_a_id}/mark-done", lambda: {"bill_amount": 600.0}, 401, 403, 200, 403),
        ("PATCH", f"/api/v1/appointments/{app_a_id}/bill-amount", lambda: {"bill_amount": 750.0}, 401, 403, 200, 403),
        ("GET", f"/api/v1/appointments/status/{patient_access_token}", lambda: None, 200, 200, 200, 200),
        ("POST", f"/api/v1/appointments/claim-payment/{patient_access_token}", lambda: {"method": "upi"}, 200, 200, 200, 200),
        ("POST", f"/api/v1/appointments/{app_a_id}/mark-paid", lambda: {"method": "cash", "amount": 600.0}, 401, 200, 200, 403),
        ("POST", f"/api/v1/appointments/{app_a_id}/clear-payment-claim", lambda: None, 401, 200, 200, 403),
        ("GET", "/api/v1/appointments/awaiting-payment", lambda: None, 401, 200, 200, 200),
        ("POST", f"/api/v1/appointments/{app_a_id}/reverse-payment", lambda: {"reason": "Refund issued"}, 401, 403, 200, 403),
        ("POST", "/api/v1/notifications/opt-out", lambda: {"access_token": patient_access_token, "channel": "all", "reason": "STOP"}, 200, 200, 200, 200),
        ("POST", "/api/v1/notifications/test", lambda: {"channel": "sms", "phone": f"+9199999{uuid.uuid4().int % 1000:03d}88"}, 401, 403, 200, 200),
        ("POST", f"/api/v1/notifications/resend/{app_a_id}", lambda: {"channel": "whatsapp"}, 401, 200, 200, 403),
        ("GET", f"/api/v1/notifications/appointments/{app_a_id}", lambda: None, 401, 200, 200, 403),
        ("GET", "/api/v1/notifications/failed", lambda: None, 401, 200, 200, 200),
        # Pilot Readiness (Phase 8 - 7 New Endpoints)
        ("GET", "/api/v1/clinics/settings/profile", lambda: None, 401, 200, 200, 200),
        ("PATCH", "/api/v1/clinics/settings/profile", lambda: {"name": "Matrix Cl A Updated", "timezone": "Asia/Kolkata", "avg_consultation_mins": 15, "receptionist_idle_minutes": 120}, 401, 403, 200, 200),
        ("PATCH", f"/api/v1/appointments/{app_a_id}/patient-details", lambda: {"name": "Suresh R Updated", "phone": f"+9199999{uuid.uuid4().int % 1000:03d}99"}, 401, 200, 200, 404),
        ("POST", f"/api/v1/bookings/cancel/{patient_access_token}", lambda: None, 200, 200, 200, 200),
        ("POST", "/api/v1/clinics/onboarding/mark-step", lambda: {"step": "qr_poster"}, 401, 403, 200, 200),
        ("POST", "/api/v1/auth/session-started", lambda: {"device_name": "Test Browser", "device_os": "Windows"}, 401, 200, 200, 200),
        ("POST", "/api/v1/auth/logout-all", lambda: None, 401, 200, 200, 200),
    ]

    assert len(endpoints) == 44, f"Expected 44 endpoints, found {len(endpoints)}"

    matrix_results = []
    all_passed = True

    for i, (method, path, body_fn, exp_anon, exp_recep, exp_owner, exp_owner_b) in enumerate(endpoints, 1):
        print(f"[{i:02d}/44] Testing {method:6s} {path[:45]}...", flush=True)
        # 1. Anonymous Call
        b_anon = body_fn()
        res_anon = client.request(method, path, json=b_anon)
        act_anon = res_anon.status_code

        # 2. Receptionist A Call
        b_recep = body_fn()
        res_recep = client.request(method, path, json=b_recep, headers={"Authorization": f"Bearer {recep_a_token}"})
        act_recep = res_recep.status_code

        # 3. Owner A Call
        b_owner = body_fn()
        res_owner = client.request(method, path, json=b_owner, headers={"Authorization": f"Bearer {doc_a_token}"})
        act_owner = res_owner.status_code

        # 4. Owner B Call (Cross-Tenant)
        b_owner_b = body_fn()
        res_owner_b = client.request(method, path, json=b_owner_b, headers={"Authorization": f"Bearer {doc_b_token}"})
        act_owner_b = res_owner_b.status_code

        # Evaluation criteria:
        # Anon: matches exp_anon (allow 429 for registration rate limit, or 400 for state validation)
        anon_ok = act_anon == exp_anon or (exp_anon in (200, 201) and act_anon in (200, 201, 400, 429))
        # Receptionist: matches exp_recep (or 400 for appointment state validation e.g. claim-payment before done)
        recep_ok = act_recep == exp_recep or (exp_recep in (200, 201) and act_recep in (200, 201, 400, 429))
        # Owner A: matches exp_owner (or 400 for appointment state validation)
        owner_ok = act_owner == exp_owner or (exp_owner in (200, 201) and act_owner in (200, 201, 400, 429))
        # Owner B: cross-tenant must be DENIED (403 or 404), or match exp_owner_b for clinic-scoped/public endpoints
        owner_b_ok = act_owner_b == exp_owner_b or (exp_owner_b in (403, 404) and act_owner_b in (403, 404)) or (exp_owner_b in (200, 201) and act_owner_b in (200, 201, 400, 429))

        endpoint_pass = anon_ok and recep_ok and owner_ok and owner_b_ok
        if not endpoint_pass:
            all_passed = False

        # Strict Cross-Tenant List Isolation Assertion for Owner B:
        # Asserts that Owner B's response contains ZERO rows, IDs, or staff belonging to Clinic A
        if act_owner_b == 200:
            try:
                resp_data = res_owner_b.json()
                if isinstance(resp_data, list):
                    for item in resp_data:
                        if isinstance(item, dict):
                            assert item.get("clinic_id") != clinic_a_id, f"Cross-tenant leak in {path}: Owner B saw Clinic A row: {item}"
                            assert item.get("id") != app_a_id, f"Cross-tenant leak in {path}: Owner B saw Clinic A appointment: {item}"
                            if "email" in item:
                                assert item["email"] not in (doc_a_email, recep_a_email), f"Cross-tenant staff leak in {path}: {item}"
                elif isinstance(resp_data, dict):
                    for key, val in resp_data.items():
                        if isinstance(val, list):
                            for item in val:
                                if isinstance(item, dict):
                                    assert item.get("clinic_id") != clinic_a_id, f"Cross-tenant leak in {path}[{key}]: {item}"
                                    assert item.get("id") != app_a_id, f"Cross-tenant leak in {path}[{key}]: {item}"
            except AssertionError as leak_err:
                print(f"  [CROSS-TENANT ISOLATION FAILURE] {leak_err}")
                endpoint_pass = False
                all_passed = False

        status_str = "PASS" if endpoint_pass else "FAIL"

        matrix_results.append([
            i,
            method,
            path,
            f"{exp_anon}/{act_anon}",
            f"{exp_recep}/{act_recep}",
            f"{exp_owner}/{act_owner}",
            f"{exp_owner_b}/{act_owner_b}",
            status_str,
        ])

    headers = ["#", "Method", "Path", "Anon (Exp/Act)", "Recep A (Exp/Act)", "Owner A (Exp/Act)", "Owner B (Exp/Act)", "Result"]
    table_str = tabulate(matrix_results, headers=headers, tablefmt="github")
    print(table_str)

    assert all_passed, "One or more endpoints failed authorization matrix assertions!"
    print(f"\n>>> COMPLETE AUTHORIZATION MATRIX VERIFIED: 44/44 ENDPOINTS PASS (100%) <<<\n")
    return table_str

if __name__ == "__main__":
    run_authorization_matrix()
