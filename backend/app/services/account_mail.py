"""Deliver short-lived employee credentials without persisting plaintext."""

import logging
import smtplib
from email.message import EmailMessage

from app.core.config import settings

logger = logging.getLogger(__name__)


def send_temporary_password(address: str, username: str, password: str) -> None:
    if not settings.smtp_host or not settings.smtp_from:
        logger.error("SMTP delivery blocked: SMTP_HOST or SMTP_FROM is missing")
        raise ValueError("SMTP is not configured")
    message = EmailMessage()
    message["From"] = settings.smtp_from
    message["To"] = address
    message["Subject"] = "Votre accès PharmAssist"
    message.set_content(
        f"Bonjour,\n\nVotre identifiant PharmAssist est {username}.\n"
        f"Votre mot de passe temporaire est : {password}\n\n"
        "Il expire dans 24 heures. Connectez-vous et choisissez immédiatement un nouveau mot de passe.\n"
    )
    stage = "connect"
    try:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as smtp:
            if settings.smtp_starttls:
                stage = "starttls"
                smtp.starttls()
            if settings.smtp_username:
                stage = "authenticate"
                smtp.login(settings.smtp_username, settings.smtp_password)
            stage = "send"
            smtp.send_message(message)
    except (OSError, smtplib.SMTPException, ValueError):
        # Exception details expose SMTP status/reply, but never include message body or
        # credentials. Do not log address, username, password, or email contents.
        logger.exception("SMTP delivery failed at stage=%s host=%s port=%s", stage,
                         settings.smtp_host, settings.smtp_port)
        raise
    logger.info("SMTP delivery accepted by server host=%s port=%s", settings.smtp_host, settings.smtp_port)
