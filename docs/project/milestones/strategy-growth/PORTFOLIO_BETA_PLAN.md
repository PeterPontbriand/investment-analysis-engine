# Portfolio beta plan

The plan for portfolio beta, the engine's first operation that takes holdings in a request, and for the portfolio
analysis family that it starts. It follows the [Market beta plan](MARKET_BETA_PLAN.md), whose decision BT18 reserved it,
and it serves Investment Analysis Portfolio ([Portfolio plan](https://github.com/PeterPontbriand/investment-analysis-portfolio/blob/main/docs/PLAN.md)).

## At a glance

- **What it is:** a second family of analysis strategies for portfolio-wide calculations, with portfolio beta as its first
  member. A portfolio strategy takes a holdings snapshot in a request. Portfolio beta returns one beta for the holdings,
  against one benchmark, in one return currency, over the months that every holding shares. It also returns the beta of the whole
  portfolio with cash, the holdings it left out and why, and the month-by-month return pairs.
- **What else it builds:** a generic job core that refreshes and portfolio analyses share, a saved run for portfolio analyses,
  an HTTP API for them (all under `/v1/portfolio-analyses`), the matching MCP operations and one direct command.
- **What it is not:** a valuation of holdings (Investment Analysis Portfolio does that), a blended benchmark, a forecast, a
  recommendation to buy or sell, a change to the Market beta strategy, or a change to any refresh endpoint or document.
- **Rules it follows:** `AGENTS.md`, the [local HTTP API rules](../../ARCHITECTURE.md#local-http-api-rules), the Market beta
  decisions BT1 to BT20, the decisions PB1 to PB14 in [Appendix A](#appendix-a-decisions-pb1-to-pb14) and the decisions PA1 to
  PA32 in [Appendix B](#appendix-b-decisions-pa1-to-pa32). It adds no data provider and costs $0.
- **When:** after release 1.1.0. The code ships in release 1.2.0. Investment Analysis Portfolio needs it for its Beta screen
  (unit PF.3a in its plan).

## Sequence and status

| Order | Work | Status | Completed |
| :--- | :--- | :--- | :--- |
| 1 | [Plan record](#bt3-plan-record) | Complete | 2026-12-29 |
| 2 | [Job core (BT.3a)](#bt3a-job-core) | Complete | 2026-12-29 |
| 3 | [Portfolio strategy family and Portfolio beta (BT.3b)](#bt3b-portfolio-strategy-family-and-portfolio-beta) | Complete | 2026-12-29 |
| 4 | [API, saved runs and MCP (BT.3c)](#bt3c-api-saved-runs-and-mcp) | Complete | 2026-12-29 |
| 5 | [Release 1.2.0 (BT.3d)](#bt3d-release-120) | Complete | 2026-12-29 |

## Work units

### BT.3 plan record

- **Problem:** the Market beta plan leaves the portfolio operation to the Portfolio plan, and the Portfolio plan left
  portfolio beta out of its version 1.
- **Decision:** PB1 to PB14 and PA1 to PA32, approved by the project owner on 2026-12-29.
- **Scope:** this plan, its entry in the Master Plan, and a link from the Market beta plan.
- **Branch:** `docs/bt3-portfolio-beta-plan` and `docs/bt3-portfolio-analyses-plan`.
- **Detail:** [Appendix A](#appendix-a-decisions-pb1-to-pb14) and [Appendix B](#appendix-b-decisions-pa1-to-pa32).

### BT.3a job core

- **Problem:** the refresh job code holds the state machine, queue, stop and kept-job rules, but it is tied to refreshes. A
  portfolio analysis reads many tickers and is long work, so it needs the same machinery.
- **Decision:** PA8 and PA9. The job core becomes generic, and refresh is one kind of job. One lane runs one job at a time,
  whatever its kind. No refresh endpoint, document, failure code or MCP operation changes.
- **Scope:** the generic core, the refresh kind on top of it, the import changes in the files that name the old types, and tests
  that keep every existing refresh test passing unedited.
- **Branch:** `feat/bt-3a-job-core`.
- **Detail:** PA8 and PA9 in [Appendix B](#appendix-b-decisions-pa1-to-pa32). ⚠ no slice plan yet.

### BT.3b portfolio strategy family and Portfolio beta

- **Problem:** no strategy takes holdings, and the instrument envelope needs a ticker. A portfolio calculation cannot fit it.
- **Decision:** PA1 to PA7 and PA17 to PA25. A sibling `BasePortfolioAnalyzer`, the closed tuple `PORTFOLIO_STRATEGIES`, a
  holding runner, and Portfolio beta as the first strategy, with amounts in their own currency converted by the engine.
- **Scope:** the family, the shared beta statistics, the strategy with its settings, codec, presenter and direct command
  (PA27), the user guide, glossary terms and `FINANCE_MATH.md` section, the scenario tests, and the rule edits of PA29.
  The direct command has no `--save` yet: it needs the saved-run table, so BT.3c adds it. The Golden Suite runner
  dispatches instrument tools, so the PA31 scenarios are unit tests in `tests/analysis/portfolio_beta/`; Golden Suite cases
  for portfolio strategies need their own decision.
- **Branch:** `feat/bt-3b-portfolio-beta`.
- **Detail:** [Appendix B](#appendix-b-decisions-pa1-to-pa32). ⚠ no slice plan yet.

### BT.3c API, saved runs and MCP

- **Problem:** a client cannot start, follow, keep or read a portfolio analysis.
- **Decision:** PA10 to PA16 and PA26. Portfolio jobs always answer `202`. A new table keeps saved runs.
- **Scope:** the eight endpoints, the feature name `portfolio_analyses`, the failure codes, the migration and repository, the
  saved run and its record, the regenerated OpenAPI file, schemas and `operations.json`, the seven MCP operations with their
  tests, the `--save` option of the direct command, and a measured cold run of the project owner's real portfolio.
  Three points differ from the decisions as written. A job reports `total`, `finished` and `remaining` and no `admitted`,
  because a portfolio analysis reads its holdings in one pass and learns that a holding is admitted only when it finishes.
  The request body has no `provider_check`, because the strategy reports a provider failure for each holding, in the result.
  The stored record is not an MCP operation, as the stored record of a run is not: the adapter never offers a record export.
- **Branch:** `feat/bt-3c-portfolio-api`.
- **Detail:** [Appendix B](#appendix-b-decisions-pa1-to-pa32). ⚠ no slice plan yet.

### BT.3d release 1.2.0

- **Problem:** the unit has no release.
- **Decision:** PA30. The release follows the release rules for pre-releases and tags.
- **Scope:** the version bump, `uv.lock`, `schemas/openapi.json`, the release note (it names the new table) and the check for
  the tag the project owner pushes.
- **Branch:** `chore/release-1-2-0`.
- **Detail:** ⚠ no slice plan yet.

## Scope limits

- The operation takes values from the request. The engine does not value holdings and does not read a portfolio. It converts
  each amount into the return currency (PA18).
- No blended benchmark, no weekly or daily returns and no risk-free rate (BT5, BT19).
- No beta that follows the changing holdings over time. That needs prices at every flow date and belongs to the
  Portfolio plan (PB1). A calculation that needs transaction history takes a different input (PA6).
- The endpoints are additive to `/v1`. They change no existing response.
- No generator for portfolio strategies and no delete operation for saved runs (PA5, PA16).
- The Investment Analysis Portfolio app calls the HTTP API and not the MCP adapter.

## Acceptance criteria

- The result for holdings that share all months equals the weighted average of their single-ticker betas, and the
  tests show it.
- The result for holdings that differ in months equals the beta of the fixed-weight portfolio on the common months,
  and the tests show that an average of stored betas would differ.
- A window under 36 common months gives no number, and the result names the holdings that limit it.
- Each left-out holding has a reason, and the result states the share of invested value that the number covers.
- Cash has beta zero, and the result carries both the invested-part beta and the whole-portfolio beta.
- A portfolio with USD and CAD holdings and cash gives one result in one return currency, and the result states the rate and its
  date.
- The saved run keeps the holdings lines and the license classes of its inputs. The MCP adapter withholds it from a
  model unless the project owner chooses `share`.
- Every existing refresh test passes unedited after the job core change.
- Every check in `AGENTS.md` section 7 passes, and the OpenAPI file, the MCP operations and the generated help are
  current.

## Background

On 2026-12-17 the project owner asked for the engine to be ready for portfolio beta, one of the first features of
Investment Analysis Portfolio. The Market beta plan fixed three rules for it (BT18). On 2026-12-28 the project owner
asked to import the real portfolio into the Portfolio app and see its beta. The list PB1 to PB14 came from that request. It
also answers the open questions of the Market beta plan: the endpoint, cash, holdings without a beta, and whether the saved run
keeps the holdings.

On 2026-12-29 the project owner asked for the exact shape of the endpoint. A first draft built portfolio beta as a one-off
operation. The project owner decided that portfolio-wide calculations are not a one-off, that nothing but the project owner's own
copy of the suite is installed yet, and that the engine should be built right once. The list PA1 to PA32 replaces the first
draft. It sets up a family of portfolio strategies and a generic job core, and portfolio beta is the first member.

## Appendix A: decisions PB1 to PB14

Approved by the project owner on 2026-12-29. The list is kept word for word, with its headings one level lower. The
answers to its questions: only Wealthsimple accounts are the real portfolio today, and nothing stops the real import.

### PB1. Scope of the first beta.

Recommendation: one beta for the whole portfolio, and one for each account, of today's holdings. It answers "how has my current mix behaved against the market over the past five years". It is not a forecast and not the beta of the past holdings. Rejected: a beta that follows the changing holdings over time (needs history of prices at every flow date, which PF.4 builds).

### PB2. Where the calculation runs.

Recommendation: in the Engine, as BT18 and the suite Direction of 2026-12-15 require. The Portfolio app sends weights and shows the result. It does no beta math. Rejected: the Portfolio app averaging the single-ticker betas, because BT18 rule 2 shows that this gives a wrong number when holdings use different months.

### PB3. Weights.

Recommendation: each holding's weight is its current market value divided by the total, in the return currency, from the PF.3 valuation. The weights are fixed for the whole window. The app shows the date of the prices that made the weights.

### PB4. Benchmark and return currency.

Recommendation: one benchmark for the whole run. The default follows the home currency: Canadian dollars with XIC.TO. The project owner can switch the run to US dollars with SPY. A holding in the other currency is converted with the Bank of Canada rate, by the rule the Engine already uses for market beta (BT12). Rejected for v1: a blended benchmark (BT19), which needs weights that the investor chooses.

### PB5. Common months.

Recommendation: the Engine recomputes every holding's beta on the months that all holdings share, as BT18 rule 2 says. Window: 60 months at most, 36 at least, as for market beta. The result names the holdings that shortened the window.

### PB6. Too few common months.

Recommendation: the Engine gives no number, and names the holdings that limit the window and the months each one has. The Portfolio screen lets the project owner leave one of them out of the beta and run again. The screen then states the share of value that is left out. The Engine never drops a holding by itself.

### PB7. Holdings without a beta.

Recommendation: funds without a ticker, bonds, GICs, crypto and any holding without an Engine ticker or with too little history are left out of the weights. Each one is listed with its reason and its share of invested value. The result states "covers X% of invested value". The screen shows a warning below 80% coverage and still shows the number. The 80% is a named setting in the Portfolio app, not a hidden constant.

### PB8. Cash.

Recommendation: cash has a beta of zero by definition. The request carries the cash amount as one extra line, and the Engine returns two numbers: the beta of the invested part, and the beta of the whole portfolio with cash. The screen shows the whole-portfolio number first. The cash amount comes from the ledger at face value (PF13).

### PB9. What the screen shows.

Recommendation: a new screen named Beta in the side panel. It shows:
- the adjusted beta as the main figure, and the raw beta beside it, each with a plain-words line;
- the benchmark, the return currency, the number of months, the end month and R-squared;
- a table of the holdings: weight, beta and contribution (weight times beta), sorted by contribution;
- the left-out holdings with reasons and the coverage line;
- one fixed sentence that the number describes the past and is not a forecast;
- no "buy" or "sell" wording anywhere.
Wording follows the Portfolio wording rules (one word per concept, no third-person "the app", tooltips instead of help icons).

### PB10. Engine endpoint.

Recommendation: a new additive endpoint, `POST /v1/portfolio-analyses`, scope `analyze`, with a new feature name in `GET /v1/info`. The request holds a list of lines (ticker, weight), an optional cash amount, the benchmark choice and the return currency. The Engine plan for this unit fixes the exact shape. The Portfolio app checks the feature name and not the version, as PF20 says. MCP clients: the BT.3 unit also adds the operation to the MCP adapter in the same release (1.2.0), so an MCP client can run a portfolio beta from holdings that it supplies. The adapter builds its tools from the API description in `operations.json`, so this is a regenerated file plus tests, not a new design. The Portfolio app itself calls the HTTP API directly (WP21), not the adapter. Rejected: a new strategy in the watchlist (a portfolio is not a ticker).

### PB11. Saved runs and privacy.

Recommendation: the Engine saves the run with its holdings lines, so the number can be checked later. The holdings stay in the project owner's own Engine database and leave the machine nowhere. The MCP adapter withholds portfolio runs from a model by default (data-use mode `withhold`, MA17) until the project owner chooses `share`. Version 1 of the Portfolio app sends no holdings to a model, as PF21 says.

### PB12. Data terms.

Recommendation: Yahoo Finance prices stay `personal_use_only`, as PF21 says. Using them for the project owner's own beta on his own devices is allowed. A separate decision is needed before the app is public or paid. The run keeps the license classes of its inputs.

### PB13. Order of work.

Recommendation, in this order:
1. Engine 1.1.0 is done: release PR #504 is merged, and the tag v1.1.0 is on commit 253b43e with the release published. Nothing waits on it.
2. In parallel: Portfolio PF.3 valuation (needs the 1.1.0 exchange-rate endpoint), and a new Engine unit BT.3 "Portfolio beta operation" planned and built in a thread of its own, shipping in Engine 1.2.0.
3. Portfolio unit PF.3a "Portfolio beta" (the Beta screen), minimum Engine 1.2.0.
4. The Portfolio plan changes PF26: portfolio beta moves from "not in version 1" to PF.3a. The Engine plan gets the BT.3 row.
Rejected as the fast path: showing the weighted average of the single-ticker betas from Engine 1.1.0 now. It is one step faster and gives a number that BT18 says can be wrong.

### PB14. Getting the real portfolio in.

Recommendation: PF.2, PF.2a and PF.2c already import the real Wealthsimple files. What beta still needs from the import is an Engine ticker on every holding that has one (Canadian listings end in `.TO`). The PF.3 preview asks for the missing tickers, and asks the Engine first whether two tickers are one instrument (Engine issue #497). The project owner says what, if anything, still stops the real import today. PF.2b (the new-user guide) is not needed for beta and stays Planned.

## Appendix B: decisions PA1 to PA32

Approved by the project owner on 2026-12-29, including the scope of the job core change (the eight accepted files of PA8), the one database migration of PA14 and the rule edits of PA29. The list is kept word for word, with its headings lower. The question of the first draft about mixed currencies led to the currency rules in PA2, PA3, PA18 and PA24.

### A. The family

#### PA1. How are portfolio-wide calculations built?

- **Recommended:** as a second strategy family, beside the instrument strategies. A portfolio strategy subclasses a new
  `BasePortfolioAnalyzer[ResultT, ConfigT]` with `run_analysis(portfolio, context, config)`, where `portfolio` is a typed
  holdings snapshot (PA2) and `context` is the existing `AnalysisContext`. Each portfolio strategy owns its typed
  configuration, calculation and result, as every strategy does. Portfolio beta is the first member.
- Alternatives:
  - A one-off function for portfolio beta (the first draft of this list). Rejected: each later calculation would rebuild the endpoint,
    saved run, job and MCP exposure.
  - Forcing a portfolio through the ticker envelope with a made-up ticker. Rejected: it would break run lists, comparisons,
    refresh entries and the `NOT NULL` ticker column.
- **Why:** the project owner named more portfolio-wide calculations to come. Doing it once, properly, costs less than doing
  it for each one.

#### PA2. What is the input?

- **Recommended:** a `PortfolioInput`, typed and frozen: one `return_currency` (`USD` or `CAD`), 1 to 100 lines, and optional
  `cash`. A line holds a client `reference`, an optional `label`, a `ticker` or null, an optional `left_out` flag, a `currency`
  and a `value` **in that currency**. `cash` is a list of amounts, each with a `currency`, at most one for each currency, so
  a USD cash balance and a CAD cash balance are two entries. Amounts are decimal text, never floats.
- **Mixed currencies:** a portfolio of USD and CAD holdings is the normal case, so the request carries each amount in its own
  currency and the **engine** converts to the return currency (PA18). The Portfolio app does not convert for this feature.
  Two things are separate: the *weights* use the converted values, and the *returns* of each holding are converted month by
  month by Market beta (BT11, BT12). Both rules are the engine's, so a client and an MCP caller get the same answer.
- The input is a snapshot of today's holdings (PB1). A calculation that needs transaction history (a money-weighted return, for
  example) takes a different input and is a later, separate decision. Nothing here blocks it.
- **Why:** this is the shared input of every calculation on the project owner's list (PA6).

#### PA3. What are the rules for the lines?

- **Recommended:**
  - `reference`: non-empty, at most 64 characters, unique in the request, echoed back.
  - `label`: optional, at most 120 characters, marked as outside text.
  - `currency`: an ISO 4217 code. `USD` and `CAD` are converted. A line in any other currency has no rate (the engine holds
    the Bank of Canada `FXUSDCAD` series only), so it is left out with reason `incompatible_currency`. A cash entry in any other
    currency is refused with `invalid_parameter`, because cash cannot be left out without changing the answer.
  - `value`: a decimal greater than zero, in the line's `currency`. Each cash `amount`: a decimal of zero or more. No negative
    values: short positions and margin are out of scope for version 1. No value that is not finite.
  - `ticker`: a ticker or null. Null means that the holding has no ticker (a fund without one, a bond, a GIC, crypto).
  - `left_out`: optional boolean, false when absent. The Portfolio screen uses it for PB6, so a rerun keeps every line.
  - Two lines with the same ticker are refused with `invalid_parameter` and the references named. The client adds them
    first. Whether two tickers are one instrument is for the client and Engine issue #497.
- **Why:** clear limits and no hidden defaults. The client keeps its own holding keys.

#### PA4. How does a portfolio strategy get per-holding data?

- **Recommended:** through an injected **holding runner**, a shared capability in `analysis/shared/`. A portfolio strategy
  receives it at construction, like every dependency. The runner runs an instrument analysis for each line that has a
  ticker, with bounded concurrency (as a refresh does), honors cancellation, reports one progress event for each line, and
  returns the typed instrument results in line order. Portfolio beta asks it for Market beta results. Concentration needs
  no per-holding data and does not call it.
- The runner runs each instrument analysis through that strategy's own analyzer, so point-in-time, currency and provenance rules
  are not repeated (`AGENTS.md` §9). It saves no per-holding run.
- **Why:** this keeps the progress and cancellation plumbing out of every portfolio strategy. The strategy still owns what it
  asks for and what it does with the answers.

#### PA5. How are portfolio strategies listed?

- **Recommended:** one closed, statically declared tuple, `PORTFOLIO_STRATEGIES`, in `investment_analysis_engine/strategy_wiring.py`
  (or a sibling file the plan names), of `PortfolioStrategyDescriptor` entries. A descriptor declares wiring only: identifiers,
  versions, types and references to the strategy's own functions. No registry, no discovery, no self-registration, no
  descriptor hierarchy, no common result type. `scripts/new_strategy.py` is not extended in this unit: with one member the
  generator would be a guess. A short "Portfolio strategies" section in `STRATEGY_DEVELOPMENT.md`, written from the first
  member, tells the author of the second one how to add it by hand.
- **Why:** `AGENTS.md` §3 already permits this pattern. The rule text changes to name the second tuple (PA31).

#### PA6. Does the envelope fit the calculations to come? (paper check)

- **Recommended:** accept the envelope only if this check holds. It names the calculations on the project owner's list and what
  each needs:

| Calculation | Needs from the holdings | Per-holding data (holding runner) | Fits? |
| :--- | :--- | :--- | :--- |
| Portfolio beta (first) | values, cash, currency | monthly return pairs (Market beta) | Yes |
| Portfolio volatility, maximum drawdown | values, cash, currency | monthly return pairs (the same legs as beta) | Yes, and reuses beta's legs |
| Concentration (largest holding, top N, a Herfindahl index) | values | none | Yes, with no holding runner call |
| Currency or sector exposure | values, currency | instrument profiles (currency, sector) | Yes, with a different leg kind |
| Money-weighted return, contribution over time | transaction history | prices at each flow date | No: a different input; a later decision |

- **Why:** the envelope is shared only where all of these agree. The last row is the known limit, and it is stated now.

#### PA7. What is not shared?

- **Recommended:** the result type, the metrics, the limits and the presentation text stay with each strategy. `MetricResult`,
  reason codes and retained provenance are the shared conventions, as for instrument strategies. There is no
  "portfolio result" base class.
- **Why:** this keeps the heterogeneity invariant of Architecture §2.

### B. Asynchronous work

#### PA8. How does the job core become generic?

- **Recommended:** extract a generic job core from `RefreshJob` and `RefreshJobs`: the state machine, the queue, stop, the
  cancellation, the event recording and the kept ended jobs, over a `JobWork` that a kind supplies (what runs, how it reports
  progress, what its result is, and the three hooks for queueing, stopping in the queue and failing). Refresh becomes one
  kind and portfolio analysis another. The refresh behavior, its endpoints, documents, failure codes and MCP operations do not
  change, and the existing refresh tests pass unchanged and unedited. The old `RefreshJobState` becomes the generic job state;
  because a name has one home (`AGENTS.md` §5), the files that import it change their import.
- **Files edited outside new code (they need the project owner's scope approval, `AGENTS.md` §4):** `application/refresh_jobs.py`,
  `application/scheduler.py`, `api/refresh_documents.py`, `api/routes.py`, `api/handlers.py`, `api/app.py`, `cli_serve.py`
  and `core/failure_codes.py`.
- **Why:** this is the refactor the project owner asked for. It lands first, alone, so a regression is caught before anything depends on it.

#### PA9. Do portfolio jobs share the lane with refreshes?

- **Recommended:** yes, one lane. One job runs at a time, whatever its kind. At most 10 jobs wait, counted across kinds. When
  the lane is full, a refresh keeps its existing failure `refresh_job_running`, and a portfolio analysis gets the new
  `portfolio_job_running`.
- **Why:** both call the same data providers behind the shared request limiter. Two lanes would fight over it.

#### PA10. What does a portfolio job look like?

- **Recommended:**
  - `POST /v1/portfolio-analyses` always answers `202` with a `Location` that names the job. It first checks everything it
    can without running (the request, the method, the selection, the scope), so a bad request answers `400` and starts no job.
  - The job's ID is minted at that point and is the ID of the saved run when the run is saved. It never changes.
  - The poll document names the state (`queued`, `running`, `stopping`, `completed`, `stopped`, `failed`), the totals of
    holdings admitted, finished and remaining, the events after a sequence number (one for each finished holding), and the
    finished analysis document when the job completed.
  - A job is kept in memory. A job that has ended stays among the last 10 ended portfolio jobs, so a client that polls late
    still reads its answer. Refresh keeps one ended job, as today; the kept count is a setting of the kind.
  - A job is not recorded durably. A portfolio analysis only reads and computes, so a restart loses no state, and the client
    sends the request again. A restart answers `404 portfolio_job_not_found` for the old ID, and a saved run stays readable.
- **Why:** a calculation that reads many tickers is long work by nature. One mode for every request, with no sync and job
  split, is simpler for clients.

### C. API

#### PA11. Which endpoints are added?

- **Recommended:** nine, all additive, as a documented family:
  - `GET /v1/portfolio-strategies` (read): the portfolio strategies, as `GET /v1/strategies` does for instrument ones.
  - `GET /v1/portfolio-strategies/{method_id}/selection` (read): the selection form of one.
  - `POST /v1/portfolio-analyses` (analyze): start a job; body `method_id`, `selection`, `portfolio`, `save`, `provider_check`.
  - `GET /v1/portfolio-analyses/{portfolio_analysis_id}/job` (read): poll a job, with `after` for events.
  - `POST /v1/portfolio-analyses/{portfolio_analysis_id}/job/stop` (analyze): stop a job. A queued job leaves the queue, a
    running job stops admitting more holdings.
  - `GET /v1/portfolio-analyses` (read): list saved runs, newest first, paged (`limit`, `offset`, `has_more`).
  - `GET /v1/portfolio-analyses/{portfolio_analysis_id}` (read): read one saved run.
  - `GET /v1/portfolio-analyses/{portfolio_analysis_id}/record` (read): the stored envelope as written, as
    `GET /v1/runs/{id}/record` does.
  - `GET /v1/portfolio-analyses/job` is **not** added: a client holds the ID from the `Location`.
- Every route names its scope, has a summary and described fields, and uses outside-text marks. The 1.1.0 OpenAPI baseline file
  shows only additions.
- **Why:** this follows the refresh pattern and the Local HTTP API rules, so a client that knows refreshes already knows these.

#### PA12. What does `GET /v1/info` show?

- **Recommended:** one new feature name, `portfolio_analyses`. The Portfolio app checks it and not the version (PF20). Each
  portfolio strategy appears in `GET /v1/portfolio-strategies`, so a client checks for the method there (BT17 pattern).

#### PA13. Which failures are added?

- **Recommended:** `portfolio_job_running` (the lane is full), `portfolio_job_not_found` (the job is not kept),
  `portfolio_analysis_not_found` (no saved run with that ID). A request that breaks a rule of PA2 or PA3 answers `400
  invalid_parameter` and names the field. A scope missing is `403 scope_not_granted`.

### D. Saved runs

#### PA14. Where is a saved run kept?

- **Recommended:** a new table `portfolio_analysis_runs`, created by one database migration, with the columns of
  `analysis_runs` that make sense here: `portfolio_analysis_id`, `analysis_id`, `method_id`, `outcome`, `completed_at`,
  `return_currency`, the five version columns (`run_schema_version`, `config_schema_version`, `method_version`,
  `result_schema_version`, `evidence_codec_version`) and the compressed `envelope_json`. It has no `ticker`. The run schema
  version of portfolio runs starts at 1 and follows the run-record rules ("Saved runs are durable"): a change to a stored
  shape keeps a reader for every released shape.
- **The migration adds a table and changes no existing data.** `AGENTS.md` §11 reserves migrations against user data for the
  project owner, so approval of this list is the approval for this one migration. The existing upgrade, backup and restore
  flow carries the table.
- **Why:** one table for the whole family, with no per-strategy table.

#### PA15. What does a saved run keep?

- **Recommended:** the whole request (`portfolio` lines with every field, cash, currency), the selection as run, the result, the
  evidence (each holding's return pairs in the return currency with the provider, adjustment and conversion records the
  instrument strategy gave), and the license classes of the inputs (PB11, PB12). With the lines and the pairs, anyone can
  recompute the number by hand.

#### PA16. Can a saved run be deleted?

- **Recommended:** not in 1.2.0. The holdings stay in the project owner's own database and its backups, and the existing database
  erase removes them. The Portfolio app saves only runs the user chooses to keep (`save` is false by default). A delete
  operation is an additive change if a need appears. (The API has no delete for ordinary runs either.)

### E. Portfolio beta, the first strategy

#### PA17. What are its identifiers and settings?

- **Recommended:** analysis `portfolio_beta`, method `portfolio_monthly_ols_beta`, alias `portfolio-beta`, user-facing name
  "Portfolio beta". Its selection holds `benchmark` (optional), `periods`, `minimum_periods`, `as_of` and `use_cache`, with the
  ranges and meanings of the Market beta selection. Its `settings.toml` holds `periods` 60 and `minimum_periods` 36. The default
  benchmark per return currency (`SPY`, `XIC.TO`) stays a Market beta setting: composition passes it to the holding runner
  (a strategy never reads settings). The Blume constants and the least-squares function move into a shared beta-statistics
  function in `analysis/shared/` that both beta strategies call.

#### PA18. How are the weights set (PB3, PB7, PB8)?

- **Recommended:** first convert every amount to the return currency. A `USD` or `CAD` amount in the other currency is
  multiplied or divided by the Bank of Canada `FXUSDCAD` rate by the rule the engine already uses for a current quote (CAN.2): the
  latest rate dated strictly before the boundary's day, at most 7 days old, through the shared quote-conversion capability. A
  live run uses its execution day, and a historical run uses its `as_of`, so the weights stay point-in-time. When no usable rate
  exists, every amount in the other currency is left out with `exchange_rate_unavailable`, and a cash entry that cannot be
  converted fails the run as `unavailable` with that reason. The result states the rate and its date.
  Then let `V` be the sum of the converted `value` over the included lines, `W` the sum over the left-out lines, and `C` the
  converted cash.
  - Invested part: the weight of line `i` is `value_i / V`.
  - Whole portfolio with cash: the weight of line `i` is `value_i / (V + C)`, and cash has weight `C / (V + C)` and beta 0.
  - A left-out line is in neither denominator, because its beta is unknown, and the engine never treats unknown as zero
    (`AGENTS.md` §8). The result carries `coverage = V / (V + W)`.

#### PA19. How is the common-month beta computed (PB5, BT18)?

- **Recommended:** the common months are the calendar months in which every included line has a return pair, within the last
  `periods` complete months. For each common month, the portfolio return is `Σ weight_i × return_i`, with fixed weights (PB1).
  The raw beta is the least-squares slope of the portfolio return on the benchmark return, with the sample statistics of BT3.
  By linearity it equals `Σ weight_i × beta_i`, where each `beta_i` is that line's beta on the common months, and each line's
  `contribution` is that product. At least `minimum_periods` common months are needed.

#### PA20. Which statistics does the result carry?

- **Recommended:** for the invested part: raw beta, adjusted beta (`0.67 × raw + 0.33`), correlation, R-squared, standard error
  and the month count, each as in Market beta. For the whole portfolio, with `s = V / (V + C)`: raw beta `s × raw`, adjusted
  beta `s × adjusted` (cash has no estimation error, so the Blume pull toward 1 applies to the estimated part only), standard
  error `s × standard error`; correlation and R-squared are the invested part's, because a constant cash share does not change
  them. With no cash, the two blocks are equal and both are present. No intercept (BT8).

#### PA21. What if there are too few common months (PB6)?

- **Recommended:** the result is `unavailable` with reason `insufficient_common_months`, no beta, and the full holding and
  limiting-holding lists (PA23). The strategy never drops a holding by itself.

#### PA22. Which holdings are left out, and why (PB7)?

- **Recommended:** a line is left out with a reason code. A line with no ticker: `no_ticker`. A line with `left_out`:
  `left_out_by_request`. A line whose Market beta result is unavailable: that result's own reason code (for example
  `insufficient_history`, `provider_no_data`, `provider_error`, `incompatible_currency`). If the benchmark cannot be read, every
  line fails and the result is `unavailable` with the benchmark's reason. With no included line: `no_included_holdings`. The new
  codes are `no_ticker`, `left_out_by_request`, `insufficient_common_months` and `no_included_holdings`.

#### PA23. How does the result name the lines that limit the window (PB5, PB6)?

- **Recommended:** `limiting_holdings` lists each included line that lacks at least one month that all the other included lines
  share. Each item has `reference`, `ticker`, `own_pair_count`, `first_month`, `last_month`, `blocking_months` (how many of the
  other lines' common months it lacks) and `common_pair_count_without` (the common months if only this line were left out),
  sorted by `blocking_months`, largest first. It is filled when the status is `ok` with a shortened window, and when it is
  `insufficient_common_months`. The Beta screen uses it to offer "leave this holding out and get N months" with no extra request.

#### PA24. What does the result look like?

- **Recommended:** the strategy's own `PortfolioBetaResult`, projected into a `PortfolioBetaDocument` (`schema_version` 1) that
  the job poll and the saved run both carry. Fields, each described with its unit:
  - identity and time: `analysis`, `method`, `method_version`, `portfolio_analysis_id`, `status`, `reason_code`, `reason`,
    `requested_as_of`, `effective_as_of`;
  - setup: `return_currency`, `benchmark`, `benchmark_is_default`, `periods`, `minimum_periods`, `first_month`, `last_month`,
    `common_pair_count`;
  - amounts as decimal text, all in the return currency: `invested_value`, `left_out_value`, `cash`, `coverage`;
  - `conversion`: the `FXUSDCAD` rate and its date that converted the amounts, or null when nothing needed conversion;
  - statistics: `invested` and `whole` (PA20);
  - lists: `holdings` (reference, ticker, value, weight, weight with cash, beta, own pair count, contribution, sorted by absolute
    contribution; each with the line's own currency and value beside the converted value), `left_out` (reference, ticker, currency,
    value, share of invested value, reason code, reason), `limiting_holdings`
    (PA23), `pairs` (month, portfolio return, benchmark return), `warnings`, `limitations`, `diagnostics`;
  - `license_classes`.

#### PA25. License classes and withholding (PB11, PB12)?

- **Recommended:** the document is marked as a whole, with the classes of its inputs, `personal_use_only` for Yahoo prices. A
  document marked as a whole is withheld as a whole in the MCP mode `withhold`, so a model sees neither the holdings nor the
  numbers by default.

### F. MCP, command line and documents

#### PA26. Which MCP operations are added in the same release (PB10)?

- **Recommended:** the regenerated `operations.json` gains eight operations: `list_portfolio_strategies`,
  `get_portfolio_selection_form`, `start_portfolio_analysis`, `get_portfolio_analysis_job`, `stop_portfolio_analysis_job`,
  `list_portfolio_analyses`, `get_portfolio_analysis` and `get_portfolio_analysis_record`. Their input schemas come from the OpenAPI
  file. The unit adds tests that the generator output is current, that each operation is listed, that a whole-document
  `personal_use_only` mark is withheld in `withhold` and passed in `share`, and that `start_portfolio_analysis` with `save` true
  asks for confirmation like the other tools that write. The Portfolio app does not use the adapter (PF20, WP21).

#### PA27. Is there a command?

- **Recommended:** yes, `ian portfolio-beta`, the portfolio strategy's direct command, because every operation is reachable
  through the command line and the API (the "one front door" rule). It reads the request from a JSON file (`--request <file>`),
  runs in the foreground with a progress line for each holding, and prints the text, or with `--json` the document, with
  `--save` to keep the run. The details follow the direct-command rules in `AGENTS.md`.

#### PA28. Which documents change?

- **Recommended:** a user guide for Portfolio beta; glossary terms (coverage, common months, left-out holding, cash share);
  a `FINANCE_MATH.md` section; a "Portfolio strategies" section of `STRATEGY_DEVELOPMENT.md`; the OpenAPI file and the schemas;
  the MCP operation file; the generated help bundle; and the Architecture package table only if a new package appears (the
  recommended design adds none).

### G. Rules, delivery and tests

#### PA29. Which rules does this unit change?

- **Recommended:** three edits, each in the pull request that needs it, listed in the pull request text:
  1. `AGENTS.md` §9: "Every strategy shares one invocation envelope" gains the second envelope for portfolio strategies.
  2. `AGENTS.md` §3: the permitted closed tuples gain `PORTFOLIO_STRATEGIES`.
  3. Architecture §2 and §6: the heterogeneity and strategy-boundary text name the two families and what each shares.
- These are changes to the rules, which the project owner approves with this list. The edits replace the old wording and do not
  add a second rule beside it (`AGENTS.md` §4, "Removing superseded rules").

#### PA30. How is the unit cut?

- **Recommended:** four pull requests, each reviewable alone, in this order:
  1. **Job core** (`feat/bt-3a-job-core`): PA8 and PA9. No new behavior. Every existing refresh test passes unedited.
  2. **Family and Portfolio beta** (`feat/bt-3b-portfolio-beta`): PA1 to PA7, PA17 to PA25 (the strategy, its shared beta
     statistics, the holding runner, the descriptor tuple, the codec, the presenter, the settings, the Golden Suite cases), PA27 and the
     rule edits of PA29. No API yet.
  3. **API, saved runs and MCP** (`feat/bt-3c-portfolio-api`): PA10 to PA16, PA26 and PA28's generated files. This is the contract
     the Portfolio app needs.
  4. **Release 1.2.0** (`chore/release-1-2-0`): the version bump, OpenAPI, release note (the new table is named in it), and the
     tag for the project owner to push.
- Pull requests 2 and 3 can overlap in review but build in order.

#### PA31. Which tests prove it?

- **Recommended:**
  - Job core: the existing refresh job tests, unchanged, plus tests for the generic core with a fake kind (state changes, queue
    order across kinds, stop in the queue, stop while running, a failed kind, kept ended jobs).
  - Conformance: every `PORTFOLIO_STRATEGIES` entry has every piece, as for `STRATEGIES`.
  - Golden Suite (synthetic prices and rates only, with a note that says so): lines that share every month, where the result
    equals the weighted average of the single-ticker betas; lines with different months, where it differs from that average
    and equals the hand-computed regression; one line that shortens the window; too few common months; a line with no
    ticker; a line with `left_out`; a line with no history; cash; a holding in the other currency; the benchmark
    unavailable.
  - API: the job flow (202, poll, stop, finished document, restart), the lane shared with a refresh, saved-run read-back equal to
    the job's document, the record export, and scope checks.
  - A saved run reads back after the migration, and an older database upgrades (`AGENTS.md` §4, durable runs).
  - The measured time of a cold run of the project owner's real portfolio, reported in pull request 3.

#### PA32. What does this list not decide?

- How the Beta screen looks (PB9, the Portfolio plan's PF.3a).
- Daily or weekly returns, a blended benchmark, a risk-free rate, and a beta that follows the changing holdings over time (plan
  scope limits).
- A generator for portfolio strategies, a delete operation, and calculations that need transaction history: later, additive
  decisions, each with its own list.
- Other portfolio calculations (PA6): each gets its own decision list.
