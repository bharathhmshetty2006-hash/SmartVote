"""
Candidate Management API Routes (/api/candidates/*).

Supports candidate profile creation, editing, pre-voting deletion guard,
and validated photo uploads to Supabase Storage.
"""

import secrets
from flask import Blueprint, current_app, g, jsonify, request

from middleware.auth import get_db, require_auth, require_roles
from services.election_service import sync_election_statuses
from services.supabase_client import SupabaseError
from utils.audit import record_audit_log
from utils.security import clean_text, is_valid_uuid

candidates_bp = Blueprint("candidates", __name__, url_prefix="/api/candidates")

ALLOWED_IMAGE_TYPES = {
    "image/jpeg": "jpg",
    "image/png": "png",
    "image/webp": "webp",
}
MAX_PHOTO_BYTES = 5 * 1024 * 1024


def _validate_image_bytes(raw: bytes, mimetype: str) -> tuple[bool, str]:
    if not raw or len(raw) > MAX_PHOTO_BYTES:
        return False, "Photo must be non-empty and under 5 MB."
    if mimetype not in ALLOWED_IMAGE_TYPES:
        return False, "Only JPEG, PNG, and WebP images are permitted."

    # Verify magic bytes so non-image files cannot masquerade via MIME headers
    if mimetype == "image/jpeg" and not raw.startswith(b"\xff\xd8\xff"):
        return False, "Invalid JPEG file header."
    if mimetype == "image/png" and not raw.startswith(b"\x89PNG\r\n\x1a\n"):
        return False, "Invalid PNG file header."
    if mimetype == "image/webp" and not (raw[:4] == b"RIFF" and raw[8:12] == b"WEBP"):
        return False, "Invalid WebP file header."
    return True, ""


def _parse_candidate_payload() -> tuple[dict, object | None]:
    if request.content_type and "multipart/form-data" in request.content_type:
        data = request.form.to_dict()
        photo = request.files.get("photo")
        return data, photo
    return request.get_json(silent=True) or {}, None


@candidates_bp.get("")
@require_auth
def list_candidates():
    db = get_db()
    sync_election_statuses(db)
    is_admin = g.current_user.get("role") in ("super_admin", "election_admin")

    election_id = clean_text(request.args.get("election_id"), 50)
    q = clean_text(request.args.get("q"), 100)

    filters: dict[str, str] = {}
    if election_id:
        if not is_valid_uuid(election_id):
            return jsonify({"error": "Validation Error", "message": "Invalid election_id."}), 400
        filters["election_id"] = f"eq.{election_id}"

    if q:
        safe_q = q.replace(",", " ")
        filters["or"] = f"(full_name.ilike.*{safe_q}*,department.ilike.*{safe_q}*,organization.ilike.*{safe_q}*)"

    try:
        candidates = db.select("candidates", filters=filters, order="display_order.asc,created_at.asc") or []
        if not is_admin and candidates:
            visible_elections = db.select("elections", columns="id", filters={"status": "neq.draft"}) or []
            visible_ids = {e["id"] for e in visible_elections}
            candidates = [c for c in candidates if c["election_id"] in visible_ids]
        return jsonify({"candidates": candidates}), 200
    except SupabaseError as exc:
        return jsonify({"error": "Query Failed", "message": exc.message}), exc.status_code


@candidates_bp.post("")
@require_roles("super_admin", "election_admin")
def create_candidate():
    data, photo_file = _parse_candidate_payload()
    election_id = clean_text(data.get("election_id"), 50)
    full_name = clean_text(data.get("full_name"), 120)
    department = clean_text(data.get("department"), 100)
    organization = clean_text(data.get("organization"), 120)
    description = clean_text(data.get("description"), 1000)
    manifesto = clean_text(data.get("manifesto"), 5000)

    if not is_valid_uuid(election_id):
        return jsonify({"error": "Validation Error", "message": "Valid election_id is required."}), 400
    if len(full_name) < 2:
        return jsonify({"error": "Validation Error", "message": "Candidate name must be at least 2 characters."}), 400

    db = get_db()
    try:
        election = db.select("elections", filters={"id": f"eq.{election_id}"}, single=True)
        if not election:
            return jsonify({"error": "Not Found", "message": "Target election not found."}), 404
        if election.get("status") in ("completed", "cancelled"):
            return jsonify({"error": "Conflict", "message": "Cannot add candidates to a completed or cancelled election."}), 409

        photo_url = clean_text(data.get("photo_url"), 500)
        if photo_file and getattr(photo_file, "filename", ""):
            raw = photo_file.read()
            ok_img, img_err = _validate_image_bytes(raw, photo_file.mimetype)
            if not ok_img:
                return jsonify({"error": "Validation Error", "message": img_err}), 400
            ext = ALLOWED_IMAGE_TYPES[photo_file.mimetype]
            object_path = f"{election_id}/{secrets.token_hex(12)}.{ext}"
            bucket = current_app.config.get("SUPABASE_STORAGE_BUCKET", "candidate-photos")
            photo_url = db.upload_file(bucket, object_path, raw, photo_file.mimetype)

        created = db.insert(
            "candidates",
            {
                "election_id": election_id,
                "full_name": full_name,
                "department": department,
                "organization": organization,
                "description": description,
                "manifesto": manifesto,
                "photo_url": photo_url,
                "display_order": int(data.get("display_order") or 0),
            },
        )
        candidate = created[0] if isinstance(created, list) and created else created

        record_audit_log(
            db,
            action="CANDIDATE_CREATED",
            actor_id=g.current_user["id"],
            actor_role=g.current_user["role"],
            resource_type="candidate",
            resource_id=candidate["id"],
            details={"election_id": election_id, "full_name": full_name},
        )
        return jsonify({"message": "Candidate added successfully.", "candidate": candidate}), 201
    except SupabaseError as exc:
        return jsonify({"error": "Creation Failed", "message": exc.message}), exc.status_code


@candidates_bp.put("/<candidate_id>")
@require_roles("super_admin", "election_admin")
def update_candidate(candidate_id: str):
    if not is_valid_uuid(candidate_id):
        return jsonify({"error": "Validation Error", "message": "Invalid candidate ID."}), 400

    data, photo_file = _parse_candidate_payload()
    db = get_db()
    try:
        existing = db.select("candidates", filters={"id": f"eq.{candidate_id}"}, single=True)
        if not existing:
            return jsonify({"error": "Not Found", "message": "Candidate not found."}), 404

        patch: dict = {}
        if "full_name" in data:
            name = clean_text(data["full_name"], 120)
            if len(name) < 2:
                return jsonify({"error": "Validation Error", "message": "Candidate name must be at least 2 characters."}), 400
            patch["full_name"] = name
        if "department" in data:
            patch["department"] = clean_text(data["department"], 100)
        if "organization" in data:
            patch["organization"] = clean_text(data["organization"], 120)
        if "description" in data:
            patch["description"] = clean_text(data["description"], 1000)
        if "manifesto" in data:
            patch["manifesto"] = clean_text(data["manifesto"], 5000)
        if "display_order" in data and str(data["display_order"]).isdigit():
            patch["display_order"] = int(data["display_order"])

        if photo_file and getattr(photo_file, "filename", ""):
            raw = photo_file.read()
            ok_img, img_err = _validate_image_bytes(raw, photo_file.mimetype)
            if not ok_img:
                return jsonify({"error": "Validation Error", "message": img_err}), 400
            ext = ALLOWED_IMAGE_TYPES[photo_file.mimetype]
            object_path = f"{existing['election_id']}/{secrets.token_hex(12)}.{ext}"
            bucket = current_app.config.get("SUPABASE_STORAGE_BUCKET", "candidate-photos")
            patch["photo_url"] = db.upload_file(bucket, object_path, raw, photo_file.mimetype)

        if not patch:
            return jsonify({"message": "No changes submitted.", "candidate": existing}), 200

        updated = db.update("candidates", {"id": f"eq.{candidate_id}"}, patch)
        candidate = updated[0] if updated else existing

        record_audit_log(
            db,
            action="CANDIDATE_UPDATED",
            actor_id=g.current_user["id"],
            actor_role=g.current_user["role"],
            resource_type="candidate",
            resource_id=candidate_id,
            details={"updated_fields": list(patch.keys())},
        )
        return jsonify({"message": "Candidate updated successfully.", "candidate": candidate}), 200
    except SupabaseError as exc:
        return jsonify({"error": "Update Failed", "message": exc.message}), exc.status_code


@candidates_bp.delete("/<candidate_id>")
@require_roles("super_admin", "election_admin")
def delete_candidate(candidate_id: str):
    if not is_valid_uuid(candidate_id):
        return jsonify({"error": "Validation Error", "message": "Invalid candidate ID."}), 400

    db = get_db()
    sync_election_statuses(db)
    try:
        candidate = db.select("candidates", filters={"id": f"eq.{candidate_id}"}, single=True)
        if not candidate:
            return jsonify({"error": "Not Found", "message": "Candidate not found."}), 404

        election = db.select("elections", filters={"id": f"eq.{candidate['election_id']}"}, single=True)
        if election and election.get("status") in ("active", "completed"):
            return jsonify(
                {
                    "error": "Conflict",
                    "message": "Candidates cannot be deleted after voting has started or completed.",
                }
            ), 409

        votes = db.select(
            "voter_participation",
            columns="id",
            filters={"election_id": f"eq.{candidate['election_id']}"},
            limit=1,
        ) or []
        if votes:
            return jsonify(
                {
                    "error": "Conflict",
                    "message": "Candidates cannot be deleted after ballots have been cast.",
                }
            ), 409

        db.delete("candidates", {"id": f"eq.{candidate_id}"})
        record_audit_log(
            db,
            action="CANDIDATE_DELETED",
            actor_id=g.current_user["id"],
            actor_role=g.current_user["role"],
            resource_type="candidate",
            resource_id=candidate_id,
            details={"election_id": candidate["election_id"], "full_name": candidate["full_name"]},
        )
        return jsonify({"message": "Candidate deleted successfully."}), 200
    except SupabaseError as exc:
        return jsonify({"error": "Delete Failed", "message": exc.message}), exc.status_code
