# Investment Analysis Engine: Master Plan

This roadmap defines the product direction, release goals and engineering constraints.

The [milestone plan](milestones/v0.2/IMPLEMENTATION_PLAN.md) owns active work-package
scope and status. The [v0.3 plan](milestones/v0.3/IMPLEMENTATION_PLAN.md) holds the draft
scope of the next milestone. [Architecture](ARCHITECTURE.md) explains system boundaries;
the [Discovery Workbook](DISCOVERY_WORKBOOK.md) records rationale.

The engine has no interaction with language models (ruling of 2026-12-06). Everything about
models, plain-English questions and multi-step research is planned in the
[Investment Analysis Assistant repository](https://github.com/PeterPontbriand/investment-analysis-assistant); the rules that bind every
application are in the [Investment Analysis Suite repository](https://github.com/PeterPontbriand/investment-analysis-suite/blob/main/docs/DIRECTION.md).

## 1. Portfolio Competencies & Flagship Showcase

This repository delivers a usable local investment analysis engine while demonstrating production-grade AI systems engineering:

- **A Versioned API for Other Applications:** A local HTTP API and a command line expose every function. A desktop application, a script or an AI assistant uses the engine through them, and the engine itself contains no model.
- **Systems & Architectural Design:** Modular layering, provider abstractions, and clean separation of concerns.
- **Data Engineering & Persistence:** Transactional SQLite storage, schema migration versioning, data quality gates, and local caching pipelines.
- **Quantitative Financial Modeling:** Mathematical rigor across materially different analytical strategies, including the Graham Number screening ceiling, a separate forecast-dependent Graham growth estimate, market-price momentum, historical free-cash-flow and earnings-growth analysis, the Step 3.5 quantitative screening suite (Piotroski F-Score, Altman Z-Score, the accrual ratio, EV/EBITDA & FCF Yield, Interest Coverage, ROIC / Incremental ROIC, and Shareholder Yield), and later valuation multiples and risk metrics. Analytical strategies are deterministic Python capabilities exposed through typed, swappable interfaces rather than model-specific reasoning.
- **Production Quality & Security:** Defensive static typing (`mypy --strict`), automated unit testing, dependency auditing, and local network isolation.
- **Localization (i18n):** Deep internationalization for Canadian financial standards (`en-CA` / `fr-CA`).

Illustrative use case: An investor adds a ticker to a local watchlist or analyzes it directly, lets the system perform the repetitive quantitative work, and later inspects concise results, detailed provenance, and completed analysis history before deciding what deserves further research.

*(These competencies are the natural output of building something genuinely useful — not a separate target to design toward.)*

---

## 2. High-Level System Architecture

### Today

```text
┌────────────────────────────────────────────────────────────────────────────┐
│     Command line and versioned local HTTP API (desktop application,        │
│                  scripts, any other client)                                │
│ direct analysis · watchlists (Step 3.4) · run history · result views       │
└───────────────────────────────┬────────────────────────────────────────────┘
                                │
                                ▼
                     Typed Tool / Analysis Dispatch
                                │
          ┌─────────────────────┼─────────────────────┐
          ▼                     ▼                     ▼
 Momentum analysis        Graham analysis       FCF / earnings growth
 historical prices    number / growth methods   annual financial facts
          │                     │                     │
          │              resolved typed inputs        │
          │                     ▲                     │
          │              InputResolver ◄──────────────┘
          │         override → cache → provider
          │                     │
          ▼                     ▼
   BaseDataClient       Financial-fact providers
 historical prices    quote / fundamentals / macro
          │                     │
          └─────────────┬───────┘
                        ▼
             SQLite / durable cache (Step 3.1)
                        │
                        ▼
            Analysis Run library (Step 3.4)
                        │
                        ▼
       concise · details · diagnostics · JSON views
```

Momentum, Graham, the Step 2.4 Free Cash Flow & Earnings Growth strategy, and the Step 3.5 quantitative screening suite are intentionally **heterogeneous**. They share the existing tool-dispatch environment and a coherent investor-facing presentation language, but they do not require a common internal result shape. The project must not introduce a speculative strategy/plugin/registry framework or giant generic `AnalysisResult` merely to make the strategies look alike.

Step 2.3 established Graham's method, input-resolution, production-provider, and terminal-presentation foundations.  Step 2.5 evaluates the resulting stable v0.2 deterministic strategy/tool contracts. Step 3.1 adds durable production persistence/cache. Step 3.4 adds the local research workspace: watchlists, user-initiated concurrent refresh, and a durable Analysis Run library. Step 3.5 adds the deterministic quantitative screening suite.

## 2.5 Product boundaries

Separate applications divide the work. Each does one job and talks to the others only through a stated route. The suite-wide record of every application, what it must not do and how it reaches the others is in the [Investment Analysis Suite repository](https://github.com/PeterPontbriand/investment-analysis-suite/blob/main/docs/PRODUCT_BOUNDARIES.md); the project owner's rulings that concern several applications are in its [direction record](https://github.com/PeterPontbriand/investment-analysis-suite/blob/main/docs/DIRECTION.md). This section keeps what binds the engine itself.

**Investment Analysis Engine (IAN).** It computes deterministic, point-in-time evidence for an instrument, keeps it as Analysis Runs, and lets an investor filter on it. It serves the versioned [local HTTP API](milestones/v0.2/api/API_CONTRACT_AND_SLICE_PLAN.md) and calls no other application. It must not:

- generate trading signals or orders;
- simulate portfolios or backtests;
- keep an investor's holdings or transactions;
- score its own predictions, or show an investor any outcome it is later measured against;
- design, weight or validate its own composite scores or rankings; or
- interact with a language model in any way.

IAN implements published, fully specified methods, such as the Piotroski F-Score's nine tests, exactly as specified, and makes no claim that they predict anything.

The Investment Analysis Desktop is the GUI application recorded in [API plan A.1](milestones/v0.2/api/API_CONTRACT_AND_SLICE_PLAN.md#a1-a-separate-gui-application-over-a-local-api-2026-10-30); it reads and acts only through the engine's local HTTP API. The engine may also serve current descriptive details of a company, such as its description and website, labelled as not evidence; no analysis, run, strategy or filter reads them ([API plan A.28](milestones/v0.2/api/API_CONTRACT_AND_SLICE_PLAN.md#a28-company-details-of-a-ticker-2026-11-29)).

### Models stay outside the engine

Ruled by the project owner on 2026-12-06. The engine has no interaction with language models. A model reaches it only through its versioned local HTTP API, or through an [MCP adapter](#future-mcp-adapter) built on that API, exactly as any other client does. The engine stays entirely deterministic quantitative analysis. Consequences, also ruled on 2026-12-06:

- A model's reading of a filing is not engine evidence.
- Answer Records, if they exist, live in the assistant application's own store, never in the engine's database.
- Executive PDF reporting, plain-English questions and multi-step research are not engine work.
- The Light Mode step and two of the v0.2 exit criteria left the engine; the [v0.2 plan](milestones/v0.2/IMPLEMENTATION_PLAN.md#decision-record-light-mode-and-model-work-left-the-engine-2026-12-06) records it.

The plans, principles and reasoning that concerned models, and the loop code, are kept in the Investment Analysis Assistant repository. The last engine commit that holds the loop is tagged [`model-loop-snapshot`](https://github.com/PeterPontbriand/investment-analysis-engine/tree/model-loop-snapshot). The engine's own copy is removed by the model-code removal unit in the [v0.2 sequence table](milestones/v0.2/IMPLEMENTATION_PLAN.md#sequence-and-status).

### Interfaces and separate computers

Approved by the project owner on 2026-11-22.

1. **Every interface offers every function.** Every function the engine offers a user is available through both the command line and the versioned local HTTP API, so a person, or an agent acting for them, can use the command line, the desktop application or the API interchangeably. The [local HTTP API rules](ARCHITECTURE.md#local-http-api-rules)' "one front door" applies it to the API. `ian serve` itself is the named exception.
2. **No new same-computer assumption.** Every new interaction between the desktop application and the engine goes through the API. None goes through environment variables, files or command-line calls, apart from starting `ian serve`. Today the desktop application starts `ian serve` itself and reads its port and token from standard output, and the engine accepts only local connections with a per-launch token and no TLS. Those are deliberate local-only choices; serving another computer is a separate future work package, not a change made in passing.
3. **The engine controls its storage.** No document or output names a storage path that a client is expected to act on, so a future database other than SQLite keeps every interface working. The sample workspace ([API.20](milestones/v0.2/api/API_CONTRACT_AND_SLICE_PLAN.md#api20--sample-workspace)) is the first feature built this way.

### Future portfolio application

The portfolio application is a planned future application. It is unscheduled, has no repository and has no name yet. Two rules bind it, and bind the engine's side of the route:

1. Its only route into IAN is the versioned local HTTP API: no database reads and no Python imports.
2. Holdings stay with it. IAN keeps no record of an investor's holdings or transactions. It receives holdings only as input to a request, for evidence that depends on them, such as look-through aggregation or concentration.

Its user interface and whether a saved Analysis Run of evidence computed from holdings keeps those holdings as its input are decided when the work that needs them starts. The [suite record](https://github.com/PeterPontbriand/investment-analysis-suite/blob/main/docs/PRODUCT_BOUNDARIES.md#future-portfolio-application) holds the rest.

### Future MCP adapter

An MCP (Model Context Protocol) adapter would let an assistant the investor already uses call the engine. It is the route a model takes into the engine. It is built before release 1.0.0, as a work package of the [v0.2 plan](milestones/v0.2/IMPLEMENTATION_PLAN.md#sequence-and-status). It is a separate package in this repository, with its own wheel that the engine's release tag builds. It imports nothing from `investment_analysis_engine`, so the engine package itself still has no interaction with a model. Three rules bind it:

1. Its only route into IAN is the versioned local HTTP API, started and authenticated as any client starts `ian serve`: no database reads and no Python imports.
2. Each tool it offers is one API operation, with that operation's inputs, documents and reason codes. It adds no calculation, ranking or wording of its own.
3. It offers reads freely. An operation that changes stored data or starts a refresh runs only after the assistant's host confirms it with the investor.

Changes to the API follow the [local HTTP API rules](ARCHITECTURE.md#local-http-api-rules), which keep the adapter a thin layer.

### Decision records

The product-boundary decisions of 2026-11-01 (the engine stays a point-in-time evidence and filter provider; predictive testing belongs to a separate future evaluator; per-instrument risk measures stay in the engine) and the portfolio decision of 2026-11-24 are kept word for word in the [suite record](https://github.com/PeterPontbriand/investment-analysis-suite/blob/main/docs/PRODUCT_BOUNDARIES.md#decision-record-product-boundaries-2026-11-01). The rule they state for the engine is [design principle 18](#3-core-design-principles).

---

## 3. Core Design Principles

1. **Deterministic Execution, No Models in the Engine:** Math, caching and data processing run in native Python functions. The engine has no interaction with language models; a model reaches it only through the versioned local HTTP API or an MCP adapter over it ([Product boundaries](#25-product-boundaries); ruling of 2026-12-06).
2. **Local-First & Isolated by Default:** No cloud dependencies for the engine's own work; network outbound calls require an explicit local cache miss and pass through an outbound guardrail.
3. **Observable & Auditable by Default:** Every result keeps its provenance, and human-oriented operational logging is a separate concern. The engine records no machine-readable run telemetry (removed with the model loop; [v0.2 plan record](milestones/v0.2/IMPLEMENTATION_PLAN.md#414-telemetry-removal-suite4)).
4. **Moved.** Native schema enforcement on model output concerned the model loop. See [the Assistant's inherited principles](https://github.com/PeterPontbriand/investment-analysis-assistant/blob/main/docs/inherited/MODEL_PRINCIPLES.md). The engine's own boundary rule is the [local HTTP API rules](ARCHITECTURE.md#local-http-api-rules).
5. **Fail Safely & Gracefully:** Classify failures into transient retries vs. hard boundaries; surface clear diagnostic traces rather than unhandled crashes.
6. **Configurability over Brittle Dependencies:** Prefer clean abstractions and configuration so third-party libraries or engines can be swapped without cascading changes.
7. **Moved.** Light Mode concerned running a local model and left the engine on 2026-12-06 ([v0.2 plan record](milestones/v0.2/IMPLEMENTATION_PLAN.md#decision-record-light-mode-and-model-work-left-the-engine-2026-12-06)).
8. **Heterogeneous Strategy Independence:** Financial-analysis strategies remain independently typed and deterministic. The runtime, data layer, and evaluation harness must not assume that every financial-analysis request is a Momentum request or force materially different strategies into one shape.
9. **Method and Assumption Explicitness:** The Graham Number and forecast-dependent Graham growth value are separate methods. Outputs identify the selected method, input basis, and applicability; the growth method never invents a growth rate. Historical FCF/earnings-growth metrics likewise identify their period basis and do not masquerade as forecasts.
10. **Point-in-Time Data Integrity:** Financial inputs are resolved as of the requested analysis time, carry auditable provenance, and fail unavailable when a provider cannot support the requested historical boundary without look-ahead.
11. **Progressive Disclosure for Investors:** Default output answers the investment question concisely; detailed provenance, resolution diagnostics, and machine-readable output remain one explicit option away. Operational logs are not the investor-facing presentation surface.
12. **Bounded Work Before Unattended Automation:** v0.2 may queue and concurrently execute deterministic analyses in response to a user request and retain completed results. Unattended scheduling, proactive monitoring and notifications remain later work.
13. **Time-Aware Security Identity:** A ticker is a venue-scoped, reusable display identifier rather than permanent issuer or instrument identity. Investor views retain the ticker plus best-effort instrument identity and its resolution time; persisted historical runs keep the identity snapshot used at execution instead of silently relabeling an old result through a later ticker lookup.
14. **Deterministic, Versioned Investor-Report Projection:** An investor report is a reproducible projection of a persisted Analysis Run, not a new calculation or canonical result. Projection versions evolve independently from strategy method and result-schema versions, and historical rendering never fetches current provider data.
15. **Moved.** Plain-English answers are the Investment Analysis Assistant's work. See [its inherited principles](https://github.com/PeterPontbriand/investment-analysis-assistant/blob/main/docs/inherited/MODEL_PRINCIPLES.md).
16. **Evidence, Not Advice:** The engine does not tell anyone to buy, sell or hold, and it attaches no score, rank or probability to an instrument's prospects. A published screen's score, such as the F-Score, describes that screen's own rule and is not a statement about the instrument's prospects. Testing whether a method predicts anything belongs to the future evaluator ([Product boundaries](#25-product-boundaries)), not to the engine.
17. **Moved.** Measuring model-based steps is the Assistant's work. See [its inherited principles](https://github.com/PeterPontbriand/investment-analysis-assistant/blob/main/docs/inherited/MODEL_PRINCIPLES.md).
18. **A Point-in-Time Evidence and Filter Provider:** The engine's role is to provide point-in-time evidence and filters, for example "only allow an equity where Graham passes and Momentum is bullish as of date T", not to be a trading-signal or order-generation system. IAN does not: generate trading signals or orders; simulate portfolios or backtests; score its own predictions; design, weight or validate its own composite scores or rankings. IAN implements published, fully specified methods, such as the Piotroski F-Score's nine tests, exactly as specified, and makes no claim that they predict anything. The wording originates in [the IR plan's section 6](milestones/v0.2/integration-readiness/IR_CONTRACT_AND_SLICE_PLAN.md#6-background-origin-of-this-work-package); the boundary to the other applications is in [Product boundaries](#25-product-boundaries).

---

## 4. Hardware

The engine runs on an ordinary computer and needs no GPU and no model; see [Hardware](../user/HARDWARE.md). Hardware tiers for running a local model belong to the Investment Analysis Assistant and are kept in [its inherited principles](https://github.com/PeterPontbriand/investment-analysis-assistant/blob/main/docs/inherited/MODEL_PRINCIPLES.md).

---

## 5. Security & Isolation Model

- **Tool Execution Boundaries:** Tools operate on explicit typed parameters. No dynamic string evaluation (`eval()`) or raw shell command invocation.
- **Outbound Network Guard:** All remote calls (e.g., `yfinance`) are routed through a single outbound client wrapper enforcing rate limits, local cache checks, and domain whitelisting.
- **Filesystem Constraints:** File outputs (reports, logs) are restricted to designated subdirectories (`/reports`, `/logs`, `/data`).
- **Untrusted External Data:** Text from providers and filings is data. It is validated and typed, and is never interpreted as instructions or executed.
- **Secret Management:** Sensitive parameters and API keys are ingested via environment variables managed by Pydantic BaseSettings, never hardcoded or committed.

---

## 6. Failure Taxonomy & Handling Strategy

```text
               ┌─────────────────────────────────┐
               │         System Failure          │
               └────────────────┬────────────────┘
                                │
        ┌───────────────────────┴───────────────────────┐
        ▼                                               ▼
┌───────────────────────────────┐               ┌───────────────────────────────┐
│     Transient / Recoverable   │               │   Non-Recoverable / Fatal     │
├───────────────────────────────┤               ├───────────────────────────────┤
│ - Provider Timeout            │               │ - Database Corruption         │
│ - Locked Database             │               │ - Missing Ticker Data         │
│ - Rate-Limited External API   │               │ - Unsupported As-Of Boundary  │
├───────────────────────────────┤               ├───────────────────────────────┤
│ Action:                       │               │ Action:                       │
│ Safe retry with error context │               │ Halt step, log audit trace,   │
│ up to max-retry threshold.    │               │ emit human-readable diagnostic│
└───────────────────────────────┘               └───────────────────────────────┘
```

---

## 7. Configuration Strategy

System settings are managed through the project's centralized `ProjectSettings` model in `investment_analysis_engine/config/__init__.py`, using `pydantic-settings` and environment-variable overrides.

- **Execution Limits:** Max transient retries (default: 3) and timeouts; later reliability work may add more explicit limits.
- **Cache & Database:** SQLite connection path and later persistence/cache settings.
- **Localization:** System default locale (`en-CA` / `fr-CA`), Currency defaults (`CAD`).
- **Operational Logging:** `investment_analysis_engine/utils/logger_util.py` routes every logger's records at the configured level and above to one rotating log file (`app.log` in the per-user log folder by default) and writes nothing to the terminal. It uses configurable log level, file name, maximum file size, backup count, encoding, and time-based rotation settings.

---

## 8. Ordered Implementation Steps & Release Milestones

| Order | Release | Status | Completed |
| :--- | :--- | :--- | :--- |
| 1 | [v0.1 — orchestration](#milestone-v01-core-orchestration-engine) | Complete | 2026-07-31 |
| 2 | [v0.2 — analysis and research workspace, ends with release 1.0.0](milestones/v0.2/IMPLEMENTATION_PLAN.md#sequence-and-status) | Complete | 2026-12-28 |
| 3 | [Strategy growth, after release 1.0.0](#strategy-growth) | In progress | |
| 3A | [Engine host and failover, after release 1.0.0](milestones/engine-host/ENGINE_HOST_CONTRACT_AND_SLICE_PLAN.md#2-sequence-and-status) | In progress | |
| 4 | [Filing evidence and filters, after release 1.0.0](#milestone-v03-deterministic-filing-evidence-and-filters) | Planned | |
| 5 | [Analytics expansion and localization, after release 1.0.0](#milestone-v04-analytics-expansion--canadian-localization) | Planned | |
| 6 | [v1.0 — continuous verification](#milestone-v10-continuous-verification) | Retired | |

**Release 1.0.0.** Milestone v0.2 ends with engine release 1.0.0, the first release that is not a pre-release. The project owner decided this on 2026-12-12; the decisions are in the [v0.2 plan](milestones/v0.2/IMPLEMENTATION_PLAN.md#appendix-a-path-to-release-100-decisions). The work after 1.0.0 has no milestone numbers: the packages above are released as `1.x` versions, and the use of the Investment Analysis Assistant sets their order. The headings v0.3 and v0.4 below keep their names so that links to them still work. The milestone "v1.0 — continuous verification" is retired, because its only step is already met.

**Carry into the next release (after 1.2.0).** The change that prepares the next engine release reads this list. The change that completes an item removes it.

- **The website's installation page.** The [published page](https://peterpontbriand.github.io/investment-analysis-suite/docs/installation.html) comes from release 1.2.0. Its section "A computer that stays on" still ends with a paragraph about one example device. The paragraph left [the guide](../user/INSTALLATION.md#a-computer-that-stays-on) on 2026-12-29, because the documents name no hardware brand or model. The page changes when the Suite catalogue lists the next engine release. After that, open the page and check that the paragraph is gone.

**Work-package identifiers.** Within an active milestone's own implementation plan, most
work-package rows follow the roadmap's own decimal Step/Slice numbering (`2.3`, `3.3A`, ...).
A smaller number of rows instead use a short, milestone-scoped letter code, reserved for work
that does not fit neatly as a sub-number of one existing Step — typically because it cuts across
several existing Steps (a refactor, an audit) or was identified mid-milestone rather than planned
from the start. A bare `Issue #NN` reference is a GitHub issue folded into a work package's scope,
not a code in this scheme. Within any one lettered or numbered work package, its own contract
document may further divide implementation into slices (`Slice A`, `Slice B1`, ...) — a
convention local to that one document, not a project-wide identifier. Each milestone's own
implementation plan defines, lists, and links its current letter codes; consult that plan for what
a specific code stands for, rather than expecting this document to enumerate them.

Milestone v0.3 uses letter codes (`FR`, `TOP`, `FLT`) because it was planned after Steps 4–7 had been numbered. Steps 4–7 keep their numbers, so existing references to them still hold. Steps 6 and 7 left the engine on 2026-12-06 (see Milestone v1.0), so their numbers are not reused.

### **Milestone v0.1: Core Orchestration Engine**

Complete. These steps built the model loop that the 2026-12-06 ruling retired from the engine ([Product boundaries](#25-product-boundaries)); the record stays as history.


#### Step 1: Local Orchestration Engine & Structured Tool Dispatch
* **Step 1.1: Environment Config & Core LLM Client**
* **Step 1.2: Pydantic Tool Definition & Parsing Layer**
* **Step 1.3: Asynchronous Orchestration Loop & Message Context**

### **Milestone v0.2: Reliability, Observability, Strategy Generalization, Data Persistence & Investor Workflow**

Deliver deterministic financial analyses with provenance, reliable local execution,
persistent research records and a usable investor workflow through the command line and the API. The
[implementation plan](milestones/v0.2/IMPLEMENTATION_PLAN.md) owns work-package
scope, sequencing and status; its companion contracts supply technical detail.

The [research-workspace contract](milestones/v0.2/step-3.4/STEP_3_4_CONTRACT_AND_SLICE_PLAN.md) defines watchlist, Analysis Run, replay and refresh interfaces with bounded implementation slices.

The [local HTTP API](milestones/v0.2/api/API_CONTRACT_AND_SLICE_PLAN.md) lets a separate GUI application use the engine. A new user installs the suite installer, which installs the engine and then the applications that the user chooses ([suite installer decisions](milestones/v0.2/IMPLEMENTATION_PLAN.md#appendix-d-suite-installer-decisions)); the CLI remains supported.

### **Milestone v0.3: Deterministic Filing Evidence and Filters**
**Entry condition:** release 1.0.0 is out and the project owner approves the items. This work has no milestone number of its own any more; it is released in `1.x` versions.

Candidate additions to the engine's deterministic evidence. The [v0.3 plan](milestones/v0.3/IMPLEMENTATION_PLAN.md) owns work-package scope and order; it is a draft, and no item is scheduled.

| Work package | What it delivers |
| :--- | :--- |
| **FR.1 — Filing events** | Dated warning signs taken from SEC filing records: late-filing notices, auditor changes, non-reliance statements, amended annual reports. |
| **FR.3 — Keyword filing rules** | Fixed rules over named parts of named filings for facts that exist only as prose, such as going-concern doubt, with the matched passage quoted. |
| **TOP.1 — Strategy topics** | Each strategy declares the topics it speaks to; the local HTTP API serves them. |
| **FLT.1 — Stated-condition filter** | An operation that applies an investor's stated conditions, joined by "and", to stored results by rule, with one optional measure to sort by. |

**Not in this milestone:** advice; any score, rank or probability about an instrument; anything that involves a model. The plain-English question work this milestone once held moved to the [Investment Analysis Assistant](https://github.com/PeterPontbriand/investment-analysis-assistant/blob/main/docs/inherited/V0_3_PLAN.md) on 2026-12-06.

### **Milestone v0.4: Analytics Expansion & Canadian Localization**
**Entry condition:** release 1.0.0 is out. Its order against the other work after 1.0.0 is set later. This work has no milestone number of its own any more; it is released in `1.x` versions.

#### Step 4: Analytical Expansion & Quantitative Modeling
Momentum, Graham, Free Cash Flow & Earnings Growth, the Piotroski F-Score and the Altman Z-Score are already established, and the other Step 3.5 screens are planned in [Strategy growth](#strategy-growth). Step 4 expands the analytical library rather than introducing the first fundamental screens. New strategies remain independently specified, deterministic, and strongly typed; the roadmap does not treat a broad named-investor philosophy as an implementable strategy unless it is decomposed into explicit, testable analytical rules.

* **Step 4.1: Additional Fundamental Valuation Multiples & Screening Analyzers:** Add deterministic fundamental and relative-valuation screens using the existing typed analysis and financial-fact boundaries.
  * **Price-to-Cash-Flow and Price-to-Free-Cash-Flow Screens (`P/CF` & `P/FCF`):** Implement analyzers evaluating market capitalization against operating cash flow (`P/CF = Market Cap / Operating Cash Flow`) and free cash flow (`P/FCF = Market Cap / FCF`). These are valuation multiples/screens rather than intrinsic-value models.
  * **Free-Cash-Flow Reuse:** Reuse the Step 2.4 canonical FCF definition (`FCF = CFO - CapEx`), CapEx sign normalization, period-alignment rules, provenance, and edge-case semantics rather than defining a competing FCF calculation. Broader FCF variants or discounted-cash-flow models require separate explicit specification.
  * **Candidate Independent Analyses:** Subject to separate product-policy approval and data evidence, consider independently typed deterministic analyses for cash-conversion quality; point-in-time estimate revisions; growth-adjusted cash-flow valuation; and leverage and earnings stability. FCF/share growth is owned by Step 2.4. These candidates do not define a composite method. ROIC and incremental ROIC, formerly a candidate here, moved into Step 3.5 on 2026-09-30. See the [Evidence Provider Roadmap](EVIDENCE_PROVIDER_ROADMAP.md) for further, less-developed candidates beyond this list.
  * **Data & Resolution Seam:** Reuse and extend the financial-fact boundary established in Steps 2.3–2.4 rather than adding provider-specific retrieval logic to the analyzer.
* **Step 4.2: Additional Technical Indicators:** Expand beyond the initial SMA/crossover Momentum implementation (for example RSI/EMA/MACD only when explicitly selected and specified).
* **Step 4.3: Risk Metrics:** Add per-instrument risk measures, for example beta (planned first, in the [Market beta plan](milestones/strategy-growth/MARKET_BETA_PLAN.md)), maximum drawdown and volatility, as ordinary deterministic analyses in the engine, independently typed like every other strategy. The Investment Analysis Desktop can show results side by side; the engine does not merge independent strategy outputs into unified typed models. Composite screens, universe screening and cross-sectional ranking that the project would design or validate itself, with their empirical validation, move to the future predictive evaluator (published, fully specified screens stay in the engine); see [Product boundaries](#25-product-boundaries). No analysis in the engine ranks instruments by its own judgment: that would be an unvalidated composite under another name.

#### Step 5: Localization Engine for Canadian Markets (en-CA / fr-CA)
* **Step 5.1:** i18n core framework.
* **Step 5.2:** Localized financial/currency formatters.
* **Step 5.3:** Locale-aware reporting text and compliance disclaimers.
* Canadian market data (Canadian tickers, SEC filer links, currency conversion) is the v0.2 work package [CAN](milestones/v0.2/canadian-listings/CAN_CONTRACT_AND_SLICE_PLAN.md), not this step.

### Strategy growth

Work after release 1.0.0. It adds strategies one at a time, and the use of the Investment Analysis Assistant sets their order. The project owner decided on 2026-12-12 that Step 3.5 ends with release 1.0.0 ([Step 3.5 plan A.28](milestones/v0.2/step-3.5/STEP_3_5_CONTRACT_AND_SLICE_PLAN.md#a28-step-35-ends-at-release-100-2026-12-12)). The candidates are:

- Market beta, the first Step 4.3 risk measure and the first strategy after release 1.0.0. The future portfolio application needs it for portfolio beta. The project owner approved its plan on 2026-12-17: the [Market beta plan](milestones/strategy-growth/MARKET_BETA_PLAN.md);
- Portfolio beta, the first strategy of a new family of portfolio analyses that take holdings in a request, with a job core shared with refreshes, after release 1.1.0 and shipping in release 1.2.0. The project owner approved its plan on 2026-12-29: the [Portfolio beta plan](milestones/strategy-growth/PORTFOLIO_BETA_PLAN.md);
- the Step 3.5 rows not built before 1.0.0: valuation multiples, Interest Coverage and ROIC (3.5.5), the accrual ratio (3.5.4b) and Shareholder Yield (3.5.6), with their Golden Suite cases (3.5.7). Their specifications stay in the [Step 3.5 plan](milestones/v0.2/step-3.5/STEP_3_5_CONTRACT_AND_SLICE_PLAN.md#2-sequence-and-status);
- ETF aggregation ([P2-ETF](milestones/v0.2/IMPLEMENTATION_PLAN.md#47a-p2--durable-instrument-profiles--etf-aggregate-fcf-growth)), which still needs its own provider-evidence and product-policy decision;
- the candidates of Step 4.1 below.

A new strategy is an additive change, so it ships in a `1.x` release. Release 1.1.0 holds Market beta, the exchange-rate endpoint that Investment Analysis Portfolio needs, agent skills for contributors and explanations of unavailable tests and metrics: the [release 1.1.0 plan](milestones/release-1.1/RELEASE_1_1_CONTRACT_AND_SLICE_PLAN.md). The [simulated contributor run](SIMULATED_CONTRIBUTOR_RUN.md) is deferred to a future milestone (project owner, 2026-12-29).

### **Milestone v1.0: Continuous Verification**
**Retired on 2026-12-12.** Its only step, 6.3, is met: the canonical Golden Suite runs inside pytest on every pull request and every push to `main`. The text below is kept as history.

#### Step 6.3: Continuous Golden-Suite Evaluation Gate
* A continuous gate that runs the deterministic Golden Suite (numerical correctness against independently reviewed expected values) using the Step 2.5 benchmark infrastructure.

Steps 6.1 and 6.2 (multi-step planner, self-correction and proactive-monitoring guardrails) and Step 7 (plotting and executive Markdown/PDF reports) left the engine on 2026-12-06. They now belong to the Investment Analysis Assistant and to whatever serves as its interface; their text is kept word for word in its [inherited document](https://github.com/PeterPontbriand/investment-analysis-assistant/blob/main/docs/inherited/V1_0_STEPS_6_AND_7.md). A gate on model behaviour is the Assistant's.

---

## 9. Performance & Quality Targets

| Category | Metric | Target Threshold |
| :--- | :--- | :--- |
| **Code Quality** | Type Coverage | Zero mypy (`mypy --strict`) errors in supported source code and tests |
| **Code Quality** | Annotation Completeness | 100% typed public interfaces |
| **Testing** | Unit Test Line Coverage | ≥ 85% project-wide (`pytest --cov=investment_analysis_engine`) |
| **Accuracy** | Golden Suite Pass Rate | ≥ 90% aggregate pass rate on deterministic numerical correctness |
| **Performance** | CLI Startup Latency | < 500 ms (excluding network access) |
| **Performance** | SQLite Query Latency | < 50 ms (indexed local cache lookup under representative single-user workload) |
| **Reliability** | Unhandled Exceptions | 0 on golden test suite |
| **Adoption** | Investor workflow (analyze/watchlist → refresh → stored run → concise/details/provenance) documented and smoke-tested through the command line and the API | Required before Milestone v0.3 |

---

## 10. Operational Risk Register & Mitigations

| Risk Event | Potential Impact | Architectural Mitigation Strategy |
| :--- | :--- | :--- |
| **External API Changes (`yfinance`)** | Upstream data fetch failures or field-semantic drift | Keep historical prices and financial facts behind narrow provider boundaries; validate fields and provenance; rely on the appropriate cache where available. |
| **Point-in-time look-ahead** | Historical analysis accidentally consumes facts published later | Enforce `as_of` at resolution time, record observation/publication/availability timestamps, and return unavailable when a provider cannot answer safely. |
| **Database Lock / Concurrency Latency** | DB timeouts during concurrent analysis work | Enforce SQLite Write-Ahead Logging (WAL) mode and single-writer/multi-reader connection pooling. |
| **User-facing architecture remains developer-shaped** | Users can run the software but cannot quickly understand or revisit results | Use concise investor-facing presentation, progressive disclosure, durable Analysis Runs, and Step 3.4 watchlist/run browsing. |

---

## 11. CI/CD Pipeline & Automated Quality Gates

Every Pull Request must pass the following automated GitHub Actions pipeline before merge approval. Dependabot pull requests are never merged: reapply the same version bump on a project branch, and Dependabot then closes its own pull request. Commits on `main` are authored by project contributors only.

1. **Lint & Code Style:** `ruff check . && ruff format --check .`, plus the Markdown checks `scripts/check_doc_links.py`, `scripts/check_sequence_tables.py`, and `scripts/check_package_dependencies.py`, and the database boundary check `scripts/check_database_boundary.py`, and the additive-change check `scripts/check_api_additive.py`
2. **Strict Static Analysis:** `mypy --strict`, over the folders listed in the `[tool.mypy]` section of `pyproject.toml`
3. **Unit Tests & Coverage:** `pytest --cov=investment_analysis_engine --cov-report=term-missing`
4. **Security & Dependency Audit:** `uv audit` / `pip-audit` for known vulnerabilities.
5. **Golden Suite Evaluation:** Headless deterministic execution of the Step 2.5 Golden Suite.

---

## 11.5 Strategy/Data Contracts & Golden-Test Determinism

The project distinguishes these related but separate concerns:

1. **Operational logs** answer what happened operationally.
2. **Historical-price and financial-fact contracts** define what deterministic analytics may request.
3. **Golden fixtures** provide immutable deterministic evidence for benchmark execution.
4. **Production persistence/cache** provides durable market/fundamental data storage beginning in Step 3.1.
5. **Evaluation results** record whether a benchmark run produced the correct deterministic result.
6. **Analysis Runs** are durable investor-domain records of requested analyses, configurations, typed results, provenance, warnings, status, and timestamps; Step 3.4 owns this product-facing history.
8. **Result views/reports** are deterministic, explicitly versioned projections of an Analysis Run in concise terminal, detailed, diagnostic, JSON, or later Markdown/PDF form. In v0.2 a report is not a second canonical persisted result object. Projection versions evolve independently from calculation method and result-schema versions; historical projections use only persisted run evidence and explicit rendering options.
9. **Filing events** (v0.3 candidate) are dated evidence taken from SEC filings' records. Each carries its form type, filing date and acceptance time, so a historical `as_of` never sees a later filing.

Step 2.3 established the minimum data capabilities required by Momentum and Graham:

- historical market data for Momentum through `BaseDataClient`;
- quote and fundamental facts for Graham through a dedicated valuation boundary, plus a macro-observation contract that does not imply an approved production AAA series;
- field-by-field input resolution with overrides, a minimal cache seam, strict as-of handling, and provenance.

Step 2.4 minimally extends those financial-fact/resolution foundations for period-aligned operating cash flow and capital expenditures, derives project-defined FCF with explicit lineage, and adds historical FCF/diluted-EPS growth semantics without creating a parallel data architecture. Before closeout, it also hardens the shared contracts that the Golden Suite will depend on: result invariants, investor-facing status language, typed failure presentation, quote classification, earnings/share compatibility, supported Graham routing, and exact presentation regression evidence.

Evaluation requires exact expected domain outcomes and one canonical deterministic report. SEC foreign-filing support uses the same provider-neutral fact and provenance boundaries.

The Golden Suite must never silently fall back to live market data when fixture evidence is missing.

---

## 11.6 Investor-Facing Presentation Boundary

Investor-facing output is a presentation concern, not an excuse to force heterogeneous strategies into one internal result model. Momentum, Graham, and Free Cash Flow & Earnings Growth retain strategy/method-specific typed result objects; strategy-specific presenters map those results into a coherent visual grammar. Before the Golden Suite begins, every status must have an explicit plain-English investor label and successful and failed executions must cross one typed result/presentation boundary, even when concise rendering reduces a failure to one friendly sentence:

- identity: ticker, analysis/method, requested `as_of`;
- status/applicability;
- headline metrics and plain-language relationship between them;
- source/freshness summary;
- material warnings and visible user overrides;
- `--details` for financial provenance/derivations;
- `--diagnostics` for resolution/cache/provider behavior; and
- `--json` for stable machine-readable output.

Operational logging remains on the diagnostics/logging subsystem and must not be used as the primary investor-facing renderer. The default view favors high-signal financial information; raw provider/cache mechanics are progressively disclosed.

## 12. Operational Logging

`investment_analysis_engine/utils/logger_util.py` is the operational logging infrastructure. It provides asynchronous queue-based logging to a file only (a root-logger queue handler, so third-party records are included; there is no console handler), time- and size-based rotation, configurable backup counts, background compression, graceful shutdown that flushes the queue before the process exits, and an uncaught-exception hook that logs a CRITICAL record and shows the traceback on standard error. Its configuration is driven through the existing settings system.

The engine records no machine-readable run telemetry. The trajectory telemetry of Steps 2.1 and 3.1 served the retired model loop and was removed by [SUITE.4](milestones/v0.2/IMPLEMENTATION_PLAN.md#414-telemetry-removal-suite4); a copy is kept for study in the Investment Analysis Assistant repository.

---

## 13. Documentation Strategy

Documentation lives in the repository and is updated with the code:

- **`README.md`:** Current capabilities, quickstart, disclaimer, and high-level roadmap.
- **`AGENTS.md`:** Development-agent guardrails and documentation precedence.
- **`docs/project/ARCHITECTURE.md`:** Current architectural boundaries and near-term target seams.
- **`docs/project/DISCOVERY_WORKBOOK.md`:** Architectural rationale, decisions, and trade-offs.
- **`docs/user/FINANCE_MATH.md`:** Authoritative project math/data semantics for implemented and explicitly planned deterministic strategies.
- **`docs/user/GLOSSARY.md`:** Shared project terminology.
- **`docs/user/HARDWARE.md`:** What the engine needs: no GPU and no model.
- **`docs/project/milestones/v0.2/IMPLEMENTATION_PLAN.md`:** Operational implementation detail for the active v0.2 milestone.
- **`docs/project/milestones/v0.3/IMPLEMENTATION_PLAN.md`:** Draft scope, order and acceptance criteria for the deterministic filing-evidence and filter candidates.
- **`docs/project/EVIDENCE_PROVIDER_ROADMAP.md`:** Non-authoritative candidate backlog of future strategies and platform features; this Master Plan and the implementation plan above remain authoritative for scope and sequencing.
- **`docs/project/milestones/v0.2/step-2.3/STEP_2_3_GRAHAM_DESIGN.md`:** Compact approved Step 2.3 method, resolution, provenance, CLI, fixture, and review record.
- **`docs/project/milestones/v0.2/step-2.4/STEP_2_4_FCF_EARNINGS_GROWTH_DESIGN.md`:** Initial Step 2.4 financial, data, CLI, presentation, and review design.
- **`docs/EVALUATIONS.md`:** Step 2.5 Golden Suite status, usage target, scoring, fixtures, reporting, and extension policy.
- **`docs/project/SPEC_WORKFLOW.md`:** How a unit of work is handed off through a spec committed on its branch: the roles, the flow, the review order and the usage rules. `docs/project/SPEC_TEMPLATE.md` is the spec's fixed shape, and the escalation table is in `AGENTS.md` §11.
- **`docs/project/STRATEGY_DEVELOPMENT.md`:** The single contributor guide for adding an analysis strategy: the workflow, the generated edit-site table, the settings convention and the background on how a strategy fits into the code.
- **`docs/I18N_GUIDE.md`:** **Planned for localization work.** Translation/report-localization procedures.

Do not assume a planned guide already exists. During implementation, create/update planned documents only in the step that explicitly owns them.

---

*This Master Plan records the current execution roadmap. It is versioned through Git; document version numbers are intentionally not embedded in this document.*
