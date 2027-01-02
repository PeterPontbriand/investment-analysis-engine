# Milestone Documentation

This index is the entry point for project sequence, status, implementation plans, and milestone evidence. The [v0.2 Implementation Plan](v0.2/IMPLEMENTATION_PLAN.md#sequence-and-status) is the authoritative sequence and status table for the active project milestone; consult its linked plans for current scope and sequencing.

## Milestones

- [Milestone v0.2](v0.2/IMPLEMENTATION_PLAN.md) — active milestone plan and sequence/status table. Its step directories contain method designs, implementation contracts, slice plans, evidence, reviews, closeout records, and deferred-work decisions.
- [Milestone v0.3](v0.3/IMPLEMENTATION_PLAN.md) — draft plan for deterministic filing evidence and filters. No item is approved or scheduled.
- [Market beta plan](strategy-growth/MARKET_BETA_PLAN.md) — the first strategy after release 1.0.0, approved 2026-12-17.
- [Strategy design decisions plan](strategy-growth/DESIGN_DECISIONS_PLAN.md) — the decisions behind each strategy's calculation, with public sources, shown in the applications, approved 2026-12-31.
- [Assistant support plan](assistant-support/ASSISTANT_SUPPORT_PLAN.md) — the Engine changes that Investment Analysis Assistant needs, approved 2027-01-01.
- [Engine host plan](engine-host/ENGINE_HOST_CONTRACT_AND_SLICE_PLAN.md) — an always-on Engine host for the local network, with backups on the other computers and a one-action failover, approved 2026-12-29.
- [Release 1.1.0 plan](release-1.1/RELEASE_1_1_CONTRACT_AND_SLICE_PLAN.md) — Market beta, the exchange-rate endpoint, agent skills and explanations of unavailable tests, the first release after 1.0.0.

The implementation plan answers what work exists and its current status. Companion plans own the details and local acceptance criteria. Review and closeout records preserve evidence and decisions; Git history preserves approval and publication history. Update the authoritative owner instead of copying status into other indexes.

## Finding milestone records

Use the plan's links and the directory names below to locate records by work area:

- `step-2.2` through `step-2.6` — strategy designs, provider coverage, evaluation, and reliability.
- `step-3.1` through `step-3.5`, `r1`, `r2`, and `step-3.3a` — persistence, package boundaries, repositories, data quality, workspace execution, and planned quantitative screens.
- `step-2.5a`, `p2-profiles`, `existing-strategy-correctness`, and `integration-readiness` — provider coverage, instrument profiles, correctness reviews, and integration preparation.
- `graham-comparison` — completed Graham price-comparison repair: evidence, contract, and implementation/verification record.
- `issue-17` — telemetry closeout plan and verification contract.
- Other top-level v0.2 records document deferred decisions, package work, and repository audits.

For project rationale and alternatives across milestones, see the [Discovery Workbook](../DISCOVERY_WORKBOOK.md). For overall project direction, see the [Master Plan](../MASTER_PLAN.md).
