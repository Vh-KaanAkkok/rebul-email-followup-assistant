---
status: accepted
---

# Hard Architectural Ban on Automatic Email Sending (HITL-Only Drafts)

The system is architecturally incapable of sending emails automatically: no outbound SMTP or Microsoft Graph `Mail.Send` call exists in the PoC codebase. Drafts are generated with a one-line grounded rationale and presented exclusively for human review, editing, and copy-to-Outlook (with direct Outlook Drafts folder write via `Mail.ReadWrite` deferred to Phase 2).

## Consequences

- Zero risk of accidental customer communication during PoC demo or beta testing.
- All automated follow-ups terminate at a reviewable `Draft` + `Alert` rather than external side effects.
