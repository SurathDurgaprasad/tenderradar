from email.message import EmailMessage

import pytest

from tenderradar.emailer import EmailDisabledError, SmtpSender


def test_sender_from_env_is_disabled_even_with_settings(monkeypatch):
    monkeypatch.setenv("TENDERRADAR_SMTP_HOST", "smtp.example.com")
    monkeypatch.setenv("TENDERRADAR_SMTP_PASSWORD", "placeholder")
    s = SmtpSender.from_env()
    assert s.enabled is False
    assert s.host == "smtp.example.com"


def test_send_always_raises_and_never_connects():
    s = SmtpSender(host="smtp.example.com")
    with pytest.raises(EmailDisabledError):
        s.send(EmailMessage())


def test_repr_does_not_leak_password(monkeypatch):
    monkeypatch.setenv("TENDERRADAR_SMTP_PASSWORD", "s3cret-placeholder")
    assert "s3cret" not in repr(SmtpSender.from_env())
