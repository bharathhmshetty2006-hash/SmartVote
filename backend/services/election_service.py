"""
Election lifecycle, status synchronization, eligibility, and notification helpers.
"""

from datetime import datetime, timezone
import logging
from typing import Any

from services.supabase_client import SupabaseError

logger = logging.getLogger("smartvote.elections")


def parse_iso_datetime(value: str) -> datetime | None:
    if not value:
        return None
    try:
        cleaned = str(value).strip().replace("Z", "+00:00")
        dt = datetime.fromisoformat(cleaned)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except ValueError:
        return None


def sync_election_statuses(db) -> None:
    """Ask PostgreSQL to auto-activate scheduled elections and auto-close expired ones."""
    try:
        db.rpc("sync_election_statuses", {})
    except Exception as exc:
        logger.warning("sync_election_statuses RPC skipped: %s", exc)


def evaluate_voter_eligibility(db, election: dict[str, Any], profile: dict[str, Any]) -> tuple[bool, str]:
    """
    Determine whether `profile` is eligible to vote in `election`.
    Mirrors the PostgreSQL `cast_anonymous_ballot` eligibility rules.
    """
    if not profile.get("is_active", True):
        return False, "Your account is currently deactivated."

    rules = election.get("rules") or {}
    require_verified = rules.get("require_verified_email", True)
    if require_verified and not profile.get("is_verified", False):
        return False, "Please verify your email address before voting."

    override = db.select(
        "voter_eligibility",
        filters={
            "election_id": f"eq.{election['id']}",
            "voter_id": f"eq.{profile['id']}",
        },
        single=True,
    )

    allow_all = election.get("allow_all_voters", True)
    election_dept = (election.get("department") or "").strip()
    voter_dept = (profile.get("department") or "").strip()

    if allow_all:
        if override and override.get("is_eligible") is False:
            return False, "You have been marked ineligible for this election."
        if election_dept and (not override or not override.get("is_eligible")):
            if voter_dept.lower() != election_dept.lower():
                return False, f"This election is restricted to the {election_dept} department."
        return True, "Eligible"

    if override and override.get("is_eligible") is True:
        return True, "Eligible"
    return False, "You are not on the eligible voter list for this election."


def count_eligible_voters(db, election: dict[str, Any]) -> int:
    """Compute eligible voter count via DB RPC with Python fallback."""
    try:
        res = db.rpc("count_eligible_voters", {"p_election_id": election["id"]})
        if isinstance(res, int):
            return res
    except SupabaseError:
        pass

    voters = db.select("profiles", columns="id,department,is_active,role", filters={"is_active": "eq.true", "role": "eq.voter"}) or []
    overrides = db.select("voter_eligibility", filters={"election_id": f"eq.{election['id']}"}) or []
    override_map = {row["voter_id"]: row["is_eligible"] for row in overrides}

    if election.get("allow_all_voters", True):
        dept = (election.get("department") or "").strip().lower()
        total = 0
        for v in voters:
            ov = override_map.get(v["id"])
            if ov is False:
                continue
            if dept and ov is not True and (v.get("department") or "").strip().lower() != dept:
                continue
            total += 1
        return total

    active_ids = {v["id"] for v in voters}
    return sum(1 for vid, elig in override_map.items() if elig and vid in active_ids)


def notify_voters_for_election(db, election: dict[str, Any], title: str, message: str, notif_type: str = "election") -> None:
    """Create in-app notifications for active voters in scope."""
    try:
        voters = db.select("profiles", columns="id,department", filters={"is_active": "eq.true", "role": "eq.voter"}) or []
        dept = (election.get("department") or "").strip().lower()
        rows = []
        for v in voters:
            if dept and (v.get("department") or "").strip().lower() != dept:
                continue
            rows.append(
                {
                    "user_id": v["id"],
                    "election_id": election["id"],
                    "title": title,
                    "message": message,
                    "type": notif_type,
                }
            )
        if rows:
            db.insert("notifications", rows)
    except Exception as exc:
        logger.warning("Failed creating notifications for election %s: %s", election.get("id"), exc)
