"""Modüler router'lar, yanıt şemaları (`src/schemas`) ve merkezi hata yakalama (`core/exceptions`) testleri."""
from __future__ import annotations

from src.services.demo_seed import seed_demo_data
from tests.conftest import run


def test_centralized_exception_responses(api_client):
    client, headers = api_client

    # 401 — UnauthorizedError
    r401 = client.get("/api/v1/cases")
    assert r401.status_code == 401
    body401 = r401.json()
    assert body401["detail"]
    assert body401["error"]["code"] == "unauthorized"
    assert body401["error"]["request_id"]

    # 404 — NotFoundError
    r404 = client.get("/api/v1/cases/case_does_not_exist", headers=headers)
    assert r404.status_code == 404
    body404 = r404.json()
    assert body404["error"]["code"] == "not_found"
    assert body404["error"]["context"]["case_id"] == "case_does_not_exist"

    # 400 — ConfigurationError (Graph ayarları boşken)
    r400 = client.post("/api/v1/ingest/graph-sync", headers=headers)
    assert r400.status_code == 400
    assert r400.json()["error"]["code"] == "configuration_error"


def test_typed_router_response_models_and_openapi(test_repo, api_client):
    client, headers = api_client
    run(seed_demo_data(test_repo.db))

    assert client.get("/api/v1/health").status_code == 200
    assert client.get("/api/v1/auth/me", headers=headers).status_code == 200
    assert client.get("/api/v1/auth/demo-profiles").status_code == 200
    assert client.get("/api/v1/profile", headers=headers).status_code == 200

    dash = client.get("/api/v1/dashboard?as_of=2026-12-26T12:00:00%2B00:00", headers=headers)
    assert dash.status_code == 200
    cid = dash.json()["cases"][0]["id"]

    assert client.get(f"/api/v1/cases/{cid}", headers=headers).status_code == 200
    assert client.get("/api/v1/notes", headers=headers).status_code == 200
    assert client.post("/api/v1/drafts/generate", headers=headers, json={"case_id": cid}).status_code == 200
    assert client.post("/api/v1/briefings/generate", headers=headers, json={"period": "MORNING"}).status_code == 200
    assert client.post("/api/v1/sla/run", headers=headers).status_code == 200
    assert client.get("/api/v1/chat/history", headers=headers).status_code == 200

    # OpenAPI şeması hatasız derlenmeli ve tüm router response modellerini içermeli
    openapi = client.get("/openapi.json")
    assert openapi.status_code == 200
    schemas = openapi.json()["components"]["schemas"]
    for expected in ("HealthResponse", "DashboardResponse", "CaseDetailResponse", "DraftGenerateResponse", "ReplayResponse"):
        assert expected in schemas

    # Repository katmanının tipli DTO döndürdüğünü doğrula
    from src.dto import ActionItemDTO, CaseDTO, MessageDTO, UserDTO

    u = test_repo.users.get_user_by_email("yasemin@rebul.com")
    assert isinstance(u, UserDTO)
    cases = test_repo.cases.list(u.id)
    assert cases and isinstance(cases[0], CaseDTO)
    msgs = test_repo.messages.list(u.id)
    assert msgs and isinstance(msgs[0], MessageDTO)
    acts = test_repo.actions.list(u.id)
    assert acts and isinstance(acts[0], ActionItemDTO)
