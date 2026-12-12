# Deferred — Standard Delivery Surfaces

**Status:** deferred. This note now covers only Parquet/Arrow export.
**Reconsider at:** the start of the planning of the evaluator application, because cross-sectional batches are what
the evaluator needs. The evaluator is a future application of the suite with no plan yet; its planning links back here.
**Discovered:** 2026-09, via the [evidence provider roadmap](../../../EVIDENCE_PROVIDER_ROADMAP.md)'s
"Standard delivery surfaces" candidate.
**Not a blocker:** this note does not block release 1.0.0 or any other work package.

## Trigger

The evidence provider roadmap's "Standard delivery surfaces" idea bundled four integration mechanisms under one
heading: an MCP server, an HTTP API with an OpenAPI description, published JSON Schemas, and Parquet/Arrow export for
cross-sectional batches. Three of them now have an owner:

- Published JSON Schemas came with [IR](../integration-readiness/IR_CONTRACT_AND_SLICE_PLAN.md) item 7.
- The HTTP API is owned by [API](../api/API_CONTRACT_AND_SLICE_PLAN.md) since 2026-10-30.
- The MCP adapter became a work package of the [milestone plan](../IMPLEMENTATION_PLAN.md#sequence-and-status) on
  2026-12-12, before release 1.0.0 ([Master Plan §2.5](../../../MASTER_PLAN.md#future-mcp-adapter)).

Parquet/Arrow export is the only one left.

## Problem

A batch-processing consumer that wants columnar output has no supported way to get it. It can read the HTTP API's JSON
documents or the command line's `--json` output, one document at a time.

## Likely scope, once picked up

- Decide whether real consumer demand justifies it. The project's guardrails caution against building speculative
  generality ahead of an actual need.
- Parquet/Arrow export is scoped to cross-sectional batches (many tickers at once). That capability does not exist today
  outside a watchlist refresh's own batching, so the work needs its own specification of what a "batch" means as an
  export unit.
- It reuses the typed envelope models of [IR](../integration-readiness/IR_CONTRACT_AND_SLICE_PLAN.md) rather than a
  second serialization shape.
- It decides whether the export sits on the application layer or on the HTTP API.

## Out of scope for this note

This note does not ask for the export to be built. It records that the export was considered and deliberately
deferred, not overlooked.

## History

- 2026-09: the project owner confirmed that standard delivery surfaces become their own work package, scheduled after
  Step 3.5.
- 2026-10-30: the HTTP API moved out of this note into work package API.
- 2026-11-13: the MCP route was decided: a thin adapter over the local HTTP API, with one tool per API operation.
- 2026-12-06: the project owner ruled that the engine has no interaction with language models, so the MCP adapter is
  the route a model takes into the engine, as a client of the API.
- 2026-12-12: the MCP adapter left this note and became a work package before release 1.0.0. Its code lives in the
  engine repository as a separate package. Parquet/Arrow export stays here.
