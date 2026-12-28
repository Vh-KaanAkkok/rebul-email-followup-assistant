"""Çevrimdışı Outlook dışa aktarım (.eml, .mbox, .json) içe aktarıcı."""
from __future__ import annotations

import base64
import email
import json
import logging
import mailbox
from datetime import datetime, timezone
from email.header import decode_header
from email.message import Message
from email.utils import parsedate_to_datetime
from pathlib import Path

from src.schemas.ingest import AttachmentIn, EmailIngestRequest
from src.core.exceptions import UnsupportedEmailPayloadError

logger = logging.getLogger(__name__)


def _decode_mime_header(val: str | None) -> str:
    if not val:
        return ""
    parts = decode_header(val)
    out = []
    for chunk, enc in parts:
        if isinstance(chunk, bytes):
            out.append(chunk.decode(enc or "utf-8", errors="replace"))
        else:
            out.append(str(chunk))
    return "".join(out).strip()


def _parse_email_message(msg: Message, folder: str = "Inbox") -> EmailIngestRequest:
    subject = _decode_mime_header(msg.get("Subject")) or "(Konusuz)"
    sender = _decode_mime_header(msg.get("From"))
    to_raw = _decode_mime_header(msg.get("To"))
    cc_raw = _decode_mime_header(msg.get("Cc"))
    to_list = [x.strip() for x in to_raw.split(",") if x.strip()]
    cc_list = [x.strip() for x in cc_raw.split(",") if x.strip()]

    date_hdr = msg.get("Date")
    try:
        dt = parsedate_to_datetime(date_hdr) if date_hdr else datetime.now(timezone.utc)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        sent_at = dt.astimezone(timezone.utc).replace(microsecond=0).isoformat()
    except Exception:
        sent_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat()

    body_text = ""
    body_html = None
    attachments: list[AttachmentIn] = []

    if msg.is_multipart():
        for part in msg.walk():
            cdisp = (part.get("Content-Disposition") or "").lower()
            ctype = (part.get_content_type() or "").lower()
            filename = _decode_mime_header(part.get_filename())
            payload = part.get_payload(decode=True)
            if not isinstance(payload, bytes):
                raw_payload = part.get_payload()
                if isinstance(raw_payload, str):
                    payload = raw_payload.encode(part.get_content_charset() or "utf-8", errors="replace")
                elif isinstance(raw_payload, list):
                    payload = part.as_bytes()
                else:
                    logger.error("Desteklenmeyen e-posta payload türü: %s", type(raw_payload).__name__)
                    raise UnsupportedEmailPayloadError(
                        f"Desteklenmeyen e-posta payload türü: {type(raw_payload).__name__}"
                    )
            if filename or "attachment" in cdisp:
                attachments.append(
                    AttachmentIn(
                        filename=filename or "ek_dosya",
                        content_type=ctype,
                        content_base64=base64.b64encode(payload).decode("ascii"),
                        is_inline=("inline" in cdisp),
                        byte_size=len(payload),
                    )
                )
            elif ctype == "text/plain" and not body_text:
                body_text = payload.decode(part.get_content_charset() or "utf-8", errors="replace")
            elif ctype == "text/html" and body_html is None:
                body_html = payload.decode(part.get_content_charset() or "utf-8", errors="replace")
    else:
        payload = msg.get_payload(decode=True)
        if isinstance(payload, bytes):
            body_text = payload.decode(msg.get_content_charset() or "utf-8", errors="replace")
        elif isinstance(payload, str):
            body_text = payload
        elif payload is None:
            body_text = ""
        else:
            logger.error("Desteklenmeyen e-posta payload türü: %s", type(payload).__name__)
            raise UnsupportedEmailPayloadError(
                f"Desteklenmeyen e-posta payload türü: {type(payload).__name__}"
            )

    if not body_text and body_html:
        import re, html as _html
        body_text = _html.unescape(re.sub(r"<[^>]+>", " ", body_html))

    return EmailIngestRequest(
        internet_message_id=(msg.get("Message-ID") or "").strip() or None,
        conversation_id=(msg.get("Thread-Index") or msg.get("References") or "").strip() or None,
        in_reply_to=(msg.get("In-Reply-To") or "").strip() or None,
        folder=folder,
        sender=sender,
        to_recipients=to_list,
        cc_recipients=cc_list,
        subject=subject,
        body_text=body_text.strip(),
        body_html=body_html,
        sent_at=sent_at,
        attachments=attachments,
    )


def load_archive_path(path: str | Path, *, default_folder: str = "Inbox") -> list[EmailIngestRequest]:
    """Tek bir `.json`, `.mbox`, `.eml` dosyasını veya klasör ağacını yükler."""
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"Arşiv yolu bulunamadı: {p}")

    out: list[EmailIngestRequest] = []
    if p.is_file():
        suf = p.suffix.lower()
        if suf == ".json":
            raw = json.loads(p.read_text(encoding="utf-8"))
            items = raw.get("emails", raw) if isinstance(raw, dict) else raw
            out.extend(EmailIngestRequest.model_validate(item) for item in items)
        elif suf == ".eml":
            msg = email.message_from_bytes(p.read_bytes())
            out.append(_parse_email_message(msg, folder=default_folder))
        elif suf == ".mbox":
            mb = mailbox.mbox(str(p))
            for m in mb:
                out.append(_parse_email_message(m, folder=default_folder))
        else:
            raise ValueError(f"Desteklenmeyen arşiv formatı: {suf} (.json, .eml, .mbox desteklenir)")
    else:
        for file in sorted(p.rglob("*")):
            if not file.is_file():
                continue
            folder_name = file.parent.name if file.parent != p else default_folder
            if file.suffix.lower() in {".eml", ".mbox", ".json"}:
                out.extend(load_archive_path(file, default_folder=folder_name))

    out.sort(key=lambda m: m.sent_at)
    return out
