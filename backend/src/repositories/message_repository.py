"""E-posta ve Ek Dosya veri erişim katmanı (`MessageDTO`, `AttachmentDTO`)."""
from __future__ import annotations

from typing import Any

from src.core.time_utils import normalize_iso_timestamp
from src.db.connection import dumps
from src.db.models.message import attachment_row_to_dto, message_row_to_dto
from src.dto.message import AttachmentDTO, MessageDTO
from src.repositories.base import BaseRepository, new_id, now_iso


class MessageRepository(BaseRepository):
    def get_by_internet_id(self, user_id: str, internet_message_id: str) -> MessageDTO | None:
        row = self.db.fetchone(
            "SELECT * FROM messages WHERE user_id = ? AND internet_message_id = ?",
            (user_id, internet_message_id),
        )
        return message_row_to_dto(row) if row else None

    def get(self, user_id: str, message_id: str) -> MessageDTO | None:
        row = self.db.fetchone("SELECT * FROM messages WHERE user_id = ? AND id = ?", (user_id, message_id))
        if not row:
            return None
        return message_row_to_dto(row, attachments=self.list_attachments(user_id, message_id))

    def insert(self, data: dict[str, Any]) -> MessageDTO:
        msg_id = data.get("id") or new_id("msg")
        self.db.execute(
            """
            INSERT INTO messages (
                id, user_id, internet_message_id, conversation_id, in_reply_to, folder,
                direction, recipient_role, sender, sender_email, to_recipients_json, cc_recipients_json,
                subject, body_clean, body_raw, body_html, signature_text, sent_at, web_link,
                counterparty_type, account_key, is_ooo, is_newsletter, external_links_json,
                manual_check_warning, created_at
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """,
            (
                msg_id,
                data["user_id"],
                data["internet_message_id"],
                data.get("conversation_id"),
                data.get("in_reply_to"),
                data.get("folder", "Inbox"),
                data["direction"],
                data.get("recipient_role", "TO"),
                data["sender"],
                data["sender_email"],
                dumps(data.get("to_recipients", [])),
                dumps(data.get("cc_recipients", [])),
                data["subject"],
                data["body_clean"],
                data["body_raw"],
                data.get("body_html"),
                data.get("signature_text"),
                data["sent_at"],
                data.get("web_link"),
                data.get("counterparty_type", "INTERNAL"),
                data.get("account_key", ""),
                1 if data.get("is_ooo") else 0,
                1 if data.get("is_newsletter") else 0,
                dumps(data.get("external_links", [])),
                data.get("manual_check_warning"),
                now_iso(),
            ),
        )
        return self.get(data["user_id"], msg_id)  # type: ignore[return-value]

    def update_warning(self, message_id: str, warning_text: str) -> None:
        self.db.execute("UPDATE messages SET manual_check_warning = ? WHERE id = ?", (warning_text, message_id))

    def list(self, user_id: str, *, as_of: str | None = None, limit: int = 500) -> list[MessageDTO]:
        if as_of:
            rows = self.db.fetchall(
                "SELECT * FROM messages WHERE user_id = ? AND sent_at <= ? ORDER BY sent_at ASC LIMIT ?",
                (user_id, normalize_iso_timestamp(as_of), limit),
            )
        else:
            rows = self.db.fetchall(
                "SELECT * FROM messages WHERE user_id = ? ORDER BY sent_at DESC LIMIT ?",
                (user_id, limit),
            )
        return [message_row_to_dto(r) for r in rows]

    def find_attachment_by_hash(self, user_id: str, sha256_hash: str) -> AttachmentDTO | None:
        row = self.db.fetchone(
            "SELECT * FROM attachments WHERE user_id = ? AND sha256_hash = ? AND status = 'PROCESSED' LIMIT 1",
            (user_id, sha256_hash),
        )
        return attachment_row_to_dto(row) if row else None

    def insert_attachment(self, data: dict[str, Any]) -> AttachmentDTO:
        att_id = data.get("id") or new_id("att")
        self.db.execute(
            """
            INSERT INTO attachments (
                id, user_id, message_id, file_name, file_type, mime_type, storage_path,
                sha256_hash, byte_size, status, ocr_used, ocr_confidence, extracted_text,
                metadata_json, created_at
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """,
            (
                att_id,
                data["user_id"],
                data["message_id"],
                data["file_name"],
                data.get("file_type", "unknown"),
                data.get("mime_type"),
                data.get("storage_path"),
                data["sha256_hash"],
                int(data.get("byte_size", 0)),
                data.get("status", "PROCESSED"),
                1 if data.get("ocr_used") else 0,
                data.get("ocr_confidence"),
                data.get("extracted_text"),
                dumps(data.get("metadata", {})),
                now_iso(),
            ),
        )
        row = self.db.fetchone("SELECT * FROM attachments WHERE id = ?", (att_id,))
        return attachment_row_to_dto(row)  # type: ignore[arg-type]

    def list_attachments(self, user_id: str, message_id: str) -> list[AttachmentDTO]:
        rows = self.db.fetchall(
            "SELECT * FROM attachments WHERE user_id = ? AND message_id = ? ORDER BY created_at ASC",
            (user_id, message_id),
        )
        return [attachment_row_to_dto(r) for r in rows]
