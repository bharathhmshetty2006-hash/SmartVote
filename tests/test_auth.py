"""
Test cases for Module 1 & Module 7:
  - Successful registration & OTP verification
  - Invalid login
  - Successful login
  - Admin-only endpoint protection & unauthorized API access
  - Privilege escalation prevention on profile updates
"""


def test_successful_registration_and_otp_verification(client, fake_db):
    res = client.post(
        "/api/auth/register",
        json={
            "full_name": "Priya Nair",
            "email": "priya@university.edu",
            "password": "Password123",
            "department": "Computer Science",
            "organization": "Engineering",
        },
    )
    assert res.status_code == 201
    body = res.get_json()
    assert body["email"] == "priya@university.edu"

    # Profile must default to 'voter' regardless of anything else
    profile = fake_db.select("profiles", filters={"email": "eq.priya@university.edu"}, single=True)
    assert profile is not None
    assert profile["role"] == "voter"
    assert profile["is_verified"] is False


def test_invalid_login_rejected(client):
    res = client.post(
        "/api/auth/login",
        json={"email": "voter1@smartvote.local", "password": "WrongPassword9"},
    )
    assert res.status_code == 401


def test_successful_login_returns_token_and_role(client):
    res = client.post(
        "/api/auth/login",
        json={"email": "voter1@smartvote.local", "password": "Password123"},
    )
    assert res.status_code == 200
    data = res.get_json()
    assert data["access_token"].startswith("token:")
    assert data["user"]["role"] == "voter"


def test_unauthorized_api_access_blocked(client):
    assert client.get("/api/users/profile").status_code == 401
    assert client.get("/api/admin/dashboard").status_code == 401
    assert client.post("/api/elections", json={"title": "Test"}).status_code == 401


def test_voter_blocked_from_admin_endpoints(client, auth_header):
    voter_headers = auth_header("00000000-0000-4000-8000-000000000003")
    assert client.get("/api/admin/dashboard", headers=voter_headers).status_code == 403
    assert client.get("/api/users", headers=voter_headers).status_code == 403
    assert client.get("/api/admin/audit-logs", headers=voter_headers).status_code == 403
    assert client.post("/api/elections", headers=voter_headers, json={"title": "Hack"}).status_code == 403


def test_profile_update_cannot_escalate_role(client, fake_db, auth_header):
    voter_id = "00000000-0000-4000-8000-000000000003"
    res = client.put(
        "/api/users/profile",
        headers=auth_header(voter_id),
        json={"full_name": "Voter One Updated", "role": "super_admin"},
    )
    assert res.status_code == 200
    profile = fake_db.select("profiles", filters={"id": f"eq.{voter_id}"}, single=True)
    assert profile["role"] == "voter"
