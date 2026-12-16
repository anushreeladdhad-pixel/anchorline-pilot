"""Outbound email over SMTP (Gmail app password)."""
from __future__ import annotations

import smtplib
import ssl
from email.message import EmailMessage
from email.utils import make_msgid
from typing import Optional

from app.config import Settings


def send_email(
    settings: Settings,
    to: str,
    subject: str,
    text_body: str,
    html_body: Optional[str] = None,
    smtp_factory=None,
    headers: Optional[dict] = None,
) -> str:
    """Send one message and return its Message-ID. smtp_factory is for tests."""
    msg = EmailMessage()
    msg["From"] = settings.mail_address
    msg["To"] = to
    msg["Subject"] = subject
    message_id = make_msgid(domain=settings.mail_address.split("@")[-1] or None)
    msg["Message-ID"] = message_id
    for k, v in (headers or {}).items():
        msg[k] = v
    msg.set_content(text_body)
    if html_body:
        msg.add_alternative(html_body, subtype="html")

    factory = smtp_factory or (
        lambda: smtplib.SMTP_SSL(settings.smtp_host, settings.smtp_port, context=ssl.create_default_context(), timeout=30)
    )
    with factory() as smtp:
        smtp.login(settings.mail_address, settings.mail_app_password)
        smtp.send_message(msg)
    return message_id
