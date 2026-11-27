"""
Test cases for Module 5 & Module 7 (Secure Voting):
  - Voter eligibility validation (department & email verification)
  - Successful vote submission & QR receipt generation
  - Duplicate voting prevention
  - Voting before election starts / after election ends
  - Concurrent vote submissions race safety
  - Anonymous ballot privacy (no voter_id in ballots, no candidate_id in receipts/history/audit_logs)
"""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

ADMIN_ID = "00000000-0000-4000-8000-000000000002"
VOTER_CS = "00000000-0000-4000-8000-000000000003"
VOTER_MECH = "00000000-0000-4000-8000-000000000004"
VOTER_UNVERIFIED = "00000000-0000-4000-8000-000000000005"


def _create_election_with_candidate(client, auth_header, status="active", start_h=-2, end_h=24, department=None):
    now = datetime.now(timezone.utc)
    el_res = client.post(
        "/api/elections",
        headers=auth_header(ADMIN_ID),
        json={
            "title": f"Test Election ({status})",
            "status": status,
            "department": department,
            "starts_at": (now + timedelta(hours=start_h)).isoformat(),
            "ends_at": (now + timedelta(hours=end_h)).isoformat(),
        },
    )
    eid = el_res.get_json()["election"]["id"]
    c_res = client.post(
        "/api/candidates",
        headers=auth_header(ADMIN_ID),
        json={"election_id": eid, "full_name": "Candidate One"},
    )
    cid = c_res.get_json()["candidate"]["id"]
    return eid, cid


def test_successful_vote_and_duplicate_prevention(client, auth_header):
    eid, cid = _create_election_with_candidate(client, auth_header, status="active")

    # First vote succeeds
    res1 = client.post(
        "/api/voting/cast",
        headers=auth_header(VOTER_CS),
        json={"election_id": eid, "candidate_id": cid},
    )
    assert res1.status_code == 201
    receipt = res1.get_json()["receipt"]
    assert receipt["receipt_code"].startswith("SV-")
    assert receipt["qr_code_data_url"].startswith("data:image/png;base64,")

    # Duplicate vote is rejected
    res2 = client.post(
        "/api/voting/cast",
        headers=auth_header(VOTER_CS),
        json={"election_id": eid, "candidate_id": cid},
    )
    assert res2.status_code == 409


def test_voter_eligibility_department_and_verification(client, auth_header):
    eid, cid = _create_election_with_candidate(client, auth_header, status="active", department="Computer Science")

    # Wrong department rejected
    mech_res = client.post(
        "/api/voting/cast",
        headers=auth_header(VOTER_MECH),
        json={"election_id": eid, "candidate_id": cid},
    )
    assert mech_res.status_code == 403

    # Unverified email rejected
    unver_res = client.post(
        "/api/voting/cast",
        headers=auth_header(VOTER_UNVERIFIED),
        json={"election_id": eid, "candidate_id": cid},
    )
    assert unver_res.status_code == 403


def test_voting_before_start_and_after_end_rejected(client, auth_header):
    future_eid, future_cid = _create_election_with_candidate(client, auth_header, status="scheduled", start_h=5, end_h=24)
    res_early = client.post(
        "/api/voting/cast",
        headers=auth_header(VOTER_CS),
        json={"election_id": future_eid, "candidate_id": future_cid},
    )
    assert res_early.status_code == 409

    past_eid, past_cid = _create_election_with_candidate(client, auth_header, status="active", start_h=-48, end_h=-1)
    res_late = client.post(
        "/api/voting/cast",
        headers=auth_header(VOTER_CS),
        json={"election_id": past_eid, "candidate_id": past_cid},
    )
    assert res_late.status_code == 409


def test_concurrent_vote_submissions_only_one_accepted(app, client, fake_db, auth_header):
    eid, cid = _create_election_with_candidate(client, auth_header, status="active")

    def cast_once():
        with app.test_client() as local_client:
            return local_client.post(
                "/api/voting/cast",
                headers=auth_header(VOTER_CS),
                json={"election_id": eid, "candidate_id": cid},
            ).status_code

    with ThreadPoolExecutor(max_workers=6) as pool:
        statuses = list(pool.map(lambda _: cast_once(), range(6)))

    assert statuses.count(201) == 1
    assert statuses.count(409) == 5
    assert len(fake_db.tables["anonymous_ballots"]) == 1
    assert len(fake_db.tables["voter_participation"]) == 1


def test_anonymous_ballot_privacy_guarantees(client, fake_db, auth_header):
    eid, cid = _create_election_with_candidate(client, auth_header, status="active")

    res = client.post(
        "/api/voting/cast",
        headers=auth_header(VOTER_CS),
        json={"election_id": eid, "candidate_id": cid},
    )
    assert res.status_code == 201
    receipt = res.get_json()["receipt"]

    # Receipt must NEVER contain candidate_id
    assert "candidate_id" not in receipt

    # anonymous_ballots must NEVER contain voter_id
    ballot = fake_db.tables["anonymous_ballots"][0]
    assert "voter_id" not in ballot

    # voter_participation and history must NEVER contain candidate_id
    part = fake_db.tables["voter_participation"][0]
    assert "candidate_id" not in part
    hist_res = client.get("/api/voting/history", headers=auth_header(VOTER_CS))
    assert "candidate_id" not in hist_res.get_json()["history"][0]

    # Audit log for VOTE_CAST must NEVER expose candidate_id
    vote_logs = [l for l in fake_db.tables["audit_logs"] if l["action"] == "VOTE_CAST"]
    assert len(vote_logs) == 1
    assert "candidate_id" not in (vote_logs[0].get("details") or {})
