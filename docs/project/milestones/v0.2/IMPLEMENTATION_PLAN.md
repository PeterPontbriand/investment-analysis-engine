# Milestone v0.2 Implementation Plan

This plan defines the work, constraints and acceptance criteria for reliable
financial analysis, local persistence and the investor research workspace.

## Sequence and status

This table owns work-package order and status. Linked companion plans own local
slice order and review gates; evidence records do not repeat either. Git history
retains earlier decisions and publication history.

**Work-package identifiers.** The `Order` column mixes numbered Steps/Slices in the roadmap's own
decimal sequence (`2.3`, `3.3A`, `3.5`, ...) with short lettered work-package codes, per the
[Master Plan](../../MASTER_PLAN.md#8-ordered-implementation-steps--release-milestones)'s general
convention for when a letter code is used instead of a decimal sub-number. This milestone's
current codes:

- `R1` / `R2` — a refactor-work code: the Graham analyzer separation and the analysis-package
  split, both pure refactors with no new functionality.
- `R3` — a repository-wide dead code audit ([plan](r3/R3_DEAD_CODE_AUDIT_PLAN.md)): locate and remove
  code, branches, and files that can no longer be reached, across all of `investment_analysis_engine/`, not scoped to one
  strategy or module. Scheduled deliberately before Step 3.5 (which adds the
  quantitative-screen analyzers) so the audit runs while the codebase is still a manageable size,
  rather than after another substantial expansion makes the same audit larger and more error-prone.
- `P1` / `P2` — short for "Profile": the instrument-identity/kind applicability work, then the
  durable instrument-profile cache built on it.
- `ESC-A` through `ESC-E` — an acronym of "Existing Strategy Correctness" (the correctness
  audit/repair/renewal work package), which uses its own internal `A`→`E` gate sequence rather than
  decimal sub-numbers.
- `IR` — short for "Integration Readiness"
  ([contract](integration-readiness/IR_CONTRACT_AND_SLICE_PLAN.md)): makes the existing four
  analyses safely consumable by an external harness (point-in-time evidence/filter provider, not a
  trading-signal generator). **Reordered 2026-09-24 to run before `R3` and `SWC`**, not after —
  IR.2 itself removes dead code and the per-strategy dispatch shape both of those packages would
  otherwise have to audit or delete separately; see the
  [milestone-plan status history](integration-readiness/IR_CONTRACT_AND_SLICE_PLAN.md#a6-milestone-plan-status-history).
- `PH` — short for "Provider Health"
  ([contract](provider-health/PH_CONTRACT_AND_SLICE_PLAN.md)): an opt-in live suite, scheduled run and
  failure classification so that a broken or changed online service (Yahoo, SEC EDGAR) is visible to the
  project owner from a scheduled run and to a user from the first line of the error message. PH.1 ran first;
  PH.2a to PH.2e, issue #40 and PH.3a to PH.3c followed SWC.4c. All finished (2026-10-11), so its row is numbered `13`
  and sits among the complete rows, above `SWC`.
- `MR` — short for "Massive Removal" ([plan](massive-removal/MR_MASSIVE_REMOVAL_PLAN.md)): removes the unfinished,
  untested Massive provider until a requirement makes it worth bringing back. Its row is numbered `11A` so the
  rows after it keep their numbers and sits among the complete rows; it ran inside `PH`, after PH.2b and before PH.2c, and before `PKG`.
- `PD` — short for "Package Dependencies" ([plan](package-dependencies/PD_PACKAGE_DEPENDENCIES_PLAN.md)): declares what
  each top-level `investment_analysis_engine/` package owns and imports in one table, checks it against the code, removes Mermaid from the
  documentation, and files the two-way package pairs ([issue #114](https://github.com/PeterPontbriand/investment-analysis-engine/issues/114)).
  Its row is numbered `11B` and sits among the complete rows; it ran after `MR` and PH.2c, before issue #40 and PH.3.
- `LAY` — short for "Layering" ([plan](layering/LAY_CONTRACT_AND_SLICE_PLAN.md)): moves a fixed set of files and names so
  the top-level `investment_analysis_engine/` packages form layers with no import loop of any length, and changes the dependency check to
  keep it so (the decision on [issue #114](https://github.com/PeterPontbriand/investment-analysis-engine/issues/114)).
  Its row is numbered `12A` so the rows after it keep their numbers; it runs before `PKG`.
- `PC` — short for "Pattern Cleanup" ([plan](pattern-cleanup/PC_CONTRACT_AND_SLICE_PLAN.md)): removes the patterns that
  the Step 3.5 strategies would otherwise copy (a single-valued option, user-facing "sentence" naming, test helpers
  that hide their setup, a help screen that fails on a cp1252 console), while `AGENTS.md` §0 still permits interface
  changes. Its row is numbered `14B` so the rows after it keep their numbers; it runs after `SWC` and before Step 3.5.
- `PKG` — the `src` → real top-level package rename ([plan](pkg/PKG_RENAME_PLAN.md)), split out of `IR`
  given its scale. Not `R4`, deliberately: that code is already used as a document-local
  requirement/test-ID label elsewhere, and reusing it here would recreate the same collision noted
  below for `graham-comparison`'s local `R1`/`R2`/`R3`.
- `SWC` — short for "Strategy Wiring Consolidation"
  ([contract](swc/SWC_CONTRACT_AND_SLICE_PLAN.md)): replaces the per-strategy hand-wiring
  duplicated across the orchestrator, workspace, codec, and reporting layers (and evaluation's
  fixture composition) with one statically-declared strategy descriptor list, before Step 3.5
  adds seven more strategies to it. Absorbs IR.5's scope (typed JSON envelope models and
  generated schemas). Origin: [proposal](swc/STRATEGY_WIRING_CONSOLIDATION_PROPOSAL.md), accepted
  2026-09-24.
- `API` — short for "local HTTP API" ([plan](api/API_CONTRACT_AND_SLICE_PLAN.md)): an application layer that the CLI
  and a versioned local HTTP API both call, so that a separate GUI application can use the engine. Its row is numbered
  `15A`; it runs after Step 3.5's 3.5.3e, 3.5.3e1c, [issue 207](https://github.com/PeterPontbriand/investment-analysis-engine/issues/207) and [issue 210](https://github.com/PeterPontbriand/investment-analysis-engine/issues/210) ([order](step-3.5/STEP_3_5_CONTRACT_AND_SLICE_PLAN.md#2-sequence-and-status)), and before the remaining Step 3.5 strategies, while Step 3.5 stays in progress.

- `CAN` — short for "Canadian listings" (umbrella [issue #301](https://github.com/PeterPontbriand/investment-analysis-engine/issues/301)): makes the strategies that read company financial facts usable for tickers listed in Canada. CAN.0 gathers evidence and writes the plan; CAN.1 links a Canadian ticker to its SEC filer; CAN.2 converts currencies for price comparisons; CAN.3, retired on 2026-12-07, would have added a source for companies that file only in Canada; those companies are not supported. Its row is numbered `15B`. Approved by the project owner on 2026-11-25 (decisions C12 to C22, [API plan A.20](api/API_CONTRACT_AND_SLICE_PLAN.md#a20-sec-edgar-ticker-coverage-explained-and-warned-2026-11-25)). Engine order from that date: API.23, #304, #305, API.24, CAN.0, CAN.1, #307, API.20 and API.21, CAN.2, then Step 3.5's 3.5.5. On 2026-11-28 the project owner added API.25 and API.26 after API.21, before CAN.2 ([API plan A.25](api/API_CONTRACT_AND_SLICE_PLAN.md#a25-engine-releases-for-the-desktop-2026-11-28), R9). On 2026-11-30 the project owner decided that API.26's first pre-release is cut before API.25 ([API plan A.29](api/API_CONTRACT_AND_SLICE_PLAN.md#a29-first-engine-pre-release-2026-11-30), ER1).
- `SVC` — short for "shared service": makes the engine a long-lived service that several applications use at once, with client tokens and scopes, a recorded and queued refresh, and schedules that run while no application is open. Its row is numbered `15C`. Approved by the project owner on 2026-12-08 (decisions SS1 to SS31, [SVC plan Appendix A](service/SVC_CONTRACT_AND_SLICE_PLAN.md#appendix-a-shared-service-decisions)). It absorbs the refresh-record unit drafted as API.31.

PC (PC.1 to PC.4) and GR (GR.1 to GR.3) are complete; Step 3.5 is in progress
([order](layering/LAY_CONTRACT_AND_SLICE_PLAN.md#2-sequence-and-status)).

Note the resulting collision: `graham-comparison/GRAHAM_COMPARISON_REPAIR_PLAN.md` uses its own
document-local `R1 → R2 → R3` sequence (evidence → implementation → verification), unrelated to
this milestone's `R1`/`R2`/`R3` codes above — that document's own status line marks it closed, its
evidence already folded into the Existing Strategy Correctness audit, so it carries no current
sequencing meaning.

| Order | Work | Status | Completed |
| :--- | :--- | :--- | :--- |
| 1 | [Telemetry and native schema enforcement (2.1–2.2)](#41-step-21--trajectory-logging--telemetry) | Complete | 2026-08-17 |
| 2 | [Graham, FCF growth, evaluation and SEC FPI/IFRS (2.3–2.5A)](#43-step-23--graham-methods-input-resolution--data-contracts) | Complete | 2026-09-02 |
| 3 | [Reliability, SQLite, analyzer/CLI separation and package split (2.6, 3.1, R1, R2)](#46-step-26--circuit-breakers--timeout-limits) | Complete | 2026-09-07 |
| 4 | [Repositories, telemetry verification and data quality (3.2, Issue #17, 3.3)](#48-step-32--dao--repository-layer) | Complete | 2026-09-08 |
| 5 | [Existing-analysis correctness](existing-strategy-correctness/EXISTING_STRATEGY_CORRECTNESS_PLAN.md#sequence-and-status) | Complete | 2026-09-11 |
| 6 | [Database readiness (3.3A)](step-3.3a/STEP_3_3A_CONTRACT_AND_SLICE_PLAN.md#sequence-and-status) | Complete | 2026-09-13 |
| 7 | [Research workspace (3.4)](step-3.4/STEP_3_4_CONTRACT_AND_SLICE_PLAN.md) | Complete | 2026-09-20 |
| 8 | [Durable instrument profiles (P2-Profiles)](p2-profiles/P2_PROFILES_CONTRACT_AND_SLICE_PLAN.md#sequence-and-status) | Complete | 2026-09-22 |
| 9 | [Existing-analysis renewal (ESC-D)](existing-strategy-correctness/ESC_D_RENEWAL_PLAN.md) | Complete | 2026-09-23 |
| 10 | [Integration readiness (IR)](integration-readiness/IR_CONTRACT_AND_SLICE_PLAN.md#2-sequence-and-status) | Complete | 2026-10-01 |
| 11 | [Repository-wide dead code audit (R3)](r3/R3_DEAD_CODE_AUDIT_PLAN.md) | Complete | 2026-10-01 |
| 11A | [Massive provider removal (MR)](massive-removal/MR_MASSIVE_REMOVAL_PLAN.md#2-sequence-and-status) | Complete | 2026-10-10 |
| 11B | [Package dependency map (PD)](package-dependencies/PD_PACKAGE_DEPENDENCIES_PLAN.md#2-sequence-and-status) | Complete | 2026-10-10 |
| 13 | [Provider health (PH)](provider-health/PH_CONTRACT_AND_SLICE_PLAN.md#2-sequence-and-status) | Complete | 2026-10-11 |
| 12A | [Package layering (LAY)](layering/LAY_CONTRACT_AND_SLICE_PLAN.md#2-sequence-and-status) | Complete | 2026-10-15 |
| 12B | [Remove the unreachable TTM EPS basis](existing-strategy-correctness/EXISTING_STRATEGY_CORRECTNESS_PLAN.md#esc-ttm--remove-the-unreachable-ttm-eps-basis) | Complete | 2026-10-15 |
| 14 | [`src` package rename (PKG)](pkg/PKG_RENAME_PLAN.md) | Complete | 2026-10-17 |
| 12 | [Strategy wiring consolidation (SWC)](swc/SWC_CONTRACT_AND_SLICE_PLAN.md#2-sequence-and-status) | Complete | 2026-10-19 |
| 14B | [Pattern cleanup before Step 3.5 (PC)](pattern-cleanup/PC_CONTRACT_AND_SLICE_PLAN.md#2-sequence-and-status) | Complete | 2026-10-21 |
| 14A | [Gate reliability (GR)](gate-reliability/GR_GATE_RELIABILITY_PLAN.md#2-sequence-and-status) | Complete | 2026-10-21 |
| 15A | [Local HTTP API for the GUI application (API)](api/API_CONTRACT_AND_SLICE_PLAN.md#2-sequence-and-status) | Complete | 2026-11-10 |
| 16 | [Model code removal (SUITE.3)](#413-model-code-removal-suite3) | Complete | 2026-12-06 |
| 16A | [Telemetry removal (SUITE.4)](#414-telemetry-removal-suite4) | Complete | 2026-12-08 |
| 15 | [Quantitative screens (3.5)](step-3.5/STEP_3_5_CONTRACT_AND_SLICE_PLAN.md#2-sequence-and-status) | In progress | |
| 15B | [Canadian listings (CAN)](canadian-listings/CAN_CONTRACT_AND_SLICE_PLAN.md#2-sequence-and-status) | In progress | |
| 15C | [The engine as a shared service (SVC)](service/SVC_CONTRACT_AND_SLICE_PLAN.md#2-sequence-and-status) | Next | |
| 15D | [Simulated strategy contributor run](../../SIMULATED_CONTRIBUTOR_RUN.md#2-sequence-and-status) | Planned | |
| Deferred | [ETF aggregation (P2-ETF)](#47a-p2--durable-instrument-profiles--etf-aggregate-fcf-growth) | Deferred | |
| Deferred | [Standard delivery surfaces (MCP server, Parquet/Arrow export)](deferred/DEFERRED_STANDARD_DELIVERY_SURFACES.md) | Deferred | |

Every deferred note states a **Reconsider at** point that names a work package, and that work package's plan links back to it.

## 1. Purpose & Scope

This plan turns the high-level Master Plan steps for Milestone v0.2 into an actionable, sequenced work package that the development team can organize around **before** writing production code.

**In scope**

Reliable execution, deterministic analysis/evaluation, provider evidence,
SQLite repositories and caches, data quality, watchlists, Analysis Runs,
quantitative screens and the investor workflow through the command line and the local HTTP API.

**Out of scope (explicit)**
- Milestone v0.3 deterministic filing evidence and filters
- Anything that involves a language model: the engine has none ([record](#decision-record-light-mode-and-model-work-left-the-engine-2026-12-06))
- Milestone v0.4 analytics expansion or localization
- Unattended scheduling and proactive monitoring/notifications
- A graphical interface inside this repository, and full-screen TUI work. Rich terminal presentation, CLI workspace commands, persistent run browsing and the local HTTP API that a separate GUI application uses ([API](api/API_CONTRACT_AND_SLICE_PLAN.md)) are in scope.

**Success definition for the milestone**<br/>
A clean, model-free analysis workflow exists that:
1. Passes the deterministic Golden Suite at the ≥ 90 % target for numerical correctness.
2. Has hard circuit-breaker and timeout limits.
3. Persists data, execution logs, and later investor-facing Analysis Run history in SQLite (WAL) with typed repositories and basic data-quality checks.
4. Presents Momentum, Graham, Free Cash Flow & Earnings Growth, **and the Step 3.5 quantitative screening suite** through a coherent terminal experience, and through the local HTTP API, with concise defaults, detailed provenance, explicit overrides/warnings or assumptions, resolution diagnostics, and machine-readable output.
5. Has a green `main`, and a fresh clone that follows the installation guide completes the investor workflow through the command line.

The end-to-end new-user workflow through the desktop application is the desktop application's criterion, in its own repository. The earlier success items about trajectory logging, native model-schema enforcement and Light Mode usage left the engine on 2026-12-06 ([record](#decision-record-light-mode-and-model-work-left-the-engine-2026-12-06)).

---

## 2. Guiding Constraints

The following core principles govern all technical decisions across Milestone v0.2.

| Constraint | Description & Architectural Principle | Primary Impacted Packages |
| :--- | :--- | :--- |
| **Python Determinism** | Deterministic math stays in Python; the engine has no interaction with a language model. | Step 2.2, Step 2.3, Step 2.4, Step 2.5 |
| **Typed Tool Interfaces** | All tool arguments and return structures must be strictly defined via Pydantic models. | Step 2.1, Step 2.2, Step 2.3, Step 2.4, Step 3.2 |
| **Strict Quality Gates** | Strict typing (`mypy --strict`), Ruff, and pytest coverage are non-negotiable CI gates. | All Work Packages |
| **Guarded Egress** | Outbound network access is strictly guarded (cache-first, rate-limited, domain-whitelisted). | Step 2.3, Step 2.4, Step 3.1, Step 3.3 |
| **Classified Diagnostics** | Failures are categorized (transient vs. non-recoverable) and surface structured diagnostics. | Step 2.1, Step 2.6 |
| **Decoupled Contracts** | Decoupled, swappable implementations behind narrow interfaces are preferred over direct library dependencies. | Step 2.1, Step 2.3, Step 2.4, Step 3.1 |
| **Heterogeneous Strategy Independence** | Financial-analysis strategies must be independently selectable, deterministic, typed, and swappable. The runtime and data layer must not assume that all financial analysis follows a single analytical pattern. | Step 2.3, Step 2.4, Step 2.5, Step 3.1, Step 4 |
| **Method-Explicit Financial Semantics** | Every financial result identifies the exact method, input convention, output meaning, assumptions, and applicability; related formulas are never silently conflated. | Step 2.3, Step 2.4 |
| **Traceable, Time-Bounded Inputs** | Resolved values retain provenance, reporting/observation and availability dates, retrieval time, transformations, override/cache state, and the requested analysis `as_of`. | Step 2.3, Step 2.4, Step 3.1, Step 3.3 |
| **Progressive Investor Disclosure** | Default terminal output is concise and financial; provenance, derivations, resolution diagnostics, and JSON are explicit deeper views. Operational logs are not the presentation surface. | Step 2.3, Step 2.4, Step 3.4, Step 3.5 |
| **Analysis Run as Canonical Product Record** | Persist the requested analysis/configuration, typed result, provenance, warnings, and timestamps; render reports/views from that record rather than generating a competing canonical artifact. | Step 3.4 |
| **Deterministic Versioned Report Projection** | Project investor reports from persisted Analysis Runs without provider calls, financial recalculation, or mutable current-state enrichment. Version the projection contract independently from calculation methods and result schemas. | Step 3.4 |
| **Bounded Concurrent Workflow** | v0.2 may concurrently execute user-requested work; unattended scheduling/proactive monitoring remains later work. | Step 3.4, Step 3.5 |

---

## 3. Branch and review practice

Use a branch for a coherent unit of work and a purpose-specific prefix such as
`docs/`, `feat/` or `fix/`. A passing quality gate does not grant an outstanding
approval. Follow the linked contract for local gates and scope changes.

## 4. Detailed Work Packages

### 4.1 Step 2.1 – Trajectory Logging & Telemetry

Trajectory logging separates typed, fail-open execution telemetry from operational logging. Retain provider-reported metrics, sanitize payloads before hashing/persistence, and preserve ordered span linkage.

See [Architecture](../../ARCHITECTURE.md#logging-boundary) and the [telemetry verification contract](issue-17/ISSUE_17_TELEMETRY_CLOSEOUT_PLAN.md).

### 4.2 Step 2.2 – Native Schema Enforcement

Use native Ollama JSON-schema constraints where supported, followed by Pydantic validation and bounded recovery. Unknown native capability uses the configured conservative fallback.

Light Mode verification must record the actual Ollama/model versions, constrained request, observed response and pass/fail result. See [reliability contracts](step-2.6/STEP_2_6_RELIABILITY_SLICE_PLAN.md).

### 4.3 Step 2.3 – Graham Methods, Input Resolution & Data Contracts

Provide separately typed Graham Number and growth-value methods, field-level input resolution, provenance and progressive disclosure. Preserve explicit growth assumptions and first-class quote retrieval.

The [Graham design](step-2.3/STEP_2_3_GRAHAM_DESIGN.md) owns detailed semantics; the [slice plan](step-2.3/STEP_2_3_GRAHAM_SLICE_PLAN.md) owns local delivery detail.

### 4.4 Step 2.4 – Free Cash Flow & Earnings Growth Analysis

Provide historical total/per-share FCF and diluted-EPS growth with explicit classification, period alignment, availability and provider-evidence rules. Preserve the heterogeneous strategy boundary.

The [FCF design](step-2.4/STEP_2_4_FCF_EARNINGS_GROWTH_DESIGN.md) owns semantics; the [provider mapping](step-2.4/STEP_2_4_PROVIDER_MAPPING_RECORD.md) owns source evidence.

### 4.5 Step 2.5 – Golden-Test Suite & Strategy Evaluation

Evaluate tool/method selection and deterministic numerical correctness over provider-free fixtures, including applicability, historical boundaries and unavailable outcomes. Require the heterogeneous minimum catalog, evaluator self-tests and separate empirical reporting.

See the [evaluation contract](../../../EVALUATIONS.md), [slice plan](step-2.5/STEP_2_5_GOLDEN_SUITE_SLICE_PLAN.md), and [independent expected values](step-2.5/STEP_2_5_EXPECTED_VALUES.md).

### 4.5A Step 2.5A – SEC EDGAR Foreign-Private-Issuer Annual-Filing Coverage

Support reviewed foreign annual forms and exact IFRS duration concepts with one analysis-scoped snapshot, taxonomy lock and affirmative security-unit compatibility. Do not infer missing preferred equity as zero or introduce ADR/FX conversion.

See the [mapping contract](step-2.5a/SEC_EDGAR_FPI_IFRS_D0_MAPPING_RECORD.md) and [slice plan](step-2.5a/SEC_EDGAR_FPI_IFRS_SLICE_PLAN.md).

### 4.6 Step 2.6 – Circuit Breakers & Timeout Limits

Enforce bounded retries, execution deadlines and circuit-breaker limits with structured terminal outcomes and fail-open telemetry.

See the [reliability contract, verification and slice plan](step-2.6/STEP_2_6_RELIABILITY_SLICE_PLAN.md).

### 4.7 Step 3.1 – SQLite DB & Migration Infrastructure

Use Alembic-controlled SQLite, typed transactions, WAL, durable financial/historical caches and optional SQLite telemetry. Keep JSONL telemetry as the default.

See the [SQLite plan](step-3.1/STEP_3_1_SQLITE_SLICE_PLAN.md) and [field-level mapping](step-3.1/STEP_3_1_D0_PERSISTENCE_MAPPING.md).

### 4.7A P2 – Durable Instrument Profiles & ETF Aggregate FCF Growth

**P2-Profiles — durable instrument profiles:** Owns items 1–2, 8, and 9 below
and the profile-specific fixtures in item 6. Before
implementation, review the identity key, provider disagreement/precedence,
freshness/invalidation, refresh, and historical-snapshot contract against the
completed repository and data-quality boundaries. Acceptance requires migrated
storage, deterministic reopen/reuse and ticker-reuse tests, truthful retained
provenance, an immutable execution snapshot suitable for Analysis Runs, the
unified data-quality exception hierarchy in item 8, and every production
instrument-profile composition site (item 9) actually resolving through the
durable cache rather than the primitive existing unused — a cache no
production code calls does not replace a live lookup.
No ETF holdings ingestion or aggregation belongs to this deliverable.

**P2-ETF — ETF aggregation strategy:** Owns items 3–5, holdings/aggregate fixtures
in item 6, and item 7. Preserve the separate evidence/product-policy gate before
implementation. Do not create
speculative ETF schemas or infrastructure while implementing P2-Profiles or 3.4.
Deferred: separate prioritization and provider/product-policy approval after Step 3.5;
not a Milestone v0.2 validation prerequisite.

**Goal:** Replace repeated live descriptive/classification lookups with durable, time-aware instrument profiles and add a distinct look-through FCF-growth strategy for ETFs without changing the meaning of the existing company-level strategy.

**Required planning and implementation work:**

1. Persist normalized instrument kind, raw provider classification, name, venue, stable identifiers where available, provider provenance, retrieval/resolution time, and explicit freshness/expiry metadata behind a narrow repository/cache contract. Ticker alone is not a permanent identity or sufficient cache key.
2. Define cache precedence, TTL/invalidation, refresh, provider disagreement, ticker-reuse, and historical-snapshot rules. Step 3.4 Analysis Runs retain the exact identity/profile snapshot used at execution and never relabel a historical run from mutable current metadata.
3. Complete a separate provider-evidence and product-policy checkpoint for ETF holdings: provider/licensing constraints, holdings effective dates, weights, cash/derivatives, duplicate exposure, constituent identifiers, currency conversion, missing/stale constituents, coverage thresholds, rebalancing, and `as_of` semantics.
4. Implement ETF aggregate FCF Growth as a separate strategy/tool with its own typed configuration, result, method/version identifiers, coverage diagnostics, aggregation semantics, fixtures, and investor limitations. It may reuse approved company-level calculations per constituent, but it must not add ETF branches to or redefine `analyze_fcf_earnings_growth`.
5. Keep selection explicit and auditable. A company-level FCF request for a known ETF remains `not_applicable`; it must not silently invoke the aggregate strategy. Any later convenience routing belongs at the orchestration layer and requires its own reviewed selection behavior.
6. Add deterministic holdings/profile fixtures and independently verified aggregate expectations. Live providers and mutable caches remain excluded from deterministic tests and Golden fixture truth.
7. Revisit Golden coverage only after the strategy's contracts and production behavior pass their own review gate. Add cases through the existing review-directed expansion process rather than changing the original benchmark retrospectively.
8. Standardize data-quality validation failures under a single exception hierarchy (a `DataQualityError` base with focused subclasses) so `cached_client`, the Momentum analyzer, and financial-input resolvers raise consistent, orchestrator-catchable errors instead of the current mix of `DataFetchError` and bare `ValueError`. Carry the underlying quality-decision/failure reason on the exception and update the affected unit tests accordingly. Discovered during Step 3.3 review (Issue #33).
9. Wire the durable instrument-profile cache into every production instrument-profile composition site (Momentum's CLI/refresh call sites and the shared Graham/FCF composition helper), not merely provide it as an unused capability. A genuinely storage-free CLI path is not forced to open a database solely for this cache; sites reviewed and classified as intentionally database-free remain live-only. Discovered during P2-Profiles Slice C review 2026-09-21; scoped in [P2_PROFILES_CONTRACT_AND_SLICE_PLAN.md §13](p2-profiles/P2_PROFILES_CONTRACT_AND_SLICE_PLAN.md#13-slice-d--wire-the-durable-cache-into-production-instrument-profile-composition).

**P2 non-goals:** treating an ETF as an operating company, deriving holdings from an instrument name, hiding incomplete constituent coverage, using an LLM for aggregation mathematics, silently substituting the ETF strategy, or coupling strategy calculators directly to SQLite.

### 4.7B R1 – Graham Analyzer Separation & Shared CLI Plumbing Extraction

Separate method-specific Graham analyzers/configuration and shared CLI support while preserving financial semantics and heterogeneous interfaces.

See the [R1 contract](r1/R1_CONTRACT_AND_SLICE_PLAN.md).

### 4.7b R2 – Analysis Strategy Package Split

Separate analysis packages and extract only demonstrably equivalent shared helpers. Preserve Momentum/FCF behavior and use explicit dependency injection without a registry or auto-discovery framework.

See the [R2 contract](r2/R2_CONTRACT_AND_SLICE_PLAN.md) and [migration inventory](r2/R2_MIGRATION_INVENTORY.md).

### 4.8 Step 3.2 – DAO & Repository Layer

Provide bounded cache-key enumeration, stored-fact inspection and trajectory SQL ownership behind typed repositories. Preserve storage representation, eligibility and public telemetry interfaces.

See the [repository contract](step-3.2/STEP_3_2_CONTRACT_AND_SLICE_PLAN.md).

### 4.9 Step 3.3 – Data Quality & Cache Invalidation Pipeline

Validate incoming data and control cache refresh/invalidation while preserving financial semantics and provenance; do not turn telemetry into execution control.

See the [data-quality contract](step-3.3/STEP_3_3_CONTRACT_AND_SLICE_PLAN.md).

### 4.9R Existing Strategy Correctness Audit and Repair

Require independent arithmetic, realistic provider-shaped tests, complete output/consumer coverage and a defect ledger. Missing financial values and freshness limitations must be explicit.

See the [correctness contract](existing-strategy-correctness/EXISTING_STRATEGY_CORRECTNESS_PLAN.md).

### 4.9A Step 3.3A – Fresh Database Initialization & Schema Readiness

Initialize only verified fresh storage through bundled Alembic; reject incompatible storage, keep existing-schema upgrades explicit and expose sanitized actionable errors. No repair, fallback database or new business tables.

See the [readiness contract](step-3.3a/STEP_3_3A_CONTRACT_AND_SLICE_PLAN.md) and [final evidence](step-3.3a/SLICE_D_FINAL_ACCEPTANCE.md).

### 4.10 Step 3.4 – Local Research Workspace & Analysis Run Library

The [approved contract and 25 Cline slices](step-3.4/STEP_3_4_CONTRACT_AND_SLICE_PLAN.md) define request/storage/replay/refresh interfaces, file scopes and focused verification. Gate A and Slice B1 were accepted on 2026-09-13, with [completion evidence](step-3.4/SLICE_B1_COMPLETION_EVIDENCE.md). Slices B2–B4 are also accepted; B4 acceptance and B5 implementation authorization were granted on 2026-09-15. B5 was accepted on 2026-09-15 against its [completion evidence](step-3.4/SLICE_B5_COMPLETION_EVIDENCE.md). B6 was accepted on 2026-09-15 against its [completion evidence](step-3.4/SLICE_B6_COMPLETION_EVIDENCE.md). C1 was accepted on 2026-09-16 against its [completion evidence](step-3.4/SLICE_C1_COMPLETION_EVIDENCE.md); C2 is the next slice and has not been started.

**Goal**
Turn the command-line program into a small local research workbench: users maintain ticker/analysis lists, initiate a refresh, and revisit durable completed results without requiring a GUI or unattended service.

**Product model**
- A **watchlist** is a named local collection of tickers plus supported requested analysis types/configuration.
- An **Analysis Run** is the durable investor-domain record of one requested analysis: `analysis_run_id`, ticker, analysis/method, requested `as_of`, configuration snapshot, status, typed result payload, resolved-input provenance, the security identity/instrument-profile snapshot used by the run, warnings, start/completion times, and calculation/version identifiers. It may reference execution/telemetry identity, but does not overload `RunContext`.
- A **report/view** is a deterministic, explicitly versioned projection of an Analysis Run. v0.2 does not persist a competing canonical report document.
- A **refresh** is a user-initiated batch that may execute multiple ticker/analysis jobs concurrently and persist each completed Analysis Run immediately.

**Initial CLI workflow**
```text
ian watchlist create core
ian watchlist add core KO MSFT CNR.TO
ian watchlist remove core MSFT
ian watchlist show core
ian refresh core
ian runs list
ian runs show ANALYSIS_RUN_ID [--details|--diagnostics|--json]
```

Exact command spelling may be refined during implementation, but the user capability must remain equivalent. The initial default watchlist profile uses analyses that require no invented forward-growth assumption: Momentum, Graham Number, and historical FCF/Earnings Growth. `graham_growth_value` may be enabled only when an explicit persisted/user-supplied growth configuration is attached and shown as an assumption.

**Extension boundary:** Use stable method identifiers and versioned configuration/result
contracts independently of CLI spelling or inheritance. Retain heterogeneous
result/provenance shapes and explicit watchlist analysis selections; adding a
strategy must not silently change existing watchlists. Persist the exact request-scoped
instrument-profile snapshot used during execution and replay it without mutable
metadata reads. P2-Profiles follows this step.
Unsupported requests retain explicit applicability outcomes. ETF holdings and
aggregation are not required for this workspace and are deferred to P2-ETF;
no speculative plugin framework or ETF schema is authorized here.

**Concurrency boundary**
`refresh` may run independent jobs concurrently within the user-started process and write completed runs as they finish; a second CLI invocation may read already-persisted completed results under SQLite/WAL. Step 3.4 does **not** install a daemon/service, schedule unattended work, monitor markets proactively, or send notifications.

**Implementation outline**
1. Add migration-controlled persistence for watchlists, memberships/configuration, refresh batches if useful, and Analysis Runs.
2. Add narrow typed repositories/services for watchlist management and Analysis Run storage/query.
3. Add a narrow investor-report projector that consumes only the persisted Analysis Run plus explicit presentation mode/locale/format options. Reuse strategy presentation semantics where practical, but do not regenerate financial calculations merely to view a completed run.
4. Add user-initiated concurrent refresh with bounded worker/concurrency limits and per-job classified status.
5. Persist each completed/failed/unavailable run independently so one ticker/provider failure does not discard other completed work.
6. Preserve reproducibility: `as_of`, config, method version, result, provenance, warnings, and source timestamps travel with the Analysis Run.
7. Give the report projection contract its own explicit version, independent of method and typed result-schema versions. Persist or emit the selected projection version so rendered history is auditable; breaking structural or semantic changes require a new projection version.
8. Keep projection replay pure with respect to external and mutable state: no provider or LLM calls, financial recalculation, current identity lookup, mutable cache reads, or implicit current-clock enrichment. The same stored run, projection version, mode, and explicit locale/format options produce the same semantic output.
9. Retain historical projection implementations or provide an explicit, auditable migration. Never silently reinterpret an old run under a breaking projection contract.
10. Add deterministic tests for create/add/remove/show, refresh fan-out, partial failures, persistence/reload, run-list ordering/filtering, projection-version dispatch, historical projection replay, and view rendering.

**Acceptance criteria**
- Named watchlists can add/remove tickers and show configured supported analyses.
- A refresh over multiple ticker/analysis combinations executes with bounded concurrency and independently persisted outcomes.
- `runs list` exposes completed/unavailable/failed work without requiring recomputation.
- `runs show` renders the same concise/details/diagnostic/JSON information from the stored Analysis Run.
- Investor reports expose an explicit projection version that evolves independently from calculation method and typed result-schema versions.
- Replaying the same stored Analysis Run under the same projection version and explicit rendering options produces the same semantic report without provider/LLM access, financial recalculation, mutable cache reads, identity re-resolution, or current-clock enrichment.
- Breaking report changes create a new projection version; historical versions remain reproducible or use an explicit audited migration.
- Analysis Run identity is distinct from, but linkable to, execution telemetry identity.
- No daemon, unattended scheduler, proactive monitoring, notifications, full-screen TUI, or executive report generator is introduced.

### 4.11 Step 3.5 – Deterministic Quantitative Screening Strategies

Implement independently typed Piotroski, Altman, accrual-ratio, valuation-multiple,
Interest Coverage, ROIC and Shareholder Yield analyses using public data, explicit applicability and provenance.
The [screening contract](step-3.5/STEP_3_5_CONTRACT_AND_SLICE_PLAN.md) owns
component scope and local delivery detail.

### 4.11A API – Local HTTP API for the GUI application

An application layer that the CLI and a versioned local HTTP API (`ian serve`) both call, so that a separate GUI
application can use watchlists, refreshes, stored runs and direct analysis. A strategy appears in the API through its
descriptor, with no API code of its own. The API also serves the investor-facing help content and links every label,
status and code it returns to the term that explains it. No GUI is built in this repository.

The [API contract](api/API_CONTRACT_AND_SLICE_PLAN.md) owns slice order, scope and acceptance criteria.

### 4.12 Step 3.6 – removed

Step 3.6 ("Light Mode Support") was never built. It was removed from the engine on 2026-12-06; see the [decision record](#decision-record-light-mode-and-model-work-left-the-engine-2026-12-06). Its plan text is kept word for word in the Investment Analysis Assistant's [inherited document](https://github.com/PeterPontbriand/investment-analysis-assistant/blob/main/docs/inherited/LIGHT_MODE_AND_V0_2_CRITERIA.md) and at the tag [`model-loop-snapshot`](https://github.com/PeterPontbriand/investment-analysis-engine/tree/model-loop-snapshot).

### 4.13 Model code removal (SUITE.3)

- **Problem:** the engine still held the model loop, and the plans no longer ask for it.
- **Decision:** remove all of the loop's code: the orchestration loop, its prompts and runtime guardrails file, its message context and reliability circuit, the model client and the model-output schema code, the parsing of tool calls from model output and the tool-schema generator, the Ollama mode of `ian evaluate` and the Golden Suite's strategy-selection scoring, the model and reliability settings, and the `ollama` dependency. Keep the tool-dispatch layer that every strategy uses, and the deterministic Golden Suite.
- **Scope:** done. A file-by-file check found that the dispatcher, the tool registration, the tool names, the arguments base, the tool runtime and the call request and result shapes are used by every strategy and by the Golden Suite, so they stay; the telemetry recorder stays as the Golden Suite runner's record of a run. The suite moved to version `h1-v8`: reports lose `execution_mode`, `model_configuration` and the `strategy_selection` component, and each case declares the tool it exercises. The `tool_description` field of the strategy descriptor, which only the removed schema generator read, is gone. The stored trajectory event types and their database constraint were left as they are, because changing them is a migration. Release `0.2.0a7` carries the change. Renaming the `orchestrator` package stays a separate later unit, because it touches every strategy.
- **Branch:** `feat/remove-model-code`.
- **Detail:** ⚠ no slice plan; the [release notes](../../../releases/0.2.0a7.md) and the [Evaluations guide](../../../EVALUATIONS.md) describe the result.

### 4.14 Telemetry removal (SUITE.4)

- **Problem:** after the model loop left, the engine still held its trajectory telemetry: the recorder, its JSONL and
  SQLite sinks, the `trajectory_events` table and five settings. Only the Golden Suite runner and the command line's
  data-quality hook wrote events, and nothing read them back.
- **Decision:** remove all of it; the project owner approved the decision list (TM1 to TM13) on 2026-12-08. The code
  is kept unchanged for study in the Investment Analysis Assistant repository, under `reference/ian-telemetry/`.
  Migration `0012_remove_telemetry` drops the table; `ian db upgrade` makes a backup first, which keeps the stored
  events. Setting a removed `IAN_TELEMETRY_*` variable stops the engine with a message naming it as removed. The Golden
  Suite report keeps a fresh `run_id` per run and loses each case's `trajectory_id`, so the suite moved to `h1-v9`.
  The always-empty `telemetry_run_id` of a saved run stays, because removing it changes the stored run format; it goes
  the next time that format's version changes for another reason (a follow-up issue tracks it).
- **Scope:** done. Removed the `telemetry` package, the trajectory event model and repository, the unused
  nested-settings support, and their tests; rewrote the logging rules in `AGENTS.md` §6, `ARCHITECTURE.md` §2, §8, §11
  and §13 and `MASTER_PLAN.md` §12. Closes issue #370.
- **Branch:** `refactor/remove-telemetry`.
- **Detail:** ⚠ no slice plan; the decision is recorded here and the release notes of the next pre-release describe
  the change.

### Decision record: Light Mode and model work left the engine (2026-12-06)

The project owner ruled on 2026-12-06 that the engine has no interaction with language models; a model reaches it only through the versioned local HTTP API or an MCP adapter over it ([Master Plan section 2.5](../../MASTER_PLAN.md#models-stay-outside-the-engine); suite [direction record](https://github.com/PeterPontbriand/investment-analysis-suite/blob/main/docs/DIRECTION.md)). For this plan:

- **Step 3.6 (Light Mode Support)** left the engine. Its goal, outline, synthesis boundary and acceptance criteria moved to the Investment Analysis Assistant. A Desktop v1.0 release satisfies the intent of accepting a complete new-user workflow.
- **Success items 1, 2 and 7 and exit criteria 2 and 3** were rewritten to what the engine verifies itself: the deterministic Golden Suite for numerical correctness, a green `main`, and a clean-clone command-line check without synthesis. The new-user workflow through the desktop application is the Desktop's own criterion.
- **Steps 2.1 and 2.2** (trajectory telemetry and native schema enforcement) are complete and stay as history; their loop-side code is removed by [SUITE.3](#413-model-code-removal-suite3).
- **Milestone v0.3, v1.0 Steps 6 and 7** were revised in the [Master Plan](../../MASTER_PLAN.md#8-ordered-implementation-steps--release-milestones) and the [v0.3 plan](../v0.3/IMPLEMENTATION_PLAN.md).
- The earlier text is unchanged at the tag [`model-loop-snapshot`](https://github.com/PeterPontbriand/investment-analysis-engine/tree/model-loop-snapshot) (commit `f2c38ae`).

## 6. Quality Gates

The following quality checks must pass on every pull request within this milestone:

* `python scripts/check_doc_links.py`, `python scripts/check_sequence_tables.py`, and `python scripts/check_package_dependencies.py`
* `ruff check . && ruff format --check .`
* `mypy --strict investment_analysis_engine tests scripts`
* `pytest` (unit and integration) with monitored coverage trends
* Zero untyped public interfaces
* Zero secret or API key leaks in trajectory outputs
* Verified command-line investor workflow once Step 3.5 lands

---

## 7. Exit Criteria for Milestone v0.2

All of the following must be true before declaring the milestone complete and starting Milestone v0.3:

1. Steps 2.1–2.6 and 3.1–3.5, including the Step 3.4 research workspace and the Step 3.5 quantitative screening suite, work package API and the model code removal (SUITE.3) are fully implemented and merged.
2. Step 2.5 Golden-test suite exists, runs headlessly, exercises Momentum, Graham Number, Graham Growth Value, and Free Cash Flow & Earnings Growth as independent strategies, and reports numerical-correctness and overall pass rates against the ≥ 90 % target.
3. A fresh repository clone that follows the installation guide completes the investor workflow through the command line: direct/watchlist analysis (including selected Step 3.5 screens), refresh, persisted Analysis Run, concise view and detailed provenance. The same workflow through the local HTTP API is covered by the API work package's acceptance criteria.
4. CI pipeline is green on `main`.
5. Master Plan and Discovery Workbook cross-references remain consistent.
6. Temporary scaffolding and blocking TODOs are cleaned up or documented.

---

## 8. Design references

Financial semantics live in the strategy designs and [Finance Math](../../../user/FINANCE_MATH.md). Architectural rationale lives in the [Discovery Workbook](../../DISCOVERY_WORKBOOK.md). Scope exclusions remain in the relevant work package; approval history is available in Git.
