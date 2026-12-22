-- Run this in Supabase SQL Editor (https://supabase.com/dashboard -> SQL Editor)
-- Creates the tables used by the DiagnostiQ FastAPI backend.

CREATE TABLE IF NOT EXISTS public.ml_users (
    user_id TEXT PRIMARY KEY,
    username TEXT NOT NULL UNIQUE,
    email TEXT NOT NULL UNIQUE CHECK (length(trim(email)) > 0),
    password_hash TEXT NOT NULL CHECK (length(trim(password_hash)) > 0),
    role TEXT NOT NULL DEFAULT 'user',
    learning_goal TEXT NOT NULL DEFAULT '',
    preferred_track TEXT NOT NULL DEFAULT 'All Tracks',
    preferred_subjects_json TEXT NOT NULL DEFAULT '[]',
    created_by TEXT NOT NULL DEFAULT 'self',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_login_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Safe migration if ml_users already exists without auth columns or NOT NULL constraints
ALTER TABLE public.ml_users ADD COLUMN IF NOT EXISTS email TEXT UNIQUE;
ALTER TABLE public.ml_users ADD COLUMN IF NOT EXISTS password_hash TEXT NOT NULL DEFAULT '';
ALTER TABLE public.ml_users ADD COLUMN IF NOT EXISTS role TEXT NOT NULL DEFAULT 'user';

-- Remove legacy rows without email/password before enforcing NOT NULL
DELETE FROM public.ml_users
WHERE email IS NULL OR trim(email) = '' OR password_hash IS NULL OR trim(password_hash) = '';

ALTER TABLE public.ml_users ALTER COLUMN email SET NOT NULL;
ALTER TABLE public.ml_users ALTER COLUMN password_hash SET NOT NULL;
ALTER TABLE public.ml_users ALTER COLUMN password_hash DROP DEFAULT;

CREATE TABLE IF NOT EXISTS public.ml_custom_questions (
    question_id TEXT PRIMARY KEY,
    track TEXT NOT NULL,
    subject TEXT NOT NULL,
    concept_id TEXT NOT NULL,
    concept_name TEXT NOT NULL,
    question_text TEXT NOT NULL,
    options_json TEXT NOT NULL,
    correct_option TEXT NOT NULL,
    explanation TEXT NOT NULL DEFAULT '',
    misconception_name TEXT NOT NULL DEFAULT '',
    created_by TEXT NOT NULL DEFAULT 'user',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS public.ml_sessions (
    session_id TEXT PRIMARY KEY,
    learner_id TEXT NOT NULL,
    learner_name TEXT NOT NULL,
    track_filter TEXT NOT NULL DEFAULT 'All Tracks',
    subject_filter TEXT NOT NULL DEFAULT 'All Subjects',
    subject_filters_json TEXT NOT NULL DEFAULT '[]',
    strategy TEXT NOT NULL DEFAULT 'active_eig',
    max_questions INTEGER NOT NULL DEFAULT 10,
    completed INTEGER NOT NULL DEFAULT 0,
    current_question_id TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS public.ml_session_answers (
    id BIGSERIAL PRIMARY KEY,
    session_id TEXT NOT NULL REFERENCES public.ml_sessions(session_id) ON DELETE CASCADE,
    step INTEGER NOT NULL,
    question_id TEXT NOT NULL,
    selected_option TEXT NOT NULL,
    correct_option TEXT NOT NULL,
    is_correct INTEGER NOT NULL,
    misconception_id TEXT,
    response_time_ms INTEGER NOT NULL DEFAULT 12000,
    theta_after DOUBLE PRECISION NOT NULL,
    se_after DOUBLE PRECISION NOT NULL,
    concept_mastery_after DOUBLE PRECISION NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (session_id, question_id)
);

-- Enable Row Level Security (optional: adjust policies for your auth model)
ALTER TABLE public.ml_users ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.ml_custom_questions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.ml_sessions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.ml_session_answers ENABLE ROW LEVEL SECURITY;

-- Permissive anon/publishable policies for backend-driven demo usage
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_policies WHERE tablename = 'ml_users' AND policyname = 'allow_all_ml_users') THEN
        CREATE POLICY allow_all_ml_users ON public.ml_users FOR ALL USING (true) WITH CHECK (true);
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_policies WHERE tablename = 'ml_custom_questions' AND policyname = 'allow_all_ml_custom_questions') THEN
        CREATE POLICY allow_all_ml_custom_questions ON public.ml_custom_questions FOR ALL USING (true) WITH CHECK (true);
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_policies WHERE tablename = 'ml_sessions' AND policyname = 'allow_all_ml_sessions') THEN
        CREATE POLICY allow_all_ml_sessions ON public.ml_sessions FOR ALL USING (true) WITH CHECK (true);
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_policies WHERE tablename = 'ml_session_answers' AND policyname = 'allow_all_ml_session_answers') THEN
        CREATE POLICY allow_all_ml_session_answers ON public.ml_session_answers FOR ALL USING (true) WITH CHECK (true);
    END IF;
END $$;

-- Grant table and sequence privileges to the anon/authenticated roles used by publishable keys
GRANT USAGE ON SCHEMA public TO anon, authenticated;
GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE
    public.ml_users,
    public.ml_custom_questions,
    public.ml_sessions,
    public.ml_session_answers
TO anon, authenticated;
GRANT USAGE, SELECT ON SEQUENCE public.ml_session_answers_id_seq TO anon, authenticated;
