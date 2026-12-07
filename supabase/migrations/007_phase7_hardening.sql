-- ====================================================================
-- ClinicQ Migration 007: Phase 7 Security Hardening & SaaS Guardrails
-- ====================================================================

-- 1. SaaS Subscriptions & Data Retention on clinics table
ALTER TABLE public.clinics 
ADD COLUMN IF NOT EXISTS subscription_status VARCHAR(20) NOT NULL DEFAULT 'trial'
CHECK (subscription_status IN ('trial', 'active', 'past_due', 'expired', 'canceled'));

ALTER TABLE public.clinics 
ADD COLUMN IF NOT EXISTS trial_ends_at TIMESTAMPTZ NOT NULL DEFAULT (NOW() + INTERVAL '14 days');

ALTER TABLE public.clinics 
ADD COLUMN IF NOT EXISTS data_retention_months INT NOT NULL DEFAULT 24;

-- 2. View Security: Enforce security_invoker on public_clinics
-- This ensures the view executes under the calling role's permissions rather than view owner
ALTER VIEW public.public_clinics SET (security_invoker = true);

-- Enable anonymous users to read non-sensitive columns of clinics via public_clinics view
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_policies 
        WHERE tablename = 'clinics' AND policyname = 'Anonymous can read public clinic info'
    ) THEN
        CREATE POLICY "Anonymous can read public clinic info"
        ON public.clinics
        FOR SELECT
        TO anon
        USING (true);
    END IF;
END $$;

-- 3. Explicit default deny on opt_out_records for client roles
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_policies 
        WHERE tablename = 'opt_out_records' AND policyname = 'Service role only access to opt_out_records'
    ) THEN
        CREATE POLICY "Service role only access to opt_out_records"
        ON public.opt_out_records
        FOR ALL
        TO anon, authenticated
        USING (false);
    END IF;
END $$;

-- 4. Right-to-Erasure Database Procedure
CREATE OR REPLACE FUNCTION public.anonymize_patient_data(
    p_patient_id UUID,
    p_clinic_id UUID
)
RETURNS JSONB
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
DECLARE
    v_affected INT := 0;
BEGIN
    -- Verify patient belongs to the clinic
    IF NOT EXISTS (
        SELECT 1 FROM public.patients WHERE id = p_patient_id AND clinic_id = p_clinic_id
    ) THEN
        RETURN jsonb_build_object('success', false, 'error', 'Patient not found in this clinic');
    END IF;

    -- Anonymize patient profile
    UPDATE public.patients
    SET name = 'Anonymous Patient',
        phone = NULL,
        updated_at = NOW()
    WHERE id = p_patient_id AND clinic_id = p_clinic_id;

    -- Anonymize appointment records (clear name, phone, medical reason text, whatsapp opt in)
    -- Preserves token, bill_amount, and payment records for clinic tax/financial audit
    UPDATE public.appointments
    SET patient_name = 'Anonymous Patient',
        patient_phone = NULL,
        reason = 'Patient data erased upon request',
        whatsapp_opt_in = false,
        updated_at = NOW()
    WHERE patient_id = p_patient_id AND clinic_id = p_clinic_id;
    GET DIAGNOSTICS v_affected = ROW_COUNT;

    -- Delete notification logs associated with this patient's appointments
    DELETE FROM public.notification_logs
    WHERE appointment_id IN (
        SELECT id FROM public.appointments WHERE patient_id = p_patient_id AND clinic_id = p_clinic_id
    );

    RETURN jsonb_build_object(
        'success', true, 
        'appointments_anonymized', v_affected,
        'message', 'Patient personal data successfully erased'
    );
END;
$$;

REVOKE EXECUTE ON FUNCTION public.anonymize_patient_data(UUID, UUID) FROM PUBLIC;
REVOKE EXECUTE ON FUNCTION public.anonymize_patient_data(UUID, UUID) FROM anon;
GRANT EXECUTE ON FUNCTION public.anonymize_patient_data(UUID, UUID) TO authenticated;
