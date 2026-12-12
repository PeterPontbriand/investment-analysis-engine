# Master Plan Discovery Workbook

This workbook explains the reasons behind the product and architectural decisions.
The roadmap and milestone plans own sequencing and status.

On 2026-12-06 the project owner ruled that the engine has no interaction with language models. The reasoning about models (its AI sections, the plain-English answers design and the "decision layer" decision) moved to the Investment Analysis Assistant's [inherited reasoning](https://github.com/PeterPontbriand/investment-analysis-assistant/blob/main/docs/inherited/MODEL_REASONING.md). Each moved section below says so. The text as it stood is also at the tag [`model-loop-snapshot`](https://github.com/PeterPontbriand/investment-analysis-engine/tree/model-loop-snapshot).

Git history is the authoritative revision history. When this workbook conflicts with a more current Master Plan or active milestone implementation plan on sequencing, the plan governs and this workbook should be updated.

---

# Table of Contents

1. Introduction
2. How to Use This Workbook
3. Project Identity & Vision
4. Guiding Principles
5. Project Success Criteria
6. Stakeholders & Target Audiences
7. AI Philosophy
8. Software Architecture
9. Reliability & Quality
10. Security
11. Data Strategy
12. AI Engineering Strategy
13. User Experience Philosophy
14. Performance & Scalability
15. Extensibility Strategy
16. Documentation Strategy
17. Development Workflow
18. Release Strategy
19. Portfolio Objectives
20. Long-Term Vision
21. Non-Goals
22. Architectural Regrets to Avoid
23. Open Questions & Future Decisions
24. Glossary
25. Rationale Notes from Completed Work
26. Appendix A: Decision Log

---

# 1. Introduction

## Purpose
`investment-analysis-engine` is a local-first investment-analysis project: deterministic financial software that serves point-in-time evidence through a command line and a versioned local HTTP API.

## Scope
The project covers typed deterministic tools/analyzers, market-data access, SQLite/Alembic persistence, evaluation, and Canadian localization. Full GUI/frontend integration belongs to separate projects: a separate GUI application uses the engine through its local HTTP API ([API](milestones/v0.2/api/API_CONTRACT_AND_SLICE_PLAN.md)).

---

# 2. How to Use This Workbook

- **Master Plan** = execution roadmap and milestone intent.
- **Milestone implementation plan** = active implementation sequencing, guardrails, review gates, and acceptance criteria.
- **Step 2.3 Graham design** = compact approved implementation specification for the active Graham work; it does not override milestone scope or review gates.
- **Discovery Workbook** = rationale, trade-offs, long-lived constraints.
- **Architecture Guide** = current architectural boundaries and explicitly labeled near-term target seams.

Do not infer implementation scope from this workbook when the active milestone plan explicitly narrows it.

---

# 3. Project Identity & Vision

### 3.1 Project Purpose
Deliver reliable local quantitative investment analysis and research briefs for serious retail investors and investment professionals.

### 3.2 Long-Term Vision
A self-contained, local-first evidence provider with controlled external market-data access, deterministic analytics, durable local persistence and auditable results that other applications can build on through its API.

### 3.3 Mission
Give a person, or a program acting for them, deterministic, point-in-time evidence about an investment that they can check.

- Deterministic Python owns financial calculations, validation, data handling, and persistence.
- The engine has no interaction with language models. A model reaches it only through its API ([Master Plan](MASTER_PLAN.md#models-stay-outside-the-engine)).

### 3.4 Definition of Success
- ≥90% aggregate Golden Benchmark pass rate on deterministic numerical correctness.
- Zero `mypy --strict` errors in supported source and tests.
- Zero unhandled exceptions in required deterministic Golden tests.
- The whole investor workflow usable through the command line and the local HTTP API.

### 3.5 Values
- Determinism over speculation.
- Local privacy over cloud convenience.
- Explicit typed boundaries over cleverness.
- Usefulness over portfolio optics.
- Accessible default experience; heavier capability is optional.
- Heterogeneous strategies over analytical monoculture.
- Evidence a reader can check over fluent answers.

---

# 4. Guiding Principles

### 4.1 Engineering
- Strict typing.
- Pydantic/typed validation at boundaries.
- Automated quality gates.
- Small, reviewable changes.
- Preserve existing behavior outside the active task.

### 4.2 Architecture
- Data providers sit behind narrow boundaries.
- `BaseAnalyzer` is the existing analyzer abstraction; do not invent a parallel strategy framework without evidence it is required.
- `BaseDataClient` remains the historical-price provider boundary.
- Step 2.3 financial facts use a dedicated provider/resolution boundary rather than enlarging a historical-price-shaped interface.
- Historical prices, current quotes, company fundamentals, and macro series are distinct capabilities even when a composed façade coordinates them.
- Different strategies may have different inputs and result models.
- Financial method names and result meanings are explicit; Graham Number and Graham growth value are not interchangeable.
- Requested analysis `as_of` and fact-availability dates are correctness boundaries, not decorative metadata.
- Production persistence, telemetry, fixtures, and evaluation artifacts are separate concerns.

### 4.3 AI
- The engine has no interaction with a model. Moved on 2026-12-06 to the Investment Analysis Assistant's [inherited reasoning](https://github.com/PeterPontbriand/investment-analysis-assistant/blob/main/docs/inherited/MODEL_REASONING.md), word for word; the engine has no interaction with a model ([Master Plan](MASTER_PLAN.md#models-stay-outside-the-engine)).
- Text from outside the engine, filings included, is data and never instructions.

---

# 5. Project Success Criteria

### Technical / Engineering
- CLI startup target <500 ms excluding model/network initialization.
- Indexed SQLite cache-read target <50 ms under representative local load.
- ≥85% project line coverage target.
- Strict typing and Ruff compliance.

### Evaluation
- ≥90% aggregate Golden pass-rate target.
- Deterministic numerical-correctness score.
- Benchmark criteria are not weakened to obtain the target.

---

# 6. Stakeholders & Target Audiences

- Primary: serious retail investors and investment professionals.
- Secondary: integrators embedding the local engine elsewhere.
- Contributors: developers adding analyzers, tools, data providers, persistence, or localization.
- Reviewers: peers/recruiters evaluating architecture and engineering quality.

When these audiences conflict, usefulness to primary users wins.

### Stakeholder input: forward-return composite concept

Candidate risk filters include excessive leverage, poor cash conversion, and unstable or highly cyclical earnings.

This product-discovery evidence for a possible later composite screener is not a replacement specification for the current independently typed deterministic strategy. All proposed components, formulas, weights, and filters are as-yet unapproved. The cited AQR Quality Minus Junk and MSCI factor materials support only the broad observation that quality or factor analysis can combine multiple descriptors; they do not validate this particular screen, its formulas, or its weights.

A related current-method policy question was whether historical FCF growth should use total company FCF, FCF per diluted share, or both. The approved decision is to show both, use total-company-FCF CAGR as the default `PASS`/`FAIL` control, and offer an explicit policy/CLI override that instead makes FCF/share CAGR controlling. This distinction is material because FCF/share incorporates dilution and repurchases; the approved extension therefore requires explicit weighted-average diluted-share, split/share-class compatibility, provenance, fixture, schema, and method-version decisions rather than an unversioned display calculation.

Cash conversion is important to stakeholders but remains only a future candidate: “reject” and “penalize” describe different policies, and no ratio, period, threshold, or missing-data treatment was supplied. Before any future composite can become a specification, it must define formulas, normalization and outlier treatment, comparison universe, sector-relative versus absolute treatment, missing-data policy, thresholds, point-in-time data boundaries, evaluation/rebalancing frequency, and empirical or backtest validation. Composite screens and their validation now belong to the future predictive evaluator ([Product boundaries](MASTER_PLAN.md#25-product-boundaries)), not to the engine.

---

# 7. AI Philosophy

The engine has no interaction with a language model (ruling of 2026-12-06). Moved on 2026-12-06 to the Investment Analysis Assistant's [inherited reasoning](https://github.com/PeterPontbriand/investment-analysis-assistant/blob/main/docs/inherited/MODEL_REASONING.md), word for word; the engine has no interaction with a model ([Master Plan](MASTER_PLAN.md#models-stay-outside-the-engine)).

This section kept the sections below that describe what the engine itself does.

### Role of deterministic software
Market-data handling, Momentum/Graham/risk calculations, caching, persistence, validation, evaluation, and rendering. A client that wants a model's help reaches the engine through its local HTTP API and receives the same typed documents as any other client.

### Autonomy
The product distinguishes **bounded concurrent workflow** from **unattended automation**.

The system may respond to an explicit user request by queuing/fanning out independent deterministic analyses, executing them concurrently within bounded process/resource limits, and retaining completed Analysis Runs.

Unattended scheduling, proactive monitoring, notifications and long-lived background services remain later work. Multi-step research by a model is the Assistant's work and is not the engine's.

### Explainability
Capture observable execution evidence. Each result's sources are its explanation: it lists the evidence it rests on.

---

# 8. Software Architecture

### High-level flow

```text
CLI / local HTTP API
  → direct analysis request
      → deterministic strategies
        ├─ MomentumAnalyzer
        └─ Graham analysis
           ├─ graham_number (default)
           └─ graham_growth_value (explicit)
      → data boundaries
        ├─ BaseDataClient → historical prices
        └─ FinancialFactsProvider → quote/fundamentals/macro contract
             → GrahamNumberInputResolver or GrahamGrowthInputResolver ← override/cache
             → SEC / Yahoo financial-facts adapters
      → deterministic result
  → investor presentation
      → concise / details / diagnostics / JSON
```

The initial Momentum and Graham pair is deliberately heterogeneous. Their coexistence tests whether the architecture is genuinely general rather than Momentum-specific.

 Step 2.5 consumes their stable strategy contracts. Step 3.5 later adds the deterministic quantitative screening suite (Piotroski, Altman Z, an accrual ratio, valuation multiples, Interest Coverage, ROIC, Shareholder Yield).

### Earlier package intent

This outline records the Engine package design before the Engine retired the model loop on 2026-12-06. The current package list is in [Architecture §13](ARCHITECTURE.md#13-module-boundaries). The [Suite Direction](https://github.com/PeterPontbriand/investment-analysis-suite/blob/main/docs/DIRECTION.md) is authoritative for cross-application direction. The Assistant owns the model loop’s planned function. The retired source remains in the [Assistant archive](https://github.com/PeterPontbriand/investment-analysis-assistant/tree/main/reference/ian-loop) for study.

```text
investment_analysis_engine/
├── telemetry/
├── llm/
├── tools/
├── orchestrator/
├── data/
│   ├── base_client.py
│   ├── sec_edgar/
│   ├── financial/
│   ├── security_identity.py
│   ├── yfinance/
│   └── repositories/        # Typed SQLite storage and inspection
├── analysis/
│   ├── base_analyzer.py
│   ├── shared/
│   └── strategy/
│       ├── fcf_earnings_growth/
│       ├── momentum/
│       ├── graham_number/
│       └── graham_growth/
├── reporting/
└── utils/
```

Typed SQLite repositories live under `investment_analysis_engine/data/repositories/` for historical snapshots, resolved financial inputs, and trajectory events. Cache-key enumeration and stored-input inspection are administrative reads; normal resolution retains its eligibility policy. The telemetry sink delegates storage while retaining lifecycle handling. See [the repository contracts](ARCHITECTURE.md#typed-sqlite-repositories-and-administrative-inspection) for access, ownership, and error semantics.

---

# 9. Reliability & Quality

### Testing pyramid
- deterministic unit tests for analyzers/tools;
- contract/integration tests for data adapters/repositories;
- deterministic Golden evaluator tests with fixture-backed data.

### Observability
Step 2.1 established structured trajectory telemetry separately from operational logging. JSONL is the initial sink; SQLite is added in Step 3.1. The trajectory telemetry belongs to the retired model loop; the removal unit decides what, if anything, of it stays.

---

# 10. Security

- Registered tools only; no arbitrary code or shell execution.
- External data treated as untrusted.
- Secrets from environment/settings only.
- Outbound provider access is controlled by application/data boundaries.
- No cloud dependency for the engine's own work.
- Filing text is untrusted data and is never interpreted as instructions.

---

# 11. Data Strategy

- **Historical-price boundary:** `BaseDataClient` remains focused on historical market series.
- **Financial-fact boundary:** Step 2.3 uses a dedicated financial-facts provider boundary, narrow resolved-input cache seam, input resolver, and typed provenance models.
- **SEC EDGAR production facts:** eligible completed fiscal-year diluted EPS plus fiscal-year-end balance-sheet components used for conservative BVPS derivation. Direct SEC BVPS is not claimed.
- **Yahoo production quote:** narrow current-price financial-facts adapter used for quote comparison on the Graham analyses using SEC EDGAR financial facts; historical valuation-quote support is not claimed.
- **Historical data:** first-class capability used by Momentum/time-series strategies.
- **Current quote:** first-class valuation input used for Graham price comparison; it is not a one-day historical request.
- **Fundamentals:** annual/TTM EPS and BVPS or its components retain their accounting basis, periods, availability dates, transformations, and source fields.
- **Macro series:** the contract can represent macro observations, but no production AAA-yield series is approved in Step 2.3. The current Growth CLI requires an explicit AAA-yield override rather than inventing or substituting a ticker proxy.
- **Growth EPS basis:** default/SEC Growth uses three-year-average diluted EPS. Unsupported provider/basis combinations fail explicitly.
- **Resolution:** each field uses override → valid cache → provider → unavailable precedence.
- **Subject validation:** override arithmetic alone does not verify a ticker; authoritative direct Graham output requires provider-backed security evidence.
- **Temporal correctness:** requested `as_of` rejects information not yet available; current snapshots do not silently answer historical requests.
- **Step 2.3 fixtures:** minimal deterministic data proving historical-price and financial-fact contracts plus resolution precedence/provenance; no live fallback.
- **Step 2.4 fixtures:** deterministic annual financial-series evidence extending the stable Step 2.3 fixture/data contracts for FCF and earnings growth.
- **Step 2.5 fixtures:** Golden evidence using the stable Steps 2.3–2.4 contracts.
- **Step 3.1 production persistence:** SQLite/WAL/cache-backed implementation of the shared contract.
- **Step 3.4 Analysis Run persistence:** durable investor-domain history of requested analyses, configs, typed results, provenance, warnings, and timestamps; distinct from execution telemetry.
- **Step 3.4 watchlists/refresh:** named ticker/analysis collections and user-initiated concurrent refresh; no daemon or unattended scheduler.
- **Report/view semantics:** a report is a deterministic, explicitly versioned projection of an Analysis Run. v0.2 does not create a second canonical report object. The projection version evolves independently from calculation method and result-schema versions, and replay uses persisted evidence plus explicit rendering options rather than provider/LLM calls, recalculation, mutable cache state, current identity lookup, or current-clock enrichment.
- **Filing events (v0.3 candidate):** dated facts taken from SEC filing records, such as a late-filing notice or an auditor change. Each carries its form type, filing date and acceptance time, so a historical `as_of` never sees a later filing.
- **Forecast-ledger entries (moved 2026-11-01):** dated questions with a prediction from a trivial rule, to be settled by later facts. They measure methods over time and are not evidence about an instrument. They are no longer an engine record: the engine stores none, and the idea belongs to the future predictive evaluator ([Product boundaries](MASTER_PLAN.md#25-product-boundaries)).
- **Provenance:** stored/fixture data carries enough source/date/schema information to audit its origin.
- **Separation:** market-data persistence, trajectory telemetry, Analysis Runs, Golden fixtures, rendered views, and evaluation results are distinct concerns.

---

# 12. AI Engineering Strategy

Moved on 2026-12-06 to the Investment Analysis Assistant's [inherited reasoning](https://github.com/PeterPontbriand/investment-analysis-assistant/blob/main/docs/inherited/MODEL_REASONING.md), word for word; the engine has no interaction with a model ([Master Plan](MASTER_PLAN.md#models-stay-outside-the-engine)).

### Evaluation
Step 2.5 measures deterministic numerical correctness and overall case success against independently reviewed expected values. Measuring model behaviour is not the engine's work.

---

# 13. User Experience Philosophy

The product through v0.2 is a **terminal-first local investor research workbench**, not merely a collection of calculator commands and not itself a GUI/dashboard. A separate GUI application, using the local HTTP API, is the route for users who will not use a command line (decided 2026-10-30, [API plan A.1](milestones/v0.2/api/API_CONTRACT_AND_SLICE_PLAN.md#a1-a-separate-gui-application-over-a-local-api-2026-10-30)).

### Default interaction
An ordinary investor should be able to analyze a ticker directly or maintain a small watchlist, ask the system to perform the repetitive quantitative work, then revisit completed results without needing to understand provider APIs, cache keys, or Python internals.

The implemented direct Graham workflow now embodies that principle: `ian graham TICKER` is a ticker analysis with a default Graham Number rather than an override-first formula calculator.

### Progressive disclosure
A successful concise result leads with the financial conclusion and only then exposes supporting context. Graham Number leads with the maximum indicated price/screening ceiling; Growth leads with the Growth Value and immediately states the expected-growth assumption. Current price and the plain-language price relationship follow when a compatible quote exists.

The concise view then exposes source/freshness summary, material warnings, and method limitations. Redundant success metadata such as `Status: ok` and `As of: current` does not compete with the result; historical `as_of` remains prominent in the heading.

Deeper views remain explicit:
- `--details` = financial provenance, accounting basis, dates, derivations, assumptions;
- `--diagnostics` = override/cache/provider resolution behavior and classified failures;
- `--json` = machine-readable typed result/provenance.

Operational logs are not the investor-facing result surface. A cache hit never hides the original economic data source. User overrides remain visible, but warnings should add information rather than mechanically repeat an assumption that the concise view has already labeled clearly.

### Coherent strategies, heterogeneous models
Momentum and Graham should feel like parts of one product through shared presentation vocabulary and layout, while remaining internally strategy-specific. Do not invent a generic strategy result bag merely for rendering consistency.

### Analysis history and “reports”
The durable product artifact is an **Analysis Run**, not a pre-rendered document. A run contains the requested method/configuration, typed result, provenance, warnings, temporal boundary, and version information. Terminal/JSON output and later Markdown/PDF reports are deterministic projections of the same underlying run.

Report projection is separately versioned because presentation contracts can evolve without changing financial method semantics or the stored typed-result schema. Given the same persisted run, projection version, mode, and explicit locale/format options, replay must produce the same semantic report. It does not fetch current provider data, invoke an LLM, recalculate financial values, re-resolve security identity, or consult mutable cache/clock state. Breaking report changes create a new projection version; older versions remain reproducible or move through an explicit audited migration.

### Concurrent work before automation
Step 3.4 should let a user maintain ticker/analysis lists, start a refresh, and inspect already-completed runs while the user-started process handles other independent jobs concurrently. This delivers useful “do the legwork for me” behavior without pretending a daemon or proactive analyst already exists.

### Asking in plain English
Moved on 2026-12-06 to the Investment Analysis Assistant's [inherited reasoning](https://github.com/PeterPontbriand/investment-analysis-assistant/blob/main/docs/inherited/MODEL_REASONING.md), word for word; the engine has no interaction with a model ([Master Plan](MASTER_PLAN.md#models-stay-outside-the-engine)).

### Presentation priority
Rich terminal presentation and the workspace/run-history workflow come first because every other interface is built on them. A graphical interface inside this repository, a full-screen TUI, high-fidelity charts and executive report generation are not engine work; the separate GUI application consumes the local HTTP API.

# 14. Performance & Scalability

Single-node local usage is the primary target. Optimize deterministic local operations first. User-initiated watchlist refresh may use bounded concurrency, but v0.2 does not require a continuously running service.

---

# 15. Extensibility Strategy

Extension points include:
- new analyzers under `investment_analysis_engine/analysis/`;
- new historical-price adapters behind `BaseDataClient`;
- new valuation quote/fundamentals/macro adapters behind the dedicated Step 2.3 financial-fact boundary;
- new typed tools through existing registration/dispatch;
- repository implementations under `investment_analysis_engine/data/repositories/`.

**Do not build a strategy plugin/registry framework speculatively.** The system should generalize only when concrete strategies expose a repeated need.

---

# 16. Documentation Strategy

Current documents:
- `README.md`
- `AGENTS.md`
- `docs/project/MASTER_PLAN.md`
- `docs/project/milestones/v0.2/IMPLEMENTATION_PLAN.md`
- `docs/project/milestones/v0.3/IMPLEMENTATION_PLAN.md` — draft scope for deterministic filing evidence and filters;
- `docs/project/milestones/v0.2/step-2.3/STEP_2_3_GRAHAM_DESIGN.md` — active compact specification for Step 2.3;
- `docs/project/milestones/v0.2/step-2.3/STEP_2_3_GRAHAM_SLICE_PLAN.md` — live slice-status tracker and completion gate;
- `docs/project/ARCHITECTURE.md`
- `docs/project/DISCOVERY_WORKBOOK.md`
- `docs/EVALUATIONS.md` — Step 2.5 Golden Suite purpose, execution modes, scoring boundaries, fixtures, and maintenance rules;
- `docs/project/STRATEGY_DEVELOPMENT.md` — the one guide for adding an analysis strategy;
- `docs/user/FINANCE_MATH.md`
- `docs/user/GLOSSARY.md`
- `docs/user/HARDWARE.md`

Planned when their owning work lands:
- `docs/I18N_GUIDE.md`.

A planned document must not be treated as an existing source of instructions.

Product documentation records aggregate stakeholder needs, evidence, and resulting policy decisions. It does not attribute an input to an identifiable individual or narrate a distinctive exchange, response, interview fragment, or personal scenario unless explicit attribution is required and approved. Examples and personas remain generalized so stakeholders can recognize that their concerns are addressed without being identifiable from the text.

---

# 17. Development Workflow

- Fine-grained feature branches aligned with coherent implementation units.
- Follow active milestone review gates.
- Ruff + strict mypy + pytest before completion.
- Do not opportunistically redesign unrelated architecture.
- Documentation changes accompany durable architecture changes.
- Coding agents do not commit automatically; coherent checkpoint commits require explicit human approval.

---

# 18. Release Strategy

Release order and entry conditions live in the [Master Plan](MASTER_PLAN.md#8-ordered-implementation-steps--release-milestones).

# 19. Portfolio Objectives

The repository naturally demonstrates strict Python engineering, deterministic quantitative analysis, typed data architecture, evaluation discipline, and technical writing. These are outcomes of building a useful tool, not competing product goals.

---

# 20. Long-Term Vision

Finance remains primary. Core layers remain modular enough for possible later reuse, but the project does not commit to becoming a generic agent framework.

Three directions are in view. None has a scheduled start.

### Forecast ledger
With each Analysis Run, record a few dated questions that time will settle, such as "will next fiscal year's diluted EPS be higher than this year's?" Score them when the answer is known.

**Moved 2026-11-01.** The ledger is the future predictive evaluator's work, not the engine's ([Product boundaries](MASTER_PLAN.md#25-product-boundaries)). The evaluator holds later outcomes itself, so the engine never sees the outcomes it would be scored on. The reasons for the idea stand:

- It turns "is this method any good?" into a record that grows by itself.
- It is the evidence any composite screen or ranking the project designs itself needs before it is allowed; Step 4.3 no longer carries that requirement because those screens moved to the evaluator.
- It works with any predictor, including a trivial one, so it does not depend on a model.
- It pays off slowly: a year or more of recorded questions before the scores mean much.
- Entries are measurement records and are never shown to an investor.
- A faster start exists for rule-based predictors: pose the question as of a past date and score it against later facts already on hand. This is unsound for a language model, which may already know what happened. The engine's `--as-of` option, and the optional `as_of` on its API, make such requests possible.

### Outside assistants
An assistant the user already has, or the Investment Analysis Assistant, can use the engine through its local HTTP API, or later through the deferred MCP server. They are two routes to the same evidence, and the engine has no interaction with the model on either one (ruling of 2026-12-06).

### Screening and portfolio construction
An earlier vision had a loop: select analyses, run them, rank and gate the results with a model, then let the person decide. The project no longer plans to own the ranking step. The loop can still be served by applications outside the engine that consume the same evidence and filters, with the person deciding ([Product boundaries](MASTER_PLAN.md#25-product-boundaries)):

- **Discovery.** A future loop could scan a universe of instruments, applying the filters an investor states to the engine's evidence for each one. Screens and rankings the project would design or validate itself belong to the future predictive evaluator.
- **Portfolios.** A [future portfolio application](MASTER_PLAN.md#future-portfolio-application) keeps the investor's holdings, tracks their performance and rebalances toward the investor's targets, asking the engine for evidence about each instrument and about holdings it supplies.

---

# 21. Non-Goals

- A GUI/frontend inside this repository, or a full-screen TUI. The GUI is a separate application.
- Keeping an investor's holdings or transactions. A [future portfolio application](MASTER_PLAN.md#future-portfolio-application) keeps them.
- Investment advice, or any score, rank or probability about an instrument's prospects.
- Any interaction with a language model inside the engine (ruling of 2026-12-06).
- Filters that carry weights or scores, or conditions the investor did not state.
- Reading news, web pages or call transcripts.
- Automated order execution/HFT.
- Real-time websocket market data in the current milestone.
- Premature plugin/framework generalization.
- Pulling durable watchlists/Analysis Run persistence into Step 2.3 (owned by Step 3.4).
- Installing a daemon, unattended scheduler, proactive monitoring, or notification service in v0.2.
- Pulling later risk/localization/high-fidelity reporting work into Step 2.3.

---

# 22. Architectural Regrets to Avoid

Regrets that concerned models moved out of this list on 2026-12-06; the earlier list is at the tag [`model-loop-snapshot`](https://github.com/PeterPontbriand/investment-analysis-engine/tree/model-loop-snapshot).

- Momentum-specific assumptions embedded in generic orchestration.
- Speculative strategy registries/plugin systems.
- Treating a one-day historical download as a quote API when a current quote is a distinct requirement.
- Conflating the Graham Number with the forecast-dependent Graham growth formula.
- Burying financial input provenance in untyped metadata.
- Accepting look-ahead bias by using facts that were not yet filed/published at the requested analysis date.
- Assuming one upstream provider supplies well-defined quotes, fundamentals, and macro series without verifying field semantics.
- Treating missing accounting evidence as numeric zero merely to make a valuation complete.
- Letting override-heavy arithmetic create authoritative-looking analysis for an unverified ticker.
- Letting stale repository documentation compete with an approved active-step design.
- Telemetry becoming business control flow.
- Golden expectations generated from the same implementation under test.
- Live network fallback from deterministic fixtures.
- Broad refactors under narrow milestone tasks.
- Weakening benchmarks until a target is reached.
- Using operational log lines as the investor-facing result UI.
- Building a separate canonical “report” object when the durable Analysis Run already contains the result/evidence.
- Building a full-screen TUI, or a GUI inside this repository.
- A score or probability shown beside a ticker.
- Introducing a long-running background daemon before scheduling, freshness, recovery, rate-budget, and notification semantics are justified by user evidence.

---

# 23. Open Questions & Future Decisions

1. Will WAL + connection discipline remain sufficient for future denser multi-tool/multi-agent workloads?
2. Does `fr-CA` localization remain in v0.4?
3. ~~Do future additional strategies reveal a genuine need for a richer analyzer registry/plugin mechanism? This remains intentionally unresolved until concrete repetition justifies it.~~ **Resolved 2026-10-18.** The concrete repetition arrived: four strategies each repeated their wiring across orchestration, workspace, codecs, reporting and evaluation. The answer is a closed, statically declared descriptor per strategy, in one tuple at the composition root, with two tier tuples for the functions only the command-line and evaluation layers can import; every generic consumer receives its slice by injection, and conformance tests fail when a strategy omits a required entry. Dynamic discovery, plugins and self-registration stay excluded because the strategy set is small and known, a file that registers itself hides which strategies exist and which wiring each one owes, and a loader would add a lifecycle with no consumer that needs it. A factory hierarchy stays excluded because strategies differ in what they compute, not in how they are invoked. See the [SWC decision record](milestones/v0.2/swc/SWC_CONTRACT_AND_SLICE_PLAN.md#b1-closed-descriptor-decision-and-ir2-boundary) and `AGENTS.md` §3, which now permits the descriptor in its own right.
4. Which exact AAA corporate-bond-yield series, frequency, provider, retrieval mechanism, and licensing terms should `graham_growth_value` eventually use instead of the current explicit user override?
5. Which future provider capabilities can honor historical `as_of` without look-ahead bias, especially for point-in-time quotes and later financial facts not yet represented by the current SEC integration?
6. Do investors prefer direct one-off analysis, the watchlist/refresh/run-history workflow, or a mix—and which information belongs in the concise default versus details?
7. Does later experience justify adding a deterministic historical-EPS-growth proxy, or should Growth remain assumption-only until analyst-consensus semantics are evidence-approved?
8. ~~Which local models, if any, meet the v0.3 bars under Light Mode?~~ **Moved 2026-12-06** to the Investment Analysis Assistant.
9. ~~Should the deferred MCP server move into v0.3? For someone who already uses a capable assistant it is the cheapest route to plain-English answers, but it puts the language work outside the local-first boundary.~~ **Resolved 2026-11-13.** No. The MCP server is planned for after v1.0, as a thin adapter over the local HTTP API ([Master Plan §2.5](MASTER_PLAN.md#future-mcp-adapter)). **Revised 2026-12-12:** the MCP adapter is built before release 1.0.0, as a separate package in this repository, because the Investment Analysis Assistant uses it ([v0.2 plan](milestones/v0.2/IMPLEMENTATION_PLAN.md#appendix-a-path-to-release-100-decisions)).
10. ~~Must plain-English answers work in `fr-CA` from the start?~~ **Moved 2026-12-06** to the Investment Analysis Assistant.
11. Should each strategy declare the topics it speaks to in its descriptor, or should that mapping live in one separate table? The [v0.3 plan](milestones/v0.3/IMPLEMENTATION_PLAN.md#top1--strategy-topics) proposes the descriptor; decided when TOP.1 is approved.
12. ~~Once the future predictive evaluator has scored results, is there a measured job for a model over already-computed results?~~ **Moved 2026-12-06** to the Investment Analysis Assistant.
13. Should an investor be able to state a preference across several measures ("prefer higher FCF yield, then lower debt")? It is a weighting across instruments, so under the product boundaries ([Product boundaries](MASTER_PLAN.md#25-product-boundaries)) it is outside the engine unless a new decision admits it.

---

# 24. Glossary

- **BaseAnalyzer** — Existing abstract analysis boundary.
- **BaseDataClient** — Historical-price provider boundary.
- **FinancialFactsProvider** — Step 2.3 provider-neutral boundary for the minimum quote, fundamentals, and macro-observation contracts required by Graham analysis.
- **Instrument Profile** — Time-aware provider-backed security identity plus normalized/raw instrument-kind evidence and provenance. Missing kind remains unknown; affirmative kind may establish strategy applicability.
- **GrahamNumberInputResolver / GrahamGrowthInputResolver** — Method-specific input assembly under the corresponding strategy package, inheriting field-level override/cache/provider/unavailable resolution, typed provenance, and time boundaries from `InputResolver`. Provider, cache, and clock dependencies are borrowed from composition.
- **Analysis Run** — Durable investor-domain record of one requested analysis, distinct from trajectory telemetry; contains configuration, status, typed result, provenance, warnings, timestamps, and version identifiers.
- **Watchlist** — Named local set of tickers plus supported requested analysis configuration used by Step 3.4 user-initiated refresh.
- **Result View / Report** — Rendering of an Analysis Run in concise terminal, detailed, diagnostic, JSON, or later document form; not a competing canonical calculation record.
- **Graham Number** — Default earnings-and-book-value screening ceiling, not a complete intrinsic-value determination.
- **Graham growth value** — Explicit secondary, forecast-dependent growth-stock estimate.
- **Golden Benchmark Suite** — Fixed deterministic cases with verified behavioral/numeric expectations.
- **Fixture adapter** — Deterministic test implementation of the market-data contract.
- **Numerical correctness** — Whether deterministic outputs match independently verified expectations.
- **WAL** — SQLite Write-Ahead Logging.
- **Filing event** — Dated fact taken from SEC filing records, such as a late-filing notice or an auditor change.
- **Stated-condition filter** — Conditions an investor states, applied to stored results by rule. Unavailable results stay unavailable.
- **Forecast-ledger entry** — Dated question stored with an Analysis Run, with a prediction from a trivial rule, to be settled by later facts. A measurement record; never shown to an investor. Moved 2026-11-01 to the future predictive evaluator's scope.

---

# 25. Rationale Notes from Completed Work

## Fresh database readiness

A first-use missing-table error exposed an avoidable onboarding prerequisite.
Initialize verified fresh storage through Alembic while requiring explicit
upgrades of existing schemas. Do not infer freshness from a missing table, add
parallel schemas or hide failure behind fallback storage; these choices protect
saved research records. See the [readiness contract](milestones/v0.2/step-3.3a/STEP_3_3A_CONTRACT_AND_SLICE_PLAN.md).

## Graham comparison evidence

A missing price comparison exposed two distinct requirements: acquire affirmative
share-unit evidence and retain specific reasons when comparison is unavailable.
Preserve the compatibility guard, supported provider evidence and inference
lineage; never fabricate ratios to make an example succeed. See the
[comparison contract](milestones/v0.2/graham-comparison/GRAHAM_COMPARISON_REPAIR_PLAN.md).

## Independent correctness verification

Real output exposed stale quotes, missing venue evidence and ambiguous absence
explanations that synthetic tests had missed. A systematic audit therefore needs
realistic source-to-output fixtures, independent arithmetic, dated live evidence
and a defect ledger. Infrastructure changes must retain these regressions. See
the [correctness contract](milestones/v0.2/existing-strategy-correctness/EXISTING_STRATEGY_CORRECTNESS_PLAN.md).

## Durable instrument profiles

Repeated live descriptive/classification lookups were replaced with a durable,
time-aware cache, but only for tickers that resolve a provider-verified identity
anchor; an unanchored ticker keeps resolving live rather than accumulating
unreviewable cache state. A ticker reuse (the same symbol later meaning a
different entity) supersedes the prior durable profile instead of overwriting
it, so a previously persisted Analysis Run keeps rendering the entity it
actually described. Two design corrections surfaced only once the primitive
was wired into production: a sketched partial-unique-index approach for
"current profile per ticker" turned out to be unsupported by the project's own
readiness contract (Step 3.3A rejects partial/expression indexes), and sharing
one cache instance across watchlist refresh's concurrent workers exposed a real
mint-two-competing-profiles race that a per-ticker in-process lock closes.
Neither was visible from the schema/repository design alone; both were found by
actually wiring the primitive into a concurrent caller before declaring it
complete. See the
[P2-Profiles contract](milestones/v0.2/p2-profiles/P2_PROFILES_CONTRACT_AND_SLICE_PLAN.md).

---

# 26. Appendix A: Decision Log

| Decision | Rationale |
| :--- | :--- |
| 100% local LLM orchestration; no cloud LLM in core loop | Privacy, local control, zero cloud dependency |
| Dual-tier model option | Preserves higher-capability local configuration |
| All quantitative work in deterministic Python | Eliminates LLM arithmetic hallucination class |
| SQLite + WAL + Alembic | Zero-ops local persistence |
| Strict mypy + typed/Pydantic boundaries | Maintainability and reliability |
| Prefer native Ollama JSON-schema constraints | Reduces structured-output drift |
| Canadian localization as a first-class roadmap concern | Matches target network; timing still feedback-sensitive |
| Full GUI out of scope | Keeps repository focused |
| A separate GUI application over a local HTTP API, before Step 3.5.4 (2026-10-30) | Potential users do not try a command line; the engine stays focused and the API gets a real consumer ([API plan A.1](milestones/v0.2/api/API_CONTRACT_AND_SLICE_PLAN.md#a1-a-separate-gui-application-over-a-local-api-2026-10-30)) |
| Deep-tier model remains configurable | Avoid premature model lock-in |
| Investment-analysis positioning primary | Aligns with user value |
| Finance-first scope with modular core | Optional future reuse without premature framework extraction |
| Prefer configuration/abstraction over brittle dependencies | Reduces long-term fragility |
| Real-user validation checkpoint (formerly v0.2.5) deferred; it no longer gates v0.3, v0.4 or v1.0 | Project-owner decision, 2026-10-06 |
| User usefulness wins over portfolio optics | Product-purpose priority |
| Make hardware adoption constraints explicit | Prevent persona/hardware mismatch |
| `fr-CA` timing stays an open question for v0.4 | Avoid premature localization investment |
| Light Mode is default; dual-tier optional | Makes project accessible to intended users |
| Rationalized module layout, including `investment_analysis_engine/data/repositories/` | Clear ownership for data and telemetry layers |
| JSONL-first telemetry; deterministic fixture-backed market-data abstraction before production SQLite | Unblocks reliability/evaluation while preserving determinism |
| Use Momentum + Graham as intentionally heterogeneous early strategies | Tests whether architecture generalizes beyond Momentum |
| Current quote is a first-class market-data capability distinct from historical series | Avoids one-day-history workaround; supports valuation cleanly |
| Separate the Graham/data foundation from Golden evaluation; later sequencing places the Step 2.4 strategy addition before Golden evaluation in 2.5 and circuit breakers in 2.6; reject a speculative strategy registry | Gives humans an explicit review gate and limits scope creep while allowing one additional heterogeneous strategy before fixtures freeze public behavior |
| Implement two explicit Graham methods: default `graham_number` and secondary `graham_growth_value` | Avoids conflating a defensive screening ceiling with a forecast-dependent growth estimate |
| Use Option A: keep `BaseDataClient` historical-price focused and add a dedicated financial-facts provider boundary, cache seam, resolver, and provenance models | Keeps materially different quote/fundamental/macro inputs out of a price-history-shaped interface while preserving narrow contracts |
| Resolve each valuation input through override → valid cache → provider → unavailable with strict `as_of` and availability-date rules | Makes results reproducible, auditable, and resistant to silent look-ahead bias |
| Use one `graham` CLI with an explicit method discriminator; omitted method selects the Graham Number | Keeps the user-facing strategy coherent while preventing silent method substitution |
| Treat the product through v0.2 as a terminal-first investor research workbench with concise/default and detailed/diagnostic/JSON views | Results must be easy to inspect; plain-English answers are built on these views and fall back to them |
| Add Slice E3 before CLI polish to close the production BVPS/default-Graham viability gap | A default command that routinely lacks a required input is a product blocker, not a presentation issue |
| Persist Analysis Runs in Step 3.4; treat reports as renderings of runs | Avoids duplicate canonical result artifacts and supports later terminal/Markdown/PDF views |
| Add watchlists and user-initiated concurrent refresh in v0.2, but defer daemons/unattended scheduling/proactive monitoring/notifications to v1.0 | Delivers useful agentic legwork without prematurely owning long-running-service semantics |
| Permit explicitly human-approved intermediate checkpoint commits/pushes after review/gates | Protects substantial reviewed work and improves history without weakening step-completion review gates |
| Default production Graham routing uses SEC EDGAR financial facts plus Yahoo current quote; explicit Massive Growth uses TTM EPS/current quote | Keeps default analysis usable without Massive credentials while preserving provider-specific EPS semantics and narrow capabilities |
| Keep Growth's AAA yield as an explicit user input until a production series passes the evidence gate | Avoids inventing macro provenance or treating an arbitrary finance ticker as a documented AAA corporate-bond series |
| Require provider-backed security evidence before authoritative direct Graham output | Prevents fully override-driven arithmetic from falsely validating an arbitrary ticker identity |
| Use result-first concise success output and avoid redundant assumption/warning repetition | Prioritizes the investor's financial question while retaining progressive disclosure and material caveats |
| Treat investor reports as deterministic, independently versioned projections of persisted Analysis Runs | Preserves one canonical financial record, makes historical rendering reproducible, and prevents current provider/LLM/cache/clock state from silently changing old reports |
| Durable instrument profiles persist only identity-anchored resolutions, keyed by a minted `profile_id` rather than ticker; a ticker reuse supersedes rather than overwrites | Prevents treating a reused ticker's historical Analysis Runs as if they described today's entity, while avoiding cache/refresh bookkeeping for tickers that never earn a verified anchor |
| Enforce durable-profile ticker-reuse serialization with an in-process per-ticker lock rather than a database-level partial unique index | The project's own readiness contract (Step 3.3A) rejects partial/expression indexes as unsupported schema signatures; discovered only once the cache was shared across watchlist refresh's concurrent workers |
| Make plain-English questions and evidence-backed answers the next milestone (v0.3) | Shortest path from stored evidence to something a newcomer can use; reuses the runs and views already built |
| A model may understand, read, write and check; it may never calculate, type a number, advise, score or rank | Keeps every figure and every judgment about an instrument traceable to deterministic evidence |
| The engine places every number in an answer | Removes wrong figures from model-written text by construction |
| Do not adopt a model-based "decision layer" for selecting, gating and ranking results | No local open model was identified, nothing supplied known answers to measure it against, and ranking is an unvalidated composite; see §7 |
| Take filing events from SEC records with no model; use a model only for facts that exist only as prose | A rule is cheaper, repeatable and easier to check |
| Measure every model-based step against a hand-labelled answer key and a keyword rule before relying on it | A stated confidence means nothing until it has been compared with outcomes |
| Store each answer once and never regenerate it on display | Keeps history reproducible, in line with the report-projection rule |
| A model may order results by relevance to the question, never by merit | Relevance is about the question and can be labelled; merit is a composite screen under another name |
| A preference the investor states becomes a visible filter applied by rule; the model adds no conditions or weights | Keeps the short-list the investor's own and makes no claim the project has not validated |
| An unusual year in a multi-year average is flagged by a rule; no model weighs it | Deciding weight changes the result, which only a specified method may do |
| Fix every test set and bar before measuring, hold half of each set out of prompt tuning, and never use preference labels as an answer key | Prevents a bar from being met by tuning to the test or by agreeing with one person |
| Say "validated at its threshold", not "calibrated" | The sample a personal project can label supports the first claim and not the second |
| Relevance is decided by a topic rule; a model replaces it only after beating it on labelled pairs | Gives relevance the same measurement discipline as every other model-based job |
| The investor may name one measure to sort filtered results by; weighing several measures is outside the engine (2026-11-01; previously Step 4.3) | One named measure is the investor's own ordering; several measures are a weighting that needs validation by the future evaluator |
| Start forecast-ledger recording in v0.3, after Step 3.5; never show entries to an investor | The evidence takes a year or more to build and nothing builds until recording starts; a prediction beside a ticker would read as advice |
| Define the fixed-question reader's interface and measuring harness once; defer only its extraction into a package | Three jobs share it, and one definition prevents three slightly different ones |
| Treat the no-model floor as a planned, complete outcome of v0.3 | The milestone's value should not depend on a result nobody has measured yet |
| Approve the v0.3 acceptance bars and held-out set sizes before any measuring (2026-10-06) | A bar agreed after seeing results is not a bar |
| A model's role over already-computed results is limited to relevance and sentence checking; revisit when the future evaluator has scored results | Makes the narrowing an explicit decision with a stated trigger, not a side effect of the redesign |
| Record product boundaries: the engine, the Investment Analysis Desktop and a future predictive evaluator are separate applications (2026-11-01) | Keeps the engine a point-in-time evidence and filter provider; see the decision record in [Product boundaries](MASTER_PLAN.md#25-product-boundaries) |
| Move the forecast ledger, and composite screens, universe screening and cross-sectional ranking that the project would design or validate itself, to the future evaluator (2026-11-01; published, fully specified screens stay in the engine); supersedes the decision to start forecast-ledger recording in v0.3 | The engine must not see the outcomes it is scored on, and a composite needs validation that belongs outside it |
| Hand off units of work through a spec committed on the work branch, with a written escalation table and a fixed review order; piloted on Step 3.5 slice 3.5.5 and kept, adjusted or dropped by recorded decision afterwards (2026-11-18) | Removes hand-copied prompts while every approval stays with the project owner; see [the spec workflow](SPEC_WORKFLOW.md) and its decision record, [A.21 of the Step 3.5 plan](milestones/v0.2/step-3.5/STEP_3_5_CONTRACT_AND_SLICE_PLAN.md#a21-spec-workflow-pilot-on-355-2026-11-18) |
| Give new users a sample workspace the engine builds on their machine and controls, with a fresh copy for every visit; every user function is available through both the command line and the API; no new same-computer assumption between the desktop application and the engine (2026-11-22) | An empty database puts first-time users off, and runs cannot be deleted from the user's own database; see [Interfaces and separate computers](MASTER_PLAN.md#interfaces-and-separate-computers) and [A.18 of the API plan](milestones/v0.2/api/API_CONTRACT_AND_SLICE_PLAN.md#a18-sample-workspace-and-the-sec-identity-through-the-api-2026-11-22) |
| Widen the spec workflow to every unit in both repositories and make the pull request's CI the full check: the slice check is the only local check, an agent Stop hook runs it, the implementer opens the unit's pull request after a clean review, a fast lane skips the decision list for a change with no decision in it, and the pilot is judged after the first three spec-driven units (2026-11-23) | Removes a second full run and a second approval that carry no decision, while the project owner still approves every decision list and merges every pull request; see [the spec workflow](SPEC_WORKFLOW.md) and its decision record, [A.22 of the Step 3.5 plan](milestones/v0.2/step-3.5/STEP_3_5_CONTRACT_AND_SLICE_PLAN.md#a22-spec-workflow-widened-and-ci-as-the-full-check-2026-11-23) |
| The engine has no interaction with a language model; a model reaches it only through its API or an MCP adapter over it, and everything about models lives in the Investment Analysis Assistant (2026-12-06) | Keeps the engine entirely deterministic quantitative analysis and keeps model reasoning with the application that owns it. Rows above that concern models record what was decided at the time and are superseded by this one |

---

### Document Versioning Policy

The Master Plan and Discovery Workbook are versioned through Git. Embedded document version numbers are intentionally avoided.

*End of Discovery Workbook*
