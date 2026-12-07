-- =============================================================================
-- Migration 009: Pilot Readiness (Idle Timeout, Session Revocation, Onboarding)
-- =============================================================================

BEGIN;

-- 1. Add owner-configurable receptionist idle timeout & onboarding state to clinics
ALTER TABLE public.clinics
ADD COLUMN IF NOT EXISTS receptionist_idle_minutes INT NOT NULL DEFAULT 120,
ADD COLUMN IF NOT EXISTS onboarding_qr_opened BOOLEAN NOT NULL DEFAULT false,
ADD COLUMN IF NOT EXISTS onboarding_tv_opened BOOLEAN NOT NULL DEFAULT false,
ADD COLUMN IF NOT EXISTS onboarding_dismissed BOOLEAN NOT NULL DEFAULT false;

-- Add check constraint for receptionist_idle_minutes (15 to 480 minutes) if not present
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 
        FROM pg_constraint 
        WHERE conname = 'chk_clinics_receptionist_idle_minutes'
    ) THEN
        ALTER TABLE public.clinics
        ADD CONSTRAINT chk_clinics_receptionist_idle_minutes 
        CHECK (receptionist_idle_minutes BETWEEN 15 AND 480);
    END IF;
END $$;

-- 2. Add sessions_revoked_at to profiles for immediate token invalidation
ALTER TABLE public.profiles
ADD COLUMN IF NOT EXISTS sessions_revoked_at TIMESTAMPTZ DEFAULT NULL;

COMMENT ON COLUMN public.clinics.receptionist_idle_minutes IS 'Inactivity timeout in minutes for receptionists (15 to 480 mins, default 120).';
COMMENT ON COLUMN public.clinics.onboarding_qr_opened IS 'Tracks whether the clinic owner has opened the QR poster page.';
COMMENT ON COLUMN public.clinics.onboarding_tv_opened IS 'Tracks whether the clinic owner has opened the live TV display page.';
COMMENT ON COLUMN public.clinics.onboarding_dismissed IS 'Tracks whether the clinic owner has dismissed the onboarding checklist card.';
COMMENT ON COLUMN public.profiles.sessions_revoked_at IS 'Timestamp of global session revocation; JWT tokens with iat before this timestamp are rejected.';

COMMIT;
