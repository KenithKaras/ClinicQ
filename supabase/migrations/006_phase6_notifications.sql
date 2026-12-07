-- ============================================================================
-- ClinicQ Phase 6 Migration: Message Notifications & Outbox Pattern
-- ============================================================================

-- 1. Notification settings in clinics table
ALTER TABLE public.clinics
ADD COLUMN IF NOT EXISTS notify_sms_enabled BOOLEAN NOT NULL DEFAULT false,
ADD COLUMN IF NOT EXISTS notify_whatsapp_enabled BOOLEAN NOT NULL DEFAULT true,
ADD COLUMN IF NOT EXISTS notify_threshold_ahead INT NOT NULL DEFAULT 2,
ADD COLUMN IF NOT EXISTS daily_notification_cap INT NOT NULL DEFAULT 200;

-- 2. Notification tracking in appointments table
ALTER TABLE public.appointments
ADD COLUMN IF NOT EXISTS whatsapp_opt_in BOOLEAN NOT NULL DEFAULT false,
ADD COLUMN IF NOT EXISTS manual_resends_count INT NOT NULL DEFAULT 0;

-- 3. Opt-out records table (support STOP / patient opt-out)
CREATE TABLE IF NOT EXISTS public.opt_out_records (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    phone TEXT NOT NULL UNIQUE,
    channel TEXT NOT NULL DEFAULT 'all' CHECK (channel IN ('all', 'whatsapp', 'sms')),
    reason TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 4. Notification Outbox & Logs table
CREATE TABLE IF NOT EXISTS public.notification_logs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    clinic_id UUID NOT NULL REFERENCES public.clinics(id) ON DELETE CASCADE,
    appointment_id UUID REFERENCES public.appointments(id) ON DELETE CASCADE,
    event_type TEXT NOT NULL CHECK (
        event_type IN (
            'confirmed', 
            'confirmed_ready', 
            'turn_approaching', 
            'called_in', 
            'receipt', 
            'cancelled', 
            'test_message', 
            'manual_resend_1', 
            'manual_resend_2', 
            'manual_resend_3'
        )
    ),
    channel TEXT NOT NULL CHECK (channel IN ('whatsapp', 'sms')),
    recipient_phone TEXT NOT NULL,
    recipient_phone_masked TEXT NOT NULL,
    patient_first_name TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'processing', 'sent', 'failed', 'skipped')),
    attempts INT NOT NULL DEFAULT 0,
    max_attempts INT NOT NULL DEFAULT 3,
    last_attempt_at TIMESTAMPTZ,
    next_retry_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    sent_at TIMESTAMPTZ,
    error_message TEXT,
    provider TEXT NOT NULL DEFAULT 'mock',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Index for worker poll: fast lookup of pending items ready for dispatch
CREATE INDEX IF NOT EXISTS idx_notification_logs_poll 
ON public.notification_logs(status, next_retry_at) 
WHERE status = 'pending';

-- Index for per-phone daily cap check
CREATE INDEX IF NOT EXISTS idx_notification_logs_phone_today 
ON public.notification_logs(recipient_phone, created_at);

-- Index for per-clinic daily cap check
CREATE INDEX IF NOT EXISTS idx_notification_logs_clinic_today 
ON public.notification_logs(clinic_id, created_at);

-- 5. UNIQUE CONSTRAINT to claim slot BEFORE sending
-- Guarantees atomic enqueue: only ONE notification per event_type per channel per appointment!
CREATE UNIQUE INDEX IF NOT EXISTS uq_notification_slot
ON public.notification_logs(appointment_id, event_type, channel)
WHERE appointment_id IS NOT NULL;

-- 6. Row Level Security on notification_logs
ALTER TABLE public.notification_logs ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "Staff can view notification logs of their clinic" ON public.notification_logs;
CREATE POLICY "Staff can view notification logs of their clinic"
ON public.notification_logs FOR SELECT
TO authenticated
USING (clinic_id = public.get_current_clinic_id());

-- Opt-out table: readable/writable by service role only, or staff of clinic
ALTER TABLE public.opt_out_records ENABLE ROW LEVEL SECURITY;
