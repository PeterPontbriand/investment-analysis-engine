# Investment Analysis Engine Architecture

## 1. Purpose and how to read this document

This document explains system boundaries, data ownership, and execution flow. Content describes current behavior unless it appears in [*Planned work*](#12-planned-work), which is the only place a not-yet-built item is described.

**Related roadmap:** [MASTER_PLAN.md](MASTER_PLAN.md)<br/>
**Active implementation detail:** [milestones/v0.2/IMPLEMENTATION_PLAN.md](milestones/v0.2/IMPLEMENTATION_PLAN.md)<br/>
**Rationale:** [DISCOVERY_WORKBOOK.md](DISCOVERY_WORKBOOK.md)<br/>
**Adding a strategy:** [STRATEGY_DEVELOPMENT.md](STRATEGY_DEVELOPMENT.md)<br/>

For work-package sequencing and status, see the [milestone table](milestones/v0.2/IMPLEMENTATION_PLAN.md#sequence-and-status).

---

## 2. Architectural invariants

- **Deterministic execution:** Python performs calculations, validation, data processing, and persistence. No model takes part (see *No model interaction* below).
- **Typed boundaries:** Tool/analyzer/data inputs and outputs are explicitly typed at application boundaries.
- **Heterogeneous strategies:** Different financial strategies may have different config/data/result shapes. The architecture must not impose one strategy's data or result shape on other strategies.
- **No speculative strategy framework:** Reuse the existing `BaseAnalyzer` and current tool-dispatch flow unless implementation proves a new abstraction is necessary. The one family beside it, the portfolio strategies ([§6](#6-analysis-strategies-the-boundary)), has its own base, `BasePortfolioAnalyzer`, and its own closed tuple.
- **Shared capability lives in shared layers:** a capability more than one strategy could use is added to the shared layer that owns it, never rebuilt inside a strategy ([§6](#6-analysis-strategies-the-boundary)).
- **Provider isolation:** Historical-price access stays behind its own narrow boundary (`BaseDataClient`/`MarketDataProvider`); financial facts use a dedicated provider/resolution boundary rather than enlarging a price-history-shaped interface.
- **Historical prices, quotes, fundamentals, and macro series are distinct capabilities:** A composed valuation façade may coordinate narrow providers, but no upstream service is assumed to supply every capability.
- **Evaluation is not persistence:** Golden fixtures, evaluation results, and production market-data storage are separate concerns.
- **No model interaction:** The Engine does not call a language model. A model reaches it only through the versioned local HTTP API or an MCP adapter built on that API. The Suite repository owns cross-application direction ([Direction](https://github.com/PeterPontbriand/investment-analysis-suite/blob/main/docs/DIRECTION.md), [Product Boundaries](https://github.com/PeterPontbriand/investment-analysis-suite/blob/main/docs/PRODUCT_BOUNDARIES.md)). The Assistant owns model-based question work and planned multi-step work.
- **Method-explicit financial semantics:** Distinct analysis methods retain explicit names, inputs, typed results, and limitations.
- **Time-bounded provenance:** Resolved inputs preserve source, reporting/observation and availability dates, transformations, cache/override state, and requested analysis `as_of`.
- **Presentation without homogenization:** Analysis strategies use a coherent investor-facing visual grammar while retaining their own typed result models.
- **Operational logs are not product UI:** User results are rendered by a presentation boundary; logs remain diagnostics.
- **Analysis Run is a product-domain record:** persisted requested analysis/config/result/provenance history; reports/views render that record.
- **Bounded concurrent work:** User-initiated refresh may execute independent analysis jobs concurrently. Daemons, unattended scheduling, proactive monitoring, and notifications remain later work.
- **Deterministic, versioned investor-report projection:** A stored Analysis Run is projected into an investor report without provider access, financial recalculation, or current-state enrichment. The projection contract has its own explicit version, independent of strategy method and result-schema versions.
- **Saved runs are durable:** the engine never changes a saved run's ID, never deletes a run on its own, and never rewrites a stored run. From `v1.0.0`, a change to the stored shape of a run, or to a strategy's stored evidence, keeps a reader for every shape released since then. A change to a strategy's calculation keeps old runs as they were computed, with the method version that made them. A change that cannot keep an old reader says so in its decision list, and the old run stays readable through the run record call (`GET /v1/runs/{id}/record`). A run that a pre-release older than `v1.0.0` stored may be refused by version. The reader accepts run shapes 4 and 5 (`SUPPORTED_RUN_SCHEMA_VERSIONS`); shape 5 stores the envelope compressed. The rules and their plan are in the [service plan](milestones/v0.2/service/SVC_CONTRACT_AND_SLICE_PLAN.md#appendix-c-saved-run-durability-decisions).
- **One clock per run:** Time-dependent decisions use injected clocks derived from `executed_at`; see [*Time and the analysis boundary*](#5-time-and-the-analysis-boundary).

---

## 3. System overview

```text
                        terminal / caller
                              │
               ┌──────────────┴──────────────┐
               ▼                             ▼
       direct analysis request        Golden Suite case         
               │                             │
               └──────────────┬──────────────┘
                              ▼
                    Tool / analysis dispatch
                              │
                  selected analysis method
                              │
                    typed input resolution
                              │
       ┌──────────────────────┼──────────────────────┐
       ▼                      ▼                      ▼
 historical series     financial facts        quotes / macro data
       │                      │                      │
 BaseDataClient /      FinancialFactsProvider / narrow providers
 MarketDataProvider
       └──────────────────────┬──────────────────────┘
                              ▼
                     typed strategy result
                              │
                              ▼
               investor presentation boundary
          concise · details · diagnostics · JSON
                              │
                 ┌────────────┴────────────┐
                 ▼                         ▼
          direct terminal view       Analysis Run library
                                             │
                                             ▼
                                later report/view formats
```

`BaseAnalyzer` remains the existing common analyzer abstraction where applicable. The diagram does **not** imply a new strategy registry, plugin system, factory hierarchy, or unified strategy-result model.

For the top-level packages, what each owns, and which they import, see [*Module boundaries*](#13-module-boundaries).

The presentation boundary is intentionally downstream of deterministic calculation and provenance. Persisted Analysis Runs are rendered through the same presentation contract rather than recalculated merely to display historical results.

---

## 4. Composition roots and dependency wiring

A composition root is where a run's concrete dependencies — provider, cache, resolver, clock, and (when persisting) the durable instrument-profile cache and Analysis Run repository — are constructed and wired together before an analyzer ever runs. The current composition roots are each strategy's `investment_analysis_engine/strategies/<strategy>/application.py` (its run function, which the direct-analysis operation and each refresh job reach through the application tier) and `investment_analysis_engine/application/refresh.py` (the refresh operation). There, `_run_job` dispatches each job through the application tier's run function and reads `executed_at` for every job a concurrent refresh runs. `investment_analysis_engine/workspace/refresh.py` supplies its own clock only to timestamp each job's persisted `AnalysisRun` capture — it never composes a job's dependencies and never supplies the `executed_at` an analysis runs against. `investment_analysis_engine/application/providers.py` holds the factory helpers both composition roots draw on (the SEC adapter and provider builders, production client and cache construction); each takes the `ApplicationContext` and reads no module-level settings object. Composition is not a strategy's own concern: an analyzer and its resolver receive already-composed dependencies through their constructors and never construct or close them.

The read operations are not a composition root. `investment_analysis_engine/application/` holds the watchlist and Analysis Run read operations (`watchlists.py`, `runs.py`) and direct analysis (`analysis.py`), each taking an `ApplicationContext` (`context.py`) that carries the caller's settings (an operation that reports a provider failure builds its own probe from them), and the one readiness-checked database opener, `open_database` (`database.py`). Each operation opens one connection through it and closes it before returning. The read commands in `cli_workspace.py` parse their parameters, call an operation inside `_workspace_failures`, and print the result; the action commands call an action in `application` that opens its own connection through the same opener. Direct analysis is one operation, `analyze`: it finds the strategy's run function in the application tier (`tier.py`), runs it, saves the run when asked, runs the provider check after a failure and returns an outcome that holds the strategy's typed document and renders its text modes, so a caller never needs a strategy's presentation. Refresh is two operations (`refresh.py`). `prepare_refresh` checks the worker count, opens the database, reads the frozen snapshot of a watchlist or checks a list of entries, makes every check that can be made before a job runs, creates the refresh ID and returns a `PreparedRefresh`; `run_refresh` hands that snapshot to the workspace coordinator, `coordinate_refresh`, which admits at most the requested number of jobs at once through one bounded-admission path and is generic over what a job returns, runs the provider check after the batch and returns an outcome that holds the summary document, whether a job failed and the text rendering. Each job runs its strategy's run function from the application tier, the same one a direct analysis runs; a strategy has no separate refresh function. The caller owns cancellation (a `threading.Event`) and may pass a progress callback that receives a started and a finished event for each job on the calling thread only, a finished event carrying the job's run in memory; a callback that raises is logged once and ignored. `investment_analysis_engine/api/` serves those same operations over HTTP: `create_app(...)` builds the application from its route table, and `ian serve` in `cli` binds the socket and starts the server. `ian service run` runs the same server as one long-lived service for each computer user: `application/service.py` keeps its lock, credential, service file and allowed origins in the settings folder, and `application/login_start.py` sets the start at login through each operating system's own per-user mechanism. The service store (`application/service_store.py`) holds the engine's users, its databases and the registered clients in the settings folder; `application/users.py` and `application/clients.py` change it under a file lock. A request's token stands for a caller (`api/authentication.py`): the user it acts for, the scopes it holds and the name a refresh records as its origin. The API calls the operations and builds no composition of its own. A refresh that outlasts a request is a job (`refresh_jobs.py`): `RefreshJobs` holds the server's latest job, runs a prepared refresh on its own thread, records each event once, as the `api` builds and sizes it, and answers a poll from the recorded events; `ian serve` cancels a running job when the server begins to stop and ends the process if its thread outlives the grace.

Every composition root reads `executed_at` exactly once per analysis it runs, via `utc_now()` — a watchlist refresh takes a separate reading for each job. That single reading threads through everything the analysis touches; see [*Time and the analysis boundary*](#5-time-and-the-analysis-boundary) for the resulting clock model. `analyze` (`investment_analysis_engine/application/analysis.py`) is the one place that decides, from `--save-run`, whether a run's capture ever reaches persistence. Every direct command calls it.

For the concrete sequence a request follows from composition through to a rendered or saved result, see the [Analysis Strategy Development Guide](STRATEGY_DEVELOPMENT.md)'s execution trace rather than a second copy of it here.

### Local HTTP API rules

These rules keep the API usable by clients other than the desktop application, including a future MCP adapter ([Master Plan §2.5](MASTER_PLAN.md#future-mcp-adapter)). A change to the API keeps to them; a change that cannot needs the project owner's approval first.

- **One front door.** Every capability a client needs is an application operation that the command line and the API both call. No endpoint composes dependencies or computes, and no capability exists for one client only.
- **Effects follow the method.** A `GET` never changes stored data or starts work. Keeping a data source's response in a provider-response cache does not count as a change to stored data: `GET /v1/prices` keeps a price it fetches in the quote or historical cache, which no client reads as a record. Whether a `POST`, `PATCH` or `DELETE` changes stored data depends only on its method and an explicit request field, such as `save`. When the method alone does not say what an operation changes, its summary does.
- **New fields are described.** A new or changed document field, query or path parameter, and request-body field has a description that says what it holds and, for a number or date, its unit or format. Each operation's summary says what it does.
- **Failures have codes.** A new failure case gets a `FailureReasonCode` value. `reason` and other messages are for people and carry no guarantee.
- **Results state their time.** A document a client may show on its own names the run or refresh it came from and the `as_of` it answers for.
- **Growing lists are paged.** A new list whose length grows with use takes `limit` and `offset` and answers `has_more`, as the runs and refreshes lists do.
- **Long work is a job.** Work that can outlast a request answers `202` with a `Location`, and the client polls it, as a refresh job does.
- **Every route names a scope.** A new endpoint declares the scope a token needs (`read` for every `GET`), and a token without it gets 403 `scope_not_granted`.
- **Outside text is marked.** A field that can hold text from an outside source, such as a company name, a provider message or a passage from a filing, says so in its description, so that a client can give it to a model as data, never as instructions.

---

## 5. Time and the analysis boundary

Every time-dependent decision in the data layer ("is this cached value still fresh?", "had this
filing been published yet?") is made against one of three well-defined instants, never against
an ad-hoc read of the wall clock. The helpers and the tolerance constant live in
`investment_analysis_engine/core/clock.py`.

### The three instants

- **`executed_at`: when the run happens.** The composition root reads the wall clock once, via
  `utc_now()`, at the start of each analysis (a watchlist refresh takes a separate reading for
  each analysis it runs) and threads the value down through `AnalysisContext`. It is never
  re-read mid-run, so every decision within one analysis sees the same instant.

- **`as_of`: the date the analysis is about, if the user asked for one.** Supplied with
  `--as-of`, it asks for the analysis as it could have been performed at that earlier point: only
  information that was publicly available by then may be used, even though the run itself happens
  later. When no `--as-of` is given, `as_of` is `None`, meaning "as of right now": a *live* run.
  Requests carry `as_of` down unchanged, `None` included, because `as_of is None` is the only way
  the data layer can tell a live run from a historical one, and the two behave differently:
  - live runs tolerate frozen-clock skew and historical runs don't (see below);
  - requests for current data keep stable cache keys across live runs;
  - historical runs omit current quotes rather than compare a past valuation with today's price.

  Never fill in a missing `as_of` with a substitute value before passing it on. Code that needs a
  concrete instant uses the analysis boundary instead.

- **The analysis boundary: the instant eligibility is judged against.** It answers "was this
  information knowable by then?" For a historical run it is `as_of`. A live run has no requested
  date, so its boundary is `executed_at`, the latest instant the run can know anything about.
  Compute it with `effective_as_of(as_of, executed_at)` from `investment_analysis_engine/core/clock.py`, which
  `AnalysisContext.effective_as_of` also uses. Don't re-derive it inline, so there is exactly one
  definition. Because the boundary is always a concrete instant, it cannot tell you whether a run
  is live; check `as_of is None` for that.

### Reading the wall clock

`utc_now()` is the only permitted read of the real wall clock in `investment_analysis_engine/`. A structural
conformance test in `tests/analysis/test_base_analyzer_conformance.py` enforces this. Everything else receives its
clock by injection, and which clock depends on what it is used for:

- A **decision clock** determines an outcome: cache or TTL freshness, a quality or eligibility
  check. It is a required constructor parameter with no default, and composition roots pass
  `lambda: executed_at`. A default would let a forgotten wire silently fall back to the wall
  clock, making one decision in a run use a different "now" from every other.
- An **event clock** only records when something happened: a row written, a provider response
  received. It defaults to `utc_now` and is injected only in tests.

### Which instant to compare against

- Freshness and TTL ("is this still recent enough?") compare against `executed_at`.
- Point-in-time eligibility ("was this knowable by then?") compares against the analysis
  boundary.

### Frozen-clock skew

In a live run, `executed_at` is fixed at the start, but provider timestamps (a quote's retrieval
time, a market observation, a fact's availability time) are stamped later, when each fetch
completes. A timestamp slightly after `executed_at` is therefore normal in a live run, not a data
problem. The timestamp-versus-boundary checks in `investment_analysis_engine/data/quality.py` (`evaluate_freshness`,
the single owner of these comparisons in the resolver) and the retrieval-age check in
`investment_analysis_engine/data/financial/quote_freshness.py` accept up to `FROZEN_CLOCK_SKEW_TOLERANCE` of it.

A historical run accepts none: a timestamp after an explicitly requested `as_of` is look-ahead,
and must fail. The tolerance is ten minutes. A timezone misconfiguration, such as local time
mistaken for UTC, produces an error of at least 30 minutes for any real-world UTC offset, so the
tolerance cannot hide that kind of defect.

---

## 6. Analysis strategies: the boundary

Every analyzer implements `BaseAnalyzer[ResultT]` (no configuration) or `BaseAnalyzer[ResultT, ConfigT]` (one typed configuration) and shares the same `run_analysis(ticker, context)` or `run_analysis(ticker, context, config)` signature — that shared signature is the full extent of what strategies share by contract. Each strategy's own execution adapter composes and invokes it differently, as the [Analysis Strategy Development Guide](STRATEGY_DEVELOPMENT.md) documents. What a strategy owns:

- its own configuration/policy model, when it has one (Piotroski has none);
- its own input resolution (which provider capabilities it needs, and how it resolves them);
- its own deterministic calculation;
- its own typed result and metrics.

What every strategy shares instead of rebuilding: `BaseAnalyzer` and `AnalysisContext`, the shared metrics and input assembly of `investment_analysis_engine/analysis/shared/`, the provider/cache contracts and `ResolvedInput`/`ResolutionTrace` provenance model, workspace execution and Analysis Run persistence, and the concise/details/diagnostics/JSON presentation grammar. `MetricResult` is a per-metric outcome convention some strategies use, not a type every strategy is required to return. When a strategy needs something none of these shared layers cover, the shared layer that should own it is extended, as `AGENTS.md` §9 describes; nothing here is a reason to build a second, strategy-specific version of shared infrastructure.

### Portfolio strategies

A portfolio strategy computes one result for a whole portfolio, not for one instrument. It is a second family beside the instrument strategies, with a second envelope: it subclasses `BasePortfolioAnalyzer[ResultT, ConfigT]` (`investment_analysis_engine/analysis/base_portfolio_analyzer.py`) and is invoked as `run_analysis(portfolio, context, config)`, where `portfolio` is a `PortfolioInput` (`investment_analysis_engine/analysis/portfolio_input.py`): lines of ticker, currency and value, and cash per currency. `AnalysisContext` carries the same cross-cutting concerns as for an instrument strategy.

- **Closed tuple.** `PORTFOLIO_STRATEGIES` in `investment_analysis_engine/strategy_wiring.py` lists the portfolio strategies, written by hand, as `STRATEGIES` is. Its descriptor type, `PortfolioStrategyDescriptor`, declares wiring only. The portfolio strategies do not join the closed selection union of the workspace or the instrument tiers.
- **What a portfolio strategy owns.** Its settings (`settings.toml`, `strategies/<alias>.toml`), its selection, its document and its codec, as an instrument strategy does.
- **What it shares.** The holding runner (`investment_analysis_engine/analysis/shared/holding_runner.py`), which runs a per-holding analysis on a bounded number of workers and reports progress, and the shared regression (`investment_analysis_engine/analysis/shared/beta_regression.py`). A portfolio strategy may compose an instrument strategy once per holding through that strategy's analyzer and application files; it never reads that strategy's private state.
- **Long work.** A portfolio calculation reads many price histories, so the HTTP interface runs it as a job on the shared job core (`investment_analysis_engine/application/jobs.py`), never inside a request.

No two instrument strategies share a strategy-specific base beyond `BaseAnalyzer` itself: each owns its configuration (where it has one), input semantics, calculation, and result type independently, and a resolver pattern used by one strategy — such as evidence truncated to `effective_as_of` and recorded as a `ResolutionTrace` — is a convention other strategies may follow, not a shared class they inherit.

For which strategies exist today and what each one computes, see the [user strategy guides](../user/strategies/README.md). For how to add a new one, trace an existing strategy end to end in the [Analysis Strategy Development Guide](STRATEGY_DEVELOPMENT.md) rather than here.

### Strategy settings

A strategy's editable defaults, such as window lengths or configured constants, ship in one TOML file per strategy, `settings.toml`, in the same folder as the module that defines the strategy's settings model (`strategies/momentum/settings.toml`). A user may override any subset of the keys in `strategies/<alias>.toml` in the per-user settings folder, where `<alias>` is the strategy's descriptor alias; the loader merges the two per key and finds the shipped file from the model's module, never from a fixed folder name. The application never writes a settings file there; the only files it writes in the settings folder are the service store with its lock and the engine service's own files (its lock, credential, service file and allowed origins). Values that define the method itself stay in code. A strategy with nothing to configure has neither file.

- **Typed model.** The strategy declares a settings model in its own package: a frozen model that forbids unknown keys, with strict types and no defaults, so the shipped file is the single source of every default value. Validators enforce the invariants, and each field's docstring documents its key.
- **Descriptor.** `StrategyDescriptor.settings_type` names the model, or is `None` for a strategy with no file.
- **Loader.** One generic loader, `load_component_settings` in `config/component_settings.py`, serves strategies and providers alike; it reads the shipped file and the user's file and validates the merged keys into the model it is given. It knows no strategy and caches the result per settings folder for the life of the process.
- **Entry points.** Strategies never read settings. The composition roots load and pass them in: direct commands take their option defaults from them, watchlist commands copy values into each selection, and calculation constants are given to the analyzer when it is built.
- **Evaluation.** Golden composition passes fixed settings of its own and never reads a settings file, so editing a file cannot change Golden results.
- **Startup validation.** Every declared file is loaded when the commands are defined, so a missing shipped file or an invalid file stops every command, including `--help`, with exit code 2 and one message that gives the full path of the file the key came from, names the key and never repeats the value. A missing user file is normal.

A test checks that every declared model has a shipped file that validates, that every shipped file belongs to a descriptor with a model, and that every model is frozen, forbids unknown keys and has no defaults.

### Provider settings

A provider's reviewed overrides use the same mechanism and the same generic loader. The SEC adapter's model, `SecEdgarSettings` in `data/sec_edgar/settings.py`, has one key, the `[ticker_overrides]` table of ticker = CIK entries; the shipped `settings.toml` beside it holds the table empty, and the user's `providers/sec_edgar.toml` in the per-user settings folder is merged over it per key (`load_component_settings` takes the folder name, `providers` instead of `strategies`). The composition root loads the file with the strategy files at startup, so an invalid file stops every command, and passes the overrides to the adapter's constructor; the adapter never reads settings. A test checks that every `settings.toml` shipped in the package is named by a package-data pattern.

---

## 7. Data providers and input resolution

The project distinguishes the financial execution flow:

```text
External Provider
      │
      ▼
Provider Adapter Boundary
      │
      ├── BaseDataClient / MarketDataProvider ──► historical series ──► Momentum
      ├── SecurityIdentityProvider ──────────────► identity / instrument-kind snapshot
      │                                                                   │
      │                                                                   ▼
      │                                    durable instrument-profile cache (optional)
      │                                                                   │
      └── FinancialFactsProvider                                          │
              ├── quote                                                   │
              ├── company fundamentals                                    │
              └── macro observation contract                              │
                      │                                                   │
        ┌─────────────┴─────────────┐                                     │
        ▼                           ▼                                     │
method-specific Graham        FCF annual-series                           │
resolver ◄── override/cache   resolver ◄── cache                          │
        │                           │                                     │
        ▼                           ▼                                     │
  resolved inputs             resolved inputs                             │
        │                           │                                     │
        ▼                           ▼                                     │
deterministic Graham method   deterministic FCF method                    │
        │                           │                                     │
        └─────────────┬─────────────┘                                     │
                       ▼                                                  │
              typed strategy result ◄─────────────────────────────────────┘
                       │
                       ▼
             presentation boundary
```

### `BaseDataClient` and `MarketDataProvider`
`BaseDataClient` is the original concrete provider boundary for historical market prices; it remains price-history focused rather than becoming the owner of fundamentals, valuation quotes, macro series, and cache policy. `MarketDataProvider` (`investment_analysis_engine/data/market_data.py`) is a narrower structural protocol — `provider_id` plus `fetch_historical_data` — and is the boundary Momentum's resolver actually consumes. `MomentumAnalyzer` takes one required `MarketDataProvider` and the series start date at construction. `BaseDataClient` satisfies the protocol structurally through its `fetch_historical_data` method, so a data client, the cached historical client, or a fixture provider is passed directly with no adapter.

Current quote retrieval is a separate valuation capability; it is not implemented as a one-day historical request.

### `FinancialFactsProvider` boundary
A dedicated provider-neutral financial-fact boundary supplies or composes the quote, company-fundamental, and annual-series capabilities the two Graham methods and FCF & Earnings Growth require. The contract can represent macro observations, but the production CLI does not currently claim an approved live AAA-yield series.

Implemented production adapters are deliberately narrow:

- **SEC EDGAR (`sec_edgar`)** — completed annual duration facts from `10-K`, `10-K/A`, `20-F`, `20-F/A`, `40-F`, and `40-F/A`. Existing exact US-GAAP mappings cover diluted EPS, diluted weighted-average shares, operating cash flow, and CapEx. Exact IFRS mappings cover diluted EPS, diluted weighted-average shares, operating cash flow, and physical-PP&E CapEx. Fiscal-year-end balance-sheet components and conservative BVPS derivation are US-GAAP; an IFRS filer's BVPS is read from its filing's XBRL instance (`filing_instance.py` and `ifrs_equity_instance.py`) only when its share-class amounts reconcile exactly to total equity, and a preferred-zero inference stays unsupported for IFRS. Preferred shares that a US-GAAP filer states only for each share class are read from the same instance (`preferred_equity_instance.py`), because Company Facts leaves out every dimensional amount. When Company Facts holds no `us-gaap` or `ifrs-full` figures of the newest fiscal year, the whole-company figures of that filing are read from its instance (`filing_facts.py`), added to the Company Facts payload in its own shape, and kept in the `filing_facts` table; every later rule reads them as it reads Company Facts, and each fact says so in its notes.
- **Yahoo Finance (`yfinance`)** — narrow current-price financial-facts adapter used for quote comparison on the Graham analyses using SEC EDGAR financial facts. It does not claim historical quote support through the financial-facts contract.

The Graham Number's default SEC route pairs SEC financial facts with Yahoo current quote comparison. SEC-backed Growth defaults to three-year-average EPS plus Yahoo quote. An unsupported EPS basis is rejected before provider work.

### Which registrant a ticker names

A ticker names the registrant it maps to today. This is the project's identity rule, stated as a definition and not as a limitation: point-in-time analysis limits the information used, not which company is studied. With `--as-of`, every SEC input is that registrant's evidence as filed or priced at the boundary, even when the ticker belonged to another registrant then.

The SEC adapter maps a ticker to a CIK through SEC's `company_tickers_exchange.json`, the one SEC ticker file the engine reads; the same request gives the identity's instrument name and its listing venue. A ticker the file lists under more than one CIK is refused with a provider failure of kind `no_data` that names the ticker and every CIK, because the order of the file never decides. A ticker the file does not list, and no override names, may be linked to a US listing by share-class FIGI (OpenFIGI, never by company name): the link is accepted only when the ticker has exactly one share class and that class exactly one US ticker that SEC's file lists under one CIK; the provenance says `cik_source=figi_link`, and the answer is stored in the `listing_links` table. A reviewed override (see [Provider settings](#provider-settings)) maps a ticker to a CIK instead; it wins over the file, including over that refusal, the provenance of the facts it resolves says `cik_source=override`, and an override naming a CIK SEC has no data for is a `no_data` failure that names the override. When the resolved registrant has filed no annual report at all (neither the submissions data nor the Company Facts shows one; an empty recent block alone decides nothing), the run fails with a `no_data` provider failure; when its annual reports all came after the boundary, the input is unavailable as of the boundary (`not_available_as_of`) through a typed signal that is not a provider failure, so no provider check runs. Both messages name the CIK and the override. A new holding company that has filed no annual report is read through the company it replaced, when the filings of the two prove it ([FINANCE_MATH](../user/FINANCE_MATH.md#a-company-that-moved-to-a-new-holding-company)). `data/sec_edgar/earlier_company.py` holds that proof, each fact names the earlier company in its notes, and the result warns. The steps to read and write them are in [Provider debugging](PROVIDER_DEBUGGING.md#which-registrant-a-ticker-names).

A price comparison whose quote is in Canadian dollars while the statements are in US dollars, or the reverse, converts the quote with the Bank of Canada's daily average rate (Valet series `FXUSDCAD`, read by `data/bank_of_canada/client.py`, host `www.bankofcanada.ca`, nothing about the user sent). The conversion is shared capability: `analysis/shared/quote_conversion.py` returns the quote in the statements' currency, with the original quote, the rate, its date, the day it became usable and when it was read in the quote's notes (`fx_*`), so no stored result shape changes. A day's rate is published after 16:30 Eastern Time, so a quote observed on a day uses the newest rate dated strictly before that day, and a rate more than 7 days older than that day is refused (`exchange_rate_stale`; no rate at all is `exchange_rate_unavailable`). Rates already read are kept in the `exchange_rates` table, one row for each date and never rewritten, or in memory where no database is open. The resolver carries the source of rates; strategies never fetch them. Only Canadian and US dollars are converted.

The shared market capitalization converts its price with the same rate rule, applied to the price date (the session date of the close, or the quote's date for a current run). `analysis/shared/metric_inputs.py` reads the rate through the resolver, and `analysis/shared/market_cap.py` stays a pure function that receives it. Its evidence keeps the price as quoted and adds a typed `conversion` part (the rate, its date, when it was read, the converted price, or the failure `exchange_rate_unavailable` or `exchange_rate_stale`), because that price is a plain number with no notes. Market capitalization is then in the filing currency. A missing or too old rate makes it unavailable with `incompatible_currency`.

### Security identity and instrument applicability
`SecurityIdentityProvider` is a narrow optional capability beside, not inside, numeric financial facts. The identity capability returns an immutable current descriptive snapshot with normalized ticker, optional instrument name/listing venue/issuer and instrument identifiers, provider identity, and timezone-aware `resolved_at`. SEC retains current ticker-name, CIK and exchange evidence from its ticker file, serving the exchange as SEC writes it (for example `Nasdaq`, `NYSE`, `OTC` or `CBOE`) and a missing exchange as no listing venue; Yahoo retains supported instrument metadata, including non-company names where available.

The instrument-kind capability preserves that one-provider snapshot and adds a separate immutable `InstrumentKindEvidence` value with normalized kind, retained raw provider classification, provider identity, and resolution time. A composed `InstrumentProfile` can therefore retain SEC identity/CIK and Yahoo kind evidence without pretending that one provider supplied both. Kind is provider-backed metadata: it is never inferred from a ticker, name, missing financial facts, or another strategy's success. The exact field mappings and schema consequences are recorded in the [instrument applicability mapping record](milestones/v0.2/step-2.5/STEP_2_5_P1_INSTRUMENT_APPLICABILITY_MAPPING_RECORD.md).

An ordered, explicitly injected profile resolver selects the best available descriptive identity by provider precedence and obtains kind evidence independently. Each provider/capability is consulted at most once per run, and one YFinance metadata fetch is shared by its identity and kind capabilities. Missing metadata, unsupported capability, and lookup failure remain unknown and fail open. They cannot invalidate or downgrade otherwise usable financial evidence. Affirmative kind evidence is different from lookup failure: a provider-confirmed ETF establishes that both Graham methods and the existing company-level FCF Growth strategy are `not_applicable`, while Momentum remains applicable. This strategy-specific applicability decision does not change any financial formula and does not silently select a future ETF strategy.

A present name uses `Instrument Name (TICKER) — Analysis` in successful, unsuccessful, and `not_applicable` presentations; whitespace is normalized without changing official capitalization or punctuation. Ordinary unavailability/provider failures do not claim the ticker is invalid without affirmative provider evidence. Current metadata does not prove the identity or instrument kind that applied at a historical analysis `as_of`.

### Input resolution: override, cache, provider, unavailable

Each required field resolves independently through one general precedence:

```text
explicit override → valid cache → configured provider → unavailable
```

Calculators receive resolved values and do not perform I/O. The resolver enforces requested `as_of` boundaries and preserves typed provenance.

Today, `GrahamNumberInputResolver` and `GrahamGrowthInputResolver` are the resolvers that use this pattern by directly inheriting the shared `InputResolver` constructor and field-resolution behavior; each lives in its strategy package's `calculation.py`, assembles only its own method inputs, and borrows the provider, cache, and clock supplied by composition without constructing or closing them. Method-input assembly adds only method-semantic annotations that are justified by retained evidence, such as fiscal-year-end basis on derived BVPS. A strategy whose inputs the shared metrics already define, such as Piotroski, has no resolver subclass: it calls the assembly functions in `investment_analysis_engine/analysis/shared/metric_inputs.py` over an `InputResolver`, and FCF-Growth takes its market capitalization from the same functions.

### Resolved input and provenance models
Typed records preserve value, units/currency, source kind, provider field/series, reporting/observation period, availability/filing date where supplied, analysis `as_of`, retrieval time, transformations/derived lineage, and override/cache state.

### Fixture-backed data capabilities
Fixture-backed data capabilities prove the historical-price and financial-fact contracts:
- deterministic;
- historical data for Momentum;
- quote, EPS history, BVPS facts/components, and AAA-yield observations for Graham;
- annual operating-cash-flow, CapEx, and diluted-EPS series for FCF & Earnings Growth;
- override/cache/provider/unavailable resolution branches;
- realistic reporting, availability, `as_of`, and retrieval metadata;
- explicit failure when data is absent;
- no live network fallback.

Fixture support for a capability does not claim that the same capability exists in a production adapter. Golden cases reuse this same foundation.

### SEC foreign-private-issuer seam

The existing SEC adapter supports the reviewed FPI/IFRS slice without creating
a parallel provider architecture:

```text
analysis request + effective as_of
               │
               ▼
immutable request-scoped SEC snapshot
    ├── Company Facts payload
    └── submissions/accession availability evidence
               │
               ▼
latest eligible annual accession / taxonomy regime
               │
       ┌───────┴────────┐
       ▼                ▼
US-GAAP duration    exact IFRS duration
10-K/20-F/40-F      EPS / diluted shares /
                    OCF / physical-PP&E CapEx
       └───────┬────────┘
               ▼
existing provider-neutral facts, provenance, and resolvers
```

All fields in one analysis use the same snapshot. Accounting regime is selected
at the requested historical boundary, not from lifetime namespace presence.
Existing annual-period, availability, currency, duplicate/restatement,
provenance, and exact-concept rules remain authoritative.

Per-share filing values and market quotes cross a separate security-unit gate.
The implemented predicate accepts only affirmative ordinary-share / 1:1 quoted-
unit evidence; unknown and ADR/ADS shapes make quote-dependent comparisons
unavailable without erasing independently supported issuer-level facts.

The Graham services complete missing unit evidence after financial input
resolution, inside the existing request-scoped SEC snapshot. The optional SEC
capability verifies original source accessions and current annual filing class
evidence through a bounded Inline XBRL reader. It supports the reviewed domestic
US-GAAP mapping of one traded common class for current requests; unsupported evidence
produces a structured absence. Derived shares and inferred preferred-share
guards retain typed source lineage through the existing financial cache format. A zero preferred-share count is inferred
only from a verified shape of the filing's own evidence, the last being balance-sheet equity lines that add up
exactly to total stockholders' equity ([FINANCE_MATH](../user/FINANCE_MATH.md#book-value-per-common-share)).
This seam adds no durable evidence cache and requires no database migration. Shared comparison
evaluation supplies both the legacy percentage and structured status/reason;
the Graham presentation schema exposes sanitized evidence and provenance.
Before the comparison, `analysis/shared/quote_split_adjustment.py` puts the quote
on the share basis of the filings behind the per-share figures. It keeps the
original quote and each split in the notes of the quote.

IFRS BVPS is not read from Company Facts, which does not preserve the
dimensional ordinary/preference share-class evidence needed to infer common
equity and denominator safely; missing preferred-share evidence is never zero.
It is read from the filing's XBRL instance for the filers that reconcile exactly,
with the preference deduction as its own derivation input. The original
approved scope and deferrals are in the
[FPI / IFRS D0 Mapping Record](milestones/v0.2/step-2.5a/SEC_EDGAR_FPI_IFRS_D0_MAPPING_RECORD.md).

---

## 8. Persistence

The project separately distinguishes persistence and artifacts:

```text
Golden fixture data ──► fixture adapter ──► deterministic/evaluation execution
production data     ──► SQLite/cache repositories
analysis result     ──► Analysis Run repository
identity/profile snapshot ─► same Analysis Run (never re-resolved for historical viewing)
Analysis Run        ──► versioned deterministic report projection
report projection   ──► concise/details/diagnostic/JSON view
evaluation result   ──► Golden evaluation artifact
```

These stores/artifacts must not be collapsed merely because they can all be serialized. An Analysis Run is the durable investor-facing outcome of one requested analysis; an evaluation result describes a Golden Suite run.

### Resolved-input cache seam
A narrow in-memory/fixture-backed `get`/`put` seam proves precedence, temporal eligibility, and provenance. The resolver—not the cache—owns provider fallback. Durable SQLite-backed caching is implemented; see `SQLiteResolvedInputCache` below.

### Typed SQLite repositories and administrative inspection

`SQLiteDatabase` owns lazy connection scopes and explicit transactions. File-backed
connections verify WAL mode, foreign keys, and the configured busy timeout;
SQLite serializes competing writers. `read()` provides a query-only snapshot.
In-memory databases support sequential scopes only. Repositories borrow an
already-migrated database and do not migrate or close it implicitly.

The first analysis that needs local storage automatically initializes a missing
or verified empty SQLite database. Existing databases require explicit upgrades;
readiness failures identify the target and next action. See
[Local Database Operations](../user/DATABASE.md) for inspection, upgrades and recovery.

| Repository | Public access | Semantics |
| :--- | :--- | :--- |
| `SQLiteMarketDataRepository` | `put`, `get`, `list_keys` | Exact historical request snapshots preserve frame structure/precision, context, and cache/retrieval timestamps. `get` returns the validated stored snapshot or `None` for a miss. |
| `SQLiteResolvedInputCache` | `put`, `get`, `get_series`, `list_keys`, `inspect`, `ttl` | Normal retrieval applies existing TTL and historical availability rules. `inspect` returns the validated stored entry irrespective of eligibility, preserving original provenance and timestamps; only an absent key returns `None`. |
| `SQLiteInstrumentProfileRepository` | `get`, `get_by_id`, `put` | `put` mints, updates in place, or supersedes-and-mints a profile per the identity-anchor/ticker-reuse rule, atomically within one transaction. Only identity-anchored resolutions are ever written; a superseded row is retained, never deleted. |
| `SQLiteAnalysisRunRepository` | `insert`, `get`, `list` | Runs are immutable and append-only: `insert` is the only write, a duplicate `analysis_run_id` conflicts, and there is no update or delete. `get` decodes the full envelope and cross-checks it against its own indexed relational columns; `list` reads only those indexed summary columns, so a corrupt full envelope elsewhere cannot break listing. |
| `SQLiteWatchlistRepository` | `create`, `get`, `list`, `summary`, `rename`, `delete`, `add_entries`, `remove_entry`, `remove_entries_for_ticker`, `remove_entries_for_method` | Each public method is one short transaction; nothing is left partially written on failure. A watchlist holds one ordered, contiguous list of entries — every removal renumbers the survivors from zero rather than leaving a gap. `create`/`rename`/lookup/removal raise typed conflict/not-found errors rather than leaking SQLAlchemy/SQLite exceptions. `delete`, `rename`, `summary` and the removal methods never decode a stored entry, so they work on a watchlist holding an entry an earlier version saved; `delete` returns the decoded watchlist only when every entry can be read. |

Both `list_keys` methods require an explicit positive integer `limit` and accept
a nonnegative integer `offset` (default zero); booleans are rejected. They select
only key columns, validate stored keys and encoding versions, and return typed
tuples ordered by canonical stored identity. Each page uses one snapshot;
separate pages across concurrent writes do not form a frozen database view.
Empty pages return empty tuples. Malformed selected data raises explicitly.

Inspection is read-only administrative access: it performs no provider calls,
refresh, deletion, financial recalculation, or freshness-policy change. Normal
financial input resolution continues through `get` / `get_series`; the existing
cache protocols do not acquire these SQLite-specific inspection methods.

### Durable instrument profiles

`SQLiteInstrumentProfileRepository` persists composed identity/kind evidence keyed by a minted `profile_id`, not by ticker: only a resolution that yields a provider-verified identity anchor (`SecurityIdentity.issuer_identifier`) becomes durable, so a ticker that never earns an anchor keeps resolving live on every request, exactly as the request-scoped composer above does unwrapped. `CachedInstrumentProfileResolver` layers freshness/TTL/refresh over that repository: a fresh durable profile is reused without a provider call; a stale or missing one refreshes live. When a refresh's anchor disagrees with the stored one — a **ticker reuse**, such as delisting and relisting — the prior row is superseded (retained, never deleted or overwritten) and a new profile is minted; the resolver serializes this decision per ticker so concurrent callers (watchlist refresh's worker pool) cannot mint two competing profiles for the same ticker. Provider precedence and disagreement handling remain entirely owned by the request-scoped composer described above; the durable layer adds only persistence, freshness and the identity/ticker-reuse rule on top of it, matching the "Time-bounded provenance" invariant (see [*Architectural invariants*](#2-architectural-invariants)). See the [P2-Profiles contract](milestones/v0.2/p2-profiles/P2_PROFILES_CONTRACT_AND_SLICE_PLAN.md) for the full identity-key, precedence, freshness and historical-snapshot design.

Every production instrument-profile composition site (each strategy's execution adapter, which both its direct command and its watchlist refresh call) resolves through this durable cache wherever a database is already open for another reason; a genuinely storage-free CLI invocation (no `--save-run`, no refresh) remains live-only rather than opening a database solely to populate the cache.

An `AnalysisRun`'s persisted `instrument_profile` is the immutable value captured at execution time regardless of whether it came from a live call or the durable cache; a later ticker-reuse supersession never relabels an already-persisted run, since replay (see [*`AnalysisRun`*](#analysisrun) below) reads only that stored snapshot and never the durable cache's current state.

### `AnalysisRun`
A durable investor-domain record of one requested analysis. It owns an `analysis_run_id`, ticker, analysis/method, requested `as_of`, configuration snapshot, status, typed result payload, resolved-input provenance, warnings, timestamps, calculation/version identifiers, and the nullable security identity/instrument-profile snapshot used by that completed run (including provider and `resolved_at`). Its `telemetry_run_id` field is always empty: the engine records no run telemetry, and the field goes the next time the stored run format changes for another reason.

A report is a rendering of an Analysis Run, not a second canonical result object. Viewing an old run must use its persisted identity snapshot rather than re-resolving the ticker and silently relabeling history after ticker reuse.

The investor-report boundary is a deterministic, versioned projection. Given the same persisted Analysis Run, projection version, presentation mode, and explicit locale/format options, it must produce the same semantic report without provider calls, LLM calls, financial recalculation, mutable cache reads, or wall-clock-dependent enrichment. The report exposes its projection version separately from the run's calculation method version and typed result-schema version. A breaking change to report structure or field meaning requires a new projection version; historical projection versions remain reproducible or require an explicit, auditable migration rather than being silently reinterpreted.

### Watchlist / refresh workspace
Named watchlists hold tickers and supported requested analyses. A user-initiated refresh may execute independent ticker/analysis jobs concurrently and persist each outcome as it finishes. No daemon, scheduler, proactive monitoring, or notification service is implied.

### Database readiness and explicit maintenance

The [fresh database readiness contract](milestones/v0.2/step-3.3a/STEP_3_3A_CONTRACT_AND_SLICE_PLAN.md)
is implemented by `investment_analysis_engine/data/repositories/readiness.py`. CLI cache composition
checks required persistence before use and initializes only missing or verified
empty storage through the Alembic migrations in `investment_analysis_engine/data/repositories/migration_scripts/`, which ship inside the package. Existing schemas require
explicit operator upgrades. Repositories remain lazy borrowers; analyzers own no
schema management. `readiness_lock.py` coordinates automatic, explicit and manual
migration owners through a persistent OS-locked sidecar, followed by an authoritative
recheck, transactional DDL and revision/structure verification before commit.

`inspect_database()` uses a read-only consistent snapshot without initialization;
`upgrade_database()` explicitly migrates only fresh or supported compatible
storage. The hidden `investment_analysis_engine/cli_database.py` maintenance group exposes these through
`db status` and `db upgrade`, with target overrides and versioned JSON reports.
Typed sanitized errors preserve stable reason categories and analysis envelopes.
Financial cache bypass and storage-free help/imports avoid opening that cache.
The migration bundle currently comprises `0001_persistence`, `0002_research_workspace`,
`0003_watchlist_entries`, `0004_instrument_profiles`, `0005_remove_cancelled_outcome`, `0006_run_watchlist_columns`, and `0007_company_about`; older-schema support
is verified with synthetic history. See [Local Database Operations](../user/DATABASE.md)
for target selection, error recovery and installation/platform limits.

---

## 9. Presentation and reports

### Investor-facing result presentation
A narrow presentation seam maps each strategy's typed outputs (see [*Analysis strategies: the boundary*](#6-analysis-strategies-the-boundary)) into a common investor-facing grammar without altering their domain models. The default view is concise and result-first; details expose financial provenance; diagnostics expose resolution mechanics; JSON exposes each strategy's stable versioned machine-readable contract. Material overrides and warnings remain visible. For the identity-name formatting rule this presentation applies (`Instrument Name (TICKER) — Analysis`), see [*Security identity and instrument applicability*](#security-identity-and-instrument-applicability).

Each JSON presentation exposes one explicit nullable `security_identity` snapshot. Identity is presentation metadata: each strategy's presentation `schema_version` bumps when identity or other presentation-only content changes, while its typed result's `result_schema_version` bumps only when the calculation result itself changes. The two version numbers are independent and are not expected to stay in step with each other.

Each strategy's concise view uses investor-facing wording specific to its own method — see the [user strategy guides](../user/strategies/README.md) for what each one says and why; the presentation seam does not impose shared wording across strategies. Successful concise output omits redundant `Status: ok` and `As of: current`; historical requests surface the `as_of` boundary in the heading. All required-input/provider/ticker failures pass through the typed presentation boundary, and every calculation status has an exhaustive plain-English investor label.

---

## 10. Tool dispatch and evaluation

### Tool dispatch

Every strategy is reached through one tool boundary: a tool name, a strict arguments model and a handler that runs the strategy's analyzer and returns its native typed result. The `investment_analysis_engine/tool_dispatch/` package holds the dispatcher, strategy-handler registration, tool names, shared argument and handler types, and request and result shapes. Direct commands, the application layer and the Golden Suite use this boundary, so fixture and production runs use the same code. The Engine retired its model-selection loop on 2026-12-06. The loop function moved out of the Engine and into the Assistant application. The Assistant owns model-based question work and planned multi-step work ([Suite Direction](https://github.com/PeterPontbriand/investment-analysis-suite/blob/main/docs/DIRECTION.md)). The retired loop code remains a [study reference in the Assistant repository](https://github.com/PeterPontbriand/investment-analysis-assistant/tree/main/reference/ian-loop). It is not active Engine code. The Suite repository is the authoritative source for cross-application planning and boundaries.

### Golden-Suite architecture

The production tool-dispatch boundary gives each strategy its own dependency class and handler in its `tool.py` under `investment_analysis_engine/strategies/` (see [*Analysis strategies: the boundary*](#6-analysis-strategies-the-boundary)); the handler is built from that dependency class and a shared `ToolRuntime` (`investment_analysis_engine/tool_dispatch/tool_runtime.py`) that carries only the injected clock and optional profile resolver. The composition root, `investment_analysis_engine/strategy_wiring.py`, declares one frozen descriptor per strategy (identity, tool, arguments model and a typed behavior bundle) and builds read-only indexes from that closed tuple. `register_analysis_tools(dispatcher, handlers)` in `investment_analysis_engine/tool_dispatch/analysis_tools.py` registers an injected mapping from tool to bound handler on the existing `AsyncToolDispatcher`, and rejects the mapping unless it matches `ToolName` in both directions. The caller builds the mapping with `bind_handlers(...)` from each strategy's injected analyzers, provider selections, calculation policy and the runtime. This keeps deterministic fixture composition and live production composition behind the same tool boundary without import-time registration, a second dispatcher, or a generic strategy framework. The tool names are the `ToolName` enum in `investment_analysis_engine/tool_dispatch/tool_names.py`. Each strategy's strict Pydantic arguments model lives in its `tool.py` and subclasses `AnalysisToolArguments` (`investment_analysis_engine/tool_dispatch/analysis_tool_arguments.py`). Tool argument schemas are read from each descriptor's `tool_arguments`; an input that matches no declared strategy raises `UndeclaredStrategyError` (`investment_analysis_engine/core/strategy_errors.py`) rather than falling to a default. Successful calls retain each strategy's native typed execution result. A failed call is classified where the dispatcher catches the exception: `ToolCallResult` carries a `reason_code` (the stable `FailureReasonCode` that `classify_failure` in `investment_analysis_engine/core` gives the exception) and, for a provider failure that carries a kind and a provider, the shared `provider_failure` element built by `provider_failure_of_exception` in `investment_analysis_engine/core`, which the failure envelope also calls. A call to an unregistered tool is `invalid_input`. A successful call carries neither field.

Deterministic fixture composition follows the same shape. A Golden case selects fixtures by identifier only, each identifier defined in the fixture module of its evidence. The generic `investment_analysis_engine/evaluation/composition.py` builds one cross-strategy context (`investment_analysis_engine/evaluation/fixture_context.py`) and asks the evaluation tier, the closed tuple `EVALUATION_STRATEGIES` in `investment_analysis_engine/evaluation/strategy_fixtures.py`, for each declared strategy's dependency class, fixture requirement and declared fixture identifiers (the supported identifier set is derived from the entries). Each strategy states both in its package's `evaluation.py` (the two Graham strategies share `investment_analysis_engine/strategies/_graham/evaluation.py`), and the tier pairs them with the strategy's core bundle by dependency type; a declared tool with no entry raises `UndeclaredStrategyError`. Each case module under `investment_analysis_engine/evaluation/cases/` is single-strategy, named for its strategy package, and holds the reviewed production arguments beside its cases; `investment_analysis_engine/evaluation/catalog.py` fixes the case order and suite versions and reads the arguments from those modules.

```text
Golden Case
   │
   ├── task and the tool it exercises
   ├── fixture IDs
   └── independently verified numeric and domain-outcome expectations
   │
   ▼
production tool dispatch over fixtures
   │
   ├── native typed strategy result
   └── deterministic result
   │
   ▼
Evaluator
   ├── numerical-correctness score
   ├── fixture and execution status
   └── overall case pass/fail
```

The Golden Suite is deterministic: it validates fixtures, contracts, analytics, evaluator behavior and report serialization, and it never calls a model or a live provider. Whether a model picks the right strategy is not measured here; a model reaches the engine only through its API, and any such measure belongs to the application that runs the model. The `evaluate` CLI runs one canonical full-suite or named-case request set and writes one explicit local JSON report.

The ≥90% target is a measurement target, not permission to weaken cases until they pass. Expected native domain outcomes are first-class evidence: a deliberate `input_unavailable` or `not_applicable` result passes only when the case expects its exact observable contract, and the same result fails when success was expected. Infrastructure/fixture failures remain distinct from valid non-success analytical outcomes.

The deterministic runner requires one canonical versioned case catalog and
request-building boundary so a mandatory gate can produce one auditable report.
Test-local per-strategy invocations are supporting evidence, not a substitute for
that complete-suite operation.

---

## 11. Reliability and logging

### Logging boundary

Operational logging and investor presentation remain separate:

```text
Engine
   │
   ├── typed analysis result ─► investor presenter ─► terminal/run view
   └── operational logging ───► human-readable execution diagnostics
```

The engine records no machine-readable run telemetry. The trajectory telemetry it once had, which served its retired
model loop, was removed; a copy is kept for study in the
[Investment Analysis Assistant repository](https://github.com/PeterPontbriand/investment-analysis-assistant/tree/main/reference/ian-telemetry).

### Failure boundary

- A failed tool call is classified where the dispatcher catches the exception, as described under *Tool dispatch*.
- Non-recoverable failures halt with structured diagnostics.
- Synchronous tool handlers run off the event-loop thread. Python cannot safely terminate arbitrary running thread work, so handlers still require their own I/O timeouts and idempotency safeguards.

---

## 12. Planned work

- **Application layer and local HTTP API** (work package API): one application layer that the CLI and a versioned local HTTP API, `ian serve`, both call. It owns production composition and returns the existing typed documents; it holds no financial logic and no strategy-specific code. The API is bound to `127.0.0.1` behind a per-launch token, and a separate GUI application is its first consumer. See the [API contract](milestones/v0.2/api/API_CONTRACT_AND_SLICE_PLAN.md).

- **ETF aggregate FCF** (P2-ETF, deferred beyond Step 3.5): remains planned. The strategy will own its holdings-effective-date, weighting, cash/derivative, currency, missing/stale constituent, coverage, rebalancing, and `as_of` semantics plus native typed configuration/result/tool identity. It may reuse company-level calculations for constituents but must not add ETF branches to or redefine the existing company-level FCF Growth strategy. Company-level FCF requested for a known ETF remains explicitly `not_applicable`; orchestration cannot silently substitute the aggregate strategy.

---

## 13. Module boundaries

This table is the single declaration of the top-level units under `investment_analysis_engine/` and the imports between them. A unit is each directory directly under `investment_analysis_engine/`, plus `strategy_wiring` (`investment_analysis_engine/strategy_wiring.py`), and `cli` (`investment_analysis_engine/main.py` and every `investment_analysis_engine/cli*.py`), except that a file directly inside a package under `investment_analysis_engine/strategies/` whose name (without `.py`) is a unit's name (`cli`, `evaluation`, `workspace` or `application`) belongs to that unit. An import is any `import investment_analysis_engine.X` or `from investment_analysis_engine.X import ...` in a file under `investment_analysis_engine/`, including one inside a function, attributed to the file it names; imports within one unit are not listed. The table lists each unit in its layer. A unit that imports no other unit is in layer 0, and any other unit is one more than the highest layer it imports, so each layer imports only from the layers before it. `scripts/check_package_dependencies.py` fails on any import loop between units and on any difference between the table and the code, including a wrong layer or row order, so change the table in the same change that adds or removes an import between units.

| Package | Layer | Owns | Imports |
| --- | --- | --- | --- |
| `core` | 0 | The package root, the shared clock, core result and status types, strategy errors, constants, the ticker normalization rule, the stable failure codes and the classifier that maps an exception to one, and the glossary term of each value of the status, reason, failure and provider code sets, which sit beside the code sets. |  |
| `help` | 0 | The served help content: the generated help bundle, its model and its loader. |  |
| `config` | 1 | The application settings object and its environment and profile loading, path validation, and the strategy-settings loader. | `core` |
| `data` | 2 | Provider contracts and adapters, financial-fact provenance and resolution, instrument identity and profiles, the license class of each data provider, the price lookup (the current price or the price as of a date of a ticker, with no analysis), the SQLite database layer with the provider-data and cache repositories and the personal-use mark they set, and the glossary terms of the input-source, reporting-period, accounting-scope, capital-expenditure-sign, instrument-kind and quote-freshness code sets. | `config`, `core` |
| `utils` | 2 | Logging setup. | `config` |
| `analysis` | 3 | The `BaseAnalyzer` and `AnalysisContext` contract, the strategy-neutral financial-resolution helpers, the shared pure metrics (market capitalization, gross profit, EBIT, depreciation and amortization, EBITDA, total debt, long-term debt, enterprise value, invested capital, free cash flow and its yield), the selection base, the run-outcome models, and the glossary terms of the run outcomes and of the shared industry-class, share-count and split-adjustment code sets. | `core`, `data` |
| `tool_dispatch` | 3 | The tool dispatcher, the registration of analysis-tool handlers, the tool names, the request and result shapes of one tool call, and the shared base for tool arguments and handlers. | `core`, `data` |
| `reporting` | 4 | The presentation helpers the strategy presenters share, the replay-projector contract the strategies implement, the typed models of the `--json` documents no single strategy or workspace command owns and of the parts several documents share, the failure envelope, and the headline cell with its glossary term. | `analysis`, `core`, `data`, `help` |
| `strategies` | 5 | One package per analysis strategy, each with its analyzer, configuration, settings model, result, selection, tool arguments and handler, presenter, CLI command, evaluation fixture composition, replay projector, and `--json` document model, plus the code several strategies share. Each strategy's vocabulary also holds the glossary term of each of its headline cells and of each value of the code sets it defines. | `analysis`, `core`, `data`, `tool_dispatch`, `reporting` |
| `workspace` | 6 | The closed selection and native-evidence unions, analysis requests, run capture, watchlists, refresh, and the run and watchlist repositories. | `analysis`, `core`, `data`, `strategies` |
| `strategy_wiring` | 7 | The closed, statically declared list of supported strategies and their shared wiring, including each strategy's glossary term and the term tables its vocabulary declares. | `analysis`, `core`, `tool_dispatch`, `reporting`, `strategies`, `workspace` |
| `workspace_documents` | 7 | Saved-run replay and the typed refresh, runs and watchlist documents, with the table of the `--json` documents no single strategy owns. | `analysis`, `core`, `data`, `reporting`, `workspace` |
| `application` | 8 | The read operations (watchlist list and show, runs list, show and compare), the instrument profile read and lookup, the price lookup operation, direct analysis (`analyze` and its outcome, with the saving of a run and the provider check after a failure), refresh (`prepare_refresh`, `run_refresh` and its outcome, with its progress callback), the refresh job an API server keeps (`RefreshJobs`), the engine service's files and the start at login, the service store with its users, databases and clients, the application context they take, the one readiness-checked database opener, the production provider and cache composition, and the application tier that pairs each strategy's run function with its core bundle. Each strategy contributes its own `application.py` (its settings loader, run function and text renderer). They return domain objects and documents and raise typed failures; they hold no CLI code, and the only module in `application/` that names strategies is the tier. | `analysis`, `config`, `core`, `data`, `reporting`, `strategies`, `strategy_wiring`, `workspace`, `workspace_documents` |
| `evaluation` | 8 | The Golden case catalog, deterministic evaluator, fixtures, and evaluation reporting. | `core`, `data`, `tool_dispatch`, `strategies`, `strategy_wiring`, `workspace` |
| `api` | 9 | The local HTTP interface served under `/v1`: the application factory, the route table, the endpoint handlers, the request bodies, the request checks (Host, Origin, bearer token), the caller a token stands for and the scope each route needs, the error mapping, the selection forms and the documents only the API serves, the help documents, locale negotiation and the headers that state the locale, and the registry of the shared code sets with the glossary term of each of their values. It calls the application operations, reads the help bundle directly because reading help is not an application operation, and holds no calculation and no logging setup. | `analysis`, `application`, `config`, `core`, `data`, `help`, `reporting`, `strategy_wiring`, `workspace`, `workspace_documents` |
| `cli` | 10 | The Typer commands (including `serve`, which launches the local HTTP interface, and the `service` group, which runs it as a long-lived service), their production wiring, and the process entry points (`main` and the start at login's `cli_service_entry`). | `analysis`, `api`, `application`, `config`, `core`, `data`, `evaluation`, `reporting`, `strategies`, `strategy_wiring`, `utils`, `workspace`, `workspace_documents` |

The MCP adapter is not a unit of this table. It is a separate package, `investment_analysis_mcp` in `mcp_adapter/`, with its own wheel, and it reaches the engine through the local HTTP API only. `scripts/check_package_dependencies.py` also fails when a file of the adapter imports `investment_analysis_engine`, or when a file of the engine imports `investment_analysis_mcp`. [`MCP_ADAPTER.md`](../user/MCP_ADAPTER.md) describes the adapter.

The provider/resolver/cache seams live with the narrowest responsible package rather than inside `BaseDataClient`. `data` owns the SQLite database layer (connection, schema, migrations and readiness) and the provider-data and cache repositories, under `investment_analysis_engine/data/repositories/`; `workspace` owns the repositories of its own records, analysis runs and watchlists, under `investment_analysis_engine/workspace/repositories/`; callers consume typed domain objects rather than SQL rows.

`data/repositories/` owns all SQLite-specific code: importing `sqlite3`, importing `sqlalchemy.dialects`, raw SQL (`exec_driver_sql` and `sqlalchemy.text`) and reading `sqlite_errorcode`. Every other module that touches storage, `workspace/repositories/` included, uses dialect-neutral SQLAlchemy Core only (`select`, `insert`, `update`, `delete`, `func`, `Connection`, `RowMapping`, the exceptions in `sqlalchemy.exc`, and URL parsing). `scripts/check_database_boundary.py` enforces it and lists no exceptions; code that needs SQLite-specific behavior moves into `data/repositories/`. Issue #291 records why: a PostgreSQL option stays contained only while that code stays in one place.

---

## 14. Contributor guardrails

- Preserve existing behavior outside the active step.
- Use the smallest change that satisfies the current milestone plan.
- Do not create a generic strategy registry merely because multiple strategies exist.
- Do not collapse distinct analysis methods behind ambiguous names or optional-field bags.
- Keep calculators free of provider/cache/CLI I/O.
- Enforce requested `as_of` as an information boundary; do not substitute later current facts.
- Do not claim a production AAA-yield series until its identity, semantics, availability, and integration are explicitly approved.
- Do not use operational logger lines as the primary investor-facing result renderer.
- Do not force heterogeneous strategies into one generic result object merely for presentation.
- Do not build a daemon, scheduler, proactive-monitoring service, notification system, full-screen TUI, or executive-report generator before the roadmap step that owns it.
- Keep application persistence SQL in the repositories of `data` (`investment_analysis_engine/data/repositories/`) and `workspace` (`investment_analysis_engine/workspace/repositories/`); migration DDL and test setup/assertion SQL retain their established owners.
- Run Ruff, `mypy --strict`, and pytest according to the active milestone plan.
- Never read the wall clock directly; use an injected clock (see [*Time and the analysis boundary*](#5-time-and-the-analysis-boundary)).
