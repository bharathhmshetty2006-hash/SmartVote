"""
Security, validation, OTP, and cryptographic helpers for SmartVote.
"""

import hashlib
import hmac
import re
import secrets
import uuid
from flask import current_app, request


EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")


def is_valid_email(email: str) -> bool:
    return bool(email and len(email) <= 254 and EMAIL_RE.match(email.strip()))


def is_valid_uuid(value: str) -> bool:
    try:
        uuid.UUID(str(value))
        return True
    except (ValueError, TypeError, AttributeError):
        return False


def validate_password_strength(password: str) -> tuple[bool, str]:
    """Enforce baseline password policy (min 8 chars, letter + digit)."""
    if not password or len(password) < 8:
        return False, "Password must be at least 8 characters long."
    if len(password) > 128:
        return False, "Password must not exceed 128 characters."
    if not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        return False, "Password must include at least one letter and one number."
    return True, ""


def clean_text(value: str | None, max_length: int = 500) -> str:
    """Trim whitespace and cap length on plain-text user input."""
    if not value:
        return ""
    return str(value).strip()[:max_length]


def generate_otp(digits: int = 6) -> str:
    """Generate a cryptographically random numeric OTP."""
    upper = 10 ** digits
    return f"{secrets.randbelow(upper):0{digits}d}"


def hash_otp(email: str, purpose: str, code: str) -> str:
    """Hash OTP with server secret so raw OTPs are never stored in the DB."""
    secret = current_app.config.get("SECRET_KEY", "dev-secret").encode("utf-8")
    msg = f"{email.strip().lower()}:{purpose}:{code.strip()}".encode("utf-8")
    return hmac.new(secret, msg, hashlib.sha256).hexdigest()


def verify_otp_hash(email: str, purpose: str, code: str, expected_hash: str) -> bool:
    computed = hash_otp(email, purpose, code)
    return hmac.compare_digest(computed, expected_hash or "")


def generate_receipt_code() -> str:
    """Generate a unique, non-reversible participation reference code."""
    token = secrets.token_hex(6).upper()
    return f"SV-{token[:4]}-{token[4:8]}-{token[8:12]}"


def get_client_ip() -> str:
    forwarded = request.headers.get("X-Forwarded-For", "")
    if forwarded:
        return forwarded.split(",")[0].strip()[:64]
    return (request.remote_addr or "")[:64]


def get_user_agent() -> str:
    return (request.headers.get("User-Agent", "") or "")[:250]
