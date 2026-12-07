-- ============================================================================
-- ClinicQ Development Database Cleanup Script (DEV PROJECT ONLY)
-- Project Ref: YOUR-TEST-PROJECT-REF (Supabase)
-- WARNING: This will permanently delete ALL data in all tables in the public schema.
-- Run this in Supabase Dashboard -> SQL Editor
-- ============================================================================

-- Step 1: Truncate all public tables in dependency order with CASCADE and restart identity
TRUNCATE TABLE 
    public.audit_logs,
    public.notification_logs,
    public.opt_out_records,
    public.payments,
    public.appointments,
    public.tokens,
    public.patients,
    public.queue_status,
    public.clinic_secrets,
    public.profiles,
    public.clinics
RESTART IDENTITY CASCADE;

-- Step 2: Verification Query (All counts should return 0)
SELECT 
    schemaname,
    relname as table_name,
    n_live_tup as approximate_row_count
FROM pg_stat_user_tables 
WHERE schemaname = 'public'
ORDER BY relname;

-- ============================================================================
-- SUPABASE AUTHENTICATION USER DELETION:
-- ============================================================================
-- Option A: Delete test users via SQL Editor (Fastest):
-- DELETE FROM auth.users WHERE email LIKE '%@clinicq-test.com' OR email LIKE '%@outbox-test.com' OR email LIKE '%@example.com';
--
-- Option B: Delete ALL non-system users in auth.users:
-- DELETE FROM auth.users WHERE id NOT IN (SELECT id FROM auth.users WHERE email = 'your-admin@clinicq.com');
--
-- Option C: Delete via Supabase Web Dashboard:
-- 1. Go to https://supabase.com/dashboard/project/YOUR-TEST-PROJECT-REF/auth/users
-- 2. Click the select-all checkbox at the top left of the users table (or select individual test users).
-- 3. Click "Delete Users" and confirm.
