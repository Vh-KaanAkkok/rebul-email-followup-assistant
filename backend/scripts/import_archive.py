"""Çevrimdışı Outlook dışa aktarım (.eml/.mbox/.json) CLI içe aktarım scripti."""
from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.core.security import hash_password
from src.db.connection import get_db
from src.repositories.user_repository import UserRepository
from src.integrations.archive_importer import load_archive_path
from src.services.ingestion_service import IngestionService
from src.services.onboarding_service import OnboardingService


async def main() -> None:
    parser = argparse.ArgumentParser(description="Rebul 6 aylık e-posta arşivini içe aktarır.")
    parser.add_argument("--path", required=True, help=".eml, .mbox, .json dosyası veya klasör yolu")
    parser.add_argument("--email", required=True, help="Kullanıcı e-posta adresi (örn. test@example.com)")
    parser.add_argument("--name", default="Pilot Kullanıcı")
    parser.add_argument("--role", default="SALES")
    parser.add_argument("--password", default="123456")
    args = parser.parse_args()

    db = get_db()
    users = UserRepository(db)
    user = users.get_user_by_email(args.email)
    if not user:
        uid = "usr_" + args.email.split("@")[0].replace(".", "_")
        user = users.upsert_user(
            user_id=uid,
            email=args.email,
            full_name=args.name,
            role_profile=args.role,
            password_hash=hash_password(args.password),
        )

    mails = load_archive_path(args.path)
    svc = IngestionService(db)
    processed = 0
    for m in mails:
        res = await svc.ingest_email(user["id"], m)
        if res.get("status") == "processed":
            processed += 1

    onb = OnboardingService(db).run_onboarding(user["id"])
    print(f"Tamamlandı: {len(mails)} mail okundu, {processed} işlendi. Onboarding özeti: {onb}")


if __name__ == "__main__":
    asyncio.run(main())
