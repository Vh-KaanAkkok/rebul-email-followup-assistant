---
status: accepted
---

# Clean Rebul Domain Model on Reused Trupt Infrastructure

We are building `mail_satis_takip_poc` with a clean Rebul-specific domain model (`Case`, `ActionItem`, `CounterpartyNote`, `Briefing`, `Alert`, `Draft`) while directly reusing proven infrastructure patterns from `Trupt_kopya` (Azure OpenAI provider with retry/rate-limit budgets, Microsoft Graph `Mail.Read` client, PDF/Office + PaddleOCR attachment extraction, Turkish text folding, quoted-thread/signature zone stripping, KVKK PII log redaction, and Docker Compose with PostgreSQL 16 + pgvector + Celery/Redis).

## Considered Options

- **Fork and mutate `Trupt_kopya` in place**: Rejected because `Trupt_kopya` is tightly coupled to single-message insurance underwriting (`submissions`, VKN exact matching, ARU/KARU, NACE activity codes) and lacks `Sent Items`, cross-thread `Case` aggregation, and time-driven silence tracking.
- **Pure greenfield without Trupt modules**: Rejected because `Trupt_kopya` already solves hard Turkish email edge cases (PaddleOCR fallback, `İ`/`ı` folding parity, signature/quote stripping, Azure 429 retry budgets, PII redaction) that would be risky to rewrite within the 06 Jan 2027 PoC deadline.

## Consequences

- Scanned PDF and image OCR (`UC-08`) is included in the PoC at low risk via Trupt's lazy-loaded PaddleOCR module (`OCR_ENABLED` toggleable).
- All tables enforce strict `user_id` scoping from day one so multi-user rollout requires no schema migration.
