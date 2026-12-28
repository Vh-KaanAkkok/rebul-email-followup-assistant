# Rebul Satış Odaklı E-posta Takip Asistanı — PoC

Rebul satış, ÜR-GE, planlama ve satın alma ekipleri için geliştirilen; **İş Vakası (`Case`) + Aksiyon Maddesi (`Action Item`) + Deterministik Üç Aşamalı SLA & Sessizlik Motoru + Kişisel Muhatap Notları + İnsan Onaylı (HITL) Taslaklar + Mobil Uyumlu Web Arayüzü** içeren PoC uygulaması.

- Domain Sözlüğü: [GLOSSARY.md](./GLOSSARY.md)
- Mimari Karar Kayıtları: [docs/adr/](./docs/adr/)

## Hızlı Başlangıç (Azure GPT-5.4 `.env` ile)

1. `.env.example` dosyasını `.env` olarak kopyalayın ve Azure OpenAI GPT-5.4 bilgilerinizi girin:
   ```env
   LLM_PROVIDER=azure
   AZURE_OPENAI_API_KEY=...
   AZURE_OPENAI_ENDPOINT=https://...
   AZURE_OPENAI_API_VERSION=2024-12-01-preview
   AZURE_OPENAI_CHAT_DEPLOYMENT=gpt-5.4
   ```
2. **Docker Compose (PostgreSQL 16 + pgvector + Redis + Celery + PaddleOCR):**
   ```powershell
   docker compose up --build -d
   ```
   - Web Arayüzü (Mobil Uyumlu): <http://localhost:8000/ui/>
   - Swagger / OpenAPI: <http://localhost:8000/docs>

3. **Yerel Hızlı Çalıştırma (SQLite + FastAPI):**
   ```powershell
   cd backend
   uvicorn src.main:app --reload --port 8000
   ```

## Demo Hesapları (`SEED_DEMO_DATA=true`)

| Profil | Rol | E-posta | Şifre |
|---|---|---|---|
| Yasemin Sağır | Satış (Profil A) | `yasemin@rebul.com` | `rebul2027` |
| Selin Demir | ÜR-GE (Profil B) | `selin.arge@rebul.com` | `rebul2027` |
| Murat Kaya | Satın Alma (Profil C) | `murat.sourcing@rebul.com` | `rebul2027` |

## 6 Aylık Gerçek Outlook Arşivi İçe Aktarımı

Rebul IT'den gelecek dışa aktarım (`.eml` / `.mbox` / `.json`) tek komutla yüklenir:
```powershell
python backend/scripts/import_archive.py --path C:\path\to\yasemin_export --email yasemin@rebul.com --name "Yasemin Sağır"
```

## Testler

```powershell
cd backend
pytest -v
```
