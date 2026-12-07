-- ============================================================================
-- ClinicQ Phase 4 Migration: Realtime Replica Identity & Consultation Timestamps
-- ============================================================================

-- 1. Add avg_consultation_mins to clinics (default 10)
ALTER TABLE public.clinics
ADD COLUMN IF NOT EXISTS avg_consultation_mins INT NOT NULL DEFAULT 10;

-- 2. Add consultation timestamps to appointments
ALTER TABLE public.appointments
ADD COLUMN IF NOT EXISTS consultation_started_at TIMESTAMPTZ,
ADD COLUMN IF NOT EXISTS done_at TIMESTAMPTZ;

-- 3. Set REPLICA IDENTITY FULL on queue_status so all column values are published on UPDATE
ALTER TABLE public.queue_status REPLICA IDENTITY FULL;

-- 4. Confirm queue_status is in supabase_realtime publication
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_publication_tables 
        WHERE pubname = 'supabase_realtime' AND tablename = 'queue_status'
    ) THEN
        ALTER PUBLICATION supabase_realtime ADD TABLE public.queue_status;
    END IF;
END $$;

-- 5. Update call_next_token to record consultation_started_at
CREATE OR REPLACE FUNCTION public.call_next_token(p_clinic_id UUID)
RETURNS INT
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
DECLARE
    v_tz TEXT;
    v_today DATE;
    v_active_patient_token INT;
    v_next_token_row RECORD;
BEGIN
    SELECT timezone INTO v_tz FROM public.clinics WHERE id = p_clinic_id;
    IF v_tz IS NULL THEN 
        v_tz := 'Asia/Kolkata'; 
    END IF;
    v_today := (CURRENT_TIMESTAMP AT TIME ZONE v_tz)::DATE;

    PERFORM pg_advisory_xact_lock(hashtext('call_next_' || p_clinic_id::text || '_' || v_today::text));

    -- Check if someone is already in consultation today
    SELECT t.token_number INTO v_active_patient_token
    FROM public.tokens t
    WHERE t.clinic_id = p_clinic_id
      AND t.token_date = v_today
      AND t.status = 'in_consultation'
    LIMIT 1;

    IF v_active_patient_token IS NOT NULL THEN
        RAISE EXCEPTION 'A patient (Token #%) is already in consultation. Please complete the current consultation before calling next.', v_active_patient_token;
    END IF;

    -- Find next waiting token: ordered by COALESCE(requeue_order, token_number)
    SELECT * INTO v_next_token_row
    FROM public.tokens
    WHERE clinic_id = p_clinic_id
      AND token_date = v_today
      AND status = 'waiting'
    ORDER BY COALESCE(requeue_order, token_number) ASC
    LIMIT 1;

    IF v_next_token_row.id IS NULL THEN
        -- No waiting tokens
        RETURN 0;
    END IF;

    -- Update token status directly to 'in_consultation'
    UPDATE public.tokens
    SET status = 'in_consultation', updated_at = NOW()
    WHERE id = v_next_token_row.id;

    -- Update appointment status directly to 'In consultation' and record consultation_started_at
    IF v_next_token_row.appointment_id IS NOT NULL THEN
        UPDATE public.appointments
        SET status = 'In consultation',
            consultation_started_at = COALESCE(consultation_started_at, NOW()),
            updated_at = NOW()
        WHERE id = v_next_token_row.appointment_id;
    END IF;

    -- Update queue_status
    INSERT INTO public.queue_status (clinic_id, queue_date, current_token, last_called_token_id, updated_at)
    VALUES (p_clinic_id, v_today, v_next_token_row.token_number, v_next_token_row.id, NOW())
    ON CONFLICT (clinic_id, queue_date)
    DO UPDATE SET 
        current_token = EXCLUDED.current_token,
        last_called_token_id = EXCLUDED.last_called_token_id,
        updated_at = NOW();

    RETURN v_next_token_row.token_number;
END;
$$;
