-- ====================================================================
-- ClinicQ Migration 003: Phase 3 Queue Enhancements
-- Walk-in Optional Phone, Simplified Waiting Flow, Re-queue Ordering
-- ====================================================================

-- 1. Walk-in Optional Phone Support
ALTER TABLE public.appointments ALTER COLUMN patient_phone DROP NOT NULL;
ALTER TABLE public.patients ALTER COLUMN phone DROP NOT NULL;

ALTER TABLE public.patients DROP CONSTRAINT IF EXISTS uq_clinic_patient_phone;
DROP INDEX IF EXISTS idx_patients_clinic_phone;
CREATE UNIQUE INDEX IF NOT EXISTS idx_patients_clinic_phone 
ON public.patients (clinic_id, phone) 
WHERE phone IS NOT NULL;

-- 2. Add Re-queue Ordering Column to Tokens
ALTER TABLE public.tokens 
ADD COLUMN IF NOT EXISTS requeue_order INT DEFAULT NULL;

-- 3. Update generate_next_token: Confirm moves directly to 'Waiting'
CREATE OR REPLACE FUNCTION public.generate_next_token(
    p_clinic_id UUID, 
    p_appointment_id UUID
)
RETURNS INT
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
DECLARE
    v_tz TEXT;
    v_today DATE;
    v_next_token INT;
    v_token_id UUID;
    v_existing_token INT;
BEGIN
    -- Check if appointment already has a token
    SELECT t.token_number INTO v_existing_token
    FROM public.tokens t
    WHERE t.appointment_id = p_appointment_id
    LIMIT 1;

    IF v_existing_token IS NOT NULL THEN
        -- Make sure status is Waiting
        UPDATE public.appointments
        SET status = 'Waiting', updated_at = NOW()
        WHERE id = p_appointment_id AND status = 'Pending';
        RETURN v_existing_token;
    END IF;

    -- Get clinic timezone
    SELECT timezone INTO v_tz FROM public.clinics WHERE id = p_clinic_id;
    IF v_tz IS NULL THEN 
        v_tz := 'Asia/Kolkata'; 
    END IF;
    
    v_today := (CURRENT_TIMESTAMP AT TIME ZONE v_tz)::DATE;

    -- Advisory lock for atomic sequence per clinic + date
    PERFORM pg_advisory_xact_lock(hashtext('token_' || p_clinic_id::text || '_' || v_today::text));

    -- Determine next sequential token number for this clinic today
    SELECT COALESCE(MAX(token_number), 0) + 1
    INTO v_next_token
    FROM public.tokens
    WHERE clinic_id = p_clinic_id AND token_date = v_today;

    -- Insert new token record
    INSERT INTO public.tokens (
        clinic_id, 
        appointment_id, 
        token_number, 
        token_date, 
        status
    )
    VALUES (
        p_clinic_id, 
        p_appointment_id, 
        v_next_token, 
        v_today, 
        'waiting'
    )
    RETURNING id INTO v_token_id;

    -- Confirm appointment straight to 'Waiting'
    UPDATE public.appointments
    SET status = 'Waiting',
        token_id = v_token_id,
        updated_at = NOW()
    WHERE id = p_appointment_id;

    -- Upsert queue_status for today
    INSERT INTO public.queue_status (clinic_id, queue_date, current_token, total_tokens_issued, updated_at)
    VALUES (p_clinic_id, v_today, 0, v_next_token, NOW())
    ON CONFLICT (clinic_id, queue_date)
    DO UPDATE SET 
        total_tokens_issued = GREATEST(public.queue_status.total_tokens_issued, EXCLUDED.total_tokens_issued),
        updated_at = NOW();

    RETURN v_next_token;
END;
$$;


-- 4. Update call_next_token:
-- Refuses if someone is currently in consultation.
-- Takes lowest waiting token ordered by COALESCE(requeue_order, token_number) ASC.
-- Sets directly to 'In consultation'.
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

    -- Update appointment status directly to 'In consultation'
    IF v_next_token_row.appointment_id IS NOT NULL THEN
        UPDATE public.appointments
        SET status = 'In consultation', updated_at = NOW()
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


-- 5. Atomic Re-queue Function (Sends No-Show to END of line)
CREATE OR REPLACE FUNCTION public.requeue_noshow_token(
    p_clinic_id UUID, 
    p_appointment_id UUID
)
RETURNS INT
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
DECLARE
    v_tz TEXT;
    v_today DATE;
    v_token_id UUID;
    v_token_number INT;
    v_max_order INT;
BEGIN
    SELECT timezone INTO v_tz FROM public.clinics WHERE id = p_clinic_id;
    IF v_tz IS NULL THEN v_tz := 'Asia/Kolkata'; END IF;
    v_today := (CURRENT_TIMESTAMP AT TIME ZONE v_tz)::DATE;

    PERFORM pg_advisory_xact_lock(hashtext('requeue_' || p_clinic_id::text || '_' || v_today::text));

    -- Get token for this appointment
    SELECT id, token_number INTO v_token_id, v_token_number
    FROM public.tokens
    WHERE appointment_id = p_appointment_id AND token_date = v_today;

    IF v_token_id IS NULL THEN
        RAISE EXCEPTION 'No active token found for this appointment today.';
    END IF;

    -- Calculate max order so far today to place this token at the END of the queue
    SELECT GREATEST(
        COALESCE(MAX(token_number), 0),
        COALESCE(MAX(requeue_order), 0)
    ) + 1
    INTO v_max_order
    FROM public.tokens
    WHERE clinic_id = p_clinic_id AND token_date = v_today;

    -- Set token back to waiting with new requeue_order
    UPDATE public.tokens
    SET status = 'waiting',
        requeue_order = v_max_order,
        updated_at = NOW()
    WHERE id = v_token_id;

    -- Set appointment back to Waiting
    UPDATE public.appointments
    SET status = 'Waiting',
        updated_at = NOW()
    WHERE id = p_appointment_id;

    RETURN v_token_number;
END;
$$;


-- 6. Nightly Stale Appointments Cleanup Function
CREATE OR REPLACE FUNCTION public.close_stale_daily_appointments()
RETURNS INT
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
DECLARE
    v_closed_count INT := 0;
BEGIN
    -- Closes any Pending or Waiting appointments from previous days as 'No-show'
    UPDATE public.appointments a
    SET status = 'No-show',
        updated_at = NOW()
    FROM public.clinics c
    WHERE a.clinic_id = c.id
      AND a.appointment_date < (CURRENT_TIMESTAMP AT TIME ZONE c.timezone)::DATE
      AND a.status IN ('Pending', 'Waiting', 'In consultation');

    GET DIAGNOSTICS v_closed_count = ROW_COUNT;
    RETURN v_closed_count;
END;
$$;
