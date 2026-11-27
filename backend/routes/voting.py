"""
Secure Voting API Routes (/api/voting/*).

Implements server-side eligibility checks, time-window validation,
atomic anonymous ballot casting via PostgreSQL RPC, QR receipt
generation, and privacy-preserving voting history.
"""

from datetime import datetime, timezone
from flask import Blueprint, g, jsonify, request

from extensions import limiter
from middleware.auth import get_db, require_auth
from services.election_service import (
    evaluate_voter_eligibility,
    parse_iso_datetime,
    sync_election_statuses,
)
from services.supabase_client import SupabaseError
from utils.email_service import send_email
from utils.qr_helper import generate_receipt_qr_data_url
from utils.security import generate_receipt_code, get_client_ip, is_valid_uuid

voting_bp = Blueprint("voting", __name__, url_prefix="/api/voting")


def _map_vote_rpc_error(message: str) -> tuple[int, str]:
    msg = str(message or "")
    if "ALREADY_VOTED" in msg:
        return 409, "You have already cast your ballot in this election."
    if "ELECTION_NOT_STARTED" in msg:
        return 409, "Voting has not started yet for this election."
    if "ELECTION_ENDED" in msg:
        return 409, "The voting window for this election has closed."
    if "ELECTION_CANCELLED" in msg:
        return 409, "This election has been cancelled."
    if "ELECTION_INACTIVE" in msg:
        return 409, "This election is not currently active."
    if "NOT_ELIGIBLE" in msg or "VOTER_UNVERIFIED" in msg or "VOTER_INACTIVE" in msg:
        return 403, msg.split(":", 1)[-1].strip() or "You are not eligible to vote in this election."
    if "INVALID_CANDIDATE" in msg:
        return 400, "Selected candidate does not belong to this election."
    if "ELECTION_NOT_FOUND" in msg:
        return 404, "Election not found."
    return 400, msg or "Unable to cast ballot."


@voting_bp.get("/eligibility/<election_id>")
@require_auth
def check_eligibility(election_id: str):
    if not is_valid_uuid(election_id):
        return jsonify({"error": "Validation Error", "message": "Invalid election ID."}), 400

    db = get_db()
    sync_election_statuses(db)
    user = g.current_user

    try:
        election = db.select("elections", filters={"id": f"eq.{election_id}"}, single=True)
        if not election or election.get("status") == "draft":
            return jsonify({"error": "Not Found", "message": "Election not found."}), 404

        participation = db.select(
            "voter_participation",
            columns="id,election_id,receipt_code,voted_at",
            filters={"election_id": f"eq.{election_id}", "voter_id": f"eq.{user['id']}"},
            single=True,
        )
        has_voted = participation is not None

        eligible, reason = evaluate_voter_eligibility(db, election, user)

        now = datetime.now(timezone.utc)
        starts_at = parse_iso_datetime(election["starts_at"])
        ends_at = parse_iso_datetime(election["ends_at"])
        within_window = bool(starts_at and ends_at and starts_at <= now <= ends_at)

        if election.get("status") != "active" or not within_window:
            window_ok = False
            if election.get("status") == "scheduled" or (starts_at and now < starts_at):
                window_reason = "Voting has not started yet."
            elif election.get("status") == "completed" or (ends_at and now > ends_at):
                window_reason = "Voting period has ended."
            else:
                window_reason = f"Election is currently {election.get('status')}."
        else:
            window_ok = True
            window_reason = "Active"

        can_vote = eligible and window_ok and not has_voted
        final_reason = (
            "You have already voted in this election."
            if has_voted
            else (reason if not eligible else window_reason)
        )

        return jsonify(
            {
                "election_id": election_id,
                "eligible": eligible,
                "has_voted": has_voted,
                "can_vote": can_vote,
                "reason": final_reason,
                "participation": participation,
            }
        ), 200
    except SupabaseError as exc:
        return jsonify({"error": "Check Failed", "message": exc.message}), exc.status_code


@voting_bp.get("/status/<election_id>")
@require_auth
def get_voting_status(election_id: str):
    if not is_valid_uuid(election_id):
        return jsonify({"error": "Validation Error", "message": "Invalid election ID."}), 400

    db = get_db()
    try:
        participation = db.select(
            "voter_participation",
            columns="id,election_id,receipt_code,voted_at",
            filters={"election_id": f"eq.{election_id}", "voter_id": f"eq.{g.current_user['id']}"},
            single=True,
        )
        return jsonify(
            {
                "election_id": election_id,
                "has_voted": participation is not None,
                "receipt_code": participation["receipt_code"] if participation else None,
                "voted_at": participation["voted_at"] if participation else None,
            }
        ), 200
    except SupabaseError as exc:
        return jsonify({"error": "Query Failed", "message": exc.message}), exc.status_code


@voting_bp.post("/cast")
@require_auth
@limiter.limit("10 per minute")
def cast_vote():
    data = request.get_json(silent=True) or {}
    election_id = str(data.get("election_id") or "").strip()
    candidate_id = str(data.get("candidate_id") or "").strip()

    if not is_valid_uuid(election_id) or not is_valid_uuid(candidate_id):
        return jsonify({"error": "Validation Error", "message": "Valid election_id and candidate_id are required."}), 400

    db = get_db()
    sync_election_statuses(db)
    user = g.current_user

    try:
        # 1. Server-side pre-flight checks (authoritative atomic lock also runs in PostgreSQL RPC)
        election = db.select("elections", filters={"id": f"eq.{election_id}"}, single=True)
        if not election or election.get("status") == "draft":
            return jsonify({"error": "Not Found", "message": "Election not found."}), 404

        now = datetime.now(timezone.utc)
        starts_at = parse_iso_datetime(election["starts_at"])
        ends_at = parse_iso_datetime(election["ends_at"])

        if election.get("status") == "cancelled":
            return jsonify({"error": "Conflict", "message": "This election has been cancelled."}), 409
        if (starts_at and now < starts_at) or election.get("status") == "scheduled":
            return jsonify({"error": "Conflict", "message": "Voting has not started yet."}), 409
        if (ends_at and now > ends_at) or election.get("status") == "completed":
            return jsonify({"error": "Conflict", "message": "Voting period has ended."}), 409
        if election.get("status") != "active":
            return jsonify({"error": "Conflict", "message": "Election is not active."}), 409

        eligible, reason = evaluate_voter_eligibility(db, election, user)
        if not eligible:
            return jsonify({"error": "Forbidden", "message": reason}), 403

        candidate = db.select(
            "candidates",
            columns="id,election_id",
            filters={"id": f"eq.{candidate_id}", "election_id": f"eq.{election_id}"},
            single=True,
        )
        if not candidate:
            return jsonify({"error": "Validation Error", "message": "Candidate does not belong to this election."}), 400

        existing_vote = db.select(
            "voter_participation",
            columns="id",
            filters={"election_id": f"eq.{election_id}", "voter_id": f"eq.{user['id']}"},
            single=True,
        )
        if existing_vote:
            return jsonify({"error": "Conflict", "message": "You have already cast your ballot in this election."}), 409

        # 2. Execute atomic anonymous ballot transaction
        receipt_code = generate_receipt_code()
        rpc_res = db.rpc(
            "cast_anonymous_ballot",
            {
                "p_election_id": election_id,
                "p_voter_id": user["id"],
                "p_candidate_id": candidate_id,
                "p_receipt_code": receipt_code,
                "p_ip_address": get_client_ip(),
            },
        )

        voted_at = (rpc_res or {}).get("voted_at") if isinstance(rpc_res, dict) else datetime.now(timezone.utc).isoformat()
        qr_data_url = generate_receipt_qr_data_url(receipt_code, election_id, voted_at)

        # Send non-revealing participation confirmation email
        send_email(
            user["email"],
            f"SmartVote Confirmation: {election['title']}",
            (
                f"Hello {user.get('full_name', 'Voter')},\n\n"
                f"Your participation in '{election['title']}' has been recorded.\n"
                f"Participation Receipt Code: {receipt_code}\n"
                f"Timestamp: {voted_at}\n\n"
                "To protect ballot secrecy, your candidate selection is never stored or included in receipts.\n"
            ),
        )

        return jsonify(
            {
                "message": "Your anonymous ballot has been recorded.",
                "receipt": {
                    "election_id": election_id,
                    "election_title": election["title"],
                    "receipt_code": receipt_code,
                    "voted_at": voted_at,
                    "qr_code_data_url": qr_data_url,
                },
            }
        ), 201
    except SupabaseError as exc:
        code, friendly = _map_vote_rpc_error(exc.message)
        return jsonify({"error": "Vote Rejected", "message": friendly}), code


@voting_bp.get("/history")
@require_auth
def voting_history():
    """Return participation history ONLY (never includes candidate choices)."""
    db = get_db()
    user = g.current_user
    try:
        rows = db.select(
            "voter_participation",
            columns="id,election_id,receipt_code,voted_at",
            filters={"voter_id": f"eq.{user['id']}"},
            order="voted_at.desc",
        ) or []

        elections = db.select("elections", columns="id,title,status,category,results_published") or []
        el_map = {e["id"]: e for e in elections}

        history = []
        for r in rows:
            el = el_map.get(r["election_id"], {})
            history.append(
                {
                    "election_id": r["election_id"],
                    "election_title": el.get("title", "Election"),
                    "election_status": el.get("status", "unknown"),
                    "results_published": el.get("results_published", False),
                    "receipt_code": r["receipt_code"],
                    "voted_at": r["voted_at"],
                }
            )
        return jsonify({"history": history}), 200
    except SupabaseError as exc:
        return jsonify({"error": "Query Failed", "message": exc.message}), exc.status_code


@voting_bp.get("/notifications")
@require_auth
def get_notifications():
    db = get_db()
    try:
        items = db.select(
            "notifications",
            filters={"user_id": f"eq.{g.current_user['id']}"},
            order="created_at.desc",
            limit=20,
        ) or []
        return jsonify({"notifications": items}), 200
    except SupabaseError as exc:
        return jsonify({"error": "Query Failed", "message": exc.message}), exc.status_code


@voting_bp.put("/notifications/read-all")
@require_auth
def mark_notifications_read():
    db = get_db()
    try:
        db.update(
            "notifications",
            {"user_id": f"eq.{g.current_user['id']}", "is_read": "eq.false"},
            {"is_read": True},
        )
        return jsonify({"message": "All notifications marked as read."}), 200
    except SupabaseError as exc:
        return jsonify({"error": "Update Failed", "message": exc.message}), exc.status_code
