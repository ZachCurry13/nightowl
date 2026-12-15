"""Keeps recent log lines in the database so a problem report can include them.

Secrets are scrubbed before storing. Readings (heart rate and so on) are never logged.
"""
import logging
import os
import re
import traceback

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

    @staticmethod
    def _why(record: logging.LogRecord) -> str:
        """For an error with a traceback: its type, its first line and where it happened, so a log line like "Error handling request" says why."""
        if not record.exc_info or not record.exc_info[0]:
            return ""
        kind, err, tb = record.exc_info
        last = traceback.extract_tb(tb)[-1] if tb else None
        where = f" at {os.path.basename(last.filename)}:{last.lineno}" if last else ""
        return f" [{kind.__name__}: {str(err).splitlines()[0][:100] if str(err) else ''}{where}]"

    def emit(self, record: logging.LogRecord) -> None:
        if record.levelno < logging.WARNING and record.name != "nightowl":
            return
        try:
            self.db.add_log(record.created, record.levelname, scrub(record.getMessage() + self._why(record), self.secrets))
        except Exception:  # logging must never break the app
            pass
