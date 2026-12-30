from __future__ import annotations

import asyncio
import html
import logging
import re
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx
from msal import ConfidentialClientApplication

from src.core.config import settings
from src.schemas.ingest import AttachmentIn, EmailIngestRequest

logger = logging.getLogger(__name__)
_TAG_RE = re.compile(r"<[^>]+>")


def _html_to_text(raw: str) -> str:
    if not raw:
        return ""
    text = re.sub(r"<(br|p|div|li|tr)[^>]*>", "\n", raw, flags=re.IGNORECASE)
    text = _TAG_RE.sub("", text)
    return html.unescape(text).strip()


class GraphReadOnlyClient:
    """Outlook / Exchange Online salt okunur okuyucu (Inbox + SentItems)."""

    def __init__(self, mailbox: str | None = None) -> None:
        self.tenant_id = settings.GRAPH_TENANT_ID
        self.client_id = settings.GRAPH_CLIENT_ID
        self.client_secret = settings.GRAPH_CLIENT_SECRET
        self.mailbox = mailbox or settings.GRAPH_MAILBOX
        self._msal_app: ConfidentialClientApplication | None = None
        self._token_lock = asyncio.Lock()
        self._http = httpx.AsyncClient(timeout=60.0)

    def is_configured(self) -> bool:
        return bool(self.tenant_id and self.client_id and self.client_secret and self.mailbox)

    async def _acquire_token(self) -> str:
        async with self._token_lock:
            if self._msal_app is None:
                self._msal_app = await asyncio.to_thread(
                    ConfidentialClientApplication,
                    client_id=self.client_id,
                    authority=f"https://login.microsoftonline.com/{self.tenant_id}",
                    client_credential=self.client_secret,
                )
            result = await asyncio.to_thread(
                self._msal_app.acquire_token_for_client,
                scopes=["https://graph.microsoft.com/.default"],
            )
        if result is None:
            raise RuntimeError("Graph API token alınamadı: MSAL geçersiz yanıt döndürdü.")
        access_token = result.get("access_token")
        if not isinstance(access_token, str) or not access_token:
            error = result.get("error_description") or result.get("error") or "Bilinmeyen hata"
            raise RuntimeError(f"Graph API token alınamadı: {error}")
        return access_token

    async def _get(self, path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        token = await self._acquire_token()
        url = path if path.startswith("http") else f"https://graph.microsoft.com/v1.0{path}"
        resp = await self._http.get(url, params=params, headers={"Authorization": f"Bearer {token}"})
        resp.raise_for_status()
        return resp.json()

    async def fetch_folders(
        self,
        *,
        folders: list[str] | None = None,
        lookback_days: int | None = None,
        max_per_folder: int = 200,
        with_attachments: bool = True,
    ) -> list[EmailIngestRequest]:
        if not self.is_configured():
            raise RuntimeError("Graph API bilgileri (.env) tanımlı değil.")
        folder_list = folders or [f.strip() for f in settings.GRAPH_FOLDERS.split(",") if f.strip()]
        days = lookback_days if lookback_days is not None else int(settings.GRAPH_LOOKBACK_DAYS)
        since = (datetime.now(timezone.utc) - timedelta(days=days)).replace(microsecond=0).isoformat().replace("+00:00", "Z")

        results: list[EmailIngestRequest] = []
        for folder in folder_list:
            params: dict[str, Any] = {
                "$top": min(50, max_per_folder),
                "$select": "id,subject,from,toRecipients,ccRecipients,receivedDateTime,sentDateTime,body,bodyPreview,hasAttachments,conversationId,internetMessageId,webLink",
                "$orderby": "receivedDateTime asc",
                "$filter": f"receivedDateTime ge {since}",
            }
            next_url: str | None = f"/users/{self.mailbox}/mailFolders/{folder}/messages"
            fetched = 0
            while next_url and fetched < max_per_folder:
                payload = await self._get(next_url, params=params if not next_url.startswith("http") else None)
                for msg in payload.get("value", []):
                    if fetched >= max_per_folder:
                        break
                    item = await self._to_ingest(msg, folder=folder, with_attachments=with_attachments)
                    results.append(item)
                    fetched += 1
                next_url = payload.get("@odata.nextLink")
        results.sort(key=lambda m: m.sent_at)
        return results

    async def _to_ingest(self, msg: dict[str, Any], *, folder: str, with_attachments: bool) -> EmailIngestRequest:
        sender_obj = (msg.get("from") or {}).get("emailAddress") or {}
        sender = f"{sender_obj.get('name', '')} <{sender_obj.get('address', '')}>".strip()
        to_list = [
            f"{(r.get('emailAddress') or {}).get('name', '')} <{(r.get('emailAddress') or {}).get('address', '')}>".strip()
            for r in (msg.get("toRecipients") or [])
        ]
        cc_list = [
            f"{(r.get('emailAddress') or {}).get('name', '')} <{(r.get('emailAddress') or {}).get('address', '')}>".strip()
            for r in (msg.get("ccRecipients") or [])
        ]
        body_obj = msg.get("body") or {}
        raw_content = body_obj.get("content") or msg.get("bodyPreview") or ""
        is_html = (body_obj.get("contentType") or "").lower() == "html"
        body_text = _html_to_text(raw_content) if is_html else raw_content

        attachments: list[AttachmentIn] = []
        if with_attachments and msg.get("hasAttachments"):
            try:
                att_payload = await self._get(f"/users/{self.mailbox}/messages/{msg['id']}/attachments")
                for a in att_payload.get("value", []):
                    if a.get("@odata.type") != "#microsoft.graph.fileAttachment":
                        continue
                    attachments.append(
                        AttachmentIn(
                            filename=a.get("name") or "ek",
                            content_type=a.get("contentType") or "application/octet-stream",
                            content_base64=a.get("contentBytes"),
                            is_inline=bool(a.get("isInline", False)),
                            byte_size=int(a.get("size", 0)),
                        )
                    )
            except Exception as exc:  # noqa: BLE001
                logger.warning("Graph ek indirme hatasi (msg=%s): %s", msg.get("id"), exc)

        sent_at = msg.get("sentDateTime") or msg.get("receivedDateTime") or datetime.now(timezone.utc).isoformat()
        return EmailIngestRequest(
            internet_message_id=msg.get("internetMessageId") or msg.get("id"),
            conversation_id=msg.get("conversationId"),
            folder=folder,
            sender=sender,
            to_recipients=to_list,
            cc_recipients=cc_list,
            subject=msg.get("subject") or "(Konusuz)",
            body_text=body_text,
            body_html=raw_content if is_html else None,
            sent_at=sent_at,
            web_link=msg.get("webLink"),
            attachments=attachments,
        )

    async def aclose(self) -> None:
        await self._http.aclose()
