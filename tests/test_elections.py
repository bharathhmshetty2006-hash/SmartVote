"""
Test cases for Module 3 & Module 4:
  - Election creation (and validation)
  - Candidate creation (including pre-voting delete guard)
  - Draft election hiding from non-admins
"""

from datetime import datetime, timedelta, timezone

ADMIN_ID = "00000000-0000-4000-8000-000000000002"
VOTER_ID = "00000000-0000-4000-8000-000000000003"


def _window(start_offset_h: int, end_offset_h: int):
    now = datetime.now(timezone.utc)
    return (now + timedelta(hours=start_offset_h)).isoformat(), (now + timedelta(hours=end_offset_h)).isoformat()


def test_election_creation_and_date_validation(client, auth_header):
    s, e = _window(-1, 24)
    res = client.post(
        "/api/elections",
        headers=auth_header(ADMIN_ID),
        json={
            "title": "Campus Council 2026",
            "description": "Annual student council vote",
            "category": "Student Governance",
            "status": "active",
            "starts_at": s,
            "ends_at": e,
        },
    )
    assert res.status_code == 201
    election = res.get_json()["election"]
    assert election["title"] == "Campus Council 2026"

    # End before start must fail
    bad = client.post(
        "/api/elections",
        headers=auth_header(ADMIN_ID),
        json={"title": "Invalid Window", "starts_at": e, "ends_at": s},
    )
    assert bad.status_code == 400


def test_candidate_creation_and_delete_guard(client, auth_header):
    s, e = _window(1, 48)
    el_res = client.post(
        "/api/elections",
        headers=auth_header(ADMIN_ID),
        json={"title": "Scheduled Election", "status": "scheduled", "starts_at": s, "ends_at": e},
    )
    election_id = el_res.get_json()["election"]["id"]

    cand_res = client.post(
        "/api/candidates",
        headers=auth_header(ADMIN_ID),
        json={
            "election_id": election_id,
            "full_name": "Aarav Sharma",
            "department": "Computer Science",
            "organization": "Innovation Slate",
            "manifesto": "Better campus labs.",
        },
    )
    assert cand_res.status_code == 201
    cand_id = cand_res.get_json()["candidate"]["id"]

    # Deleting before voting starts is permitted
    del_res = client.delete(f"/api/candidates/{cand_id}", headers=auth_header(ADMIN_ID))
    assert del_res.status_code == 200


def test_draft_election_hidden_from_voters(client, auth_header):
    s, e = _window(2, 24)
    el_res = client.post(
        "/api/elections",
        headers=auth_header(ADMIN_ID),
        json={"title": "Secret Draft", "status": "draft", "starts_at": s, "ends_at": e},
    )
    eid = el_res.get_json()["election"]["id"]

    list_res = client.get("/api/elections", headers=auth_header(VOTER_ID))
    assert all(item["id"] != eid for item in list_res.get_json()["elections"])
    assert client.get(f"/api/elections/{eid}", headers=auth_header(VOTER_ID)).status_code == 404
