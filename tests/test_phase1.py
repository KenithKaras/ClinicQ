import os
import sys
import uuid
from starlette.testclient import TestClient

# Ensure backend app is on sys.path
sys.path.insert(0, os.path.abspath("backend"))

from app.main import app
from app.core.supabase import supabase_admin, supabase_anon

client = TestClient(app)

def test_phase1_complete():
    print("\n--- [Phase 1 Test 1] Health Check ---")
    resp = client.get("/api/v1/health")
    assert resp.status_code == 200, f"Health check failed: {resp.text}"
    health_data = resp.json()
    print(f"Health Response: {health_data}")
    assert health_data["status"] == "healthy"
    assert health_data["database"] == "connected"

    # Generate unique test data to allow repeatable runs
    uid_suffix = uuid.uuid4().hex[:6]
    clinic_a_slug = f"care-plus-{uid_suffix}"
    doctor_a_email = f"dr.ramesh.{uid_suffix}@clinicq.com"
    doctor_password = "Password123!"

    print(f"\n--- [Phase 1 Test 2] Registering Clinic A ({clinic_a_slug}) ---")
    reg_payload_a = {
        "clinic_name": "CarePlus Family Clinic",
        "slug": clinic_a_slug,
        "doctor_name": "Dr. Ramesh Patel",
        "email": doctor_a_email,
        "password": doctor_password,
        "phone": "+91 99999 00001",
        "address": "101 Lotus Enclave, Mumbai",
        "timezone": "Asia/Kolkata",
    }
    reg_resp = client.post("/api/v1/auth/register-clinic", json=reg_payload_a)
    assert reg_resp.status_code == 201, f"Registration failed: {reg_resp.text}"
    clinic_a_data = reg_resp.json()
    clinic_a_id = clinic_a_data["clinic"]["id"]
    doctor_a_id = clinic_a_data["user"]["id"]
    print(f"Successfully registered Clinic A! ID: {clinic_a_id}, Doctor ID: {doctor_a_id}")

    print("\n--- [Phase 1 Test 3] Verifying Public Clinic Lookup (Safe View) ---")
    pub_resp = client.get(f"/api/v1/clinics/by-slug/{clinic_a_slug}")
    assert pub_resp.status_code == 200
    pub_data = pub_resp.json()
    print(f"Public Clinic: {pub_data['name']} (Timezone: {pub_data['timezone']})")
    assert "qr_secret" not in pub_data, "SECURITY BREACH: qr_secret leaked into public clinic view!"

    print("\n--- [Phase 1 Test 4] Doctor Sign In via Supabase Auth ---")
    login_res = supabase_anon.auth.sign_in_with_password({
        "email": doctor_a_email,
        "password": doctor_password
    })
    assert login_res.user is not None, "Doctor login failed"
    doctor_token = login_res.session.access_token
    print(f"Doctor A logged in! Auth UID: {login_res.user.id}")

    print("\n--- [Phase 1 Test 5] Doctor Access to /auth/me ---")
    me_resp = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {doctor_token}"})
    assert me_resp.status_code == 200, f"/auth/me failed: {me_resp.text}"
    me_data = me_resp.json()
    print(f"User role: {me_data['user']['role']}, Clinic ID: {me_data['user']['clinic_id']}")
    assert me_data["user"]["role"] == "owner"
    assert me_data["user"]["clinic_id"] == clinic_a_id

    print("\n--- [Phase 1 Test 6] Doctor Adding Receptionist ---")
    receptionist_email = f"reception.{uid_suffix}@clinicq.com"
    reception_password = "RecepPassword123!"
    staff_payload = {
        "full_name": "Priya Sharma",
        "email": receptionist_email,
        "password": reception_password,
        "phone": "+91 99999 00002",
        "role": "receptionist",
    }
    staff_resp = client.post(
        "/api/v1/auth/staff",
        json=staff_payload,
        headers={"Authorization": f"Bearer {doctor_token}"}
    )
    assert staff_resp.status_code == 201, f"Add staff failed: {staff_resp.text}"
    staff_data = staff_resp.json()
    print(f"Receptionist created! ID: {staff_data['id']}, Role: {staff_data['role']}")
    assert staff_data["role"] == "receptionist"
    assert staff_data["clinic_id"] == clinic_a_id

    print("\n--- [Phase 1 Test 7] Receptionist Sign In & Role Check ---")
    recep_login = supabase_anon.auth.sign_in_with_password({
        "email": receptionist_email,
        "password": reception_password
    })
    assert recep_login.user is not None, "Receptionist login failed"
    recep_token = recep_login.session.access_token

    recep_me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {recep_token}"})
    assert recep_me.status_code == 200
    assert recep_me.json()["user"]["role"] == "receptionist"
    print("Receptionist authenticated and role verified as 'receptionist'!")

    print("\n--- [Phase 1 Test 8] Security Verification: Receptionist cannot create staff ---")
    forbidden_staff = client.post(
        "/api/v1/auth/staff",
        json={
            "full_name": "Sneha",
            "email": f"sneha.{uid_suffix}@clinicq.com",
            "password": "Password123!",
            "role": "receptionist",
        },
        headers={"Authorization": f"Bearer {recep_token}"}
    )
    assert forbidden_staff.status_code == 403, f"Expected 403 Forbidden for receptionist, got {forbidden_staff.status_code}"
    print("Security Check Passed: Receptionist successfully blocked with HTTP 403 from creating staff!")

    print("\n--- [Phase 1 Test 9] Multi-Tenancy RLS Isolation Test ---")
    # Register Clinic B (Dr. Ananya Roy)
    clinic_b_slug = f"city-dental-{uid_suffix}"
    doctor_b_email = f"dr.ananya.{uid_suffix}@clinicq.com"
    reg_b = client.post("/api/v1/auth/register-clinic", json={
        "clinic_name": "City Dental Care",
        "slug": clinic_b_slug,
        "doctor_name": "Dr. Ananya Roy",
        "email": doctor_b_email,
        "password": doctor_password,
        "phone": "+91 99999 00003",
        "timezone": "Asia/Kolkata",
    })
    assert reg_b.status_code == 201
    clinic_b_id = reg_b.json()["clinic"]["id"]
    print(f"Registered Clinic B! ID: {clinic_b_id}")

    # Log in as Dr. Ananya (Clinic B) directly using Supabase client to test RLS
    login_b = supabase_anon.auth.sign_in_with_password({
        "email": doctor_b_email,
        "password": doctor_password
    })
    token_b = login_b.session.access_token

    # Initialize client authenticated with Dr. Ananya's JWT
    from supabase import create_client
    supabase_b = create_client(
        supabase_url=str(supabase_anon.supabase_url),
        supabase_key=str(supabase_anon.supabase_key),
    )
    supabase_b.auth.set_session(access_token=token_b, refresh_token=login_b.session.refresh_token)

    # Doctor B queries profiles: RLS must ONLY return profiles of Clinic B!
    profiles_b = supabase_b.table("profiles").select("*").execute()
    clinic_ids_seen_by_b = {p["clinic_id"] for p in profiles_b.data}
    print(f"Clinics visible to Dr. B: {clinic_ids_seen_by_b}")
    assert clinic_a_id not in clinic_ids_seen_by_b, f"RLS LEAK: Doctor B was able to see profiles belonging to Clinic A!"
    assert clinic_b_id in clinic_ids_seen_by_b, "Doctor B should be able to see profiles of Clinic B"

    # Verify immutable audit logs
    audit_entries = supabase_admin.table("audit_logs").select("*").eq("clinic_id", clinic_a_id).execute()
    print(f"Audit log entries recorded for Clinic A: {len(audit_entries.data)}")
    assert len(audit_entries.data) >= 2, "Expected audit entries for clinic_registered and staff_created"

    print("\n=======================================================")
    print("ALL PHASE 1 TESTS PASSED WITH 100% SUCCESS!")
    print("=======================================================\n")

if __name__ == "__main__":
    test_phase1_complete()
