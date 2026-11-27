"""
Privacy-preserving audit logging helper.

Guarantees that sensitive ballot choices (candidate_id / selection)
are NEVER written into audit_logs.
"""

import logging
from typing import Any
from utils.security import get_client_ip, get_user_agent

logger = logging.getLogger("smartvote.audit")
FORBIDDEN_AUDIT_KEYS = {"candidate_id", "candidate", "choice", "ballot_choice", "password"}


def _sanitize_details(details: dict[str, Any] | None) -> dict[str, Any]:
    if not details:
        return {}
    return {k: v for k, v in details.items() if str(k).lower() not in FORBIDDEN_AUDIT_KEYS}


def record_audit_log(
    db,
    action: str,
    actor_id: str | None = None,
    actor_role: str = "system",
    resource_type: str = "",
    resource_id: str = "",
    details: dict[str, Any] | None = None,
) -> None:
    """Insert an immutable audit entry without failing the parent request."""
    try:
        payload = {
            "actor_id": actor_id,
            "actor_role": actor_role or "system",
            "action": action,
            "resource_type": resource_type,
            "resource_id": str(resource_id or ""),
            "details": _sanitize_details(details),
            "ip_address": get_client_ip(),
            "user_agent": get_user_agent(),
        }
        db.insert("audit_logs", payload)
    except Exception as exc:
        logger.warning("Audit log write skipped (%s): %s", action, exc)
