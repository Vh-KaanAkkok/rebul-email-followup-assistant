"""Tüm `/api/v1/*` alt router'larını tek çatıda birleştirir."""
from fastapi import APIRouter

from src.api.routers import (
    auth,
    briefings,
    cases,
    chat,
    dashboard,
    demo,
    drafts,
    health,
    ingest,
    notes,
    profile,
)

api_router = APIRouter(prefix="/api/v1")

api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(profile.router)
api_router.include_router(dashboard.router)
api_router.include_router(cases.router)
api_router.include_router(notes.router)
api_router.include_router(drafts.router)
api_router.include_router(briefings.router)
api_router.include_router(chat.router)
api_router.include_router(ingest.router)
api_router.include_router(demo.router)
