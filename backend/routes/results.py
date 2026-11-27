"""
Election Results & Analytics API Routes (/api/results/*).
"""

from datetime import datetime, timezone
from flask import Blueprint, g, jsonify

from middleware.auth import _extract_bearer_token, _resolve_user_from_token, get_db, require_roles
from services.election_service import notify_voters_for_election, sync_election_statuses
from services.results_service import compute_election_tally
from services.supabase_client import SupabaseError
from utils.audit import record_audit_log
from utils.security import is_valid_uuid

results_bp = Blueprint("results", __name__, url_prefix="/api/results")


@results_bp.get("/published")
def list_published_results():
    """Public list of elections whose official results have been published."""
    db = get_db()
    sync_election_statuses(db)
    try:
        elections = db.select(
            "elections",
            filters={"results_published": "eq.true"},
            order="published_at.desc",
        ) or []
        return jsonify({"elections": elections}), 200
    except SupabaseError as exc:
        return jsonify({"error": "Query Failed", "message": exc.message}), exc.status_code


@results_bp.get("/comparison")
@require_roles("super_admin", "election_admin")
def compare_elections():
    """Return comparative turnout and ballot totals across elections for admin analytics."""
    db = get_db()
    sync_election_statuses(db)
    try:
        elections = db.select("elections", order="starts_at.desc", limit=8) or []
        comparisons = []
        for el in elections:
            tally = compute_election_tally(db, el)
            comparisons.append(
                {
                    "election_id": el["id"],
                    "title": el["title"],
                    "status": el["status"],
                    "total_votes": tally["total_votes"],
                    "eligible_voters": tally["eligible_voters"],
                    "turnout_percentage": tally["turnout_percentage"],
                }
            )
        return jsonify({"comparisons": comparisons}), 200
    except SupabaseError as exc:
        return jsonify({"error": "Analytics Failed", "message": exc.message}), exc.status_code


@results_bp.get("/<election_id>")
def get_election_results(election_id: str):
    """
    Retrieve live or published election tally.
    Unpublished results are strictly restricted to authorized admins.
    """
    if not is_valid_uuid(election_id):
        return jsonify({"error": "Validation Error", "message": "Invalid election ID."}), 400

    db = get_db()
    sync_election_statuses(db)

    is_admin = False
    token = _extract_bearer_token()
    if token:
        try:
            user = _resolve_user_from_token(token, db)
            if user and user.get("is_active") and user.get("role") in ("super_admin", "election_admin"):
                is_admin = True
        except SupabaseError:
            is_admin = False

    try:
        election = db.select("elections", filters={"id": f"eq.{election_id}"}, single=True)
        if not election:
            return jsonify({"error": "Not Found", "message": "Election not found."}), 404

        if not election.get("results_published") and not is_admin:
            return jsonify(
                {
                    "error": "Forbidden",
                    "message": "Election results have not been published yet.",
                }
            ), 403

        tally = compute_election_tally(db, election)
        return jsonify(tally), 200
    except SupabaseError as exc:
        return jsonify({"error": "Query Failed", "message": exc.message}), exc.status_code


@results_bp.post("/<election_id>/publish")
@require_roles("super_admin", "election_admin")
def publish_election_results(election_id: str):
    if not is_valid_uuid(election_id):
        return jsonify({"error": "Validation Error", "message": "Invalid election ID."}), 400

    db = get_db()
    sync_election_statuses(db)
    try:
        election = db.select("elections", filters={"id": f"eq.{election_id}"}, single=True)
        if not election:
            return jsonify({"error": "Not Found", "message": "Election not found."}), 404
        if election.get("status") == "draft":
            return jsonify({"error": "Conflict", "message": "Cannot publish results for a draft election."}), 409

        now_iso = datetime.now(timezone.utc).isoformat()
        updated = db.update(
            "elections",
            {"id": f"eq.{election_id}"},
            {"results_published": True, "published_at": now_iso},
        )
        updated_el = updated[0] if updated else election
        tally = compute_election_tally(db, updated_el)

        record_audit_log(
            db,
            action="RESULTS_PUBLISHED",
            actor_id=g.current_user["id"],
            actor_role=g.current_user["role"],
            resource_type="election",
            resource_id=election_id,
            details={"total_votes": tally["total_votes"]},
        )

        notify_voters_for_election(
            db,
            updated_el,
            title=f"Results Published: {updated_el['title']}",
            message="Official election results are now published and available to view.",
            notif_type="success",
        )

        return jsonify({"message": "Election results published successfully.", "results": tally}), 200
    except SupabaseError as exc:
        return jsonify({"error": "Publish Failed", "message": exc.message}), exc.status_code
