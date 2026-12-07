-- ====================================================================
-- ClinicQ Migration 002: Row Level Security & Functions
-- Multi-Tenant Security & Atomic Queue Automation
-- ====================================================================

-- 1. Helper Functions (SECURITY DEFINER avoids RLS recursion)
CREATE OR REPLACE FUNCTION public.get_current_clinic_id()
RETURNS UUID
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = public
AS $$
    SELECT clinic_id FROM public.profiles WHERE id = auth.uid() LIMIT 1;
$$;

CREATE OR REPLACE FUNCTION public.get_current_role()
RETURNS TEXT
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = public
AS $$
    SELECT role FROM public.profiles WHERE id = auth.uid() LIMIT 1;
$$;

CREATE OR REPLACE FUNCTION public.is_clinic_owner(p_clinic_id UUID)
RETURNS BOOLEAN
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = public
AS $$
    SELECT EXISTS (
        SELECT 1 FROM public.profiles
        WHERE id = auth.uid()
          AND clinic_id = p_clinic_id
          AND role = 'owner'
    );
$$;

-- 2. Enable RLS on All Tables
ALTER TABLE public.clinics ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.clinic_secrets ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.profiles ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.patients ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.appointments ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.tokens ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.queue_status ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.payments ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.subscriptions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.audit_logs ENABLE ROW LEVEL SECURITY;

-- 3. RLS Policies

-- --- clinics ---
DROP POLICY IF EXISTS "Staff can view their clinic" ON public.clinics;
CREATE POLICY "Staff can view their clinic"
ON public.clinics FOR SELECT
TO authenticated
USING (id = public.get_current_clinic_id());

DROP POLICY IF EXISTS "Owner can update their clinic" ON public.clinics;
CREATE POLICY "Owner can update their clinic"
ON public.clinics FOR UPDATE
TO authenticated
USING (id = public.get_current_clinic_id() AND public.get_current_role() = 'owner')
WITH CHECK (id = public.get_current_clinic_id() AND public.get_current_role() = 'owner');

-- --- clinic_secrets ---
-- Zero access for authenticated and anon roles; Accessible ONLY via service role
DROP POLICY IF EXISTS "No client access to secrets" ON public.clinic_secrets;
CREATE POLICY "No client access to secrets"
ON public.clinic_secrets
FOR ALL
TO authenticated, anon
USING (false);

-- --- profiles ---
DROP POLICY IF EXISTS "Staff can view colleagues in same clinic" ON public.profiles;
CREATE POLICY "Staff can view colleagues in same clinic"
ON public.profiles FOR SELECT
TO authenticated
USING (clinic_id = public.get_current_clinic_id());

DROP POLICY IF EXISTS "Owner can manage staff in their clinic" ON public.profiles;
CREATE POLICY "Owner can manage staff in their clinic"
ON public.profiles FOR INSERT
TO authenticated
WITH CHECK (
    clinic_id = public.get_current_clinic_id()
    AND public.get_current_role() = 'owner'
);

DROP POLICY IF EXISTS "Owner can update staff in their clinic" ON public.profiles;
CREATE POLICY "Owner can update staff in their clinic"
ON public.profiles FOR UPDATE
TO authenticated
USING (
    clinic_id = public.get_current_clinic_id()
    AND (public.get_current_role() = 'owner' OR id = auth.uid())
)
WITH CHECK (
    clinic_id = public.get_current_clinic_id()
    AND (public.get_current_role() = 'owner' OR id = auth.uid())
);

-- --- patients ---
DROP POLICY IF EXISTS "Staff can view patients of their clinic" ON public.patients;
CREATE POLICY "Staff can view patients of their clinic"
ON public.patients FOR SELECT
TO authenticated
USING (clinic_id = public.get_current_clinic_id());

DROP POLICY IF EXISTS "Staff can create patients in their clinic" ON public.patients;
CREATE POLICY "Staff can create patients in their clinic"
ON public.patients FOR INSERT
TO authenticated
WITH CHECK (clinic_id = public.get_current_clinic_id());

DROP POLICY IF EXISTS "Staff can update patients in their clinic" ON public.patients;
CREATE POLICY "Staff can update patients in their clinic"
ON public.patients FOR UPDATE
TO authenticated
USING (clinic_id = public.get_current_clinic_id())
WITH CHECK (clinic_id = public.get_current_clinic_id());

-- --- appointments ---
DROP POLICY IF EXISTS "Staff can view appointments of their clinic" ON public.appointments;
CREATE POLICY "Staff can view appointments of their clinic"
ON public.appointments FOR SELECT
TO authenticated
USING (clinic_id = public.get_current_clinic_id());

DROP POLICY IF EXISTS "Staff can create walk-in appointments" ON public.appointments;
CREATE POLICY "Staff can create walk-in appointments"
ON public.appointments FOR INSERT
TO authenticated
WITH CHECK (clinic_id = public.get_current_clinic_id());

DROP POLICY IF EXISTS "Staff can update appointments of their clinic" ON public.appointments;
CREATE POLICY "Staff can update appointments of their clinic"
ON public.appointments FOR UPDATE
TO authenticated
USING (clinic_id = public.get_current_clinic_id())
WITH CHECK (clinic_id = public.get_current_clinic_id());

-- --- tokens ---
-- Anonymous users have NO access to tokens table!
DROP POLICY IF EXISTS "Staff can view tokens of their clinic" ON public.tokens;
CREATE POLICY "Staff can view tokens of their clinic"
ON public.tokens FOR SELECT
TO authenticated
USING (clinic_id = public.get_current_clinic_id());

DROP POLICY IF EXISTS "Staff can update tokens of their clinic" ON public.tokens;
CREATE POLICY "Staff can update tokens of their clinic"
ON public.tokens FOR UPDATE
TO authenticated
USING (clinic_id = public.get_current_clinic_id())
WITH CHECK (clinic_id = public.get_current_clinic_id());

-- --- queue_status ---
-- Anonymous visitors and patients can SELECT queue_status (strictly anonymized: contains current_token, queue_date, total_tokens_issued)
DROP POLICY IF EXISTS "Anyone can view live queue status" ON public.queue_status;
CREATE POLICY "Anyone can view live queue status"
ON public.queue_status FOR SELECT
TO authenticated, anon
USING (true);

DROP POLICY IF EXISTS "Staff can update queue status" ON public.queue_status;
CREATE POLICY "Staff can update queue status"
ON public.queue_status FOR ALL
TO authenticated
USING (clinic_id = public.get_current_clinic_id())
WITH CHECK (clinic_id = public.get_current_clinic_id());

-- --- payments ---
DROP POLICY IF EXISTS "Staff can view payments of their clinic" ON public.payments;
CREATE POLICY "Staff can view payments of their clinic"
ON public.payments FOR SELECT
TO authenticated
USING (clinic_id = public.get_current_clinic_id());

-- Disallow direct client updates to payments; only backend service role updates payment status
DROP POLICY IF EXISTS "No client updates to payments" ON public.payments;
CREATE POLICY "No client updates to payments"
ON public.payments FOR UPDATE
TO authenticated, anon
USING (false);

-- --- subscriptions ---
DROP POLICY IF EXISTS "Owner can view their clinic subscription" ON public.subscriptions;
CREATE POLICY "Owner can view their clinic subscription"
ON public.subscriptions FOR SELECT
TO authenticated
USING (clinic_id = public.get_current_clinic_id() AND public.get_current_role() = 'owner');

-- --- audit_logs ---
DROP POLICY IF EXISTS "Owner can view audit logs" ON public.audit_logs;
CREATE POLICY "Owner can view audit logs"
ON public.audit_logs FOR SELECT
TO authenticated
USING (clinic_id = public.get_current_clinic_id() AND public.get_current_role() = 'owner');

DROP POLICY IF EXISTS "Staff can insert audit logs" ON public.audit_logs;
CREATE POLICY "Staff can insert audit logs"
ON public.audit_logs FOR INSERT
TO authenticated
WITH CHECK (clinic_id = public.get_current_clinic_id());


-- 4. Atomic Function: Generate Next Token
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
        RETURN v_existing_token;
    END IF;

    -- Get clinic timezone
    SELECT timezone INTO v_tz FROM public.clinics WHERE id = p_clinic_id;
    IF v_tz IS NULL THEN 
        v_tz := 'Asia/Kolkata'; 
    END IF;
    
    v_today := (CURRENT_TIMESTAMP AT TIME ZONE v_tz)::DATE;

    -- Transaction-level advisory lock unique to clinic + date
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

    -- Link token to appointment and confirm status
    UPDATE public.appointments
    SET status = 'Confirmed',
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


-- 5. Atomic Function: Call Next Token
CREATE OR REPLACE FUNCTION public.call_next_token(p_clinic_id UUID)
RETURNS INT
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
DECLARE
    v_tz TEXT;
    v_today DATE;
    v_current_token INT;
    v_next_token_row RECORD;
BEGIN
    SELECT timezone INTO v_tz FROM public.clinics WHERE id = p_clinic_id;
    IF v_tz IS NULL THEN 
        v_tz := 'Asia/Kolkata'; 
    END IF;
    v_today := (CURRENT_TIMESTAMP AT TIME ZONE v_tz)::DATE;

    PERFORM pg_advisory_xact_lock(hashtext('call_next_' || p_clinic_id::text || '_' || v_today::text));

    -- Find next waiting token for today
    SELECT * INTO v_next_token_row
    FROM public.tokens
    WHERE clinic_id = p_clinic_id
      AND token_date = v_today
      AND status = 'waiting'
    ORDER BY token_number ASC
    LIMIT 1;

    IF v_next_token_row.id IS NULL THEN
        -- No waiting tokens
        SELECT current_token INTO v_current_token
        FROM public.queue_status
        WHERE clinic_id = p_clinic_id AND queue_date = v_today;
        RETURN COALESCE(v_current_token, 0);
    END IF;

    -- Update token status to 'calling'
    UPDATE public.tokens
    SET status = 'calling', updated_at = NOW()
    WHERE id = v_next_token_row.id;

    -- Update appointment status to 'Waiting'
    IF v_next_token_row.appointment_id IS NOT NULL THEN
        UPDATE public.appointments
        SET status = 'Waiting', updated_at = NOW()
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


-- 6. Supabase Realtime Setup
DO $$
BEGIN
    -- Ensure queue_status and appointments are included in supabase_realtime publication
    IF NOT EXISTS (
        SELECT 1 FROM pg_publication_tables 
        WHERE pubname = 'supabase_realtime' AND tablename = 'queue_status'
    ) THEN
        ALTER PUBLICATION supabase_realtime ADD TABLE public.queue_status;
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_publication_tables 
        WHERE pubname = 'supabase_realtime' AND tablename = 'appointments'
    ) THEN
        ALTER PUBLICATION supabase_realtime ADD TABLE public.appointments;
    END IF;
END $$;
