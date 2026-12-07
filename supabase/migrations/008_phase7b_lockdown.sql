-- ============================================================================
-- ClinicQ Phase 7b Migration: Complete Database Lockdown & Concurrency
-- ============================================================================

-- ----------------------------------------------------------------------------
-- 1. Default-Deny: Revoke ALL privileges on public schema from anon & authenticated
-- ----------------------------------------------------------------------------
REVOKE ALL ON ALL TABLES IN SCHEMA public FROM anon, authenticated;
REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM anon, authenticated;
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA public FROM PUBLIC, anon, authenticated;

-- Ensure all future tables, sequences, and functions default to DENY
ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON TABLES FROM anon, authenticated;
ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON SEQUENCES FROM anon, authenticated;
ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON FUNCTIONS FROM PUBLIC, anon, authenticated;

-- ----------------------------------------------------------------------------
-- 2. Grant ALL back to service_role (FastAPI backend service role client)
-- ----------------------------------------------------------------------------
GRANT ALL ON ALL TABLES IN SCHEMA public TO service_role;
GRANT ALL ON ALL SEQUENCES IN SCHEMA public TO service_role;
GRANT ALL ON ALL FUNCTIONS IN SCHEMA public TO service_role;

ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON TABLES TO service_role;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON SEQUENCES TO service_role;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON FUNCTIONS TO service_role;

-- ----------------------------------------------------------------------------
-- 3. Whitelist Read-Only Access for Browser Clients
-- ----------------------------------------------------------------------------

-- Step A: Redefine public_clinics view with security_invoker = true, strictly exposing only safe columns
CREATE OR REPLACE VIEW public.public_clinics WITH (security_invoker = true) AS
SELECT 
    id, 
    name, 
    slug, 
    address, 
    phone, 
    timezone
FROM public.clinics;

-- Step B: GRANT SELECT strictly AFTER view definition
-- ANONYMOUS:
-- a. Public clinics view (directory lookup)
GRANT SELECT ON public.public_clinics TO anon;

-- b. Column-level SELECT on clinics(id, name, slug, address, phone, timezone) to back public_clinics
-- (security_invoker = true requires SELECT permission on base table columns queried by the view)
GRANT SELECT (id, name, slug, address, phone, timezone) ON public.clinics TO anon;

-- c. Queue status table (live queue display and Realtime subscription)
GRANT SELECT ON public.queue_status TO anon;


-- AUTHENTICATED (Staff / Receptionist / Doctor):
-- a. Public clinics view
GRANT SELECT ON public.public_clinics TO authenticated;

-- b. Column-level SELECT on clinics(id, name, slug, address, phone, timezone)
GRANT SELECT (id, name, slug, address, phone, timezone) ON public.clinics TO authenticated;

-- c. Queue status table (Staff Realtime subscription)
GRANT SELECT ON public.queue_status TO authenticated;

-- d. Profiles table (Staff reading own profile, filtered by RLS: id = auth.uid())
GRANT SELECT ON public.profiles TO authenticated;

-- ----------------------------------------------------------------------------
-- 4. Whitelist Function Execution for Authenticated RLS Evaluation
-- ----------------------------------------------------------------------------
-- Only grant EXECUTE to functions needed by RLS policies:
GRANT EXECUTE ON FUNCTION public.get_current_clinic_id() TO authenticated;
GRANT EXECUTE ON FUNCTION public.get_current_role() TO authenticated;
GRANT EXECUTE ON FUNCTION public.is_clinic_owner(UUID) TO authenticated;

-- All domain & maintenance functions remain STRICTLY revoked from anon, authenticated, and PUBLIC:
-- - call_next_token
-- - generate_next_token
-- - requeue_noshow_token
-- - anonymize_patient_data
-- - close_stale_daily_appointments
-- - claim_outbox_batch
-- - fn_bump_queue_status_version
-- - prevent_audit_log_modification

-- ----------------------------------------------------------------------------
-- 5. Outbox Concurrency: Atomic Batch Claim Function with FOR UPDATE SKIP LOCKED
-- ----------------------------------------------------------------------------
-- State: public.notification_logs is the unified outbox queue and audit log.
CREATE OR REPLACE FUNCTION public.claim_outbox_batch(
    p_batch_size INT DEFAULT 10,
    p_timeout_seconds INT DEFAULT 300
)
RETURNS SETOF public.notification_logs
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
DECLARE
    v_stuck_cutoff TIMESTAMPTZ := NOW() - (p_timeout_seconds || ' seconds')::INTERVAL;
BEGIN
    -- 1. Crash recovery: release jobs stuck in 'processing' longer than timeout back to 'pending'
    UPDATE public.notification_logs
    SET status = 'pending',
        updated_at = NOW()
    WHERE status = 'processing'
      AND last_attempt_at < v_stuck_cutoff;

    -- 2. Concurrency claim: lock and select pending records with FOR UPDATE SKIP LOCKED
    RETURN QUERY
    WITH to_claim AS (
        SELECT id
        FROM public.notification_logs
        WHERE status = 'pending'
          AND next_retry_at <= NOW()
        ORDER BY created_at ASC
        LIMIT p_batch_size
        FOR UPDATE SKIP LOCKED
    )
    UPDATE public.notification_logs n
    SET status = 'processing',
        attempts = n.attempts + 1,
        last_attempt_at = NOW(),
        updated_at = NOW()
    FROM to_claim tc
    WHERE n.id = tc.id
    RETURNING n.*;
END;
$$;

-- Grant claim_outbox_batch exclusively to service_role
REVOKE EXECUTE ON FUNCTION public.claim_outbox_batch(INT, INT) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.claim_outbox_batch(INT, INT) TO service_role;

-- ----------------------------------------------------------------------------
-- 6. Enhance Queue Status Version Bump Trigger for All Appointment Events
-- ----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION public.fn_bump_queue_status_version()
RETURNS TRIGGER
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
DECLARE
    v_clinic_id UUID;
    v_app_date DATE;
BEGIN
    IF (TG_OP = 'DELETE') THEN
        v_clinic_id := OLD.clinic_id;
        v_app_date := OLD.appointment_date;
    ELSE
        v_clinic_id := NEW.clinic_id;
        v_app_date := NEW.appointment_date;
    END IF;

    -- Bump version on insert, delete, or relevant updates
    IF (TG_OP IN ('INSERT', 'DELETE'))
       OR (NEW.status IS DISTINCT FROM OLD.status)
       OR (NEW.payment_claimed_at IS DISTINCT FROM OLD.payment_claimed_at)
       OR (NEW.paid_at IS DISTINCT FROM OLD.paid_at)
       OR (NEW.bill_amount IS DISTINCT FROM OLD.bill_amount) THEN

        INSERT INTO public.queue_status (clinic_id, queue_date, current_token, total_tokens_issued, version, updated_at)
        VALUES (v_clinic_id, v_app_date, 0, 0, 1, NOW())
        ON CONFLICT (clinic_id, queue_date) DO UPDATE
        SET 
            version = public.queue_status.version + 1,
            updated_at = NOW();
    END IF;

    IF (TG_OP = 'DELETE') THEN
        RETURN OLD;
    END IF;
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_appointment_bump_queue_version ON public.appointments;
CREATE TRIGGER trg_appointment_bump_queue_version
AFTER INSERT OR UPDATE OR DELETE ON public.appointments
FOR EACH ROW
EXECUTE FUNCTION public.fn_bump_queue_status_version();

-- ----------------------------------------------------------------------------
-- 7. Verification Canary: In-Migration Assertion & Automatic Cleanup
-- ----------------------------------------------------------------------------
-- Create temporary test objects to verify default privileges deny browser roles
CREATE TABLE IF NOT EXISTS public.canary_default_privs_test (
    id SERIAL PRIMARY KEY,
    canary_data TEXT NOT NULL DEFAULT 'classified_canary'
);

CREATE OR REPLACE FUNCTION public.canary_default_privs_func()
RETURNS TEXT
LANGUAGE sql
AS $$ SELECT 'canary_leak'::text; $$;

-- Verify default privileges inside PostgreSQL: assert anon and authenticated hold ZERO privileges
DO $$
DECLARE
    v_table_privs INT;
    v_func_privs INT;
BEGIN
    SELECT COUNT(*) INTO v_table_privs
    FROM information_schema.table_privileges
    WHERE table_schema = 'public' 
      AND table_name = 'canary_default_privs_test'
      AND grantee IN ('anon', 'authenticated');

    SELECT COUNT(*) INTO v_func_privs
    FROM information_schema.routine_privileges
    WHERE routine_schema = 'public'
      AND routine_name = 'canary_default_privs_func'
      AND grantee IN ('PUBLIC', 'anon', 'authenticated');

    IF v_table_privs > 0 OR v_func_privs > 0 THEN
        RAISE EXCEPTION 'ALTER DEFAULT PRIVILEGES verification failed: grants found for anon/authenticated (table_privs=%, func_privs=%)', v_table_privs, v_func_privs;
    END IF;
END;
$$;

-- Drop canary objects immediately so NO test objects linger in production schema
DROP TABLE IF EXISTS public.canary_default_privs_test CASCADE;
DROP FUNCTION IF EXISTS public.canary_default_privs_func() CASCADE;
