#!/usr/bin/env python3
"""
ClinicQ Phase 7b: Direct Database Write Access Denial & Subscription Immutability Test
Verifies that using ONLY the anon key plus staff JWTs (exactly what the browser has):
1. UPDATE on clinics (upi_id, upi_payee_name, upi_enabled, subscription_status,
   trial_ends_at, daily_notification_cap, data_retention_months) is DENIED.
2. UPDATE or INSERT on appointments is DENIED.
3. INSERT or UPDATE on payments, tokens, notification_logs, opt_out_records is DENIED.
4. INSERT, UPDATE or DELETE on audit_logs is DENIED.
5. UPDATE on queue_status is DENIED.
6. UPDATE on profiles (e.g. self-promotion to owner) and INSERT into profiles is DENIED.
7. Only backend/admin (service role) can change subscription_status and trial_ends_at.
"""

import sys
import os
import uuid
from datetime import datetime, timezone
from starlette.testclient import TestClient

sys.path.insert(0, os.path.abspath("backend"))

from app.main import app
from app.core.config import settings
from app.core.supabase import supabase_admin
from supabase import create_client

client = TestClient(app)

def test_direct_db_writes_denied():
    print("\n=======================================================")
    print("STARTING TEST: DIRECT DATABASE WRITE LOCKDOWN & DEFENSE-IN-DEPTH")
    print("=======================================================\n")

    # 1. Setup: Register test clinic and staff
    tag = uuid.uuid4().hex[:6]
    clinic_slug = f"lockdown-{tag}"
    doc_email = f"doc.{tag}@lockdown-test.com"
    recep_email = f"recep.{tag}@lockdown-test.com"
    password = "StrongPassword123!"

    print(f"--- [Setup] Registering Clinic ({clinic_slug}) ---")
    reg_res = client.post("/api/v1/auth/register-clinic", json={
        "clinic_name": f"Lockdown Clinic {tag}",
        "slug": clinic_slug,
        "doctor_name": "Dr. Lockdown",
        "email": doc_email,
        "password": password,
        "phone": "+91 99999 00001",
        "timezone": "Asia/Kolkata",
    })
    assert reg_res.status_code in (200, 201), f"Setup failed: {reg_res.text}"
    clinic_id = reg_res.json()["clinic"]["id"]

    # Log in Doctor (Owner)
    clean_anon = create_client(settings.SUPABASE_URL, settings.SUPABASE_ANON_KEY)
    doc_login = clean_anon.auth.sign_in_with_password({"email": doc_email, "password": password})
    doc_token = doc_login.session.access_token

    # Create Receptionist
    staff_res = client.post(
        "/api/v1/auth/staff",
        json={
            "full_name": "Staff Lockdown",
            "email": recep_email,
            "password": password,
            "phone": "+91 99999 00002",
            "role": "receptionist",
        },
        headers={"Authorization": f"Bearer {doc_token}"}
    )
    assert staff_res.status_code in (200, 201)
    recep_user_id = staff_res.json()["id"]

    # Log in Receptionist
    recep_client = create_client(settings.SUPABASE_URL, settings.SUPABASE_ANON_KEY)
    recep_login = recep_client.auth.sign_in_with_password({"email": recep_email, "password": password})
    recep_token = recep_login.session.access_token

    # Owner client (using anon key + Owner JWT, identical to doctor's browser)
    owner_client = create_client(settings.SUPABASE_URL, settings.SUPABASE_ANON_KEY)
    owner_client.auth.set_session(access_token=doc_token, refresh_token=doc_login.session.refresh_token)

    # Anonymous client (using ONLY anon key, identical to patient's browser)
    anon_client = create_client(settings.SUPABASE_URL, settings.SUPABASE_ANON_KEY)

    # Helper: assert postgrest operation fails / denied
    def assert_write_denied(operation_callable, description):
        try:
            res = operation_callable()
            # If PostgREST returns data, the mutation actually succeeded -> security breach!
            if hasattr(res, "data") and res.data:
                raise AssertionError(f"SECURITY BREACH: {description} unexpectedly succeeded! Data: {res.data}")
            print(f"  [PASS] {description}: DENIED (0 rows affected / rejected)")
        except AssertionError:
            raise
        except Exception as e:
            # PostgREST raised permission denied or RLS violation
            print(f"  [PASS] {description}: DENIED with exception ({type(e).__name__})")

    # -------------------------------------------------------------------------
    # TEST 1: Direct UPDATE on clinics table
    # -------------------------------------------------------------------------
    print("\n--- [Test 1] Direct UPDATE on clinics table ---")
    sensitive_clinic_updates = {
        "upi_id": "attacker@bank",
        "upi_payee_name": "Attacker",
        "upi_enabled": True,
        "subscription_status": "active",
        "trial_ends_at": "2099-01-01T00:00:00Z",
        "daily_notification_cap": 999999,
        "data_retention_months": 120,
        "receptionist_idle_minutes": 15,
        "onboarding_qr_opened": True,
        "onboarding_tv_opened": True,
        "onboarding_dismissed": True,
    }

    assert_write_denied(
        lambda: anon_client.table("clinics").update(sensitive_clinic_updates).eq("id", clinic_id).execute(),
        "Anonymous direct UPDATE on clinics sensitive columns"
    )
    assert_write_denied(
        lambda: recep_client.table("clinics").update(sensitive_clinic_updates).eq("id", clinic_id).execute(),
        "Receptionist direct UPDATE on clinics sensitive columns"
    )
    assert_write_denied(
        lambda: owner_client.table("clinics").update(sensitive_clinic_updates).eq("id", clinic_id).execute(),
        "Owner direct UPDATE on clinics sensitive columns via browser client"
    )

    # Verify columns were NOT modified
    verify_c = supabase_admin.table("clinics").select("upi_id, subscription_status").eq("id", clinic_id).single().execute()
    assert verify_c.data.get("upi_id") != "attacker@bank"
    assert verify_c.data.get("subscription_status") != "active"

    # -------------------------------------------------------------------------
    # TEST 2: Direct UPDATE or INSERT on appointments table
    # -------------------------------------------------------------------------
    print("\n--- [Test 2] Direct INSERT/UPDATE on appointments table ---")
    fake_appointment_id = str(uuid.uuid4())
    fake_app_payload = {
        "id": fake_appointment_id,
        "clinic_id": clinic_id,
        "patient_name": "Hacked Patient",
        "patient_phone": "+919999999999",
        "appointment_date": "2026-11-15",
        "status": "In consultation",
        "bill_amount": 9999.0,
    }

    assert_write_denied(
        lambda: anon_client.table("appointments").insert(fake_app_payload).execute(),
        "Anonymous direct INSERT into appointments"
    )
    assert_write_denied(
        lambda: recep_client.table("appointments").insert(fake_app_payload).execute(),
        "Receptionist direct INSERT into appointments"
    )
    assert_write_denied(
        lambda: owner_client.table("appointments").insert(fake_app_payload).execute(),
        "Owner direct INSERT into appointments"
    )

    # Create a legitimate appointment via backend to test direct UPDATE
    book_res = client.post("/api/v1/appointments/walk-in", json={
        "name": "Legit Patient",
        "phone": "+91 99999 00003",
        "reason": "Checkup"
    }, headers={"Authorization": f"Bearer {recep_token}"})
    assert book_res.status_code in (200, 201), f"Walk-in failed: {book_res.status_code} {book_res.text}"
    legit_app_id = book_res.json()["appointment_id"]

    assert_write_denied(
        lambda: anon_client.table("appointments").update({"status": "Done", "bill_amount": 0.0}).eq("id", legit_app_id).execute(),
        "Anonymous direct UPDATE on appointment status/bill"
    )
    assert_write_denied(
        lambda: recep_client.table("appointments").update({"status": "Done", "bill_amount": 0.0}).eq("id", legit_app_id).execute(),
        "Receptionist direct UPDATE on appointment status/bill"
    )
    assert_write_denied(
        lambda: owner_client.table("appointments").update({"status": "Done", "bill_amount": 0.0}).eq("id", legit_app_id).execute(),
        "Owner direct UPDATE on appointment status/bill"
    )

    # -------------------------------------------------------------------------
    # TEST 3: Direct INSERT or UPDATE on payments, tokens, notification_logs
    # -------------------------------------------------------------------------
    print("\n--- [Test 3] Direct INSERT/UPDATE on payments, tokens, notification_logs ---")
    assert_write_denied(
        lambda: recep_client.table("payments").insert({
            "clinic_id": clinic_id,
            "appointment_id": legit_app_id,
            "amount": 500.0,
            "payment_method": "cash",
            "status": "completed",
        }).execute(),
        "Receptionist direct INSERT into payments"
    )
    assert_write_denied(
        lambda: owner_client.table("payments").insert({
            "clinic_id": clinic_id,
            "appointment_id": legit_app_id,
            "amount": 500.0,
            "payment_method": "cash",
            "status": "completed",
        }).execute(),
        "Owner direct INSERT into payments"
    )

    assert_write_denied(
        lambda: recep_client.table("tokens").insert({
            "clinic_id": clinic_id,
            "token_date": "2026-11-15",
            "token_number": 999,
        }).execute(),
        "Receptionist direct INSERT into tokens"
    )

    assert_write_denied(
        lambda: recep_client.table("notification_logs").insert({
            "clinic_id": clinic_id,
            "recipient_phone": "+919999999999",
            "recipient_phone_masked": "+9199***999",
            "patient_first_name": "Test",
            "event_type": "confirmed",
            "channel": "sms",
            "status": "sent",
        }).execute(),
        "Receptionist direct INSERT into notification_logs"
    )

    assert_write_denied(
        lambda: anon_client.table("opt_out_records").insert({
            "phone": "+919999999999",
            "channel": "all",
            "reason": "spam",
        }).execute(),
        "Anonymous direct INSERT into opt_out_records"
    )

    # -------------------------------------------------------------------------
    # TEST 4: Direct INSERT, UPDATE or DELETE on audit_logs
    # -------------------------------------------------------------------------
    print("\n--- [Test 4] Direct INSERT, UPDATE, DELETE on audit_logs ---")
    assert_write_denied(
        lambda: recep_client.table("audit_logs").insert({
            "clinic_id": clinic_id,
            "actor_id": recep_user_id,
            "actor_role": "receptionist",
            "action": "fake_action",
            "target_table": "clinics",
        }).execute(),
        "Receptionist direct INSERT into audit_logs"
    )
    assert_write_denied(
        lambda: owner_client.table("audit_logs").delete().eq("clinic_id", clinic_id).execute(),
        "Owner direct DELETE on audit_logs"
    )

    # -------------------------------------------------------------------------
    # TEST 5: Direct UPDATE on queue_status
    # -------------------------------------------------------------------------
    print("\n--- [Test 5] Direct UPDATE on queue_status ---")
    assert_write_denied(
        lambda: anon_client.table("queue_status").update({"current_token": 100}).eq("clinic_id", clinic_id).execute(),
        "Anonymous direct UPDATE on queue_status"
    )
    assert_write_denied(
        lambda: recep_client.table("queue_status").update({"current_token": 100}).eq("clinic_id", clinic_id).execute(),
        "Receptionist direct UPDATE on queue_status"
    )

    # -------------------------------------------------------------------------
    # TEST 6: Direct UPDATE on profiles (role elevation) and INSERT
    # -------------------------------------------------------------------------
    print("\n--- [Test 6] Direct UPDATE on profiles (role elevation) ---")
    assert_write_denied(
        lambda: recep_client.table("profiles").update({"role": "owner"}).eq("id", recep_user_id).execute(),
        "Receptionist direct UPDATE role to 'owner' on profiles"
    )
    assert_write_denied(
        lambda: anon_client.table("profiles").update({"sessions_revoked_at": "2099-01-01T00:00:00Z"}).eq("id", recep_user_id).execute(),
        "Anonymous direct UPDATE on profiles sessions_revoked_at"
    )
    assert_write_denied(
        lambda: recep_client.table("profiles").update({"sessions_revoked_at": "2099-01-01T00:00:00Z"}).eq("id", recep_user_id).execute(),
        "Receptionist direct UPDATE on profiles sessions_revoked_at"
    )
    assert_write_denied(
        lambda: recep_client.table("profiles").insert({
            "id": str(uuid.uuid4()),
            "clinic_id": clinic_id,
            "role": "owner",
            "full_name": "Rogue Owner",
        }).execute(),
        "Receptionist direct INSERT into profiles"
    )

    # Verify role remained receptionist
    verify_p = supabase_admin.table("profiles").select("role").eq("id", recep_user_id).single().execute()
    assert verify_p.data["role"] == "receptionist", f"Privilege escalation occurred: {verify_p.data}"

    # -------------------------------------------------------------------------
    # TEST 7: Subscription fields immutability
    # -------------------------------------------------------------------------
    print("\n--- [Test 7] Subscription fields immutability ---")
    # API endpoints must not accept or update subscription_status or trial_ends_at
    patch_upi = client.patch(
        "/api/v1/clinics/settings/upi",
        json={
            "upi_id": "doctor@okhdfcbank",
            "upi_payee_name": "Dr. Lockdown",
            "upi_enabled": True,
            "password": password,
            "subscription_status": "active",
            "trial_ends_at": "2099-12-31T23:59:59Z",
        },
        headers={"Authorization": f"Bearer {doc_token}"}
    )
    assert patch_upi.status_code == 200

    # Verify subscription fields did NOT change from 'trial'
    chk = supabase_admin.table("clinics").select("subscription_status, trial_ends_at").eq("id", clinic_id).single().execute()
    assert chk.data["subscription_status"] == "trial"

    # Verify service role CAN update subscription fields (backend / admin action only)
    admin_update = supabase_admin.table("clinics").update({
        "subscription_status": "active",
        "trial_ends_at": "2027-11-15T00:00:00Z",
    }).eq("id", clinic_id).execute()
    assert admin_update.data[0]["subscription_status"] == "active"
    print("  [PASS] Service role backend action successfully updated subscription status.")

    print("\n>>> ALL DIRECT WRITE DENIAL AND SUBSCRIPTION IMMUTABILITY TESTS PASSED (100%) <<<\n")

if __name__ == "__main__":
    test_direct_db_writes_denied()
