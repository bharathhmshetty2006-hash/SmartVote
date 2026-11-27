"""
User & Profile Management API Routes (/api/users/*).
"""

from flask import Blueprint, g, jsonify, request

from middleware.auth import get_db, require_auth, require_roles
from services.supabase_client import SupabaseError
from utils.audit import record_audit_log
from utils.security import clean_text, is_valid_uuid

users_bp = Blueprint("users", __name__, url_prefix="/api/users")

ALLOWED_ROLES = {"super_admin", "election_admin", "voter"}


@users_bp.get("")
@require_roles("super_admin", "election_admin")
def list_users():
    """List users with search, role, active filters, sorting, and pagination."""
    q = clean_text(request.args.get("q"), 100)
    role = clean_text(request.args.get("role"), 30)
    is_active = clean_text(request.args.get("is_active"), 10)
    page = max(int(request.args.get("page", 1)), 1)
    per_page = min(max(int(request.args.get("per_page", 20)), 1), 100)
    offset = (page - 1) * per_page

    filters: dict[str, str] = {}
    if role in ALLOWED_ROLES:
        filters["role"] = f"eq.{role}"
    if is_active in ("true", "false"):
        filters["is_active"] = f"eq.{is_active}"
    if q:
        safe_q = q.replace(",", " ")
        filters["or"] = f"(full_name.ilike.*{safe_q}*,email.ilike.*{safe_q}*,department.ilike.*{safe_q}*)"

    db = get_db()
    try:
        rows = db.select(
            "profiles",
            columns="id,email,full_name,role,department,organization,phone,is_verified,is_active,created_at",
            filters=filters,
            order="created_at.desc",
            limit=per_page,
            offset=offset,
        ) or []
        return jsonify({"users": rows, "page": page, "per_page": per_page}), 200
    except SupabaseError as exc:
        return jsonify({"error": "Query Failed", "message": exc.message}), exc.status_code


@users_bp.get("/profile")
@require_auth
def get_my_profile():
    return jsonify({"profile": g.current_user}), 200


@users_bp.put("/profile")
@require_auth
def update_my_profile():
    data = request.get_json(silent=True) or {}
    full_name = clean_text(data.get("full_name"), 120)
    department = clean_text(data.get("department"), 100)
    organization = clean_text(data.get("organization"), 120)
    phone = clean_text(data.get("phone"), 30)

    if len(full_name) < 2:
        return jsonify({"error": "Validation Error", "message": "Full name must be at least 2 characters."}), 400

    db = get_db()
    user = g.current_user
    try:
        updated = db.update(
            "profiles",
            {"id": f"eq.{user['id']}"},
            {
                "full_name": full_name,
                "department": department,
                "organization": organization,
                "phone": phone,
            },
        )
        profile = updated[0] if isinstance(updated, list) and updated else user
        record_audit_log(
            db,
            action="PROFILE_UPDATED",
            actor_id=user["id"],
            actor_role=user.get("role", "voter"),
            resource_type="profile",
            resource_id=user["id"],
        )
        return jsonify({"message": "Profile updated successfully.", "profile": profile}), 200
    except SupabaseError as exc:
        return jsonify({"error": "Update Failed", "message": exc.message}), exc.status_code


@users_bp.put("/<user_id>/role")
@require_roles("super_admin")
def update_user_role(user_id: str):
    if not is_valid_uuid(user_id):
        return jsonify({"error": "Validation Error", "message": "Invalid user ID."}), 400

    data = request.get_json(silent=True) or {}
    new_role = clean_text(data.get("role"), 30)
    if new_role not in ALLOWED_ROLES:
        return jsonify({"error": "Validation Error", "message": "Invalid role value."}), 400

    if user_id == g.current_user["id"] and new_role != "super_admin":
        return jsonify({"error": "Forbidden", "message": "You cannot demote your own Super Admin account."}), 403

    db = get_db()
    try:
        updated = db.update("profiles", {"id": f"eq.{user_id}"}, {"role": new_role})
        if not updated:
            return jsonify({"error": "Not Found", "message": "User not found."}), 404
        record_audit_log(
            db,
            action="USER_ROLE_CHANGED",
            actor_id=g.current_user["id"],
            actor_role=g.current_user["role"],
            resource_type="profile",
            resource_id=user_id,
            details={"new_role": new_role},
        )
        return jsonify({"message": "User role updated.", "profile": updated[0]}), 200
    except SupabaseError as exc:
        return jsonify({"error": "Update Failed", "message": exc.message}), exc.status_code


@users_bp.put("/<user_id>/status")
@require_roles("super_admin", "election_admin")
def update_user_status(user_id: str):
    if not is_valid_uuid(user_id):
        return jsonify({"error": "Validation Error", "message": "Invalid user ID."}), 400

    data = request.get_json(silent=True) or {}
    if "is_active" not in data or not isinstance(data["is_active"], bool):
        return jsonify({"error": "Validation Error", "message": "Boolean field is_active is required."}), 400

    if user_id == g.current_user["id"]:
        return jsonify({"error": "Forbidden", "message": "You cannot deactivate your own account."}), 403

    db = get_db()
    try:
        target = db.select("profiles", filters={"id": f"eq.{user_id}"}, single=True)
        if not target:
            return jsonify({"error": "Not Found", "message": "User not found."}), 404
        if g.current_user["role"] == "election_admin" and target.get("role") != "voter":
            return jsonify({"error": "Forbidden", "message": "Election Admins can only manage voter accounts."}), 403

        updated = db.update("profiles", {"id": f"eq.{user_id}"}, {"is_active": data["is_active"]})
        record_audit_log(
            db,
            action="USER_STATUS_CHANGED",
            actor_id=g.current_user["id"],
            actor_role=g.current_user["role"],
            resource_type="profile",
            resource_id=user_id,
            details={"is_active": data["is_active"]},
        )
        return jsonify({"message": "User status updated.", "profile": updated[0]}), 200
    except SupabaseError as exc:
        return jsonify({"error": "Update Failed", "message": exc.message}), exc.status_code
