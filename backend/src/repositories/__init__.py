"""Modüler Repository paketi ve birleşik `Repository` cephesi (Facade).

Her varlık kendi odaklanmış repository sınıfına sahiptir (`UserRepository`,
`MessageRepository`, `CaseRepository`, `ActionRepository`, `NoteRepository`,
`AlertRepository`, `DraftRepository`, `BriefingRepository`, `ChatRepository`)
ve tüm metotlar tipli `src/dto/` nesneleri döndürür.
"""
from __future__ import annotations

from typing import Any

from src.db.connection import DBConnection, get_db
from src.dto import (
    ActionItemDTO,
    AlertDTO,
    AttachmentDTO,
    BriefingDTO,
    CaseDTO,
    ChatMessageDTO,
    CounterpartyNoteDTO,
    DraftDTO,
    FeedbackEventDTO,
    MessageDTO,
    UserDTO,
    UserProfileDTO,
)
from src.repositories.action_repository import ActionRepository
from src.repositories.alert_repository import AlertRepository
from src.repositories.briefing_repository import BriefingRepository
from src.repositories.case_repository import CaseRepository
from src.repositories.chat_repository import ChatRepository
from src.repositories.draft_repository import DraftRepository
from src.repositories.message_repository import MessageRepository
from src.repositories.note_repository import NoteRepository
from src.repositories.user_repository import UserRepository


class Repository:
    """Tüm alan repository'lerini tek DB bağlantısı üzerinde birleştiren cephe."""

    def __init__(self, db: DBConnection | None = None) -> None:
        self.db = db or get_db()
        self.users = UserRepository(self.db)
        self.messages = MessageRepository(self.db)
        self.cases = CaseRepository(self.db)
        self.actions = ActionRepository(self.db)
        self.notes = NoteRepository(self.db)
        self.alerts = AlertRepository(self.db)
        self.drafts = DraftRepository(self.db)
        self.briefings = BriefingRepository(self.db)
        self.chat = ChatRepository(self.db)

    # Users & Profiles
    def upsert_user(self, **kw: Any) -> UserDTO: return self.users.upsert_user(**kw)
    def get_user_by_email(self, email: str) -> UserDTO | None: return self.users.get_user_by_email(email)
    def get_user_by_id(self, user_id: str) -> UserDTO | None: return self.users.get_user_by_id(user_id)
    def list_users(self) -> list[UserDTO]: return self.users.list_users()
    def ensure_profile(self, **kw: Any) -> UserProfileDTO: return self.users.ensure_profile(**kw)
    def get_profile(self, user_id: str) -> UserProfileDTO: return self.users.get_profile(user_id)
    def update_profile(self, user_id: str, patch: dict[str, Any]) -> UserProfileDTO: return self.users.update_profile(user_id, patch)

    # Messages & Attachments
    def get_message_by_internet_id(self, user_id: str, internet_message_id: str) -> MessageDTO | None: return self.messages.get_by_internet_id(user_id, internet_message_id)
    def get_message(self, user_id: str, message_id: str) -> MessageDTO | None: return self.messages.get(user_id, message_id)
    def insert_message(self, data: dict[str, Any]) -> MessageDTO: return self.messages.insert(data)
    def list_messages(self, user_id: str, *, as_of: str | None = None, limit: int = 500) -> list[MessageDTO]: return self.messages.list(user_id, as_of=as_of, limit=limit)
    def find_attachment_by_hash(self, user_id: str, sha256_hash: str) -> AttachmentDTO | None: return self.messages.find_attachment_by_hash(user_id, sha256_hash)
    def insert_attachment(self, data: dict[str, Any]) -> AttachmentDTO: return self.messages.insert_attachment(data)
    def list_attachments_for_message(self, user_id: str, message_id: str) -> list[AttachmentDTO]: return self.messages.list_attachments(user_id, message_id)

    # Cases
    def create_case(self, data: dict[str, Any]) -> CaseDTO: return self.cases.create(data)
    def update_case(self, user_id: str, case_id: str, patch: dict[str, Any]) -> CaseDTO | None: return self.cases.update(user_id, case_id, patch)
    def get_case(self, user_id: str, case_id: str) -> CaseDTO | None: return self.cases.get(user_id, case_id)
    def list_cases(self, user_id: str, *, status: str | None = None, as_of: str | None = None) -> list[CaseDTO]: return self.cases.list(user_id, status=status, as_of=as_of)
    def link_case_message(self, *, user_id: str, case_id: str, message_id: str, link_reason: str) -> None: self.cases.link_message(user_id=user_id, case_id=case_id, message_id=message_id, link_reason=link_reason)
    def list_case_messages(self, user_id: str, case_id: str, *, as_of: str | None = None) -> list[MessageDTO]: return self.cases.list_messages(user_id, case_id, as_of=as_of)
    def find_cases_by_conversation(self, user_id: str, conversation_id: str) -> list[CaseDTO]: return self.cases.find_by_conversation(user_id, conversation_id)

    # Action Items
    def create_action_item(self, data: dict[str, Any]) -> ActionItemDTO: return self.actions.create(data)
    def get_action_item(self, user_id: str, action_id: str) -> ActionItemDTO | None: return self.actions.get(user_id, action_id)
    def update_action_item(self, user_id: str, action_id: str, patch: dict[str, Any]) -> ActionItemDTO | None: return self.actions.update(user_id, action_id, patch)
    def list_action_items(self, user_id: str, *, case_id: str | None = None, states: list[str] | None = None, as_of: str | None = None) -> list[ActionItemDTO]: return self.actions.list(user_id, case_id=case_id, states=states, as_of=as_of)

    # Notes & Feedback
    def create_counterparty_note(self, data: dict[str, Any]) -> CounterpartyNoteDTO: return self.notes.create_note(data)
    def list_counterparty_notes(self, user_id: str, *, account_key: str | None = None, include_dismissed: bool = False, as_of: str | None = None) -> list[CounterpartyNoteDTO]: return self.notes.list_notes(user_id, account_key=account_key, include_dismissed=include_dismissed, as_of=as_of)
    def update_counterparty_note(self, user_id: str, note_id: str, patch: dict[str, Any]) -> CounterpartyNoteDTO | None: return self.notes.update_note(user_id, note_id, patch)
    def add_feedback(self, data: dict[str, Any]) -> FeedbackEventDTO: return self.notes.add_feedback(data)

    # Alerts
    def create_alert(self, data: dict[str, Any]) -> AlertDTO: return self.alerts.create(data)
    def list_alerts(self, user_id: str, *, status: str | None = "ACTIVE", as_of: str | None = None) -> list[AlertDTO]: return self.alerts.list(user_id, status=status, as_of=as_of)
    def resolve_alerts_for_action(self, user_id: str, action_item_id: str, status: str = "RESOLVED") -> None: self.alerts.resolve_for_action(user_id, action_item_id, status=status)
    def resolve_alerts_for_case(self, user_id: str, case_id: str, status: str = "RESOLVED") -> None: self.alerts.resolve_for_case(user_id, case_id, status=status)
    def dismiss_alert(self, user_id: str, alert_id: str) -> AlertDTO | None: return self.alerts.dismiss(user_id, alert_id)

    # Drafts
    def create_draft(self, data: dict[str, Any]) -> DraftDTO: return self.drafts.create(data)
    def get_draft(self, user_id: str, draft_id: str) -> DraftDTO | None: return self.drafts.get(user_id, draft_id)
    def list_drafts(self, user_id: str, *, case_id: str | None = None) -> list[DraftDTO]: return self.drafts.list(user_id, case_id=case_id)
    def update_draft(self, user_id: str, draft_id: str, patch: dict[str, Any]) -> DraftDTO | None: return self.drafts.update(user_id, draft_id, patch)

    # Briefings & Chat
    def save_briefing(self, *, user_id: str, period: str, as_of: str, content: dict[str, Any]) -> BriefingDTO: return self.briefings.save(user_id=user_id, period=period, as_of=as_of, content=content)
    def list_briefings(self, user_id: str, *, limit: int = 10) -> list[BriefingDTO]: return self.briefings.list(user_id, limit=limit)
    def add_chat_message(self, **kw: Any) -> ChatMessageDTO: return self.chat.add(**kw)
    def list_chat_messages(self, user_id: str, *, limit: int = 30) -> list[ChatMessageDTO]: return self.chat.list(user_id, limit=limit)


__all__ = [
    "ActionRepository",
    "AlertRepository",
    "BriefingRepository",
    "CaseRepository",
    "ChatRepository",
    "DraftRepository",
    "MessageRepository",
    "NoteRepository",
    "Repository",
    "UserRepository",
]
