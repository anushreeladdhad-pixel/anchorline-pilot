"""IMAP polling (Gmail app password). Reads text only; never opens links or attachments."""
from __future__ import annotations

import email
import imaplib
from datetime import datetime, timezone
from email import policy
from email.utils import parsedate_to_datetime
from typing import Callable, List

from inbox.handler import ParsedEmail


def parse_raw(raw: bytes) -> ParsedEmail:
    msg = email.message_from_bytes(raw, policy=policy.default)
    body_part = msg.get_body(preferencelist=("plain",))
    body = body_part.get_content() if body_part else ""
    auth = " ".join(msg.get_all("Authentication-Results", []) or [])
    try:
        when = parsedate_to_datetime(msg["Date"]).astimezone(timezone.utc)
    except Exception:
        when = datetime.now(timezone.utc)
    return ParsedEmail(
        message_id=(msg["Message-ID"] or "<none-%s>" % hash(raw)).strip(), from_header=str(msg["From"] or ""),
        subject=str(msg["Subject"] or ""), body=str(body)[:20000], auth_results=auth, received_at=when,
        auto_submitted=str(msg.get("Auto-Submitted", "no")).lower() != "no" or "bulk" in str(msg.get("Precedence", "")).lower())


def poll_unseen(host: str, user: str, password: str, handle: Callable[[ParsedEmail], str]) -> int:
    n = 0
    with imaplib.IMAP4_SSL(host) as box:
        box.login(user, password)
        box.select("INBOX")
        _, data = box.search(None, "UNSEEN")
        for num in data[0].split():
            _, parts = box.fetch(num, "(BODY.PEEK[])")
            raw = parts[0][1]
            try:
                handle(parse_raw(raw))
                box.store(num, "+FLAGS", "\\Seen")   # mark read only after it was handled and logged
                n += 1
            except Exception:
                continue   # leave unseen; next poll retries
    return n
