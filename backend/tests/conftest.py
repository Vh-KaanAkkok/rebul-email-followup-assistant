"""Test fikstürleri — her test için izole bellek-içi SQLite + deterministik LLM."""
from __future__ import annotations

import asyncio
from types import SimpleNamespace
import pytest
from fastapi.testclient import TestClient

from src.ai.provider import reset_llm_provider
from src.core.config import settings
from src.core.security import create_access_token, hash_password
from src.db.connection import DBConnection, set_db
from src.repositories.action_repository import ActionRepository
from src.repositories.alert_repository import AlertRepository
from src.repositories.briefing_repository import BriefingRepository
from src.repositories.case_repository import CaseRepository
from src.repositories.chat_repository import ChatRepository
from src.repositories.draft_repository import DraftRepository
from src.repositories.message_repository import MessageRepository
from src.repositories.note_repository import NoteRepository
from src.repositories.user_repository import UserRepository
from src.main import app


@pytest.fixture()
def test_repo(tmp_path, monkeypatch) -> SimpleNamespace:
    monkeypatch.setattr(settings, "LLM_PROVIDER", "heuristic")
    monkeypatch.setattr(settings, "SEED_DEMO_DATA", False)
    monkeypatch.setattr(settings, "ATTACHMENT_STORE_PATH", str(tmp_path / "att"))
    reset_llm_provider()
    db = DBConnection("sqlite:///:memory:")
    set_db(db)
    return SimpleNamespace(
        db=db,
        users=UserRepository(db),
        messages=MessageRepository(db),
        cases=CaseRepository(db),
        actions=ActionRepository(db),
        notes=NoteRepository(db),
        alerts=AlertRepository(db),
        drafts=DraftRepository(db),
        briefings=BriefingRepository(db),
        chat=ChatRepository(db),
    )


@pytest.fixture()
def yasemin_user(test_repo: SimpleNamespace) -> dict:
    user = test_repo.users.upsert_user(
        user_id="usr_yasemin",
        email="yasemin@rebul.com",
        full_name="Yasemin Sağır",
        role_profile="SALES",
        password_hash=hash_password("rebul2027"),
    )
    test_repo.users.update_profile(
        user["id"],
        {"vip_accounts": ["Zara", "Marks & Spencer"]},
    )
    return user


@pytest.fixture()
def api_client(test_repo: SimpleNamespace, yasemin_user: dict) -> tuple[TestClient, dict[str, str]]:
    token = create_access_token(yasemin_user["id"], yasemin_user["email"], yasemin_user["role_profile"])
    client = TestClient(app)
    return client, {"Authorization": f"Bearer {token}"}


def run(coro):
    return asyncio.run(coro)
