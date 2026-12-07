import sys
import os
import uuid
from starlette.testclient import TestClient

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))

from app.main import app
from app.core.supabase import supabase_admin, supabase_anon
from app.core.rate_limiter import reset_password_failures

client = TestClient(app)

def test_staff_management_complete_flow():
    print("\n=======================================================")
    print("STARTING FULL STAFF MANAGEMENT & ACCESS TEST SUITE")
    print("=======================================================")

    # 1. Register Clinic A
    uid_a = uuid.uuid4().hex[:6]
    clinic_a_slug = f"staff-clinic-{uid_a}"
    owner_a_email = f"doctor_{uid_a}@example.com"
    owner_a_pass = "DoctorPass123!Secure"
    
    print(f"\n--- [Setup] Registering Clinic A ({clinic_a_slug}) ---")
    reg_a = client.post(
        "/api/v1/auth/register-clinic",
        json={
            "clinic_name": f"Staff Clinic {uid_a}",
            "slug": clinic_a_slug,
            "doctor_name": "Dr. Rohit Sharma",
            "email": owner_a_email,
            "password": owner_a_pass,
            "phone": "+919999900071",
            "address": "123 Medical Enclave, Mumbai",
            "timezone": "Asia/Kolkata",
        },
        headers={"X-Forwarded-For": f"10.99.1.{uuid.uuid4().hex[:3]}"}
    )
    assert reg_a.status_code == 201, f"Reg A failed: {reg_a.text}"
    clinic_a_id = reg_a.json()["clinic"]["id"]
    owner_a_id = reg_a.json()["user"]["id"]

    # Sign in Owner A
    login_a = supabase_anon.auth.sign_in_with_password({"email": owner_a_email, "password": owner_a_pass})
    owner_a_token = login_a.session.access_token

    # 2. Add Receptionist A1 to Clinic A
    recep_a_email = f"recep_{uid_a}@example.com"
    recep_a_pass = "RecepPass123!Safe"
    print(f"--- [Setup] Adding Receptionist A1 ({recep_a_email}) ---")
    add_recep_res = client.post(
        "/api/v1/auth/staff",
        json={
            "full_name": "Pooja Verma",
            "email": recep_a_email,
            "password": recep_a_pass,
            "phone": "+919999900072",
            "role": "receptionist",
        },
        headers={"Authorization": f"Bearer {owner_a_token}"}
    )
    assert add_recep_res.status_code == 201, f"Add staff failed: {add_recep_res.text}"
    recep_a_id = add_recep_res.json()["id"]

    # Sign in Receptionist A1 to obtain session JWT
    login_recep = supabase_anon.auth.sign_in_with_password({"email": recep_a_email, "password": recep_a_pass})
    recep_a_token = login_recep.session.access_token

    # 3. Register Clinic B (Owner B) for Cross-Clinic Isolation Checks
    uid_b = uuid.uuid4().hex[:6]
    clinic_b_slug = f"staff-clinic-{uid_b}"
    owner_b_email = f"doctor_{uid_b}@example.com"
    owner_b_pass = "DoctorPass123!SecureB"
    print(f"--- [Setup] Registering Clinic B ({clinic_b_slug}) ---")
    reg_b = client.post(
        "/api/v1/auth/register-clinic",
        json={
            "clinic_name": f"Staff Clinic {uid_b}",
            "slug": clinic_b_slug,
            "doctor_name": "Dr. Ananya Roy",
            "email": owner_b_email,
            "password": owner_b_pass,
            "phone": "+919999900073",
            "address": "456 Park Street, Kolkata",
            "timezone": "Asia/Kolkata",
        },
        headers={"X-Forwarded-For": f"10.99.2.{uuid.uuid4().hex[:3]}"}
    )
    assert reg_b.status_code == 201, f"Reg B failed: {reg_b.text}"
    clinic_b_id = reg_b.json()["clinic"]["id"]

    login_b = supabase_anon.auth.sign_in_with_password({"email": owner_b_email, "password": owner_b_pass})
    owner_b_token = login_b.session.access_token

    # -------------------------------------------------------------------------
    # TEST 1: Owner A Lists Staff (Includes Login Emails & Correct Fields)
    # -------------------------------------------------------------------------
    print("\n--- [Test 1] Owner A Lists Staff with Server-Side Emails ---")
    list_res = client.get("/api/v1/clinics/staff", headers={"Authorization": f"Bearer {owner_a_token}"})
    assert list_res.status_code == 200, f"List failed: {list_res.text}"
    staff_items = list_res.json()
    assert len(staff_items) == 2, f"Expected 2 staff members, got: {len(staff_items)}"
    
    # Verify owner item
    owner_item = next((s for s in staff_items if s["id"] == owner_a_id), None)
    assert owner_item is not None, "Owner A not in staff list!"
    assert owner_item["email"] == owner_a_email
    assert owner_item["role"] == "owner"
    assert owner_item["is_active"] is True
    assert "created_at" in owner_item

    # Verify receptionist item
    recep_item = next((s for s in staff_items if s["id"] == recep_a_id), None)
    assert recep_item is not None, "Receptionist A1 not in staff list!"
    assert recep_item["email"] == recep_a_email
    assert recep_item["full_name"] == "Pooja Verma"
    assert recep_item["role"] == "receptionist"
    assert recep_item["is_active"] is True
    print("✔ [PASS] Owner A successfully listed clinic staff with verified login emails and attributes.")

    # -------------------------------------------------------------------------
    # TEST 2: Receptionist and Anonymous Forbidden from Listing Staff
    # -------------------------------------------------------------------------
    print("\n--- [Test 2] Receptionist and Anonymous Blocked from Staff List ---")
    recep_list_res = client.get("/api/v1/clinics/staff", headers={"Authorization": f"Bearer {recep_a_token}"})
    assert recep_list_res.status_code == 403, f"Expected 403 for receptionist, got {recep_list_res.status_code}"

    anon_list_res = client.get("/api/v1/clinics/staff")
    assert anon_list_res.status_code == 401, f"Expected 401 for anonymous, got {anon_list_res.status_code}"
    print("✔ [PASS] Receptionist blocked (HTTP 403) and Anonymous blocked (HTTP 401) from listing staff.")

    # -------------------------------------------------------------------------
    # TEST 3: Cross-Clinic Staff List Isolation (Owner B sees 0 Clinic A staff)
    # -------------------------------------------------------------------------
    print("\n--- [Test 3] Cross-Clinic Isolation for Staff List ---")
    b_list_res = client.get("/api/v1/clinics/staff", headers={"Authorization": f"Bearer {owner_b_token}"})
    assert b_list_res.status_code == 200
    b_staff = b_list_res.json()
    clinic_a_leaks = [s for s in b_staff if s["id"] in (owner_a_id, recep_a_id) or s.get("clinic_id") == clinic_a_id]
    assert len(clinic_a_leaks) == 0, f"Cross-tenant leak detected: {clinic_a_leaks}"
    print(f"✔ [PASS] Owner B sees only Clinic B staff ({len(b_staff)} items) with 0 Clinic A leakage.")

    # -------------------------------------------------------------------------
    # TEST 4: Self-Deactivation Prevention (Owner cannot deactivate themselves)
    # -------------------------------------------------------------------------
    print("\n--- [Test 4] Owner Cannot Deactivate Themselves ---")
    self_deact = client.patch(
        f"/api/v1/clinics/staff/{owner_a_id}/status",
        json={"is_active": False},
        headers={"Authorization": f"Bearer {owner_a_token}"}
    )
    assert self_deact.status_code == 400, f"Expected 400 for self-deactivation, got {self_deact.status_code}"
    assert "cannot deactivate their own account" in self_deact.json()["detail"].lower()
    print("✔ [PASS] Self-deactivation by clinic owner cleanly rejected with HTTP 400.")

    # -------------------------------------------------------------------------
    # TEST 5: Receptionist & Cross-Clinic Owner Blocked from Modifying Status
    # -------------------------------------------------------------------------
    print("\n--- [Test 5] Unauthorized Status Modification Blocked ---")
    # Receptionist attempts to deactivate
    recep_deact = client.patch(
        f"/api/v1/clinics/staff/{recep_a_id}/status",
        json={"is_active": False},
        headers={"Authorization": f"Bearer {recep_a_token}"}
    )
    assert recep_deact.status_code == 403

    # Owner B attempts to deactivate Clinic A's receptionist
    cross_deact = client.patch(
        f"/api/v1/clinics/staff/{recep_a_id}/status",
        json={"is_active": False},
        headers={"Authorization": f"Bearer {owner_b_token}"}
    )
    assert cross_deact.status_code == 404
    print("✔ [PASS] Receptionist (HTTP 403) and Cross-Clinic Owner (HTTP 404) blocked from modifying staff status.")

    # -------------------------------------------------------------------------
    # TEST 6: Owner Deactivates Receptionist & Immediate Revocation Enforced
    # -------------------------------------------------------------------------
    print("\n--- [Test 6] Owner Deactivates Receptionist & Verifies Immediate Lockout ---")
    deact_res = client.patch(
        f"/api/v1/clinics/staff/{recep_a_id}/status",
        json={"is_active": False},
        headers={"Authorization": f"Bearer {owner_a_token}"}
    )
    assert deact_res.status_code == 200, f"Deactivate failed: {deact_res.text}"
    assert deact_res.json()["is_active"] is False

    # Deactivated receptionist tries to call protected endpoints with their EXISTING token
    # 1. /auth/me -> Token rejected immediately (401 or 403)
    me_res = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {recep_a_token}"})
    assert me_res.status_code in (401, 403), f"Expected 401 or 403 for deactivated user, got {me_res.status_code}"

    # 2. /clinics/today-qr -> Token rejected immediately
    qr_res = client.get("/api/v1/clinics/today-qr", headers={"Authorization": f"Bearer {recep_a_token}"})
    assert qr_res.status_code in (401, 403), f"Expected 401 or 403 on today-qr, got {qr_res.status_code}"

    # Verify audit log for staff_deactivated
    audit_deact = supabase_admin.table("audit_logs").select("*").eq("clinic_id", clinic_a_id).eq("action", "staff_deactivated").execute()
    assert len(audit_deact.data) >= 1, "Missing staff_deactivated audit log!"
    assert audit_deact.data[0]["resource_id"] == recep_a_id
    print("✔ [PASS] Receptionist deactivated. Existing session token immediately rejected on every endpoint. Audit log verified.")

    # -------------------------------------------------------------------------
    # TEST 7: Owner Reactivates Receptionist & Access Restored
    # -------------------------------------------------------------------------
    print("\n--- [Test 7] Owner Reactivates Receptionist & Verifies Access Restored ---")
    react_res = client.patch(
        f"/api/v1/clinics/staff/{recep_a_id}/status",
        json={"is_active": True},
        headers={"Authorization": f"Bearer {owner_a_token}"}
    )
    assert react_res.status_code == 200
    assert react_res.json()["is_active"] is True

    # Reactivated receptionist can sign in and access endpoints again
    login_react = supabase_anon.auth.sign_in_with_password({"email": recep_a_email, "password": recep_a_pass})
    assert login_react.user is not None
    me_after = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {login_react.session.access_token}"})
    assert me_after.status_code == 200, f"Expected 200 after reactivation, got {me_after.status_code}"
    assert me_after.json()["user"]["is_active"] is True

    # Verify audit log for staff_reactivated
    audit_react = supabase_admin.table("audit_logs").select("*").eq("clinic_id", clinic_a_id).eq("action", "staff_reactivated").execute()
    assert len(audit_react.data) >= 1, "Missing staff_reactivated audit log!"
    print("✔ [PASS] Receptionist reactivated. Access immediately restored and audit log verified.")

    # -------------------------------------------------------------------------
    # TEST 8: Password Validation (< 10 chars rejected)
    # -------------------------------------------------------------------------
    print("\n--- [Test 8] Password Length Validation (min 10 chars) ---")
    short_pw = client.post(
        f"/api/v1/clinics/staff/{recep_a_id}/password",
        json={"new_password": "short", "owner_password": owner_a_pass},
        headers={"Authorization": f"Bearer {owner_a_token}"}
    )
    assert short_pw.status_code == 422, f"Expected 422 for short password, got {short_pw.status_code}"
    print("✔ [PASS] Password < 10 characters rejected with HTTP 422 validation error.")

    # -------------------------------------------------------------------------
    # TEST 9: Incorrect Owner Password & 5-Attempt Lockout Enforced
    # -------------------------------------------------------------------------
    print("\n--- [Test 9] Owner Password Verification & 5-Attempt Lockout ---")
    reset_password_failures(owner_a_id)

    # 4 failed password attempts return 401
    for i in range(1, 5):
        fail_res = client.post(
            f"/api/v1/clinics/staff/{recep_a_id}/password",
            json={"new_password": "BrandNewPass123!Secure", "owner_password": "WrongPassword999!"},
            headers={"Authorization": f"Bearer {owner_a_token}"}
        )
        assert fail_res.status_code == 401, f"Attempt {i} expected 401, got {fail_res.status_code}"
        assert "incorrect owner password" in fail_res.json()["detail"].lower()

    # 5th attempt: Reaches 5-attempt threshold and triggers lockout (HTTP 429)
    locked_res = client.post(
        f"/api/v1/clinics/staff/{recep_a_id}/password",
        json={"new_password": "BrandNewPass123!Secure", "owner_password": "WrongPassword999!"},
        headers={"Authorization": f"Bearer {owner_a_token}"}
    )
    assert locked_res.status_code == 429, f"Expected 429 after 5 failures, got {locked_res.status_code}"
    assert "too many failed password attempts" in locked_res.json()["detail"].lower()
    print("✔ [PASS] 5 failed owner password attempts triggered HTTP 429 lockout.")

    # -------------------------------------------------------------------------
    # TEST 10: Successful Password Reset with Verified Owner Password
    # -------------------------------------------------------------------------
    print("\n--- [Test 10] Successful Password Reset with Owner Verification ---")
    # Reset the lockout counter for test completion
    reset_password_failures(owner_a_id)

    new_recep_pass = "PoojaBrandNew2026!Strong"
    success_pw = client.post(
        f"/api/v1/clinics/staff/{recep_a_id}/password",
        json={"new_password": new_recep_pass, "owner_password": owner_a_pass},
        headers={"Authorization": f"Bearer {owner_a_token}"}
    )
    assert success_pw.status_code == 200, f"Password reset failed: {success_pw.text}"

    # Verify audit log for staff_password_changed
    audit_pw = supabase_admin.table("audit_logs").select("*").eq("clinic_id", clinic_a_id).eq("action", "staff_password_changed").execute()
    assert len(audit_pw.data) >= 1, "Missing staff_password_changed audit log!"
    assert audit_pw.data[0]["resource_id"] == recep_a_id
    # Assert password is NOT in audit log details
    assert "password" not in audit_pw.data[0]["details"]

    # Verify Receptionist can sign in with the new password
    login_new = supabase_anon.auth.sign_in_with_password({"email": recep_a_email, "password": new_recep_pass})
    assert login_new.user is not None, "Receptionist login with new password failed!"
    assert login_new.user.id == recep_a_id
    print("✔ [PASS] Receptionist password successfully updated, verified via Supabase Auth login, and audit-logged.")

    # -------------------------------------------------------------------------
    # TEST 11: Receptionist and Cross-Clinic Owner Blocked from Changing Passwords
    # -------------------------------------------------------------------------
    print("\n--- [Test 11] Unauthorized Password Modification Blocked ---")
    recep_pw_res = client.post(
        f"/api/v1/clinics/staff/{recep_a_id}/password",
        json={"new_password": "AnotherPassword123!", "owner_password": new_recep_pass},
        headers={"Authorization": f"Bearer {login_new.session.access_token}"}
    )
    assert recep_pw_res.status_code == 403

    cross_pw_res = client.post(
        f"/api/v1/clinics/staff/{recep_a_id}/password",
        json={"new_password": "AnotherPassword123!", "owner_password": owner_b_pass},
        headers={"Authorization": f"Bearer {owner_b_token}"}
    )
    assert cross_pw_res.status_code == 404
    print("✔ [PASS] Receptionist (HTTP 403) and Cross-Clinic Owner (HTTP 404) blocked from resetting passwords.")

    print("\n=======================================================")
    print("ALL 11 STAFF MANAGEMENT & SECURITY TESTS PASSED (100%)!")
    print("=======================================================")

if __name__ == "__main__":
    test_staff_management_complete_flow()
