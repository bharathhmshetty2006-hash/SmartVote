"""
Pytest fixtures & transactional in-memory FakeSupabaseClient for SmartVote.

Simulates PostgreSQL constraints, atomic `cast_anonymous_ballot` locking,
status transitions, and anonymized ballot separation without requiring live network access.
"""

from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys
import threading
import uuid
import pytest

BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app import create_app
from services.supabase_client import SupabaseError


def _now_iso(offset_hours: float = 0) -> str:
    return (datetime.now(timezone.utc) + timedelta(hours=offset_hours)).isoformat()


class FakeSupabaseClient:
    """Thread-safe in-memory simulation of SmartVote's Supabase PostgreSQL + Auth + Storage."""

    def __init__(self):
        self._lock = threading.Lock()
        self.auth_users: dict[str, dict] = {}
        self.tables: dict[str, list[dict]] = {
            "profiles": [],
            "elections": [],
            "candidates": [],
            "voter_eligibility": [],
            "voter_participation": [],
            "anonymous_ballots": [],
            "election_results": [],
            "audit_logs": [],
            "notifications": [],
            "otp_codes": [],
            "contact_messages": [],
        }
        self.storage: dict[str, bytes] = {}
        self._seed_default_users()

    def _seed_default_users(self):
        users = [
            ("00000000-0000-4000-8000-000000000001", "superadmin@smartvote.local", "Super Admin", "super_admin", "Administration", True, True),
            ("00000000-0000-4000-8000-000000000002", "admin@smartvote.local", "Election Admin", "election_admin", "Governance", True, True),
            ("00000000-0000-4000-8000-000000000003", "voter1@smartvote.local", "Voter One", "voter", "Computer Science", True, True),
            ("00000000-0000-4000-8000-000000000004", "voter2@smartvote.local", "Voter Two", "voter", "Mechanical", True, True),
            ("00000000-0000-4000-8000-000000000005", "unverified@smartvote.local", "Unverified Voter", "voter", "Computer Science", False, True),
        ]
        for uid, email, name, role, dept, verified, active in users:
            self.auth_users[email] = {"id": uid, "email": email, "password": "Password123", "email_confirm": verified}
            self.tables["profiles"].append(
                {
                    "id": uid,
                    "email": email,
                    "full_name": name,
                    "role": role,
                    "department": dept,
                    "organization": "SmartVote University",
                    "phone": "",
                    "is_verified": verified,
                    "is_active": active,
                    "created_at": _now_iso(-24),
                    "updated_at": _now_iso(-24),
                }
            )

    @staticmethod
    def _matches_filter(row: dict, key: str, expr: str) -> bool:
        if key == "or":
            inner = expr.strip()[1:-1]
            for part in inner.split(","):
                col, op_val = part.split(".", 1)
                op, val = op_val.split(".", 1)
                if op == "ilike":
                    needle = val.strip("*").lower()
                    if needle in str(row.get(col, "")).lower():
                        return True
            return False

        op, val = expr.split(".", 1)
        row_val = row.get(key)
        if op == "eq":
            if val == "true":
                return row_val is True
            if val == "false":
                return row_val is False
            return str(row_val) == val
        if op == "neq":
            return str(row_val) != val
        if op == "is" and val == "null":
            return row_val is None
        if op == "ilike":
            return val.strip("*").lower() in str(row_val or "").lower()
        return True

    def select(self, table: str, columns: str = "*", filters=None, order=None, limit=None, offset=None, single=False):
        with self._lock:
            rows = [deepcopy(r) for r in self.tables.get(table, [])]
            if filters:
                for k, v in filters.items():
                    rows = [r for r in rows if self._matches_filter(r, k, v)]
            if order:
                first = order.split(",")[0]
                col, _, direction = first.partition(".")
                rows.sort(key=lambda r: str(r.get(col, "")), reverse=(direction == "desc"))
            if offset:
                rows = rows[offset:]
            if limit is not None:
                rows = rows[:limit]
            if single:
                return rows[0] if rows else None
            return rows

    def insert(self, table: str, payload, upsert: bool = False):
        items = payload if isinstance(payload, list) else [payload]
        inserted = []
        with self._lock:
            for item in items:
                row = deepcopy(item)
                row.setdefault("id", str(uuid.uuid4()))
                row.setdefault("created_at", _now_iso())
                row.setdefault("updated_at", _now_iso())
                if table == "voter_eligibility" and upsert:
                    self.tables[table] = [
                        r for r in self.tables[table]
                        if not (r["election_id"] == row["election_id"] and r["voter_id"] == row["voter_id"])
                    ]
                elif table == "profiles" and upsert:
                    self.tables[table] = [r for r in self.tables[table] if r["id"] != row["id"]]
                self.tables[table].append(row)
                inserted.append(deepcopy(row))
        return inserted

    def update(self, table: str, filters: dict[str, str], payload: dict):
        updated = []
        with self._lock:
            for row in self.tables.get(table, []):
                if all(self._matches_filter(row, k, v) for k, v in filters.items()):
                    row.update(deepcopy(payload))
                    row["updated_at"] = _now_iso()
                    updated.append(deepcopy(row))
        return updated

    def delete(self, table: str, filters: dict[str, str]):
        deleted = []
        with self._lock:
            remaining = []
            for row in self.tables.get(table, []):
                if all(self._matches_filter(row, k, v) for k, v in filters.items()):
                    deleted.append(deepcopy(row))
                else:
                    remaining.append(row)
            self.tables[table] = remaining
        return deleted

    def rpc(self, function_name: str, params=None):
        params = params or {}
        if function_name == "sync_election_statuses":
            now = datetime.now(timezone.utc)
            with self._lock:
                for el in self.tables["elections"]:
                    st = datetime.fromisoformat(el["starts_at"].replace("Z", "+00:00"))
                    en = datetime.fromisoformat(el["ends_at"].replace("Z", "+00:00"))
                    if el["status"] == "scheduled" and st <= now < en:
                        el["status"] = "active"
                    elif el["status"] in ("scheduled", "active") and en <= now:
                        el["status"] = "completed"
            return None

        if function_name == "cast_anonymous_ballot":
            with self._lock:
                eid = params["p_election_id"]
                vid = params["p_voter_id"]
                cid = params["p_candidate_id"]
                receipt = params["p_receipt_code"]

                if any(p["election_id"] == eid and p["voter_id"] == vid for p in self.tables["voter_participation"]):
                    raise SupabaseError("ALREADY_VOTED: You have already cast your ballot in this election.", 409)

                voted_at = _now_iso()
                self.tables["voter_participation"].append(
                    {
                        "id": str(uuid.uuid4()),
                        "election_id": eid,
                        "voter_id": vid,
                        "receipt_code": receipt,
                        "voted_at": voted_at,
                    }
                )
                # Strictly NO voter_id stored in anonymous_ballots!
                self.tables["anonymous_ballots"].append(
                    {
                        "id": str(uuid.uuid4()),
                        "election_id": eid,
                        "candidate_id": cid,
                        "ballot_hash": str(uuid.uuid4()),
                        "cast_at": voted_at,
                    }
                )
                self.tables["audit_logs"].append(
                    {
                        "id": str(uuid.uuid4()),
                        "actor_id": vid,
                        "actor_role": "voter",
                        "action": "VOTE_CAST",
                        "resource_type": "election",
                        "resource_id": eid,
                        "details": {"receipt_code": receipt},
                        "ip_address": params.get("p_ip_address", ""),
                        "created_at": voted_at,
                    }
                )
                return {"success": True, "election_id": eid, "receipt_code": receipt, "voted_at": voted_at}

        if function_name == "compute_election_results":
            return []
        return None

    # Auth simulation (tokens are formatted as "token:<user_id>")
    def auth_signup(self, email: str, password: str, user_metadata=None):
        email = email.lower()
        if email in self.auth_users:
            raise SupabaseError("User already registered", 409)
        uid = str(uuid.uuid4())
        self.auth_users[email] = {"id": uid, "email": email, "password": password, "email_confirm": False}
        return {"user": {"id": uid, "email": email}}

    def auth_login(self, email: str, password: str):
        email = email.lower()
        user = self.auth_users.get(email)
        if not user or user["password"] != password:
            raise SupabaseError("Invalid login credentials", 401)
        return {"access_token": f"token:{user['id']}", "expires_in": 3600, "user": {"id": user["id"], "email": email}}

    def auth_get_user(self, access_token: str):
        if not access_token or not access_token.startswith("token:"):
            raise SupabaseError("Invalid token", 401)
        uid = access_token.split("token:", 1)[1]
        for u in self.auth_users.values():
            if u["id"] == uid:
                return {"id": uid, "email": u["email"]}
        raise SupabaseError("User not found", 401)

    def auth_admin_update_user(self, user_id: str, attributes: dict):
        for u in self.auth_users.values():
            if u["id"] == user_id:
                u.update(attributes)
                return {"id": user_id}
        raise SupabaseError("User not found", 404)

    def upload_file(self, bucket: str, object_path: str, file_bytes: bytes, content_type: str) -> str:
        self.storage[f"{bucket}/{object_path}"] = file_bytes
        return f"https://example.supabase.co/storage/v1/object/public/{bucket}/{object_path}"


@pytest.fixture()
def fake_db():
    return FakeSupabaseClient()


@pytest.fixture()
def app(fake_db):
    application = create_app("testing")
    application.config["SUPABASE_JWT_SECRET"] = ""  # Force auth_get_user path in tests
    application.config["SUPABASE_CLIENT_FACTORY"] = lambda: fake_db
    return application


@pytest.fixture()
def client(app):
    return app.test_client()


@pytest.fixture()
def auth_header():
    def _make(user_id: str) -> dict[str, str]:
        return {"Authorization": f"Bearer token:{user_id}"}
    return _make
