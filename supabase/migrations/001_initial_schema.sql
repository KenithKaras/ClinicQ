-- ====================================================================
-- ClinicQ Migration 001: Initial Schema
-- Multi-Tenant Clinic Management SaaS
-- ====================================================================

-- 1. Enable Required Extensions
CREATE EXTENSION IF NOT EXISTS "pgcrypto";
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- 2. Clinics Table (Multi-tenant Root)
CREATE TABLE IF NOT EXISTS public.clinics (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name TEXT NOT NULL,
    slug TEXT NOT NULL UNIQUE,
    phone TEXT,
    email TEXT,
    address TEXT,
    timezone TEXT NOT NULL DEFAULT 'Asia/Kolkata',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 3. Clinic Secrets (Isolated: Service Role Only)
CREATE TABLE IF NOT EXISTS public.clinic_secrets (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    clinic_id UUID NOT NULL UNIQUE REFERENCES public.clinics(id) ON DELETE CASCADE,
    qr_secret TEXT NOT NULL DEFAULT encode(gen_random_bytes(32), 'hex'),
    razorpay_key_id TEXT,
    razorpay_key_secret_encrypted TEXT,
    cashfree_app_id TEXT,
    cashfree_secret_key_encrypted TEXT,
    encryption_iv TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 4. User Profiles (Linked to Supabase auth.users)
CREATE TABLE IF NOT EXISTS public.profiles (
    id UUID PRIMARY KEY REFERENCES auth.users(id) ON DELETE CASCADE,
    clinic_id UUID NOT NULL REFERENCES public.clinics(id) ON DELETE CASCADE,
    role TEXT NOT NULL CHECK (role IN ('owner', 'receptionist')),
    full_name TEXT NOT NULL,
    phone TEXT,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- One doctor (owner) per clinic rule
CREATE UNIQUE INDEX IF NOT EXISTS idx_one_owner_per_clinic 
ON public.profiles (clinic_id) 
WHERE role = 'owner';

-- 5. Patients Table
CREATE TABLE IF NOT EXISTS public.patients (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    clinic_id UUID NOT NULL REFERENCES public.clinics(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    phone TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_clinic_patient_phone UNIQUE (clinic_id, phone)
);

-- 6. Appointments Table
CREATE TABLE IF NOT EXISTS public.appointments (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    clinic_id UUID NOT NULL REFERENCES public.clinics(id) ON DELETE CASCADE,
    patient_id UUID NOT NULL REFERENCES public.patients(id) ON DELETE CASCADE,
    patient_name TEXT NOT NULL,
    patient_phone TEXT NOT NULL,
    appointment_date DATE NOT NULL,
    status TEXT NOT NULL DEFAULT 'Pending' CHECK (
        status IN ('Pending', 'Confirmed', 'Waiting', 'In consultation', 'Done', 'Paid', 'Cancelled', 'No-show')
    ),
    reason TEXT,
    bill_amount NUMERIC(10, 2) NOT NULL DEFAULT 0.00,
    access_token UUID NOT NULL DEFAULT gen_random_uuid() UNIQUE,
    token_id UUID,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Constraint: One active booking per phone number per clinic per day
CREATE UNIQUE INDEX IF NOT EXISTS idx_unique_active_booking_per_phone_per_day 
ON public.appointments (clinic_id, patient_phone, appointment_date) 
WHERE status IN ('Pending', 'Confirmed', 'Waiting', 'In consultation');

-- 7. Daily Tokens Table
CREATE TABLE IF NOT EXISTS public.tokens (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    clinic_id UUID NOT NULL REFERENCES public.clinics(id) ON DELETE CASCADE,
    appointment_id UUID REFERENCES public.appointments(id) ON DELETE CASCADE,
    token_number INT NOT NULL,
    token_date DATE NOT NULL,
    status TEXT NOT NULL DEFAULT 'waiting' CHECK (
        status IN ('waiting', 'calling', 'in_consultation', 'done', 'cancelled', 'skipped')
    ),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_clinic_date_token UNIQUE (clinic_id, token_date, token_number)
);

-- Foreign key link back from appointment to token
ALTER TABLE public.appointments 
DROP CONSTRAINT IF EXISTS fk_appointments_token;

ALTER TABLE public.appointments 
ADD CONSTRAINT fk_appointments_token 
FOREIGN KEY (token_id) REFERENCES public.tokens(id) ON DELETE SET NULL;

-- 8. Live Queue Status Table (Anonymized for Realtime Live Queue)
CREATE TABLE IF NOT EXISTS public.queue_status (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    clinic_id UUID NOT NULL REFERENCES public.clinics(id) ON DELETE CASCADE,
    queue_date DATE NOT NULL,
    current_token INT NOT NULL DEFAULT 0,
    total_tokens_issued INT NOT NULL DEFAULT 0,
    last_called_token_id UUID REFERENCES public.tokens(id) ON DELETE SET NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_clinic_queue_date UNIQUE (clinic_id, queue_date)
);

-- 9. Payments Table
CREATE TABLE IF NOT EXISTS public.payments (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    clinic_id UUID NOT NULL REFERENCES public.clinics(id) ON DELETE CASCADE,
    appointment_id UUID NOT NULL REFERENCES public.appointments(id) ON DELETE CASCADE,
    amount NUMERIC(10, 2) NOT NULL,
    currency TEXT NOT NULL DEFAULT 'INR',
    method TEXT NOT NULL CHECK (method IN ('upi', 'cash')),
    provider TEXT NOT NULL CHECK (provider IN ('razorpay', 'cashfree', 'cash')),
    provider_order_id TEXT,
    provider_payment_id TEXT,
    provider_signature TEXT,
    status TEXT NOT NULL DEFAULT 'pending' CHECK (
        status IN ('pending', 'paid', 'failed', 'refunded')
    ),
    verified_at TIMESTAMPTZ,
    notes JSONB DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 10. Subscriptions Table
CREATE TABLE IF NOT EXISTS public.subscriptions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    clinic_id UUID NOT NULL UNIQUE REFERENCES public.clinics(id) ON DELETE CASCADE,
    plan TEXT NOT NULL DEFAULT 'trial' CHECK (plan IN ('trial', 'starter', 'pro')),
    status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'past_due', 'cancelled')),
    valid_until TIMESTAMPTZ NOT NULL DEFAULT (NOW() + INTERVAL '30 days'),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 11. Audit Logs (Immutable Ledger)
CREATE TABLE IF NOT EXISTS public.audit_logs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    clinic_id UUID NOT NULL REFERENCES public.clinics(id) ON DELETE CASCADE,
    actor_id UUID REFERENCES auth.users(id) ON DELETE SET NULL,
    actor_role TEXT,
    action TEXT NOT NULL,
    resource_type TEXT NOT NULL,
    resource_id UUID,
    details JSONB NOT NULL DEFAULT '{}'::jsonb,
    ip_address TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Prevent any updates or deletes on audit_logs
CREATE OR REPLACE FUNCTION public.prevent_audit_log_modification()
RETURNS TRIGGER AS $$
BEGIN
    RAISE EXCEPTION 'Audit logs are immutable and cannot be updated or deleted.';
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_audit_logs_immutable ON public.audit_logs;
CREATE TRIGGER trg_audit_logs_immutable
BEFORE UPDATE OR DELETE ON public.audit_logs
FOR EACH ROW EXECUTE FUNCTION public.prevent_audit_log_modification();

-- 12. Public Clinics View (Safe for Anonymous visitors)
CREATE OR REPLACE VIEW public.public_clinics AS
SELECT 
    id, 
    name, 
    slug, 
    address, 
    phone, 
    timezone, 
    created_at
FROM public.clinics;

-- 13. Helpful Indexes
CREATE INDEX IF NOT EXISTS idx_appointments_clinic_date_status 
ON public.appointments (clinic_id, appointment_date, status);

CREATE INDEX IF NOT EXISTS idx_appointments_access_token 
ON public.appointments (access_token);

CREATE INDEX IF NOT EXISTS idx_tokens_clinic_date 
ON public.tokens (clinic_id, token_date, status);

CREATE INDEX IF NOT EXISTS idx_patients_clinic_phone 
ON public.patients (clinic_id, phone);

CREATE INDEX IF NOT EXISTS idx_payments_appointment 
ON public.payments (clinic_id, appointment_id, status);

CREATE INDEX IF NOT EXISTS idx_audit_logs_clinic_created 
ON public.audit_logs (clinic_id, created_at DESC);
