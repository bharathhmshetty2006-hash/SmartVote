"""
Admin Dashboard, Audit Logs & Backup API Routes (/api/admin/*).
"""

from datetime import datetime, timezone
from flask import Blueprint, g, jsonify, request

from middleware.auth import get_db, require_roles
from services.election_service import sync_election_statuses
from services.supabase_client import SupabaseError
from utils.audit import record_audit_log
from utils.security import clean_text

admin_bp = Blueprint("admin", __name__, url_prefix="/api/admin")


@admin_bp.get("/dashboard")
@require_roles("super_admin", "election_admin")
def admin_dashboard_summary():
    """Return real-time KPIs, chart datasets, recent elections, and recent audit logs."""
    db = get_db()
    sync_election_statuses(db)

    try:
        voters = db.select("profiles", columns="id,role,is_active", filters={"role": "eq.voter"}) or []
        elections = db.select("elections", order="created_at.desc") or []
        candidates = db.select("candidates", columns="id,election_id") or []
        ballots = db.select("anonymous_ballots", columns="id,election_id") or []
        audit_logs = db.select("audit_logs", order="created_at.desc", limit=8) or []

        active_voters = [v for v in voters if v.get("is_active", True)]
        active_elections = [e for e in elections if e.get("status") == "active"]
        completed_elections = [e for e in elections if e.get("status") == "completed"]

        # Votes per election for activity chart
        vote_counts_by_election: dict[str, int] = {}
        for b in ballots:
            eid = b["election_id"]
            vote_counts_by_election[eid] = vote_counts_by_election.get(eid, 0) + 1

        chart_items = [
            {
                "election_id": e["id"],
                "title": e["title"],
                "status": e["status"],
                "votes": vote_counts_by_election.get(e["id"], 0),
            }
            for e in elections[:6]
        ]

        total_votes = len(ballots)
        avg_turnout = round((total_votes / len(active_voters)) * 100.0, 1) if active_voters else 0.0

        return jsonify(
            {
                "stats": {
                    "total_voters": len(voters),
                    "active_voters": len(active_voters),
                    "total_elections": len(elections),
                    "active_elections": len(active_elections),
                    "completed_elections": len(completed_elections),
                    "total_candidates": len(candidates),
                    "total_votes_cast": total_votes,
                    "turnout_percentage": min(avg_turnout, 100.0),
                },
                "chart": chart_items,
                "recent_elections": elections[:8],
                "recent_activity": audit_logs,
            }
        ), 200
    except SupabaseError as exc:
        return jsonify({"error": "Dashboard Error", "message": exc.message}), exc.status_code


@admin_bp.get("/audit-logs")
@require_roles("super_admin", "election_admin")
def get_audit_logs():
    action_filter = clean_text(request.args.get("action"), 80)
    q = clean_text(request.args.get("q"), 100)
    limit = min(max(int(request.args.get("limit", 50)), 1), 200)
    offset = max(int(request.args.get("offset", 0)), 0)

    filters: dict[str, str] = {}
    if action_filter:
        filters["action"] = f"eq.{action_filter}"
    if q:
        safe_q = q.replace(",", " ")
        filters["or"] = f"(action.ilike.*{safe_q}*,resource_id.ilike.*{safe_q}*,resource_type.ilike.*{safe_q}*)"

    db = get_db()
    try:
        logs = db.select("audit_logs", filters=filters, order="created_at.desc", limit=limit, offset=offset) or []
        return jsonify({"logs": logs}), 200
    except SupabaseError as exc:
        return jsonify({"error": "Query Failed", "message": exc.message}), exc.status_code


@admin_bp.get("/backup")
@require_roles("super_admin")
def export_backup_snapshot():
    """
    Export sanitized database backup JSON for disaster recovery.
    Strictly preserves ballot secrecy by separating participation and ballots.
    """
    db = get_db()
    try:
        snapshot = {
            "exported_at": datetime.now(timezone.utc).isoformat(),
            "exported_by": g.current_user["email"],
            "profiles": db.select("profiles", columns="id,email,full_name,role,department,organization,is_verified,is_active,created_at") or [],
            "elections": db.select("elections") or [],
            "candidates": db.select("candidates") or [],
            "voter_eligibility": db.select("voter_eligibility") or [],
            "voter_participation": db.select("voter_participation") or [],
            "anonymous_ballots": db.select("anonymous_ballots") or [],
            "election_results": db.select("election_results") or [],
        }
        record_audit_log(
            db,
            action="BACKUP_EXPORTED",
            actor_id=g.current_user["id"],
            actor_role=g.current_user["role"],
            resource_type="system",
            resource_id="database_backup",
        )
        return jsonify(snapshot), 200
    except SupabaseError as exc:
        return jsonify({"error": "Backup Failed", "message": exc.message}), exc.status_code
