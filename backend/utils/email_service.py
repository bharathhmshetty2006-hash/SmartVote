"""
Email notification & OTP delivery helper.

Uses SMTP with STARTTLS when MAIL_SERVER and credentials are configured;
otherwise logs messages safely to the server logger for localhost testing.
"""

import logging
import smtplib
from email.message import EmailMessage
from flask import current_app

logger = logging.getLogger("smartvote.email")


def send_email(to_email: str, subject: str, body_text: str) -> bool:
    """Send an email via SMTP or log safely in unconfigured dev environments."""
    mail_server = current_app.config.get("MAIL_SERVER", "")
    mail_username = current_app.config.get("MAIL_USERNAME", "")
    mail_password = current_app.config.get("MAIL_PASSWORD", "")
    mail_port = int(current_app.config.get("MAIL_PORT", 587))
    use_tls = bool(current_app.config.get("MAIL_USE_TLS", True))
    sender = current_app.config.get("MAIL_DEFAULT_SENDER", "SmartVote <noreply@smartvote.local>")

    if not mail_server or not mail_username or not mail_password or "example.com" in mail_username:
        # Safe local development fallback: avoids crashing when SMTP isn't configured
        if current_app.config.get("DEBUG") or current_app.config.get("TESTING"):
            logger.info("[DEV EMAIL FALLBACK] To=%s | Subject=%s | Body=%s", to_email, subject, body_text)
        return False

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = sender
    msg["To"] = to_email
    msg.set_content(body_text)

    try:
        with smtplib.SMTP(mail_server, mail_port, timeout=10) as server:
            if use_tls:
                server.starttls()
            server.login(mail_username, mail_password)
            server.send_message(msg)
        return True
    except Exception as exc:
        logger.warning("Failed to send email to %s: %s", to_email, exc)
        return False
