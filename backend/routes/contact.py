"""
Public Contact & Inquiry API Routes (/api/contact).
"""

from flask import Blueprint, jsonify, request

from extensions import limiter
from middleware.auth import get_db
from services.supabase_client import SupabaseError
from utils.audit import record_audit_log
from utils.security import clean_text, get_client_ip, is_valid_email

contact_bp = Blueprint("contact", __name__, url_prefix="/api/contact")


@contact_bp.post("")
@limiter.limit("10 per minute")
def submit_contact_message():
    """Validate and persist a contact/support inquiry to Supabase `contact_messages`."""
    data = request.get_json(silent=True) or {}
    full_name = clean_text(data.get("full_name"), 120)
    email = clean_text(data.get("email"), 254).lower()
    organization = clean_text(data.get("organization"), 120)
    message = clean_text(data.get("message"), 2000)

    if len(full_name) < 2:
        return jsonify({"error": "Validation Error", "message": "Full name must be at least 2 characters."}), 400
    if not is_valid_email(email):
        return jsonify({"error": "Validation Error", "message": "Please enter a valid email address."}), 400
    if len(message) < 5:
        return jsonify({"error": "Validation Error", "message": "Message must be at least 5 characters."}), 400

    db = get_db()
    try:
        created = db.insert(
            "contact_messages",
            {
                "full_name": full_name,
                "email": email,
                "organization": organization,
                "message": message,
                "ip_address": get_client_ip(),
            },
        )
        record = created[0] if isinstance(created, list) and created else created
        record_audit_log(
            db,
            action="CONTACT_MESSAGE_SUBMITTED",
            actor_role="anonymous",
            resource_type="contact_message",
            resource_id=(record or {}).get("id", email),
            details={"email": email},
        )
        return jsonify({"message": "Thank you! Your inquiry has been received.", "contact": record}), 201
    except SupabaseError as exc:
        return jsonify({"error": "Submission Failed", "message": exc.message}), exc.status_code
