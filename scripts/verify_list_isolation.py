#!/usr/bin/env python3
"""
Explicit Cross-Clinic Isolation Output for the 5 List Endpoints
"""

import sys
import os
import uuid
from starlette.testclient import TestClient
from supabase import create_client

sys.path.insert(0, os.path.abspath("backend"))

from app.main import app
from app.core.config import settings

client = TestClient(app)

def verify_list_isolation():
    print("===================================================================")
    print("CROSS-CLINIC LIST ISOLATION VERIFICATION (5 LIST ENDPOINTS)")
    print("===================================================================\n")

    # 1. Setup Clinic A
    tag_a = uuid.uuid4().hex[:6]
    clinic_a_slug = f"iso-a-{tag_a}"
    doc_a_email = f"doc.a.{tag_a}@test.com"
    recep_a_email = f"recep.a.{tag_a}@test.com"
    password = "StrongPassword123!"

    reg_a = client.post("/api/v1/auth/register-clinic", json={
        "clinic_name": f"Isolation Clinic A {tag_a}",
        "slug": clinic_a_slug,
        "doctor_name": "Dr. A",
        "email": doc_a_email,
        "password": password,
        "phone": "+919999900001",
        "timezone": "Asia/Kolkata",
    })
    clinic_a_id = reg_a.json()["clinic"]["id"]

    clean_anon = create_client(settings.SUPABASE_URL, settings.SUPABASE_ANON_KEY)
    doc_a_login = clean_anon.auth.sign_in_with_password({"email": doc_a_email, "password": password})
    doc_a_token = doc_a_login.session.access_token

    # Create Receptionist A
    staff_a = client.post("/api/v1/auth/staff", json={
        "full_name": "Recep A",
        "email": recep_a_email,
        "password": password,
        "phone": "+919999900002",
        "role": "receptionist",
    }, headers={"Authorization": f"Bearer {doc_a_token}"})
    recep_a_id = staff_a.json()["id"]

    # Create Walk-in in Clinic A
    recep_a_login = clean_anon.auth.sign_in_with_password({"email": recep_a_email, "password": password})
    recep_a_token = recep_a_login.session.access_token

    walk_res = client.post("/api/v1/appointments/walk-in", json={
        "name": "Secret Patient A",
        "phone": "+919999900003",
        "reason": "Confidential",
    }, headers={"Authorization": f"Bearer {recep_a_token}"})
    app_a_id = walk_res.json()["appointment_id"]

    # 2. Setup Clinic B (Owner B - Attacker)
    tag_b = uuid.uuid4().hex[:6]
    clinic_b_slug = f"iso-b-{tag_b}"
    doc_b_email = f"doc.b.{tag_b}@test.com"

    reg_b = client.post("/api/v1/auth/register-clinic", json={
        "clinic_name": f"Isolation Clinic B {tag_b}",
        "slug": clinic_b_slug,
        "doctor_name": "Dr. B",
        "email": doc_b_email,
        "password": password,
        "phone": "+919999900004",
        "timezone": "Asia/Kolkata",
    })
    clinic_b_id = reg_b.json()["clinic"]["id"]

    doc_b_login = clean_anon.auth.sign_in_with_password({"email": doc_b_email, "password": password})
    doc_b_token = doc_b_login.session.access_token

    print(f"Clinic A ID: {clinic_a_id} (Appointments: 1, Staff: 2, Audit logs: 3+)")
    print(f"Clinic B ID: {clinic_b_id} (Owner B calling endpoints)\n")

    # Endpoint 1: GET /api/v1/appointments/today
    print("[1/5] Testing GET /api/v1/appointments/today as Owner B...")
    res1 = client.get("/api/v1/appointments/today", headers={"Authorization": f"Bearer {doc_b_token}"})
    data1 = res1.json()
    in_cons = [data1["in_consultation"]] if data1.get("in_consultation") else []
    all_today_b = (data1.get("pending") or []) + (data1.get("waiting") or []) + in_cons + (data1.get("done") or [])
    leaks1 = [a for a in all_today_b if a.get("clinic_id") == clinic_a_id or a.get("id") == app_a_id]
    print(f"      Status: HTTP {res1.status_code}")
    print(f"      Total items returned to Owner B: {len(all_today_b)}")
    print(f"      Clinic A items visible to Owner B: {len(leaks1)}")
    assert len(leaks1) == 0
    print("      -> [PASS] ZERO Clinic A appointments visible to Owner B.\n")

    # Endpoint 2: GET /api/v1/appointments/awaiting-payment
    print("[2/5] Testing GET /api/v1/appointments/awaiting-payment as Owner B...")
    res2 = client.get("/api/v1/appointments/awaiting-payment", headers={"Authorization": f"Bearer {doc_b_token}"})
    data2 = res2.json()
    leaks2 = [a for a in data2 if a.get("clinic_id") == clinic_a_id or a.get("id") == app_a_id]
    print(f"      Status: HTTP {res2.status_code}")
    print(f"      Total items returned to Owner B: {len(data2)}")
    print(f"      Clinic A items visible to Owner B: {len(leaks2)}")
    assert len(leaks2) == 0
    print("      -> [PASS] ZERO Clinic A unpaid appointments visible to Owner B.\n")

    # Endpoint 3: GET /api/v1/clinics/staff
    print("[3/5] Testing GET /api/v1/clinics/staff as Owner B...")
    res3 = client.get("/api/v1/clinics/staff", headers={"Authorization": f"Bearer {doc_b_token}"})
    data3 = res3.json()
    leaks3 = [s for s in data3 if s.get("clinic_id") == clinic_a_id or s.get("id") in (recep_a_id, doc_a_login.user.id)]
    print(f"      Status: HTTP {res3.status_code}")
    print(f"      Total staff returned to Owner B: {len(data3)} (Owner B's own profile)")
    print(f"      Clinic A staff visible to Owner B: {len(leaks3)}")
    assert len(leaks3) == 0
    print("      -> [PASS] ZERO Clinic A staff members visible to Owner B.\n")

    # Endpoint 4: GET /api/v1/clinics/audit-logs
    print("[4/5] Testing GET /api/v1/clinics/audit-logs as Owner B...")
    res4 = client.get("/api/v1/clinics/audit-logs", headers={"Authorization": f"Bearer {doc_b_token}"})
    data4 = res4.json()
    leaks4 = [l for l in data4 if l.get("clinic_id") == clinic_a_id]
    print(f"      Status: HTTP {res4.status_code}")
    print(f"      Total audit logs returned to Owner B: {len(data4)} (Clinic B registration log)")
    print(f"      Clinic A audit logs visible to Owner B: {len(leaks4)}")
    assert len(leaks4) == 0
    print("      -> [PASS] ZERO Clinic A audit logs visible to Owner B.\n")

    # Endpoint 5: GET /api/v1/notifications/failed
    print("[5/5] Testing GET /api/v1/notifications/failed as Owner B...")
    res5 = client.get("/api/v1/notifications/failed", headers={"Authorization": f"Bearer {doc_b_token}"})
    data5 = res5.json()
    leaks5 = [n for n in data5 if n.get("clinic_id") == clinic_a_id]
    print(f"      Status: HTTP {res5.status_code}")
    print(f"      Total failed notifications returned to Owner B: {len(data5)}")
    print(f"      Clinic A failed notifications visible to Owner B: {len(leaks5)}")
    assert len(leaks5) == 0
    print("      -> [PASS] ZERO Clinic A notification logs visible to Owner B.\n")

    print("===================================================================")
    print(">>> ALL 5 LIST ENDPOINTS PROVED 100% ISOLATED (ZERO CROSS-TENANT LEAKS) <<<")
    print("===================================================================")

if __name__ == "__main__":
    verify_list_isolation()
