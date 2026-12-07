-- ============================================================================
-- ClinicQ Phase 5 Migration: Billing, Direct UPI Settings & Realtime Versioning
-- ============================================================================

-- 1. Add version counter to queue_status
ALTER TABLE public.queue_status
ADD COLUMN IF NOT EXISTS version BIGINT NOT NULL DEFAULT 1;

-- 2. Add UPI settings to clinics table
ALTER TABLE public.clinics
ADD COLUMN IF NOT EXISTS upi_id TEXT,
ADD COLUMN IF NOT EXISTS upi_payee_name TEXT,
ADD COLUMN IF NOT EXISTS upi_enabled BOOLEAN NOT NULL DEFAULT false;

-- 3. Add payment tracking columns to appointments table
ALTER TABLE public.appointments
ADD COLUMN IF NOT EXISTS payment_claimed_method TEXT,
ADD COLUMN IF NOT EXISTS payment_claimed_at TIMESTAMPTZ,
ADD COLUMN IF NOT EXISTS paid_at TIMESTAMPTZ;

-- 4. Enhance payments table
ALTER TABLE public.payments ALTER COLUMN provider DROP NOT NULL;
ALTER TABLE public.payments DROP CONSTRAINT IF EXISTS payments_provider_check;
ALTER TABLE public.payments DROP CONSTRAINT IF EXISTS payments_status_check;
ALTER TABLE public.payments ADD CONSTRAINT payments_status_check CHECK (status IN ('completed', 'reversed', 'pending', 'paid', 'failed', 'refunded'));

ALTER TABLE public.payments
ADD COLUMN IF NOT EXISTS method TEXT NOT NULL DEFAULT 'cash',
ADD COLUMN IF NOT EXISTS reference_note TEXT,
ADD COLUMN IF NOT EXISTS marked_by UUID REFERENCES public.profiles(id) ON DELETE SET NULL,
ADD COLUMN IF NOT EXISTS marked_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
ADD COLUMN IF NOT EXISTS reversed_at TIMESTAMPTZ,
ADD COLUMN IF NOT EXISTS reversed_by UUID REFERENCES public.profiles(id) ON DELETE SET NULL,
ADD COLUMN IF NOT EXISTS reversal_reason TEXT;

-- Prevent marking paid twice at database constraint level
CREATE UNIQUE INDEX IF NOT EXISTS uq_active_payment_per_appointment 
ON public.payments(appointment_id) 
WHERE status = 'completed';

-- 5. Database Trigger: On appointment status change, bump queue_status.version
CREATE OR REPLACE FUNCTION public.fn_bump_queue_status_version()
RETURNS TRIGGER
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
BEGIN
    -- Only bump if status changed, payment claimed, or payment cleared
    IF (TG_OP = 'INSERT') 
       OR (NEW.status IS DISTINCT FROM OLD.status) 
       OR (NEW.payment_claimed_at IS DISTINCT FROM OLD.payment_claimed_at)
       OR (NEW.paid_at IS DISTINCT FROM OLD.paid_at) THEN
       
        INSERT INTO public.queue_status (clinic_id, queue_date, current_token, total_tokens_issued, version, updated_at)
        VALUES (NEW.clinic_id, NEW.appointment_date, 0, 0, 1, NOW())
        ON CONFLICT (clinic_id, queue_date) DO UPDATE
        SET 
            version = public.queue_status.version + 1,
            updated_at = NOW();
    END IF;
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_appointment_bump_queue_version ON public.appointments;
CREATE TRIGGER trg_appointment_bump_queue_version
AFTER INSERT OR UPDATE ON public.appointments
FOR EACH ROW
EXECUTE FUNCTION public.fn_bump_queue_status_version();

-- 6. Ensure RLS on payments
ALTER TABLE public.payments ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "Staff can view payments of their clinic" ON public.payments;
CREATE POLICY "Staff can view payments of their clinic"
ON public.payments FOR SELECT
TO authenticated
USING (clinic_id = public.get_current_clinic_id());
