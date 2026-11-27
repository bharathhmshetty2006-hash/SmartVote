# Supabase Setup Guide for SmartVote

Follow these steps to provision your PostgreSQL database, Authentication, and Storage bucket in Supabase.

## 1. Create a Supabase Project
1. Go to [https://supabase.com](https://supabase.com) and sign in (or create a free account).
2. Click **New Project**, choose your organization, name it `SmartVote`, set a strong database password, and pick the closest region.
3. Wait ~1-2 minutes for provisioning to complete.

## 2. Run `schema.sql` and `seed.sql`
1. In the left sidebar, open **SQL Editor** -> **New query**.
2. Copy the entire contents of `database/schema.sql` and click **Run**.
   - This creates all tables (`profiles`, `elections`, `candidates`, `voter_eligibility`, `voter_participation`, `anonymous_ballots`, `election_results`, `audit_logs`, `notifications`, `otp_codes`), indexes, RLS policies, the atomic `cast_anonymous_ballot()` function, and the `candidate-photos` storage bucket.
3. *(Optional for demo data)* Open a second query, paste `database/seed.sql`, and click **Run**.

## 3. Copy Your API Keys into `.env`
1. In Supabase Dashboard, go to **Project Settings** -> **API**.
2. Copy `.env.example` to `.env` in the `SmartVote/` root directory:
   ```powershell
   Copy-Item .env.example .env
   ```
3. Fill in:
   - `SUPABASE_URL` -> Project URL
   - `SUPABASE_ANON_KEY` -> `anon` `public` key
   - `SUPABASE_SERVICE_ROLE_KEY` -> `service_role` `secret` key (**keep server-side only!**)
   - `SUPABASE_JWT_SECRET` -> **Project Settings** -> **API** -> **JWT Secret**
   - `SECRET_KEY` -> Generate with:
     ```powershell
     python -c "import secrets; print(secrets.token_hex(32))"
     ```

## 4. Configure Auth Redirect URLs (For Email Verification & Password Reset)
1. Go to **Authentication** -> **URL Configuration**.
2. Set **Site URL** to `http://127.0.0.1:5500`.
3. Add `http://127.0.0.1:5500/**` and `http://localhost:5500/**` to **Redirect URLs**.

## 5. Create Your First Super Admin
1. Register a user account normally via the SmartVote registration page (or Supabase **Authentication -> Users -> Add user**).
2. Run this in the Supabase **SQL Editor**:
   ```sql
   UPDATE public.profiles
   SET role = 'super_admin', is_verified = TRUE
   WHERE email = 'your-admin-email@example.com';
   ```
