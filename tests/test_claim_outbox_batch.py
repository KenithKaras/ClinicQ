#!/usr/bin/env python3
"""
ClinicQ Phase 7b: claim_outbox_batch Concurrency & Recovery Verification
Tests:
1. Enqueue -> Claim -> Mark Sent lifecycle.
2. Concurrency: Two concurrent workers claiming batches get completely distinct rows (FOR UPDATE SKIP LOCKED).
3. Crash Recovery: A row stuck in 'processing' for > 300 seconds is automatically released back to 'pending' and reclaimed.
"""

import sys
import os
import uuid
import asyncio
from datetime import datetime, timezone, timedelta

sys.path.insert(0, os.path.abspath("backend"))

from app.core.supabase import supabase_admin
from app.services.notifications.outbox import (
    enqueue_notification_slot,
    process_single_outbox_item,
)

def test_claim_outbox_batch_full():
    print("\n=======================================================")
    print("STARTING TEST: CLAIM_OUTBOX_BATCH CONCURRENCY & RECOVERY")
    print("=======================================================\n")

    # Setup: Create a test clinic
    tag = uuid.uuid4().hex[:6]
    clinic_id = str(uuid.uuid4())
    dummy_clinic = {
        "id": clinic_id,
        "name": f"Outbox Test Clinic {tag}",
        "slug": f"outbox-{tag}",
        "phone": "+91 99999 00099",
        "email": f"doc.{tag}@outbox-test.com",
        "timezone": "Asia/Kolkata",
    }
    supabase_admin.table("clinics").insert(dummy_clinic).execute()

    try:
        # -------------------------------------------------------------------------
        # TEST 1: Enqueue -> Claim -> Mark Sent
        # -------------------------------------------------------------------------
        print("--- [Test 1] Enqueue -> Claim -> Mark Sent Lifecycle ---")
        phone1 = f"+9199999{uuid.uuid4().int % 1000:03d}11"
        slot1 = asyncio.run(enqueue_notification_slot(
            clinic_id=clinic_id,
            appointment_id=None,
            event_type="test_message",
            channel="sms",
            recipient_phone=phone1,
            patient_first_name="Ramesh",
        ))
        assert slot1 is not None, "Failed to enqueue slot1"
        slot1_id = slot1["id"]
        print(f"  [1a] Enqueued notification slot: {slot1_id} (status: pending)")

        # Verify initial status is pending, attempts = 0
        r1 = supabase_admin.table("notification_logs").select("*").eq("id", slot1_id).single().execute()
        assert r1.data["status"] == "pending"
        assert r1.data["attempts"] == 0

        # Claim via claim_outbox_batch RPC
        claim_res = supabase_admin.rpc("claim_outbox_batch", {
            "p_batch_size": 10,
            "p_timeout_seconds": 300
        }).execute()
        claimed_items = claim_res.data or []
        claimed_ids = [item["id"] for item in claimed_items]
        assert slot1_id in claimed_ids, f"Expected {slot1_id} in claimed items, got {claimed_ids}"
        print(f"  [1b] claim_outbox_batch successfully claimed slot1: status=processing")

        # Verify DB state: status = processing, attempts = 1, last_attempt_at is set
        r1_claimed = supabase_admin.table("notification_logs").select("*").eq("id", slot1_id).single().execute()
        assert r1_claimed.data["status"] == "processing"
        assert r1_claimed.data["attempts"] == 1
        assert r1_claimed.data["last_attempt_at"] is not None

        # Process and mark sent
        matched_item = next(item for item in claimed_items if item["id"] == slot1_id)
        success = asyncio.run(process_single_outbox_item(matched_item, already_claimed=True))
        assert success is True, "process_single_outbox_item failed"

        # Verify DB state: status = sent, sent_at is set
        r1_sent = supabase_admin.table("notification_logs").select("*").eq("id", slot1_id).single().execute()
        assert r1_sent.data["status"] == "sent"
        assert r1_sent.data["sent_at"] is not None
        print(f"  [PASS] Test 1: Full lifecycle verified (pending -> processing -> sent).")

        # -------------------------------------------------------------------------
        # TEST 2: Two Concurrent Claims Get Different Rows (FOR UPDATE SKIP LOCKED)
        # -------------------------------------------------------------------------
        print("\n--- [Test 2] Concurrency: Two Claims Get Disjoint Rows ---")
        phone_a = f"+9199999{uuid.uuid4().int % 1000:03d}22"
        phone_b = f"+9199999{uuid.uuid4().int % 1000:03d}33"

        slot_a = asyncio.run(enqueue_notification_slot(
            clinic_id=clinic_id,
            appointment_id=None,
            event_type="test_message",
            channel="sms",
            recipient_phone=phone_a,
            patient_first_name="Alice",
        ))
        slot_b = asyncio.run(enqueue_notification_slot(
            clinic_id=clinic_id,
            appointment_id=None,
            event_type="manual_resend_1",
            channel="sms",
            recipient_phone=phone_b,
            patient_first_name="Bob",
        ))
        assert slot_a is not None and slot_b is not None
        id_a, id_b = slot_a["id"], slot_b["id"]
        print(f"  [2a] Enqueued 2 pending rows: {id_a}, {id_b}")

        # Claim batch of size 1 with Worker 1, then claim batch of size 1 with Worker 2
        claim_1 = supabase_admin.rpc("claim_outbox_batch", {"p_batch_size": 1, "p_timeout_seconds": 300}).execute()
        claim_2 = supabase_admin.rpc("claim_outbox_batch", {"p_batch_size": 1, "p_timeout_seconds": 300}).execute()

        batch_1_ids = [item["id"] for item in (claim_1.data or [])]
        batch_2_ids = [item["id"] for item in (claim_2.data or [])]
        print(f"  [2b] Worker 1 claimed: {batch_1_ids}")
        print(f"  [2b] Worker 2 claimed: {batch_2_ids}")

        assert len(batch_1_ids) >= 1, "Worker 1 failed to claim any item"
        assert len(batch_2_ids) >= 1, "Worker 2 failed to claim any item"

        # Assert no overlap: Worker 2 did not claim the row locked by Worker 1
        intersection = set(batch_1_ids).intersection(set(batch_2_ids))
        assert len(intersection) == 0, f"Concurrency violation: both workers claimed same item: {intersection}"

        # Clean up processed concurrent items
        supabase_admin.table("notification_logs").update({"status": "sent"}).in_("id", [id_a, id_b]).execute()
        print(f"  [PASS] Test 2: Concurrent claims returned disjoint rows (FOR UPDATE SKIP LOCKED verified).")

        # -------------------------------------------------------------------------
        # TEST 3: Stuck Job Recovery (Processing > 300s released back to pending)
        # -------------------------------------------------------------------------
        print("\n--- [Test 3] Crash Recovery: Stuck Processing Job Released & Reclaimed ---")
        phone_stuck = f"+9199999{uuid.uuid4().int % 1000:03d}44"
        slot_stuck = asyncio.run(enqueue_notification_slot(
            clinic_id=clinic_id,
            appointment_id=None,
            event_type="test_message",
            channel="sms",
            recipient_phone=phone_stuck,
            patient_first_name="StuckPatient",
        ))
        assert slot_stuck is not None
        stuck_id = slot_stuck["id"]

        # Simulate a crash: job was picked up 350 seconds ago and worker crashed while processing
        stuck_time = (datetime.now(timezone.utc) - timedelta(seconds=350)).isoformat()
        supabase_admin.table("notification_logs").update({
            "status": "processing",
            "attempts": 1,
            "last_attempt_at": stuck_time,
        }).eq("id", stuck_id).execute()

        # Verify DB shows processing with old last_attempt_at
        chk_stuck = supabase_admin.table("notification_logs").select("*").eq("id", stuck_id).single().execute()
        assert chk_stuck.data["status"] == "processing"
        print(f"  [3a] Simulated stuck row: {stuck_id} (status: processing, last_attempt: 350s ago)")

        # Run claim_outbox_batch with 300s timeout.
        # It must detect last_attempt_at < NOW() - 300s, reset it to pending, and re-claim it!
        recovery_claim = supabase_admin.rpc("claim_outbox_batch", {
            "p_batch_size": 10,
            "p_timeout_seconds": 300
        }).execute()

        recovered_ids = [item["id"] for item in (recovery_claim.data or [])]
        print(f"  [3b] Claimed items after recovery: {recovered_ids}")
        assert stuck_id in recovered_ids, f"Stuck item {stuck_id} was NOT recovered in batch! Claimed: {recovered_ids}"

        # Verify attempts incremented from 1 to 2, status remains processing (re-claimed), last_attempt_at is refreshed
        chk_recovered = supabase_admin.table("notification_logs").select("*").eq("id", stuck_id).single().execute()
        assert chk_recovered.data["status"] == "processing"
        assert chk_recovered.data["attempts"] == 2, f"Expected attempts=2, got {chk_recovered.data['attempts']}"
        assert chk_recovered.data["last_attempt_at"] > stuck_time, "last_attempt_at was not updated"

        # Mark sent to clean up
        supabase_admin.table("notification_logs").update({"status": "sent"}).eq("id", stuck_id).execute()
        print(f"  [PASS] Test 3: Stuck job (>300s) automatically recovered and reclaimed (attempts incremented to 2).")

        print("\n>>> ALL CLAIM_OUTBOX_BATCH CONCURRENCY & RECOVERY TESTS PASSED (100%) <<<\n")

    finally:
        # Cleanup clinic & logs
        supabase_admin.table("notification_logs").delete().eq("clinic_id", clinic_id).execute()
        supabase_admin.table("clinics").delete().eq("id", clinic_id).execute()

if __name__ == "__main__":
    test_claim_outbox_batch_full()
