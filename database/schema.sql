-- ============================================================================
-- SmartVote - Secure Online Voting System
-- PostgreSQL / Supabase Complete Database Schema
-- ============================================================================
-- Run this script in the Supabase SQL Editor (Dashboard -> SQL Editor -> New Query).
--
-- Security Design Highlights:
--   1. Ballot Secrecy: `voter_participation` records WHO voted, while
--      `anonymous_ballots` records WHICH candidate received a vote with NO voter_id.
--   2. Atomic Vote Casting: `cast_anonymous_ballot()` validates eligibility,
--      election state, time window, and uniqueness inside one DB transaction.
--   3. Row Level Security (RLS): Enabled on every table. Direct client access to
--      `anonymous_ballots` is completely blocked.
-- ============================================================================

-- Required extension for UUID generation and cryptographic digests
CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- ----------------------------------------------------------------------------
-- 1. ENUM TYPES (Idempotent creation)
-- ----------------------------------------------------------------------------
DO $$ BEGIN
    CREATE TYPE user_role AS ENUM ('super_admin', 'election_admin', 'voter');
EXCEPTION
    WHEN duplicate_object THEN NULL;
END $$;

DO $$ BEGIN
    CREATE TYPE election_status AS ENUM ('draft', 'scheduled', 'active', 'completed', 'cancelled');
EXCEPTION
    WHEN duplicate_object THEN NULL;
END $$;

DO $$ BEGIN
    CREATE TYPE notification_type AS ENUM ('info', 'success', 'warning', 'election');
EXCEPTION
    WHEN duplicate_object THEN NULL;
END $$;

-- ----------------------------------------------------------------------------
-- 2. UTILITY TRIGGER FUNCTION: Auto-update `updated_at`
-- ----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION public.set_updated_at()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$;

-- ----------------------------------------------------------------------------
-- 3. TABLE: profiles
-- Stores application user metadata, role, and verification state.
-- Linked 1-to-1 with Supabase `auth.users(id)`.
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.profiles (
    id              UUID PRIMARY KEY REFERENCES auth.users(id) ON DELETE CASCADE,
    email           TEXT NOT NULL UNIQUE,
    full_name       TEXT NOT NULL CHECK (char_length(trim(full_name)) >= 2),
    role            user_role NOT NULL DEFAULT 'voter',
    department      TEXT DEFAULT '',
    organization    TEXT DEFAULT '',
    voter_code      TEXT UNIQUE,
    phone           TEXT DEFAULT '',
    avatar_url      TEXT DEFAULT '',
    is_verified     BOOLEAN NOT NULL DEFAULT FALSE,
    is_active       BOOLEAN NOT NULL DEFAULT TRUE,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_profiles_role ON public.profiles(role);
CREATE INDEX IF NOT EXISTS idx_profiles_department ON public.profiles(department);
CREATE INDEX IF NOT EXISTS idx_profiles_is_active ON public.profiles(is_active);

DROP TRIGGER IF EXISTS trg_profiles_updated_at ON public.profiles;
CREATE TRIGGER trg_profiles_updated_at
    BEFORE UPDATE ON public.profiles
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- Automatically provision a profile when a user registers via Supabase Auth
CREATE OR REPLACE FUNCTION public.handle_new_user()
RETURNS TRIGGER
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
BEGIN
    INSERT INTO public.profiles (id, email, full_name, role, department, organization, is_verified)
    VALUES (
        NEW.id,
        LOWER(NEW.email),
        COALESCE(NULLIF(trim(NEW.raw_user_meta_data ->> 'full_name'), ''), split_part(NEW.email, '@', 1)),
        'voter',
        COALESCE(NEW.raw_user_meta_data ->> 'department', ''),
        COALESCE(NEW.raw_user_meta_data ->> 'organization', ''),
        (NEW.email_confirmed_at IS NOT NULL)
    )
    ON CONFLICT (id) DO UPDATE
        SET email = EXCLUDED.email,
            is_verified = (NEW.email_confirmed_at IS NOT NULL);
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS on_auth_user_created ON auth.users;
CREATE TRIGGER on_auth_user_created
    AFTER INSERT ON auth.users
    FOR EACH ROW EXECUTE FUNCTION public.handle_new_user();

-- ----------------------------------------------------------------------------
-- 4. TABLE: elections
-- Stores election configuration, schedule window, rules, and publication state.
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.elections (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    title               TEXT NOT NULL CHECK (char_length(trim(title)) >= 3),
    description         TEXT NOT NULL DEFAULT '',
    category            TEXT NOT NULL DEFAULT 'General',
    department          TEXT DEFAULT NULL,
    status              election_status NOT NULL DEFAULT 'draft',
    starts_at           TIMESTAMPTZ NOT NULL,
    ends_at             TIMESTAMPTZ NOT NULL,
    rules               JSONB NOT NULL DEFAULT '{"max_choices": 1, "require_verified_email": true}'::jsonb,
    allow_all_voters    BOOLEAN NOT NULL DEFAULT TRUE,
    results_published   BOOLEAN NOT NULL DEFAULT FALSE,
    published_at        TIMESTAMPTZ DEFAULT NULL,
    created_by          UUID REFERENCES public.profiles(id) ON DELETE SET NULL,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT chk_election_dates CHECK (ends_at > starts_at)
);

CREATE INDEX IF NOT EXISTS idx_elections_status ON public.elections(status);
CREATE INDEX IF NOT EXISTS idx_elections_window ON public.elections(starts_at, ends_at);
CREATE INDEX IF NOT EXISTS idx_elections_department ON public.elections(department);
CREATE INDEX IF NOT EXISTS idx_elections_published ON public.elections(results_published);

DROP TRIGGER IF EXISTS trg_elections_updated_at ON public.elections;
CREATE TRIGGER trg_elections_updated_at
    BEFORE UPDATE ON public.elections
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- ----------------------------------------------------------------------------
-- 5. TABLE: candidates
-- Stores candidate profiles linked to an election.
-- Composite unique key (id, election_id) enables strict ballot integrity.
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.candidates (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    election_id     UUID NOT NULL REFERENCES public.elections(id) ON DELETE CASCADE,
    full_name       TEXT NOT NULL CHECK (char_length(trim(full_name)) >= 2),
    department      TEXT NOT NULL DEFAULT '',
    organization    TEXT NOT NULL DEFAULT '',
    description     TEXT NOT NULL DEFAULT '',
    manifesto       TEXT NOT NULL DEFAULT '',
    photo_url       TEXT NOT NULL DEFAULT '',
    display_order   INTEGER NOT NULL DEFAULT 0,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_candidate_id_election UNIQUE (id, election_id),
    CONSTRAINT uq_candidate_name_per_election UNIQUE (election_id, full_name)
);

CREATE INDEX IF NOT EXISTS idx_candidates_election ON public.candidates(election_id, display_order);

DROP TRIGGER IF EXISTS trg_candidates_updated_at ON public.candidates;
CREATE TRIGGER trg_candidates_updated_at
    BEFORE UPDATE ON public.candidates
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- ----------------------------------------------------------------------------
-- 6. TABLE: voter_eligibility
-- Explicit per-election voter eligibility whitelist / override list.
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.voter_eligibility (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    election_id     UUID NOT NULL REFERENCES public.elections(id) ON DELETE CASCADE,
    voter_id        UUID NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
    is_eligible     BOOLEAN NOT NULL DEFAULT TRUE,
    added_by        UUID REFERENCES public.profiles(id) ON DELETE SET NULL,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_voter_eligibility UNIQUE (election_id, voter_id)
);

CREATE INDEX IF NOT EXISTS idx_voter_eligibility_election ON public.voter_eligibility(election_id, is_eligible);
CREATE INDEX IF NOT EXISTS idx_voter_eligibility_voter ON public.voter_eligibility(voter_id);

-- ----------------------------------------------------------------------------
-- 7. TABLE: voter_participation
-- Tracks ONLY whether a voter participated in an election (NO candidate link).
-- Enforces one vote per eligible voter per election via UNIQUE constraint.
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.voter_participation (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    election_id     UUID NOT NULL REFERENCES public.elections(id) ON DELETE CASCADE,
    voter_id        UUID NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
    receipt_code    TEXT NOT NULL UNIQUE,
    voted_at        TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_one_vote_per_voter_per_election UNIQUE (election_id, voter_id)
);

CREATE INDEX IF NOT EXISTS idx_participation_election ON public.voter_participation(election_id);
CREATE INDEX IF NOT EXISTS idx_participation_voter ON public.voter_participation(voter_id, voted_at DESC);

-- ----------------------------------------------------------------------------
-- 8. TABLE: anonymous_ballots
-- Stores cast ballots with ZERO voter identity columns.
-- Composite FK guarantees the candidate belongs to the same election.
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.anonymous_ballots (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    election_id     UUID NOT NULL REFERENCES public.elections(id) ON DELETE CASCADE,
    candidate_id    UUID NOT NULL,
    ballot_hash     TEXT NOT NULL UNIQUE,
    cast_at         TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT fk_ballot_candidate_in_election
        FOREIGN KEY (candidate_id, election_id)
        REFERENCES public.candidates(id, election_id)
        ON DELETE RESTRICT
);

CREATE INDEX IF NOT EXISTS idx_anonymous_ballots_election_candidate
    ON public.anonymous_ballots(election_id, candidate_id);

-- ----------------------------------------------------------------------------
-- 9. TABLE: election_results
-- Controlled derived aggregate snapshot generated from `anonymous_ballots`.
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.election_results (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    election_id         UUID NOT NULL REFERENCES public.elections(id) ON DELETE CASCADE,
    candidate_id        UUID NOT NULL REFERENCES public.candidates(id) ON DELETE CASCADE,
    vote_count          INTEGER NOT NULL DEFAULT 0 CHECK (vote_count >= 0),
    vote_percentage     NUMERIC(6, 2) NOT NULL DEFAULT 0.00,
    total_votes         INTEGER NOT NULL DEFAULT 0 CHECK (total_votes >= 0),
    eligible_voters     INTEGER NOT NULL DEFAULT 0 CHECK (eligible_voters >= 0),
    turnout_percentage  NUMERIC(6, 2) NOT NULL DEFAULT 0.00,
    is_final            BOOLEAN NOT NULL DEFAULT FALSE,
    computed_at         TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_result_election_candidate UNIQUE (election_id, candidate_id)
);

CREATE INDEX IF NOT EXISTS idx_election_results_election ON public.election_results(election_id);

-- ----------------------------------------------------------------------------
-- 10. TABLE: audit_logs
-- Immutable security & administrative activity trail.
-- NEVER stores candidate_id for voting actions to preserve ballot secrecy.
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.audit_logs (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    actor_id        UUID REFERENCES public.profiles(id) ON DELETE SET NULL,
    actor_role      TEXT NOT NULL DEFAULT 'system',
    action          TEXT NOT NULL,
    resource_type   TEXT NOT NULL DEFAULT '',
    resource_id     TEXT NOT NULL DEFAULT '',
    details         JSONB NOT NULL DEFAULT '{}'::jsonb,
    ip_address      TEXT DEFAULT '',
    user_agent      TEXT DEFAULT '',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_audit_logs_created ON public.audit_logs(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_audit_logs_actor ON public.audit_logs(actor_id);
CREATE INDEX IF NOT EXISTS idx_audit_logs_action ON public.audit_logs(action);

-- ----------------------------------------------------------------------------
-- 11. TABLE: notifications
-- User-facing election & security notifications.
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.notifications (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id         UUID NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
    election_id     UUID REFERENCES public.elections(id) ON DELETE CASCADE,
    title           TEXT NOT NULL,
    message         TEXT NOT NULL,
    type            notification_type NOT NULL DEFAULT 'info',
    is_read         BOOLEAN NOT NULL DEFAULT FALSE,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_notifications_user_unread
    ON public.notifications(user_id, is_read, created_at DESC);

-- ----------------------------------------------------------------------------
-- 12. TABLE: otp_codes
-- Short-lived hashed OTP tokens for email verification & password reset.
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.otp_codes (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id         UUID REFERENCES public.profiles(id) ON DELETE CASCADE,
    email           TEXT NOT NULL,
    purpose         TEXT NOT NULL CHECK (purpose IN ('email_verify', 'password_reset')),
    code_hash       TEXT NOT NULL,
    expires_at      TIMESTAMPTZ NOT NULL,
    consumed_at     TIMESTAMPTZ DEFAULT NULL,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_otp_codes_email_purpose ON public.otp_codes(email, purpose, expires_at DESC);

-- ----------------------------------------------------------------------------
-- 13. HELPER FUNCTION: Check Admin Role for RLS
-- ----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION public.is_admin(uid UUID DEFAULT auth.uid())
RETURNS BOOLEAN
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = public
AS $$
    SELECT EXISTS (
        SELECT 1
        FROM public.profiles
        WHERE id = uid
          AND is_active = TRUE
          AND role IN ('super_admin', 'election_admin')
    );
$$;

-- ----------------------------------------------------------------------------
-- 14. FUNCTION: Sync Election Statuses Automatically
-- Transitions scheduled -> active and active -> completed based on NOW().
-- ----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION public.sync_election_statuses()
RETURNS VOID
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
BEGIN
    -- Activate scheduled elections whose start time has arrived
    UPDATE public.elections
    SET status = 'active'
    WHERE status = 'scheduled'
      AND starts_at <= NOW()
      AND ends_at > NOW();

    -- Complete scheduled or active elections whose end time has passed
    UPDATE public.elections
    SET status = 'completed'
    WHERE status IN ('scheduled', 'active')
      AND ends_at <= NOW();
END;
$$;

-- ----------------------------------------------------------------------------
-- 15. FUNCTION: Count Eligible Voters for an Election
-- ----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION public.count_eligible_voters(p_election_id UUID)
RETURNS INTEGER
LANGUAGE plpgsql
STABLE
SECURITY DEFINER
SET search_path = public
AS $$
DECLARE
    v_election RECORD;
    v_count INTEGER := 0;
BEGIN
    SELECT id, allow_all_voters, department
    INTO v_election
    FROM public.elections
    WHERE id = p_election_id;

    IF NOT FOUND THEN
        RETURN 0;
    END IF;

    IF v_election.allow_all_voters THEN
        SELECT COUNT(*)
        INTO v_count
        FROM public.profiles p
        LEFT JOIN public.voter_eligibility ve
               ON ve.election_id = p_election_id AND ve.voter_id = p.id
        WHERE p.is_active = TRUE
          AND p.role = 'voter'
          AND COALESCE(ve.is_eligible, TRUE) = TRUE
          AND (
              v_election.department IS NULL
              OR trim(v_election.department) = ''
              OR LOWER(p.department) = LOWER(v_election.department)
              OR ve.is_eligible = TRUE
          );
    ELSE
        SELECT COUNT(*)
        INTO v_count
        FROM public.voter_eligibility ve
        JOIN public.profiles p ON p.id = ve.voter_id
        WHERE ve.election_id = p_election_id
          AND ve.is_eligible = TRUE
          AND p.is_active = TRUE;
    END IF;

    RETURN v_count;
END;
$$;

-- ----------------------------------------------------------------------------
-- 16. FUNCTION: Atomic & Anonymous Vote Casting (`cast_anonymous_ballot`)
-- Guarantees:
--   * Active election and strict time window enforcement
--   * Active, eligible voter enforcement
--   * Row-level lock + unique constraint preventing concurrent duplicate votes
--   * Strict separation between `voter_participation` and `anonymous_ballots`
-- ----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION public.cast_anonymous_ballot(
    p_election_id UUID,
    p_voter_id UUID,
    p_candidate_id UUID,
    p_receipt_code TEXT,
    p_ip_address TEXT DEFAULT ''
)
RETURNS JSONB
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
DECLARE
    v_election      RECORD;
    v_profile       RECORD;
    v_elig_override BOOLEAN;
    v_candidate_ok  BOOLEAN;
    v_ballot_hash   TEXT;
    v_voted_at      TIMESTAMPTZ := NOW();
BEGIN
    -- Keep election states synchronized before checking
    PERFORM public.sync_election_statuses();

    -- 1. Lock the election row for consistent validation
    SELECT *
    INTO v_election
    FROM public.elections
    WHERE id = p_election_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'ELECTION_NOT_FOUND: Election does not exist.';
    END IF;

    IF v_election.status = 'cancelled' THEN
        RAISE EXCEPTION 'ELECTION_CANCELLED: This election has been cancelled.';
    END IF;

    IF NOW() < v_election.starts_at OR v_election.status IN ('draft', 'scheduled') THEN
        RAISE EXCEPTION 'ELECTION_NOT_STARTED: Voting has not started yet.';
    END IF;

    IF NOW() > v_election.ends_at OR v_election.status = 'completed' THEN
        RAISE EXCEPTION 'ELECTION_ENDED: Voting period has ended.';
    END IF;

    IF v_election.status <> 'active' THEN
        RAISE EXCEPTION 'ELECTION_INACTIVE: Election is not currently active.';
    END IF;

    -- 2. Validate voter profile
    SELECT *
    INTO v_profile
    FROM public.profiles
    WHERE id = p_voter_id;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'VOTER_NOT_FOUND: Voter profile does not exist.';
    END IF;

    IF NOT v_profile.is_active THEN
        RAISE EXCEPTION 'VOTER_INACTIVE: Your account is deactivated.';
    END IF;

    IF COALESCE((v_election.rules ->> 'require_verified_email')::BOOLEAN, TRUE)
       AND NOT v_profile.is_verified THEN
        RAISE EXCEPTION 'VOTER_UNVERIFIED: Please verify your email before voting.';
    END IF;

    -- 3. Validate voter eligibility
    SELECT ve.is_eligible
    INTO v_elig_override
    FROM public.voter_eligibility ve
    WHERE ve.election_id = p_election_id
      AND ve.voter_id = p_voter_id;

    IF v_election.allow_all_voters THEN
        IF v_elig_override IS FALSE THEN
            RAISE EXCEPTION 'NOT_ELIGIBLE: You are not eligible to vote in this election.';
        END IF;

        IF v_election.department IS NOT NULL
           AND trim(v_election.department) <> ''
           AND v_elig_override IS DISTINCT FROM TRUE
           AND LOWER(COALESCE(v_profile.department, '')) <> LOWER(v_election.department) THEN
            RAISE EXCEPTION 'NOT_ELIGIBLE_DEPARTMENT: This election is restricted to department %.', v_election.department;
        END IF;
    ELSE
        IF v_elig_override IS DISTINCT FROM TRUE THEN
            RAISE EXCEPTION 'NOT_ELIGIBLE: You are not on the eligible voter list for this election.';
        END IF;
    END IF;

    -- 4. Validate candidate belongs to this exact election
    SELECT EXISTS (
        SELECT 1
        FROM public.candidates
        WHERE id = p_candidate_id
          AND election_id = p_election_id
    ) INTO v_candidate_ok;

    IF NOT v_candidate_ok THEN
        RAISE EXCEPTION 'INVALID_CANDIDATE: Candidate does not belong to this election.';
    END IF;

    -- 5. Record participation (unique constraint blocks duplicates & concurrent races)
    BEGIN
        INSERT INTO public.voter_participation (election_id, voter_id, receipt_code, voted_at)
        VALUES (p_election_id, p_voter_id, p_receipt_code, v_voted_at);
    EXCEPTION
        WHEN unique_violation THEN
            RAISE EXCEPTION 'ALREADY_VOTED: You have already cast your ballot in this election.';
    END;

    -- 6. Generate unlinkable cryptographic ballot hash & insert anonymous ballot
    v_ballot_hash := encode(
        digest(gen_random_uuid()::TEXT || ':' || p_election_id::TEXT || ':' || clock_timestamp()::TEXT, 'sha256'),
        'hex'
    );

    INSERT INTO public.anonymous_ballots (election_id, candidate_id, ballot_hash, cast_at)
    VALUES (p_election_id, p_candidate_id, v_ballot_hash, v_voted_at);

    -- 7. Write privacy-preserving audit log (NO candidate_id stored!)
    INSERT INTO public.audit_logs (actor_id, actor_role, action, resource_type, resource_id, details, ip_address)
    VALUES (
        p_voter_id,
        v_profile.role::TEXT,
        'VOTE_CAST',
        'election',
        p_election_id::TEXT,
        jsonb_build_object('receipt_code', p_receipt_code),
        COALESCE(p_ip_address, '')
    );

    RETURN jsonb_build_object(
        'success', TRUE,
        'election_id', p_election_id,
        'receipt_code', p_receipt_code,
        'voted_at', v_voted_at
    );
END;
$$;

-- ----------------------------------------------------------------------------
-- 17. FUNCTION: Compute & Refresh Election Results Snapshot
-- Tallies `anonymous_ballots` dynamically from live database records.
-- ----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION public.compute_election_results(p_election_id UUID)
RETURNS TABLE (
    candidate_id UUID,
    full_name TEXT,
    department TEXT,
    photo_url TEXT,
    vote_count INTEGER,
    vote_percentage NUMERIC(6, 2),
    total_votes INTEGER,
    eligible_voters INTEGER,
    turnout_percentage NUMERIC(6, 2)
)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
DECLARE
    v_total_votes INTEGER := 0;
    v_eligible_voters INTEGER := 0;
    v_turnout NUMERIC(6, 2) := 0.00;
    v_is_completed BOOLEAN := FALSE;
BEGIN
    PERFORM public.sync_election_statuses();

    SELECT COUNT(*) INTO v_total_votes
    FROM public.anonymous_ballots ab
    WHERE ab.election_id = p_election_id;

    v_eligible_voters := public.count_eligible_voters(p_election_id);

    IF v_eligible_voters > 0 THEN
        v_turnout := ROUND((v_total_votes::NUMERIC / v_eligible_voters::NUMERIC) * 100.0, 2);
    END IF;

    SELECT (status = 'completed') INTO v_is_completed
    FROM public.elections WHERE id = p_election_id;

    -- Refresh derived snapshot table
    DELETE FROM public.election_results er WHERE er.election_id = p_election_id;

    INSERT INTO public.election_results (
        election_id, candidate_id, vote_count, vote_percentage,
        total_votes, eligible_voters, turnout_percentage, is_final, computed_at
    )
    SELECT
        p_election_id,
        c.id,
        COUNT(ab.id)::INTEGER AS vote_count,
        CASE
            WHEN v_total_votes > 0 THEN ROUND((COUNT(ab.id)::NUMERIC / v_total_votes::NUMERIC) * 100.0, 2)
            ELSE 0.00
        END AS vote_percentage,
        v_total_votes,
        v_eligible_voters,
        v_turnout,
        COALESCE(v_is_completed, FALSE),
        NOW()
    FROM public.candidates c
    LEFT JOIN public.anonymous_ballots ab
           ON ab.candidate_id = c.id AND ab.election_id = p_election_id
    WHERE c.election_id = p_election_id
    GROUP BY c.id;

    RETURN QUERY
    SELECT
        er.candidate_id,
        c.full_name,
        c.department,
        c.photo_url,
        er.vote_count,
        er.vote_percentage,
        er.total_votes,
        er.eligible_voters,
        er.turnout_percentage
    FROM public.election_results er
    JOIN public.candidates c ON c.id = er.candidate_id
    WHERE er.election_id = p_election_id
    ORDER BY er.vote_count DESC, c.display_order ASC, c.full_name ASC;
END;
$$;

-- ----------------------------------------------------------------------------
-- 18. ROW LEVEL SECURITY (RLS) POLICIES
-- ----------------------------------------------------------------------------
ALTER TABLE public.profiles ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.elections ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.candidates ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.voter_eligibility ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.voter_participation ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.anonymous_ballots ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.election_results ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.audit_logs ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.notifications ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.otp_codes ENABLE ROW LEVEL SECURITY;

-- PROFILES
DROP POLICY IF EXISTS "Users can view own profile" ON public.profiles;
CREATE POLICY "Users can view own profile"
    ON public.profiles FOR SELECT
    USING (auth.uid() = id OR public.is_admin());

DROP POLICY IF EXISTS "Users can update own safe profile fields" ON public.profiles;
CREATE POLICY "Users can update own safe profile fields"
    ON public.profiles FOR UPDATE
    USING (auth.uid() = id)
    WITH CHECK (auth.uid() = id);

DROP POLICY IF EXISTS "Admins can manage profiles" ON public.profiles;
CREATE POLICY "Admins can manage profiles"
    ON public.profiles FOR ALL
    USING (public.is_admin())
    WITH CHECK (public.is_admin());

-- ELECTIONS
DROP POLICY IF EXISTS "Authenticated users view non-draft elections" ON public.elections;
CREATE POLICY "Authenticated users view non-draft elections"
    ON public.elections FOR SELECT
    USING (status <> 'draft' OR public.is_admin());

DROP POLICY IF EXISTS "Admins manage elections" ON public.elections;
CREATE POLICY "Admins manage elections"
    ON public.elections FOR ALL
    USING (public.is_admin())
    WITH CHECK (public.is_admin());

-- CANDIDATES
DROP POLICY IF EXISTS "View candidates for visible elections" ON public.candidates;
CREATE POLICY "View candidates for visible elections"
    ON public.candidates FOR SELECT
    USING (
        EXISTS (
            SELECT 1 FROM public.elections e
            WHERE e.id = election_id
              AND (e.status <> 'draft' OR public.is_admin())
        )
    );

DROP POLICY IF EXISTS "Admins manage candidates" ON public.candidates;
CREATE POLICY "Admins manage candidates"
    ON public.candidates FOR ALL
    USING (public.is_admin())
    WITH CHECK (public.is_admin());

-- VOTER ELIGIBILITY
DROP POLICY IF EXISTS "Voters view own eligibility" ON public.voter_eligibility;
CREATE POLICY "Voters view own eligibility"
    ON public.voter_eligibility FOR SELECT
    USING (auth.uid() = voter_id OR public.is_admin());

DROP POLICY IF EXISTS "Admins manage eligibility" ON public.voter_eligibility;
CREATE POLICY "Admins manage eligibility"
    ON public.voter_eligibility FOR ALL
    USING (public.is_admin())
    WITH CHECK (public.is_admin());

-- VOTER PARTICIPATION (Read-own only; inserts exclusively via cast_anonymous_ballot)
DROP POLICY IF EXISTS "Voters view own participation only" ON public.voter_participation;
CREATE POLICY "Voters view own participation only"
    ON public.voter_participation FOR SELECT
    USING (auth.uid() = voter_id OR public.is_admin());

-- ANONYMOUS BALLOTS (Zero direct client access; backend/RPC only)
DROP POLICY IF EXISTS "Block all direct access to anonymous_ballots" ON public.anonymous_ballots;
CREATE POLICY "Block all direct access to anonymous_ballots"
    ON public.anonymous_ballots FOR ALL
    USING (FALSE)
    WITH CHECK (FALSE);

-- ELECTION RESULTS (Public only when published, or Admin anytime)
DROP POLICY IF EXISTS "View published results or admin" ON public.election_results;
CREATE POLICY "View published results or admin"
    ON public.election_results FOR SELECT
    USING (
        public.is_admin()
        OR EXISTS (
            SELECT 1 FROM public.elections e
            WHERE e.id = election_id AND e.results_published = TRUE
        )
    );

-- AUDIT LOGS (Admin read-only; immutable)
DROP POLICY IF EXISTS "Admins view audit logs" ON public.audit_logs;
CREATE POLICY "Admins view audit logs"
    ON public.audit_logs FOR SELECT
    USING (public.is_admin());

-- NOTIFICATIONS
DROP POLICY IF EXISTS "Users manage own notifications" ON public.notifications;
CREATE POLICY "Users manage own notifications"
    ON public.notifications FOR ALL
    USING (auth.uid() = user_id)
    WITH CHECK (auth.uid() = user_id);

-- OTP CODES (Server-only via service_role)
DROP POLICY IF EXISTS "Block direct client access to otp_codes" ON public.otp_codes;
CREATE POLICY "Block direct client access to otp_codes"
    ON public.otp_codes FOR ALL
    USING (FALSE)
    WITH CHECK (FALSE);

-- ----------------------------------------------------------------------------
-- 18b. TABLE: contact_messages (Public contact / support inquiries)
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.contact_messages (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    full_name       TEXT NOT NULL,
    email           TEXT NOT NULL,
    organization    TEXT NOT NULL DEFAULT '',
    message         TEXT NOT NULL,
    ip_address      TEXT NOT NULL DEFAULT '',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

ALTER TABLE public.contact_messages ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "Block direct client access to contact_messages" ON public.contact_messages;
CREATE POLICY "Block direct client access to contact_messages"
    ON public.contact_messages FOR ALL
    USING (FALSE)
    WITH CHECK (FALSE);

-- Ensure Supabase API roles have required schema/table/sequence/function privileges
GRANT USAGE ON SCHEMA public TO anon, authenticated, service_role;
GRANT ALL ON ALL TABLES IN SCHEMA public TO service_role;
GRANT ALL ON ALL SEQUENCES IN SCHEMA public TO service_role;
GRANT EXECUTE ON ALL FUNCTIONS IN SCHEMA public TO service_role;

-- ----------------------------------------------------------------------------
-- 19. SUPABASE STORAGE BUCKET: candidate-photos
-- ----------------------------------------------------------------------------
INSERT INTO storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
VALUES (
    'candidate-photos',
    'candidate-photos',
    TRUE,
    5242880, -- 5 MB
    ARRAY['image/jpeg', 'image/png', 'image/webp']
)
ON CONFLICT (id) DO UPDATE
    SET public = TRUE,
        file_size_limit = 5242880,
        allowed_mime_types = ARRAY['image/jpeg', 'image/png', 'image/webp'];

DROP POLICY IF EXISTS "Public read access for candidate photos" ON storage.objects;
CREATE POLICY "Public read access for candidate photos"
    ON storage.objects FOR SELECT
    USING (bucket_id = 'candidate-photos');

DROP POLICY IF EXISTS "Admins can upload candidate photos" ON storage.objects;
CREATE POLICY "Admins can upload candidate photos"
    ON storage.objects FOR INSERT
    WITH CHECK (bucket_id = 'candidate-photos' AND public.is_admin());

DROP POLICY IF EXISTS "Admins can delete candidate photos" ON storage.objects;
CREATE POLICY "Admins can delete candidate photos"
    ON storage.objects FOR DELETE
    USING (bucket_id = 'candidate-photos' AND public.is_admin());
