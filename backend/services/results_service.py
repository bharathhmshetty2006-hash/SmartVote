"""
Election Result Counting & Analytics Service.

Always computes vote totals directly from actual `anonymous_ballots`
database records (never hardcoded).
"""

from typing import Any

from services.election_service import count_eligible_voters, sync_election_statuses
from services.supabase_client import SupabaseError


def compute_election_tally(db, election: dict[str, Any]) -> dict[str, Any]:
    """Compute candidate-wise tallies, percentages, turnout, and winner metadata."""
    sync_election_statuses(db)
    election_id = election["id"]

    # Refresh DB snapshot if RPC is available
    try:
        db.rpc("compute_election_results", {"p_election_id": election_id})
    except SupabaseError:
        pass

    candidates = db.select(
        "candidates",
        filters={"election_id": f"eq.{election_id}"},
        order="display_order.asc,full_name.asc",
    ) or []
    ballots = db.select(
        "anonymous_ballots",
        columns="id,candidate_id",
        filters={"election_id": f"eq.{election_id}"},
    ) or []

    counts: dict[str, int] = {}
    for b in ballots:
        cid = b["candidate_id"]
        counts[cid] = counts.get(cid, 0) + 1

    total_votes = len(ballots)
    eligible_voters = count_eligible_voters(db, election)
    turnout_pct = round((total_votes / eligible_voters) * 100.0, 2) if eligible_voters > 0 else 0.0

    rows = []
    for c in candidates:
        votes = counts.get(c["id"], 0)
        pct = round((votes / total_votes) * 100.0, 2) if total_votes > 0 else 0.0
        rows.append(
            {
                "candidate_id": c["id"],
                "full_name": c["full_name"],
                "department": c.get("department", ""),
                "organization": c.get("organization", ""),
                "photo_url": c.get("photo_url", ""),
                "vote_count": votes,
                "vote_percentage": pct,
            }
        )

    rows.sort(key=lambda item: (-item["vote_count"], item["full_name"].lower()))

    winner = None
    is_tie = False
    if rows and total_votes > 0:
        top_votes = rows[0]["vote_count"]
        leaders = [r for r in rows if r["vote_count"] == top_votes]
        is_tie = len(leaders) > 1
        winner = leaders[0] if not is_tie else None

    return {
        "election": election,
        "total_votes": total_votes,
        "eligible_voters": eligible_voters,
        "turnout_percentage": min(turnout_pct, 100.0),
        "candidates": rows,
        "winner": winner,
        "is_tie": is_tie,
    }
