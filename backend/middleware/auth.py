"""
Authentication and Role-Based Access Control (RBAC) middleware.
"""

from functools import wraps
import jwt
from flask import current_app, g, jsonify, request

from services.supabase_client import SupabaseClient, SupabaseError


def get_db() -> SupabaseClient:
    """Factory helper so tests can cleanly override or inject a mock client."""
    factory = current_app.config.get("SUPABASE_CLIENT_FACTORY")
    if callable(factory):
        return factory()
    return SupabaseClient()


def _extract_bearer_token() -> str:
    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        return auth_header[7:].strip()
    return request.cookies.get("smartvote_token", "").strip()


def _resolve_user_from_token(token: str, db: SupabaseClient) -> dict | None:
    """Validate JWT locally (if secret set) or via Supabase Auth API, then load profile."""
    user_id = None
    jwt_secret = current_app.config.get("SUPABASE_JWT_SECRET", "")

    if jwt_secret and not jwt_secret.startswith("your-"):
        try:
            decoded = jwt.decode(
                token,
                jwt_secret,
                algorithms=["HS256"],
                options={"verify_aud": False},
            )
            user_id = decoded.get("sub")
        except jwt.PyJWTError:
            return None

    if not user_id:
        try:
            auth_user = db.auth_get_user(token)
            user_id = auth_user.get("id") if isinstance(auth_user, dict) else None
        except SupabaseError:
            return None

    if not user_id:
        return None

    profile = db.select("profiles", filters={"id": f"eq.{user_id}"}, single=True)
    return profile


def require_auth(fn):
    """Require a valid authenticated and active user profile."""
    @wraps(fn)
    def wrapper(*args, **kwargs):
        token = _extract_bearer_token()
        if not token:
            return jsonify({"error": "Unauthorized", "message": "Missing authentication token."}), 401

        db = get_db()
        try:
            profile = _resolve_user_from_token(token, db)
        except SupabaseError as exc:
            return jsonify({"error": "Service Unavailable", "message": exc.message}), exc.status_code

        if not profile:
            return jsonify({"error": "Unauthorized", "message": "Invalid or expired session token."}), 401

        if not profile.get("is_active", True):
            return jsonify({"error": "Forbidden", "message": "Your account has been deactivated."}), 403

        g.current_user = profile
        g.access_token = token
        return fn(*args, **kwargs)

    return wrapper


def require_roles(*allowed_roles: str):
    """Require an authenticated user whose role is in `allowed_roles`."""
    def decorator(fn):
        @wraps(fn)
        @require_auth
        def wrapper(*args, **kwargs):
            role = (g.current_user or {}).get("role")
            if role not in allowed_roles:
                return jsonify(
                    {
                        "error": "Forbidden",
                        "message": "You do not have permission to perform this action.",
                    }
                ), 403
            return fn(*args, **kwargs)

        return wrapper

    return decorator
