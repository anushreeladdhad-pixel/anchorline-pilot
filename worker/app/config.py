"""Environment settings. Active pilot config (versioned, from DB) is added in Milestone 3."""
from __future__ import annotations

import os
from typing import Optional

from pydantic import BaseModel

# Hardcoded on purpose (R9). Never read from env.
ALPACA_PAPER_BASE_URL = "https://paper-api.alpaca.markets"


class Settings(BaseModel):
    alpaca_key: str = ""
    alpaca_secret: str = ""
    anthropic_api_key: str = ""
    gemini_api_key: str = ""
    daily_llm_budget_usd: float = 5.0
    database_url: str = ""
    mail_address: str = ""
    mail_app_password: str = ""
    smtp_host: str = "smtp.gmail.com"
    smtp_port: int = 465
    imap_host: str = "imap.gmail.com"
    report_to: str = "squad_1@pg27.mesaschool.co"
    authorised_sender: str = "squad_1@pg27.mesaschool.co"
    alert_email: str = ""
    sec_user_agent: str = ""
    port: int = 8080
    inbox_authorised_only: bool = True   # True while the mailbox is shared with a person; False once it is dedicated


def load_settings(env: Optional[dict] = None) -> Settings:
    e = os.environ if env is None else env
    return Settings(
        alpaca_key=e.get("ALPACA_API_KEY_ID", ""),
        alpaca_secret=e.get("ALPACA_API_SECRET_KEY", ""),
        anthropic_api_key=e.get("ANTHROPIC_API_KEY", ""),
        gemini_api_key=e.get("GEMINI_API_KEY", ""),
        daily_llm_budget_usd=float(e.get("DAILY_LLM_BUDGET_USD", "5")),
        database_url=e.get("DATABASE_URL", ""),
        mail_address=e.get("MAIL_ADDRESS", ""),
        mail_app_password=e.get("MAIL_APP_PASSWORD", ""),
        smtp_host=e.get("SMTP_HOST", "smtp.gmail.com"),
        smtp_port=int(e.get("SMTP_PORT", "465")),
        imap_host=e.get("IMAP_HOST", "imap.gmail.com"),
        report_to=e.get("REPORT_TO", "squad_1@pg27.mesaschool.co"),
        authorised_sender=e.get("AUTHORISED_SENDER", "squad_1@pg27.mesaschool.co"),
        alert_email=e.get("ALERT_EMAIL", ""),
        sec_user_agent=e.get("SEC_USER_AGENT", ""),
        port=int(e.get("PORT", "8080")),
        inbox_authorised_only=e.get("INBOX_DEDICATED", "0") != "1",
    )
