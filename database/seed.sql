-- ============================================================================
-- SmartVote - Sample Seed Data (Development & Demo Testing)
-- ============================================================================
-- NOTE: Run `schema.sql` FIRST.
-- Because `profiles.id` references `auth.users(id)`, sample elections and
-- candidates below do not require pre-existing auth.users rows and can be
-- inserted immediately. Once you register users via the SmartVote UI or
-- Supabase Auth, promote your admin user with the SQL snippet at the bottom.
-- ============================================================================

-- 1. Sample Elections (Active, Scheduled, and Completed with Published Results)
INSERT INTO public.elections (
    id, title, description, category, department, status,
    starts_at, ends_at, allow_all_voters, results_published, published_at, rules
)
VALUES
(
    '11111111-1111-4111-8111-111111111101',
    'Student Council Presidential Election 2026',
    'Annual campus-wide election to select the Student Council President representing all academic departments.',
    'Student Governance',
    NULL,
    'active',
    NOW() - INTERVAL '1 day',
    NOW() + INTERVAL '5 days',
    TRUE,
    FALSE,
    NULL,
    '{"max_choices": 1, "require_verified_email": true, "allow_write_in": false}'::jsonb
),
(
    '11111111-1111-4111-8111-111111111102',
    'Computer Science Department Representative',
    'Departmental election for the Computer Science student representative on the Academic Senate.',
    'Departmental',
    'Computer Science',
    'scheduled',
    NOW() + INTERVAL '2 days',
    NOW() + INTERVAL '9 days',
    TRUE,
    FALSE,
    NULL,
    '{"max_choices": 1, "require_verified_email": true}'::jsonb
),
(
    '11111111-1111-4111-8111-111111111103',
    'Annual Tech Club Board Election',
    'Completed election for the Tech Club Executive Board Chair. Official results have been certified and published.',
    'Association',
    NULL,
    'completed',
    NOW() - INTERVAL '14 days',
    NOW() - INTERVAL '7 days',
    TRUE,
    TRUE,
    NOW() - INTERVAL '6 days',
    '{"max_choices": 1, "require_verified_email": true}'::jsonb
)
ON CONFLICT (id) DO NOTHING;

-- 2. Sample Candidates for Active Election (Student Council 2026)
INSERT INTO public.candidates (
    id, election_id, full_name, department, organization, description, manifesto, display_order
)
VALUES
(
    '22222222-2222-4222-8222-222222222101',
    '11111111-1111-4111-8111-111111111101',
    'Aarav Sharma',
    'Computer Science',
    'Innovation Alliance',
    'Final-year CS student focused on digital campus services, 24/7 library access, and transparent student budgets.',
    '1. Publish quarterly student council spending dashboards.\n2. Upgrade campus Wi-Fi and study labs.\n3. Launch peer mentorship and internship placement circles.',
    1
),
(
    '22222222-2222-4222-8222-222222222102',
    '11111111-1111-4111-8111-111111111101',
    'Meera Nair',
    'Electronics & Communication',
    'Campus Sustainability Coalition',
    'Student senator advocating green campus infrastructure, mental health counseling expansion, and club funding equity.',
    '1. Solar-powered study pods across campus.\n2. Double funding for student research and cultural clubs.\n3. Extend cafeteria hours and affordable meal plans.',
    2
),
(
    '22222222-2222-4222-8222-222222222103',
    '11111111-1111-4111-8111-111111111101',
    'Rohan Kulkarni',
    'Mechanical Engineering',
    'United Students Front',
    'Sports captain and lab coordinator committed to modernizing athletic facilities and maker spaces.',
    '1. Open-access 3D printing & robotics maker lab.\n2. Inter-college sports tournament grants.\n3. Transparent grievance redressal within 48 hours.',
    3
),
-- Candidates for Scheduled Departmental Election
(
    '22222222-2222-4222-8222-222222222201',
    '11111111-1111-4111-8111-111111111102',
    'Priya Menon',
    'Computer Science',
    'ACM Student Chapter',
    'Organiser of campus hackathons and competitive programming workshops.',
    '1. Monthly industry engineering talks.\n2. Cloud credits for student capstone projects.',
    1
),
(
    '22222222-2222-4222-8222-222222222202',
    '11111111-1111-4111-8111-111111111102',
    'Kabir Verma',
    'Computer Science',
    'Open Source Guild',
    'Maintainer of campus open-source tools and Linux user group lead.',
    '1. Curriculum feedback portal for elective courses.\n2. Dedicated GPU cluster hours for AI/ML thesis students.',
    2
),
-- Candidates for Completed Election (Tech Club Board)
(
    '22222222-2222-4222-8222-222222222301',
    '11111111-1111-4111-8111-111111111103',
    'Ananya Iyer',
    'Information Technology',
    'Tech Club',
    'Former Tech Club Secretary leading hands-on cybersecurity and cloud bootcamps.',
    '1. Bi-weekly CTF security challenges.\n2. Cross-department project showcases.',
    1
),
(
    '22222222-2222-4222-8222-222222222302',
    '11111111-1111-4111-8111-111111111103',
    'Dev Patel',
    'Data Science',
    'Tech Club',
    'Data science workshop coordinator and analytics mentor.',
    '1. Real-world dataset competitions.\n2. Alumni mentorship pairing program.',
    2
)
ON CONFLICT (id) DO NOTHING;

-- 3. Sample Anonymous Ballots for the Completed Election (So Published Results work immediately)
INSERT INTO public.anonymous_ballots (election_id, candidate_id, ballot_hash, cast_at)
SELECT
    '11111111-1111-4111-8111-111111111103',
    '22222222-2222-4222-8222-222222222301',
    encode(digest('seed-ananya-' || gs::TEXT, 'sha256'), 'hex'),
    NOW() - INTERVAL '9 days'
FROM generate_series(1, 18) AS gs
ON CONFLICT (ballot_hash) DO NOTHING;

INSERT INTO public.anonymous_ballots (election_id, candidate_id, ballot_hash, cast_at)
SELECT
    '11111111-1111-4111-8111-111111111103',
    '22222222-2222-4222-8222-222222222302',
    encode(digest('seed-dev-' || gs::TEXT, 'sha256'), 'hex'),
    NOW() - INTERVAL '9 days'
FROM generate_series(1, 11) AS gs
ON CONFLICT (ballot_hash) DO NOTHING;

-- Compute and cache results for the completed election
SELECT * FROM public.compute_election_results('11111111-1111-4111-8111-111111111103');

-- ============================================================================
-- HOW TO PROMOTE YOUR FIRST SUPER ADMIN AFTER REGISTERING:
-- Replace 'admin@smartvote.local' with your registered email and run:
--
-- UPDATE public.profiles
-- SET role = 'super_admin', is_verified = TRUE
-- WHERE email = 'admin@smartvote.local';
-- ============================================================================
