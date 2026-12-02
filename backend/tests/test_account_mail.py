from email.message import EmailMessage
from types import SimpleNamespace

import pytest


def test_sends_temporary_credentials_with_starttls(monkeypatch):
    from app.services import account_mail

    messages = []

    class SMTP:
        def __init__(self, host, port, timeout):
            assert (host, port, timeout) == ("mail.example", 587, 10)

        def __enter__(self):
            return self

        def __exit__(self, *_):
            pass

        def starttls(self):
            messages.append("tls")

        def login(self, username, password):
            assert (username, password) == ("sender", "mail-password")

        def send_message(self, message):
            assert isinstance(message, EmailMessage)
            messages.append(message)

    monkeypatch.setattr(account_mail, "settings", SimpleNamespace(
        smtp_host="mail.example", smtp_port=587, smtp_username="sender",
        smtp_password="mail-password", smtp_from="staff@example.com", smtp_starttls=True,
    ))
    monkeypatch.setattr(account_mail.smtplib, "SMTP", SMTP)
    account_mail.send_temporary_password("person@example.com", "employee-1", "temporary-secret")
    assert messages[0] == "tls"
    assert messages[1]["To"] == "person@example.com"
    assert "temporary-secret" in messages[1].get_content()


def test_missing_smtp_configuration_fails_closed(monkeypatch):
    from app.services import account_mail

    monkeypatch.setattr(account_mail, "settings", SimpleNamespace(smtp_host="", smtp_from=""))
    with pytest.raises(ValueError, match="SMTP"):
        account_mail.send_temporary_password("person@example.com", "employee-1", "secret")
