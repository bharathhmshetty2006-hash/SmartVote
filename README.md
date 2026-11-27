# SmartVote — Secure Online Voting System

**SmartVote** is a full-stack, responsive web application built for organisations, colleges, universities, companies, and associations to conduct secure, transparent, and auditable digital elections.

> **Intended Scope:** Designed for organisational, academic, corporate, and association elections (not certified for statutory government elections).

---

## 1. Key Modules & Capabilities

1. **User Registration & Authentication (`backend/routes/auth.py`, `backend/routes/users.py`)**
   - Registration, login, logout, email OTP verification, forgot/reset password, profile management, and role-based access control (`super_admin`, `election_admin`, `voter`).
2. **Admin Dashboard (`frontend/admin/admin-dashboard.html`, `backend/routes/admin.py`)**
   - Real-time KPIs (voters, elections, active/completed counts, candidates, votes cast, participation index), Chart.js activity graphs, recent audit logs, user search/filtering/pagination, and Super Admin JSON backups.
3. **Election Management (`backend/routes/elections.py`)**
   - Full CRUD, categories, department restrictions, start/end datetime validation, automatic status transitions (`scheduled -> active -> completed`), and explicit per-election eligibility lists.
4. **Candidate Management (`backend/routes/candidates.py`)**
   - Candidate profiles, manifestos, validated image uploads (JPEG/PNG/WebP magic-byte & 5 MB size checks) stored in Supabase Storage (`candidate-photos`), and pre-voting deletion guards.
5. **Secure Voting System (`backend/routes/voting.py`, `database/schema.sql`)**
   - Double-checked server-side + PostgreSQL transaction (`cast_anonymous_ballot`) validation, database-level unique constraint (`uq_one_vote_per_voter_per_election`), non-revealing participation receipts with QR codes, and strict separation between `voter_participation` and `anonymous_ballots`.
6. **Live Result Counting & Analytics (`backend/routes/results.py`, `backend/routes/reports.py`)**
   - Dynamic tallying from `anonymous_ballots`, unpublished-result protection (`403` for non-admins), Chart.js bar/pie/comparison visualizations, official winner announcement, and PDF (`ReportLab`) / Excel (`OpenPyXL`) report downloads.
7. **Security Management (`backend/middleware/auth.py`, `backend/utils/`)**
   - Server-side JWT verification, RBAC decorators, rate limiting (`flask-limiter`), security response headers, sanitized audit logging (never logging `candidate_id`), and PostgreSQL Row Level Security (RLS).

---

## 2. Project Folder Structure

```text
SmartVote/
├── frontend/
│   ├── index.html, about.html, features.html, contact.html
│   ├── login.html, register.html, forgot-password.html, reset-password.html
│   ├── dashboard/index.html
│   ├── admin/
│   │   ├── admin-dashboard.html, manage-voters.html, manage-elections.html
│   │   ├── create-election.html, manage-candidates.html, election-monitoring.html
│   │   └── results-management.html, audit-logs.html, admin-settings.html
│   ├── voter/
│   │   ├── voter-dashboard.html, available-elections.html, election-details.html
│   │   └── voting.html, vote-confirmation.html, voter-profile.html, voting-history.html
│   ├── results/
│   │   ├── published-results.html, election-results.html
│   ├── css/ (styles.css, dashboard.css)
│   ├── js/ (config.js, ui.js, api.js, auth-guard.js, landing.js, auth.js, admin-*.js, voter-*.js, results.js)
│   └── assets/ (logo.svg)
│
├── backend/
│   ├── app.py, config.py, requirements.txt
│   ├── middleware/ (auth.py)
│   ├── routes/ (auth.py, users.py, elections.py, admin.py, candidates.py, voting.py, results.py, reports.py)
│   ├── services/ (supabase_client.py, election_service.py, results_service.py)
│   ├── models/
│   └── utils/ (security.py, email_service.py, audit.py, qr_helper.py, report_generator.py)
│
├── database/
│   ├── schema.sql
│   ├── seed.sql
│   └── SUPABASE_SETUP.md
│
├── tests/
│   ├── conftest.py, test_auth.py, test_elections.py, test_voting.py, test_results.py
│
├── pytest.ini
├── .env.example
├── .gitignore
└── README.md
```

---

## 3. Localhost Deployment Guide (Windows)

### Step 1: Install Prerequisites
1. **Python (3.11+)**: Download from [python.org/downloads](https://www.python.org/downloads/), run the installer, and **check "Add python.exe to PATH"**.
2. **Visual Studio Code**: Download from [code.visualstudio.com](https://code.visualstudio.com/). Recommended extensions: *Python*, *Live Server*.
3. **Git**: Download from [git-scm.com](https://git-scm.com/) if using version control.

### Step 2: Create & Configure Supabase
1. Create a free account at [supabase.com](https://supabase.com) and click **New Project**.
2. Open **SQL Editor -> New query**, paste `database/schema.sql`, and click **Run**.
3. *(Optional sample data)* Open another query, paste `database/seed.sql`, and click **Run**.
4. In **Project Settings -> API**, note your **Project URL**, **`anon` public key**, **`service_role` secret key**, and **JWT Secret**.
5. See `database/SUPABASE_SETUP.md` for Auth redirect URLs and promoting your first Super Admin.

### Step 3: Configure Environment Variables

**PowerShell:**
```powershell
cd SmartVote
Copy-Item .env.example .env
python -c "import secrets; print(secrets.token_hex(32))"
```

**Windows Command Prompt (CMD):**
```cmd
cd SmartVote
copy .env.example .env
python -c "import secrets; print(secrets.token_hex(32))"
```

Open `.env` in VS Code and set `SECRET_KEY` (using the generated hex string), `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY`, and `SUPABASE_JWT_SECRET`. Never commit `.env` or place `SUPABASE_SERVICE_ROLE_KEY` in `frontend/`.

### Step 4: Install Dependencies & Run the Flask Backend

**PowerShell:**
```powershell
cd SmartVote
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r backend\requirements.txt
python backend\app.py
```

**Windows Command Prompt (CMD):**
```cmd
cd SmartVote
python -m venv venv
venv\Scripts\activate.bat
pip install -r backend\requirements.txt
python backend\app.py
```

Verify the backend at `http://127.0.0.1:5000/api/health`.

### Step 5: Run the Frontend

Open a **second terminal** and serve `frontend/` on port `5500`:

**PowerShell / CMD:**
```powershell
cd SmartVote\frontend
python -m http.server 5500
```

Open `http://127.0.0.1:5500/index.html` in your browser.

---

## 4. Running the Automated Test Suite

Run all tests offline using the built-in transactional `FakeSupabaseClient` test suite:

**PowerShell / CMD:**
```powershell
cd SmartVote
python -m pytest -v
```

Test coverage includes registration, login, RBAC enforcement, election & candidate validation, eligibility, duplicate & concurrent vote prevention, timing windows, anonymous ballot privacy, automatic tallying, result publication, PDF/Excel generation, RLS schema verification, and responsive CSS checks.
