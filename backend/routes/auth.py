"""
Authentication API Routes (/api/auth/*).

Handles registration, OTP email verification, login, logout,
forgot-password, and password reset.
"""

from datetime import datetime, timedelta, timezone
from flask import Blueprint, current_app, g, jsonify, request

from extensions import limiter
from middleware.auth import get_db, require_auth
from services.supabase_client import SupabaseError
from utils.audit import record_audit_log
from utils.email_service import send_email
from utils.security import (
    clean_text,
    generate_otp,
    hash_otp,
    is_valid_email,
    validate_password_strength,
    verify_otp_hash,
)

auth_bp = Blueprint("auth", __name__, url_prefix="/api/auth")


def _issue_otp(db, user_id: str | None, email: str, purpose: str) -> str:
    otp = generate_otp(6)
    ttl = int(current_app.config.get("OTP_EXPIRY_MINUTES", 10))
    expires_at = (datetime.now(timezone.utc) + timedelta(minutes=ttl)).isoformat()
    db.insert(
        "otp_codes",
        {
            "user_id": user_id,
            "email": email.lower(),
            "purpose": purpose,
            "code_hash": hash_otp(email, purpose, otp),
            "expires_at": expires_at,
        },
    )
    return otp


@auth_bp.post("/register")
@limiter.limit("10 per minute")
def register():
    data = request.get_json(silent=True) or {}
    full_name = clean_text(data.get("full_name"), 120)
    email = clean_text(data.get("email"), 254).lower()
    password = data.get("password") or ""
    department = clean_text(data.get("department"), 100)
    organization = clean_text(data.get("organization"), 120)

    if len(full_name) < 2:
        return jsonify({"error": "Validation Error", "message": "Full name must be at least 2 characters."}), 400
    if not is_valid_email(email):
        return jsonify({"error": "Validation Error", "message": "Please enter a valid email address."}), 400

    ok_pw, pw_msg = validate_password_strength(password)
    if not ok_pw:
        return jsonify({"error": "Validation Error", "message": pw_msg}), 400

    db = get_db()
    try:
        existing = db.select("profiles", columns="id", filters={"email": f"eq.{email}"}, single=True)
        if existing:
            return jsonify({"error": "Conflict", "message": "An account with this email already exists."}), 409

        signup_res = db.auth_signup(
            email=email,
            password=password,
            user_metadata={
                "full_name": full_name,
                "department": department,
                "organization": organization,
            },
        )
        user_obj = signup_res.get("user") if isinstance(signup_res, dict) else None
        user_id = (user_obj or {}).get("id") or (signup_res or {}).get("id")
        if not user_id:
            return jsonify({"error": "Registration Failed", "message": "Unable to register user account."}), 400

        # Ensure profile exists with strictly default 'voter' role
        db.insert(
            "profiles",
            {
                "id": user_id,
                "email": email,
                "full_name": full_name,
                "role": "voter",
                "department": department,
                "organization": organization,
                "is_verified": False,
                "is_active": True,
            },
            upsert=True,
        )

        otp = _issue_otp(db, user_id, email, "email_verify")
        sent = send_email(
            email,
            "SmartVote Email Verification Code",
            f"Hello {full_name},\n\nYour SmartVote verification code is: {otp}\nThis code expires in 10 minutes.\n",
        )

        record_audit_log(
            db,
            action="AUTH_REGISTER",
            actor_id=user_id,
            actor_role="voter",
            resource_type="profile",
            resource_id=user_id,
            details={"email": email},
        )

        resp_payload = {
            "message": "Registration successful. Please verify your email using the 6-digit OTP code.",
            "email": email,
            "email_sent": sent,
        }
        if not sent and current_app.config.get("DEBUG"):
            resp_payload["dev_otp_notice"] = f"SMTP not configured; check server logs or use dev OTP: {otp}"
        return jsonify(resp_payload), 201
    except SupabaseError as exc:
        return jsonify({"error": "Registration Failed", "message": exc.message}), exc.status_code


@auth_bp.post("/verify-otp")
@limiter.limit("15 per minute")
def verify_otp():
    data = request.get_json(silent=True) or {}
    email = clean_text(data.get("email"), 254).lower()
    code = clean_text(data.get("code"), 10)

    if not is_valid_email(email) or not code:
        return jsonify({"error": "Validation Error", "message": "Email and OTP code are required."}), 400

    db = get_db()
    try:
        rows = db.select(
            "otp_codes",
            filters={
                "email": f"eq.{email}",
                "purpose": "eq.email_verify",
                "consumed_at": "is.null",
            },
            order="created_at.desc",
            limit=1,
        )
        otp_row = rows[0] if rows else None
        if not otp_row:
            return jsonify({"error": "Invalid OTP", "message": "No active verification code found."}), 400

        expires_at = datetime.fromisoformat(otp_row["expires_at"].replace("Z", "+00:00"))
        if datetime.now(timezone.utc) > expires_at:
            return jsonify({"error": "Expired OTP", "message": "Verification code has expired. Request a new one."}), 400

        if not verify_otp_hash(email, "email_verify", code, otp_row["code_hash"]):
            return jsonify({"error": "Invalid OTP", "message": "Incorrect verification code."}), 400

        now_iso = datetime.now(timezone.utc).isoformat()
        db.update("otp_codes", {"id": f"eq.{otp_row['id']}"}, {"consumed_at": now_iso})
        db.update("profiles", {"email": f"eq.{email}"}, {"is_verified": True})

        if otp_row.get("user_id"):
            db.auth_admin_update_user(otp_row["user_id"], {"email_confirm": True})

        record_audit_log(
            db,
            action="AUTH_EMAIL_VERIFIED",
            actor_id=otp_row.get("user_id"),
            actor_role="voter",
            resource_type="profile",
            resource_id=otp_row.get("user_id") or email,
        )
        return jsonify({"message": "Email verified successfully. You may now sign in."}), 200
    except SupabaseError as exc:
        return jsonify({"error": "Verification Failed", "message": exc.message}), exc.status_code


@auth_bp.post("/resend-otp")
@limiter.limit("5 per minute")
def resend_otp():
    data = request.get_json(silent=True) or {}
    email = clean_text(data.get("email"), 254).lower()
    if not is_valid_email(email):
        return jsonify({"error": "Validation Error", "message": "Valid email is required."}), 400

    db = get_db()
    try:
        profile = db.select("profiles", filters={"email": f"eq.{email}"}, single=True)
        if not profile:
            return jsonify({"message": "If an account exists, a new code has been sent."}), 200

        otp = _issue_otp(db, profile["id"], email, "email_verify")
        sent = send_email(
            email,
            "SmartVote Verification Code",
            f"Your new SmartVote verification code is: {otp}\nIt expires in 10 minutes.\n",
        )
        payload = {"message": "A new verification code has been issued.", "email_sent": sent}
        if not sent and current_app.config.get("DEBUG"):
            payload["dev_otp_notice"] = f"SMTP not configured; dev OTP: {otp}"
        return jsonify(payload), 200
    except SupabaseError as exc:
        return jsonify({"error": "Request Failed", "message": exc.message}), exc.status_code


@auth_bp.post("/login")
@limiter.limit("15 per minute")
def login():
    data = request.get_json(silent=True) or {}
    email = clean_text(data.get("email"), 254).lower()
    password = data.get("password") or ""

    if not is_valid_email(email) or not password:
        return jsonify({"error": "Validation Error", "message": "Email and password are required."}), 400

    db = get_db()
    try:
        auth_res = db.auth_login(email, password)
        access_token = auth_res.get("access_token")
        user_id = (auth_res.get("user") or {}).get("id")
        if not access_token or not user_id:
            return jsonify({"error": "Unauthorized", "message": "Invalid email or password."}), 401

        profile = db.select("profiles", filters={"id": f"eq.{user_id}"}, single=True)
        if not profile:
            return jsonify({"error": "Unauthorized", "message": "User profile not found."}), 401
        if not profile.get("is_active", True):
            return jsonify({"error": "Forbidden", "message": "Account is deactivated. Contact an administrator."}), 403

        record_audit_log(
            db,
            action="AUTH_LOGIN",
            actor_id=user_id,
            actor_role=profile.get("role", "voter"),
            resource_type="session",
            resource_id=user_id,
        )

        return jsonify(
            {
                "message": "Login successful.",
                "access_token": access_token,
                "expires_in": auth_res.get("expires_in"),
                "user": profile,
            }
        ), 200
    except SupabaseError as exc:
        record_audit_log(
            db,
            action="AUTH_LOGIN_FAILED",
            actor_role="anonymous",
            resource_type="session",
            resource_id=email,
            details={"reason": exc.message},
        )
        status = 401 if exc.status_code in (400, 401) else exc.status_code
        return jsonify({"error": "Authentication Failed", "message": "Invalid email or password."}), status


@auth_bp.post("/logout")
@require_auth
def logout():
    db = get_db()
    user = g.current_user
    record_audit_log(
        db,
        action="AUTH_LOGOUT",
        actor_id=user["id"],
        actor_role=user.get("role", "voter"),
        resource_type="session",
        resource_id=user["id"],
    )
    return jsonify({"message": "Logged out successfully."}), 200


@auth_bp.post("/forgot-password")
@limiter.limit("5 per minute")
def forgot_password():
    data = request.get_json(silent=True) or {}
    email = clean_text(data.get("email"), 254).lower()
    if not is_valid_email(email):
        return jsonify({"error": "Validation Error", "message": "Please provide a valid email address."}), 400

    db = get_db()
    try:
        profile = db.select("profiles", filters={"email": f"eq.{email}"}, single=True)
        dev_notice = None
        if profile:
            otp = _issue_otp(db, profile["id"], email, "password_reset")
            sent = send_email(
                email,
                "SmartVote Password Reset Code",
                f"Use this 6-digit code to reset your SmartVote password: {otp}\nExpires in 10 minutes.\n",
            )
            record_audit_log(
                db,
                action="AUTH_PASSWORD_RESET_REQUESTED",
                actor_id=profile["id"],
                actor_role=profile.get("role", "voter"),
                resource_type="profile",
                resource_id=profile["id"],
            )
            if not sent and current_app.config.get("DEBUG"):
                dev_notice = f"SMTP not configured; dev reset OTP: {otp}"

        payload = {"message": "If that email is registered, password reset instructions have been sent."}
        if dev_notice:
            payload["dev_otp_notice"] = dev_notice
        return jsonify(payload), 200
    except SupabaseError as exc:
        return jsonify({"error": "Request Failed", "message": exc.message}), exc.status_code


@auth_bp.post("/reset-password")
@limiter.limit("10 per minute")
def reset_password():
    data = request.get_json(silent=True) or {}
    email = clean_text(data.get("email"), 254).lower()
    code = clean_text(data.get("code"), 10)
    new_password = data.get("new_password") or ""

    if not is_valid_email(email) or not code:
        return jsonify({"error": "Validation Error", "message": "Email and reset code are required."}), 400

    ok_pw, pw_msg = validate_password_strength(new_password)
    if not ok_pw:
        return jsonify({"error": "Validation Error", "message": pw_msg}), 400

    db = get_db()
    try:
        rows = db.select(
            "otp_codes",
            filters={
                "email": f"eq.{email}",
                "purpose": "eq.password_reset",
                "consumed_at": "is.null",
            },
            order="created_at.desc",
            limit=1,
        )
        otp_row = rows[0] if rows else None
        if not otp_row:
            return jsonify({"error": "Invalid Code", "message": "No active reset code found."}), 400

        expires_at = datetime.fromisoformat(otp_row["expires_at"].replace("Z", "+00:00"))
        if datetime.now(timezone.utc) > expires_at:
            return jsonify({"error": "Expired Code", "message": "Reset code has expired."}), 400

        if not verify_otp_hash(email, "password_reset", code, otp_row["code_hash"]):
            return jsonify({"error": "Invalid Code", "message": "Incorrect reset code."}), 400

        user_id = otp_row.get("user_id")
        if not user_id:
            return jsonify({"error": "Reset Failed", "message": "Associated user not found."}), 400

        db.auth_admin_update_user(user_id, {"password": new_password})
        db.update("otp_codes", {"id": f"eq.{otp_row['id']}"}, {"consumed_at": datetime.now(timezone.utc).isoformat()})

        record_audit_log(
            db,
            action="AUTH_PASSWORD_RESET",
            actor_id=user_id,
            actor_role="voter",
            resource_type="profile",
            resource_id=user_id,
        )
        return jsonify({"message": "Password updated successfully. You can now sign in."}), 200
    except SupabaseError as exc:
        return jsonify({"error": "Reset Failed", "message": exc.message}), exc.status_code
