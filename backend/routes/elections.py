"""
Election Management API Routes (/api/elections/*).
"""

from datetime import datetime, timezone
from flask import Blueprint, g, jsonify, request

from middleware.auth import get_db, require_auth, require_roles
from services.election_service import (
    count_eligible_voters,
    notify_voters_for_election,
    parse_iso_datetime,
    sync_election_statuses,
)
from services.supabase_client import SupabaseError
from utils.audit import record_audit_log
from utils.security import clean_text, is_valid_uuid

elections_bp = Blueprint("elections", __name__, url_prefix="/api/elections")

ALLOWED_STATUSES = {"draft", "scheduled", "active", "completed", "cancelled"}


@elections_bp.get("")
@require_auth
def list_elections():
    """List elections with search & status filters. Non-admins cannot see draft elections."""
    db = get_db()
    sync_election_statuses(db)

    user = g.current_user
    is_admin = user.get("role") in ("super_admin", "election_admin")
    status_filter = clean_text(request.args.get("status"), 20).lower()
    q = clean_text(request.args.get("q"), 100)
    department = clean_text(request.args.get("department"), 100)

    filters: dict[str, str] = {}
    if status_filter in ALLOWED_STATUSES:
        if status_filter == "draft" and not is_admin:
            return jsonify({"elections": []}), 200
        filters["status"] = f"eq.{status_filter}"
    elif not is_admin:
        filters["status"] = "neq.draft"

    if department:
        filters["department"] = f"ilike.*{department}*"
    if q:
        safe_q = q.replace(",", " ")
        filters["or"] = f"(title.ilike.*{safe_q}*,description.ilike.*{safe_q}*,category.ilike.*{safe_q}*)"

    try:
        elections = db.select("elections", filters=filters, order="starts_at.desc") or []
        return jsonify({"elections": elections}), 200
    except SupabaseError as exc:
        return jsonify({"error": "Query Failed", "message": exc.message}), exc.status_code


@elections_bp.post("")
@require_roles("super_admin", "election_admin")
def create_election():
    data = request.get_json(silent=True) or {}
    title = clean_text(data.get("title"), 200)
    description = clean_text(data.get("description"), 2000)
    category = clean_text(data.get("category") or "General", 80)
    department = clean_text(data.get("department"), 100) or None
    status = clean_text(data.get("status") or "draft", 20).lower()
    allow_all_voters = bool(data.get("allow_all_voters", True))
    rules = data.get("rules") if isinstance(data.get("rules"), dict) else {"max_choices": 1, "require_verified_email": True}

    starts_at = parse_iso_datetime(data.get("starts_at"))
    ends_at = parse_iso_datetime(data.get("ends_at"))

    if len(title) < 3:
        return jsonify({"error": "Validation Error", "message": "Election title must be at least 3 characters."}), 400
    if not starts_at or not ends_at:
        return jsonify({"error": "Validation Error", "message": "Valid start and end timestamps are required."}), 400
    if ends_at <= starts_at:
        return jsonify({"error": "Validation Error", "message": "End date/time must be after start date/time."}), 400
    if status not in {"draft", "scheduled", "active"}:
        return jsonify({"error": "Validation Error", "message": "Invalid initial status."}), 400

    db = get_db()
    user = g.current_user
    try:
        created = db.insert(
            "elections",
            {
                "title": title,
                "description": description,
                "category": category,
                "department": department,
                "status": status,
                "starts_at": starts_at.astimezone(timezone.utc).isoformat(),
                "ends_at": ends_at.astimezone(timezone.utc).isoformat(),
                "allow_all_voters": allow_all_voters,
                "rules": rules,
                "created_by": user["id"],
            },
        )
        election = created[0] if isinstance(created, list) and created else created

        record_audit_log(
            db,
            action="ELECTION_CREATED",
            actor_id=user["id"],
            actor_role=user["role"],
            resource_type="election",
            resource_id=election["id"],
            details={"title": title, "status": status},
        )

        if status == "active":
            notify_voters_for_election(
                db,
                election,
                title=f"Election Open: {title}",
                message="Voting is now open. Log in to view candidates and cast your secret ballot.",
            )

        return jsonify({"message": "Election created successfully.", "election": election}), 201
    except SupabaseError as exc:
        return jsonify({"error": "Creation Failed", "message": exc.message}), exc.status_code


@elections_bp.get("/<election_id>")
@require_auth
def get_election(election_id: str):
    if not is_valid_uuid(election_id):
        return jsonify({"error": "Validation Error", "message": "Invalid election ID."}), 400

    db = get_db()
    sync_election_statuses(db)
    is_admin = g.current_user.get("role") in ("super_admin", "election_admin")

    try:
        election = db.select("elections", filters={"id": f"eq.{election_id}"}, single=True)
        if not election or (election.get("status") == "draft" and not is_admin):
            return jsonify({"error": "Not Found", "message": "Election not found."}), 404

        candidates = db.select(
            "candidates",
            filters={"election_id": f"eq.{election_id}"},
            order="display_order.asc,created_at.asc",
        ) or []

        eligible_count = count_eligible_voters(db, election)
        return jsonify(
            {
                "election": election,
                "candidates": candidates,
                "eligible_voters": eligible_count,
            }
        ), 200
    except SupabaseError as exc:
        return jsonify({"error": "Query Failed", "message": exc.message}), exc.status_code


@elections_bp.put("/<election_id>")
@require_roles("super_admin", "election_admin")
def update_election(election_id: str):
    if not is_valid_uuid(election_id):
        return jsonify({"error": "Validation Error", "message": "Invalid election ID."}), 400

    data = request.get_json(silent=True) or {}
    db = get_db()
    try:
        existing = db.select("elections", filters={"id": f"eq.{election_id}"}, single=True)
        if not existing:
            return jsonify({"error": "Not Found", "message": "Election not found."}), 404

        patch: dict = {}
        if "title" in data:
            title = clean_text(data["title"], 200)
            if len(title) < 3:
                return jsonify({"error": "Validation Error", "message": "Title must be at least 3 characters."}), 400
            patch["title"] = title
        if "description" in data:
            patch["description"] = clean_text(data["description"], 2000)
        if "category" in data:
            patch["category"] = clean_text(data["category"], 80)
        if "department" in data:
            patch["department"] = clean_text(data["department"], 100) or None
        if "allow_all_voters" in data:
            patch["allow_all_voters"] = bool(data["allow_all_voters"])
        if "status" in data:
            st = clean_text(data["status"], 20).lower()
            if st not in ALLOWED_STATUSES:
                return jsonify({"error": "Validation Error", "message": "Invalid status."}), 400
            patch["status"] = st

        starts_at = parse_iso_datetime(data["starts_at"]) if "starts_at" in data else parse_iso_datetime(existing["starts_at"])
        ends_at = parse_iso_datetime(data["ends_at"]) if "ends_at" in data else parse_iso_datetime(existing["ends_at"])
        if not starts_at or not ends_at or ends_at <= starts_at:
            return jsonify({"error": "Validation Error", "message": "End date/time must be after start date/time."}), 400

        if "starts_at" in data:
            patch["starts_at"] = starts_at.astimezone(timezone.utc).isoformat()
        if "ends_at" in data:
            patch["ends_at"] = ends_at.astimezone(timezone.utc).isoformat()

        updated = db.update("elections", {"id": f"eq.{election_id}"}, patch)
        election = updated[0] if updated else existing

        record_audit_log(
            db,
            action="ELECTION_UPDATED",
            actor_id=g.current_user["id"],
            actor_role=g.current_user["role"],
            resource_type="election",
            resource_id=election_id,
            details={"updated_fields": list(patch.keys())},
        )
        return jsonify({"message": "Election updated successfully.", "election": election}), 200
    except SupabaseError as exc:
        return jsonify({"error": "Update Failed", "message": exc.message}), exc.status_code


@elections_bp.delete("/<election_id>")
@require_roles("super_admin", "election_admin")
def delete_election(election_id: str):
    if not is_valid_uuid(election_id):
        return jsonify({"error": "Validation Error", "message": "Invalid election ID."}), 400

    db = get_db()
    try:
        ballots = db.select("voter_participation", columns="id", filters={"election_id": f"eq.{election_id}"}, limit=1) or []
        if ballots:
            return jsonify(
                {
                    "error": "Conflict",
                    "message": "Cannot delete an election that already has recorded ballots. Cancel it instead.",
                }
            ), 409

        deleted = db.delete("elections", {"id": f"eq.{election_id}"})
        if not deleted:
            return jsonify({"error": "Not Found", "message": "Election not found."}), 404

        record_audit_log(
            db,
            action="ELECTION_DELETED",
            actor_id=g.current_user["id"],
            actor_role=g.current_user["role"],
            resource_type="election",
            resource_id=election_id,
        )
        return jsonify({"message": "Election deleted successfully."}), 200
    except SupabaseError as exc:
        return jsonify({"error": "Delete Failed", "message": exc.message}), exc.status_code


@elections_bp.get("/<election_id>/eligibility")
@require_roles("super_admin", "election_admin")
def get_election_eligibility(election_id: str):
    if not is_valid_uuid(election_id):
        return jsonify({"error": "Validation Error", "message": "Invalid election ID."}), 400

    db = get_db()
    try:
        rows = db.select("voter_eligibility", filters={"election_id": f"eq.{election_id}"}) or []
        return jsonify({"eligibility": rows}), 200
    except SupabaseError as exc:
        return jsonify({"error": "Query Failed", "message": exc.message}), exc.status_code


@elections_bp.post("/<election_id>/eligibility")
@require_roles("super_admin", "election_admin")
def set_voter_eligibility(election_id: str):
    if not is_valid_uuid(election_id):
        return jsonify({"error": "Validation Error", "message": "Invalid election ID."}), 400

    data = request.get_json(silent=True) or {}
    voter_id = clean_text(data.get("voter_id"), 50)
    is_eligible = bool(data.get("is_eligible", True))

    if not is_valid_uuid(voter_id):
        return jsonify({"error": "Validation Error", "message": "Valid voter_id is required."}), 400

    db = get_db()
    try:
        row = db.insert(
            "voter_eligibility",
            {
                "election_id": election_id,
                "voter_id": voter_id,
                "is_eligible": is_eligible,
                "added_by": g.current_user["id"],
            },
            upsert=True,
        )
        record_audit_log(
            db,
            action="ELIGIBILITY_UPDATED",
            actor_id=g.current_user["id"],
            actor_role=g.current_user["role"],
            resource_type="voter_eligibility",
            resource_id=election_id,
            details={"voter_id": voter_id, "is_eligible": is_eligible},
        )
        return jsonify({"message": "Voter eligibility saved.", "record": row}), 200
    except SupabaseError as exc:
        return jsonify({"error": "Save Failed", "message": exc.message}), exc.status_code
