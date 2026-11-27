"""
Test cases for Public Contact / Inquiry Submission (/api/contact) & Frontend Serving.
"""


def test_contact_submission_persists_message(client, fake_db):
    res = client.post(
        "/api/contact",
        json={
            "full_name": "Alex Morgan",
            "email": "alex@university.edu",
            "organization": "Engineering Dept",
            "message": "We would like to run our student council election next month.",
        },
    )
    assert res.status_code == 201
    body = res.get_json()
    assert body["contact"]["email"] == "alex@university.edu"

    saved = fake_db.select("contact_messages", filters={"email": "eq.alex@university.edu"}, single=True)
    assert saved is not None
    assert saved["full_name"] == "Alex Morgan"
    assert saved["organization"] == "Engineering Dept"


def test_contact_submission_validation(client):
    res = client.post(
        "/api/contact",
        json={"full_name": "A", "email": "not-an-email", "message": "hi"},
    )
    assert res.status_code == 400


def test_frontend_index_served(client):
    res = client.get("/")
    assert res.status_code == 200
    assert b"SmartVote" in res.data
