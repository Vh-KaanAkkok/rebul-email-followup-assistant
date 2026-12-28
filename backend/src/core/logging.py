"""KVKK uyumlu PII maskelemeli yapılandırılmış loglama — Trupt_kopya'dan devralındı."""
from __future__ import annotations

import json
import logging
import re
import sys
import uuid
from contextvars import ContextVar

request_id_var: ContextVar[str] = ContextVar("request_id", default="-")

_ID_RE = re.compile(r"(?<!\d)(\d{10,11})(?!\d)")
_EMAIL_RE = re.compile(r"(?<![\w.+-])([\w.+-]{1,64})@([\w-]+\.[\w.-]+)")
_IBAN_RE = re.compile(r"\bTR\d{24}\b", re.IGNORECASE)


def new_request_id() -> str:
    return uuid.uuid4().hex[:12]


def redact(text: str) -> str:
    if not text:
        return text
    text = _ID_RE.sub(lambda m: "*" * (len(m.group(1)) - 4) + m.group(1)[-4:], text)
    text = _EMAIL_RE.sub(lambda m: f"{m.group(1)[:1]}***@{m.group(2)}", text)
    return _IBAN_RE.sub(lambda m: "TR" + "*" * 20 + m.group(0)[-4:], text)


class RequestIdFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = request_id_var.get()
        return True


class RedactingFormatter(logging.Formatter):
    def __init__(self, *args, redact_pii: bool = True, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self._redact_pii = redact_pii

    def format(self, record: logging.LogRecord) -> str:
        out = super().format(record)
        return redact(out) if self._redact_pii else out


class JsonFormatter(logging.Formatter):
    def __init__(self, *, redact_pii: bool = True) -> None:
        super().__init__()
        self._redact_pii = redact_pii

    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "ts": self.formatTime(record, "%Y-%m-%dT%H:%M:%S%z"),
            "level": record.levelname,
            "logger": record.name,
            "request_id": getattr(record, "request_id", "-"),
            "message": record.getMessage(),
        }
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        text = json.dumps(payload, ensure_ascii=False, default=str)
        return redact(text) if self._redact_pii else text


def configure_logging(level: str = "INFO", *, json_format: bool = False, redact_pii: bool = True) -> None:
    lvl = getattr(logging, level.strip().upper(), logging.INFO)
    fmt: logging.Formatter = (
        JsonFormatter(redact_pii=redact_pii)
        if json_format
        else RedactingFormatter(
            fmt="%(asctime)s | %(levelname)-8s | %(request_id)s | %(name)s | %(message)s",
            redact_pii=redact_pii,
        )
    )
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(fmt)
    handler.addFilter(RequestIdFilter())
    root = logging.getLogger()
    for h in list(root.handlers):
        root.removeHandler(h)
    root.addHandler(handler)
    root.setLevel(lvl)
    for noisy in ("httpx", "httpcore", "urllib3"):
        logging.getLogger(noisy).setLevel(max(lvl, logging.WARNING))
