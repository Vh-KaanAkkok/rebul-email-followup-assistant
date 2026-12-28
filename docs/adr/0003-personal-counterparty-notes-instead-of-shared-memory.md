---
status: accepted
---

# Personal Counterparty Notes and Past-Correspondence Lookup Instead of Shared Org Memory

For the PoC, learning from past customer and internal interactions is strictly user-scoped (`user_id` isolated) and follows the lightweight lookup-and-note pattern proven in `pazarlama_poc`: past correspondence is indexed per user, distilled into source-linked personal `CounterpartyNote` records (`SENSITIVITY`, `POSITIVE_APPROACH`, `KEY_FACT`), and queried alongside recent past exchanges when generating drafts or alerts. We explicitly omit a shared corporate knowledge graph or cross-user memory pool in the PoC.

## Considered Options

- **Two-layer personal + shared corporate memory graph (Zep/Mem0 style)**: Rejected for PoC due to privacy boundaries on Yasemin Sağır's personal mailbox, added sync/permission complexity, and no immediate PoC requirement for cross-user sharing.

## Consequences

- Every `CounterpartyNote` must link to a `source_message_id` and `source_quote`, eliminating ungrounded AI psychology claims.
- User edits or deletions set `user_verified = true` (or `dismissed = true`), structurally preventing future LLM passes from overwriting human corrections.
- Shared customer visibility and leave-handover remain clean Phase 2 additions on top of `account_key`.
