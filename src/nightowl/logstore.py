"""Keeps recent log lines in the database so a problem report can include them.

Secrets are scrubbed before storing. Readings (heart rate and so on) are never logged.
"""
import logging
import re

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_TOKEN = re.compile(r"\b[A-Za-z0-9_\-]{24,}\b")  # long token-like strings


def scrub(text: str, secrets: list[str]) -> str:
    for s in secrets:
        if s and len(s) >= 3:
            text = text.replace(s, "[hidden]")
    return _TOKEN.sub("[hidden]", _EMAIL.sub("[email]", text))[:600]


class DBLogHandler(logging.Handler):
    """Writes WARNING and above, plus the app's own INFO lines, to the database."""

    def __init__(self, db, secrets: list[str]):
        super().__init__(level=logging.INFO)
        self.db, self.secrets = db, secrets

    def emit(self, record: logging.LogRecord) -> None:
        if record.levelno < logging.WARNING and record.name != "nightowl":
            return
        try:
            self.db.add_log(record.created, record.levelname, scrub(record.getMessage(), self.secrets))
        except Exception:  # logging must never break the app
            pass
