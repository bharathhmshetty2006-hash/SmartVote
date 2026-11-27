"""
Test cases for Module 6, Module 7 & Database Access Restrictions:
  - Automatic vote counting from anonymous ballots
  - Unpublished results hidden from voters/public
  - Results publication workflow
  - PDF & Excel report generation
  - Schema RLS policy & responsive CSS verification
"""

from datetime import datetime, timedelta, timezone
from pathlib import Path

ADMIN_ID = "00000000-0000-4000-8000-000000000002"
VOTER_1 = "00000000-0000-4000-8000-000000000003"
VOTER_2 = "00000000-0000-4000-8000-000000000004"


def test_automatic_vote_counting_and_publication(client, auth_header):
    now = datetime.now(timezone.utc)
    el_res = client.post(
        "/api/elections",
        headers=auth_header(ADMIN_ID),
        json={
            "title": "Board Chair 2026",
            "status": "active",
            "starts_at": (now - timedelta(hours=1)).isoformat(),
            "ends_at": (now + timedelta(hours=12)).isoformat(),
        },
    )
    eid = el_res.get_json()["election"]["id"]

    c1 = client.post("/api/candidates", headers=auth_header(ADMIN_ID), json={"election_id": eid, "full_name": "Alice"}).get_json()["candidate"]["id"]
    c2 = client.post("/api/candidates", headers=auth_header(ADMIN_ID), json={"election_id": eid, "full_name": "Bob"}).get_json()["candidate"]["id"]

    # Cast 2 votes for Alice
    assert client.post("/api/voting/cast", headers=auth_header(VOTER_1), json={"election_id": eid, "candidate_id": c1}).status_code == 201
    assert client.post("/api/voting/cast", headers=auth_header(VOTER_2), json={"election_id": eid, "candidate_id": c1}).status_code == 201

    # Voter and anonymous public blocked before publication
    assert client.get(f"/api/results/{eid}").status_code == 403
    assert client.get(f"/api/results/{eid}", headers=auth_header(VOTER_1)).status_code == 403

    # Admin can inspect live tally anytime
    admin_res = client.get(f"/api/results/{eid}", headers=auth_header(ADMIN_ID))
    assert admin_res.status_code == 200
    body = admin_res.get_json()
    assert body["total_votes"] == 2
    assert body["winner"]["full_name"] == "Alice"
    assert body["winner"]["vote_count"] == 2
    assert body["winner"]["vote_percentage"] == 100.0

    # Publish results
    pub_res = client.post(f"/api/results/{eid}/publish", headers=auth_header(ADMIN_ID))
    assert pub_res.status_code == 200

    # Now voter & public can view published results
    voter_res = client.get(f"/api/results/{eid}", headers=auth_header(VOTER_1))
    assert voter_res.status_code == 200
    assert voter_res.get_json()["candidates"][0]["candidate_id"] == c1

    # PDF and Excel reports download cleanly
    pdf_res = client.get(f"/api/reports/election/{eid}?format=pdf", headers=auth_header(ADMIN_ID))
    assert pdf_res.status_code == 200
    assert pdf_res.data.startswith(b"%PDF")

    xlsx_res = client.get(f"/api/reports/election/{eid}?format=xlsx", headers=auth_header(ADMIN_ID))
    assert xlsx_res.status_code == 200
    assert xlsx_res.data.startswith(b"PK")


def test_schema_rls_and_responsive_css_present():
    root = Path(__file__).resolve().parent.parent
    schema_sql = (root / "database" / "schema.sql").read_text(encoding="utf-8")
    assert "ALTER TABLE public.anonymous_ballots ENABLE ROW LEVEL SECURITY;" in schema_sql
    assert "USING (FALSE)" in schema_sql
    assert "uq_one_vote_per_voter_per_election" in schema_sql

    styles_css = (root / "frontend" / "css" / "styles.css").read_text(encoding="utf-8")
    dashboard_css = (root / "frontend" / "css" / "dashboard.css").read_text(encoding="utf-8")
    assert "@media (max-width: 960px)" in styles_css
    assert "@media (max-width: 960px)" in dashboard_css
