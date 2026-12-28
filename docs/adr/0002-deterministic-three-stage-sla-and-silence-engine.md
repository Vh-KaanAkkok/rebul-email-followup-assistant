---
status: accepted
---

# Deterministic Three-Stage SLA and Silence Engine

All time tracking, silence detection, and escalation alerts are executed by a deterministic scheduler reading `action_items` in the database rather than relying on LLM prompts or scheduled chat agents. Each `ActionItem` splits the working time between `start_at` and `deadline_at` (explicit date or action-type default SLA) into three equal stages (`checkpoint_stage` 1, 2, 3), raising escalating alerts when no concrete response arrives before each stage threshold.

## Considered Options

- **LLM-driven scheduled checks (Copilot-style)**: Rejected because non-deterministic prompts drift across days and miss silent threads where no new email arrives — the exact failure mode Rebul reported with Microsoft Copilot.
- **Fixed single-threshold SLA timer**: Rejected because a single breach alert fires too late (on or after the deadline), whereas sales/R&D teams explicitly need early warnings before the final day.

## Consequences

- Interim replies (*"Mailinizi aldım, bakıyoruz"*) move `state` to `ACKNOWLEDGED_IN_PROGRESS` without closing the item or halting the 3-stage clock; only a concrete new date recalculates the checkpoints.
- Working days and user working hours are respected deterministically, and the same clock function powers both live Celery Beat execution and leak-free historical `Checkpoint Replay` in the PoC demo.
