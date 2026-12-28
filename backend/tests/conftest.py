"""Test fikstürleri — her test için izole bellek-içi SQLite + deterministik LLM."""
from __future__ import annotations

import asyncio
import pytest
from fastapi.testclient import TestClient

from src.ai.provider import reset_llm_provider
from src.core.config import settings
from src.core.security import create_access_token, hash_password
from src.db.connection import DBConnection, set_db
from src.repositories import Repository
from src.main import app


@pytest.fixture()
def test_repo(tmp_path, monkeypatch) -> Repository:
    monkeypatch.setattr(settings, "LLM_PROVIDER", "heuristic")
    monkeypatch.setattr(settings, "SEED_DEMO_DATA", False)
    monkeypatch.setattr(settings, "ATTACHMENT_STORE_PATH", str(tmp_path / "att"))
    reset_llm_provider()
    db = DBConnection("sqlite:///:memory:")
    set_db(db)
    return Repository(db)


@pytest.fixture()
def yasemin_user(test_repo: Repository) -> dict:
    user = test_repo.upsert_user(
        user_id="usr_yasemin",
        email="yasemin@rebul.com",
        full_name="Yasemin Sağır",
        role_profile="SALES",
        password_hash=hash_password("rebul2027"),
    )
    test_repo.update_profile(
        user["id"],
        {"vip_accounts": ["Zara", "Marks & Spencer"]},
    )
    return user


@pytest.fixture()
def api_client(test_repo: Repository, yasemin_user: dict) -> tuple[TestClient, dict[str, str]]:
    token = create_access_token(yasemin_user["id"], yasemin_user["email"], yasemin_user["role_profile"])
    client = TestClient(app)
    return client, {"Authorization": f"Bearer {token}"}


def run(coro):
    return asyncio.run(coro)
