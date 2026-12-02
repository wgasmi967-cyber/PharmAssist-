"""Deliver short-lived employee credentials without persisting plaintext."""

import smtplib
from email.message import EmailMessage

from app.core.config import settings


def send_temporary_password(address: str, username: str, password: str) -> None:
    if not settings.smtp_host or not settings.smtp_from:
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
    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as smtp:
        if settings.smtp_starttls:
            smtp.starttls()
        if settings.smtp_username:
            smtp.login(settings.smtp_username, settings.smtp_password)
        smtp.send_message(message)
