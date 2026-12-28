"""UC-01, UC-02, UC-03, UC-04, UC-28 testleri — İzolasyon, Genellik, Replay ve API."""
from __future__ import annotations

from src.core.logging import redact
from src.core.security import create_access_token, hash_password
from src.schemas.ingest import EmailIngestRequest
from src.services.demo_seed import seed_demo_data
from src.services.ingestion_service import IngestionService
from src.services.onboarding_service import OnboardingService
from tests.conftest import run


def test_uc01_uc02_onboarding_and_customization(test_repo, yasemin_user):
    ing = IngestionService(test_repo.db)
    uid = yasemin_user["id"]

    # Sent Items + Inbox yükle
    run(ing.ingest_email(uid, EmailIngestRequest(
        internet_message_id="onb-1",
        folder="SentItems",
        sender="yasemin@rebul.com",
        to_recipients=["claire@sephora.com"],
        subject="Sephora PO-1111",
        body_text="Hello Claire, thank you for your inquiry. We will send the sample details by tomorrow.\n\nBest regards,\nYasemin",
        sent_at="2026-12-10T10:00:00+00:00",
    )))
    run(ing.ingest_email(uid, EmailIngestRequest(
        internet_message_id="onb-2",
        folder="Inbox",
        sender="claire@sephora.com",
        to_recipients=["yasemin@rebul.com"],
        subject="Sephora PO-1112",
        body_text="Could you please share the delivery update for PO-1112?",
        sent_at="2026-12-12T10:00:00+00:00",
    )))

    summary = OnboardingService(test_repo.db).run_onboarding(uid, as_of="2026-12-26T10:00:00+00:00")
    assert summary["scanned_messages"] == 2
    assert summary["tone_samples_extracted"]["en_customer"] >= 1
    assert summary["forgotten_aging_count"] >= 1

    # UC-02: VIP listesine Sephora eklenince öncelik yükselmeli
    test_repo.users.update_profile(uid, {"vip_accounts": ["Zara", "Sephora"]})
    r_after = run(ing.ingest_email(uid, EmailIngestRequest(
        internet_message_id="onb-3",
        sender="claire@sephora.com",
        to_recipients=["yasemin@rebul.com"],
        subject="Sephora PO-1113 New Order",
        body_text="Please review PO-1113.",
        sent_at="2026-12-26T11:00:00+00:00",
    )))
    assert len(r_after["alert_ids"]) == 1


def test_uc03_uc04_multi_role_isolation_exclude_filters_and_kvkk(test_repo, api_client):
    client, _ = api_client
    run(seed_demo_data(test_repo.db))

    # Yasemin (Satış) ve Selin (ÜR-GE) ayrı tokenlarla
    u_yas = test_repo.users.get_user_by_email("yasemin@rebul.com")
    u_sel = test_repo.users.get_user_by_email("selin.arge@rebul.com")
    u_mur = test_repo.users.get_user_by_email("murat.sourcing@rebul.com")

    h_yas = {"Authorization": f"Bearer {create_access_token(u_yas['id'], u_yas['email'], u_yas['role_profile'])}"}
    h_sel = {"Authorization": f"Bearer {create_access_token(u_sel['id'], u_sel['email'], u_sel['role_profile'])}"}
    h_mur = {"Authorization": f"Bearer {create_access_token(u_mur['id'], u_mur['email'], u_mur['role_profile'])}"}

    # UC-03: ÜR-GE ve Satın Alma kod değişmeden kendi işlerini takip edebilmeli
    sel_cases = client.get("/api/v1/cases", headers=h_sel).json()["cases"]
    mur_cases = client.get("/api/v1/cases", headers=h_mur).json()["cases"]
    yas_cases = client.get("/api/v1/cases", headers=h_yas).json()["cases"]
    assert len(sel_cases) >= 2
    assert len(mur_cases) >= 1
    assert len(yas_cases) >= 4

    # UC-04: Mutlak kullanıcı izolasyonu — Selin, Yasemin'in hiçbir vakasını/mesajını görememeli
    yas_case_id = yas_cases[0]["id"]
    assert client.get(f"/api/v1/cases/{yas_case_id}", headers=h_sel).status_code == 404
    assert set(c["id"] for c in sel_cases).isdisjoint(set(c["id"] for c in yas_cases))

    # UC-04: Hariç tutulan klasör ("İK") asla içe aktarılmamalı
    resp_excl = client.post(
        "/api/v1/ingest/email",
        headers=h_yas,
        json={
            "internet_message_id": "hr-secret-1",
            "folder": "İK",
            "sender": "ik@rebul.com",
            "to_recipients": ["yasemin@rebul.com"],
            "subject": "Maaş bordrosu gizli",
            "body_text": "Kişisel bordro bilgisi.",
            "sent_at": "2026-12-26T10:00:00+00:00",
        },
    )
    assert resp_excl.status_code == 200
    assert resp_excl.json()["status"] == "excluded"

    # KVKK PII log maskeleme kontrolü
    masked = redact("VKN 1234567890 mail yasemin@rebul.com IBAN TR123456789012345678901234")
    assert "1234567890" not in masked
    assert "yasemin@rebul.com" not in masked
    assert "y***@rebul.com" in masked


def test_uc28_leak_free_replay_and_live_injection(test_repo, api_client):
    client, headers = api_client
    run(seed_demo_data(test_repo.db))

    # 14 Ekim Replay Kontrol Noktası: Aralık maillerinden SIFIR sızıntı olmalı!
    rep = client.post(
        "/api/v1/demo/replay",
        headers=headers,
        json={"checkpoint_id": "cp_oct_escalation", "period": "MORNING"},
    )
    assert rep.status_code == 200
    data = rep.json()
    assert data["future_leakage_guaranteed_zero"] is True
    # 14 Ekim itibarıyla Aralık'taki PO-4012 veya Sephora PO-7720 görünmemeli!
    all_codes = {code for c in data["cases"] for code in c["extracted_codes"]}
    assert "PO-4012" not in all_codes
    assert "PO-7720" not in all_codes
    assert "PO-3950" in all_codes

    # Canlı mail enjeksiyonu: Fabrika arızası mevcut Zara PO-4012 vakasına bağlanıp taslak önermeli
    inj = client.post(
        "/api/v1/demo/live-inject",
        headers=headers,
        json={"preset": "factory_delay", "as_of": "2026-12-26T14:00:00+00:00"},
    )
    assert inj.status_code == 200
    inj_data = inj.json()
    assert inj_data["ingestion"]["status"] == "processed"
    assert len(inj_data["ingestion"]["alert_ids"]) >= 1
    assert inj_data["suggested_draft"] is not None
    assert inj_data["suggested_draft"]["status"] == "PENDING"
