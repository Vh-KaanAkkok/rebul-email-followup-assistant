"""E-posta alımı, salt okunur Outlook Graph taraması ve Cold-Start Onboarding uç noktaları."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query

from src.api.deps import get_current_user, get_db_connection
from src.core.config import settings
from src.core.exceptions import ConfigurationError, IntegrationError
from src.db.connection import DBConnection
from src.integrations.graph_client import GraphReadOnlyClient
from src.schemas.ingest import (
    BatchIngestRequest,
    EmailIngestRequest,
    GraphSyncResponse,
    IngestBatchResponse,
    IngestSingleResponse,
    OnboardingResponse,
)
from src.services.ingestion_service import IngestionService
from src.services.onboarding_service import OnboardingService
from src.services.sla_engine import SLAEngine

router = APIRouter(tags=["ingest-and-onboarding"])


@router.post("/ingest/email", response_model=IngestSingleResponse)
async def ingest_single(
    req: EmailIngestRequest,
    user: dict[str, Any] = Depends(get_current_user),
    db: DBConnection = Depends(get_db_connection),
) -> dict[str, Any]:
    return await IngestionService(db).ingest_email(user["id"], req)


@router.post("/ingest/batch", response_model=IngestBatchResponse)
async def ingest_batch(
    req: BatchIngestRequest,
    user: dict[str, Any] = Depends(get_current_user),
    db: DBConnection = Depends(get_db_connection),
) -> dict[str, Any]:
    svc = IngestionService(db)
    results = [await svc.ingest_email(user["id"], mail) for mail in sorted(req.emails, key=lambda m: m.sent_at)]
    sla = SLAEngine(db).evaluate_user(user["id"], as_of=req.run_sla_as_of) if req.run_sla_as_of else None
    return {"ingested": len(results), "results": results, "sla": sla}


@router.post("/ingest/graph-sync", response_model=GraphSyncResponse)
async def ingest_graph_sync(
    user: dict[str, Any] = Depends(get_current_user),
    db: DBConnection = Depends(get_db_connection),
) -> dict[str, Any]:
    client = GraphReadOnlyClient()
    if not client.is_configured():
        raise ConfigurationError("Microsoft Graph ayarları (.env) tanımlı değil.")
    try:
        mails = await client.fetch_folders(max_per_folder=settings.GRAPH_MAX_PER_POLL, with_attachments=True)
    except Exception as exc:
        raise IntegrationError(f"Microsoft Graph erişimi başarısız: {exc}") from exc
    finally:
        await client.aclose()
    svc = IngestionService(db)
    results = [await svc.ingest_email(user["id"], m) for m in mails]
    return {"fetched": len(mails), "results": results}


@router.post("/onboarding/run", response_model=OnboardingResponse)
def run_onboarding(
    as_of: str | None = Query(default=None),
    user: dict[str, Any] = Depends(get_current_user),
    db: DBConnection = Depends(get_db_connection),
) -> dict[str, Any]:
    return OnboardingService(db).run_onboarding(user["id"], as_of=as_of)
