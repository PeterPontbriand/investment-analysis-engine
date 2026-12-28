# Release 1.1.0: Contract and Slice Plan

The plan for engine release `1.1.0`, the first release after `1.0.0`. It adds Market beta and the exchange-rate
endpoint `GET /v1/exchange-rates`.

Placement among other work: [Master Plan, Strategy growth](../../MASTER_PLAN.md#strategy-growth).

## 1. At a glance

- **What it is:** the shared capabilities and the strategy of the [Market beta plan](../strategy-growth/MARKET_BETA_PLAN.md)
  (issue #441), the endpoint `GET /v1/exchange-rates` that Investment Analysis Portfolio needs to value holdings in
  Canadian dollars (its decision PF14), the fixes merged after `1.0.0`, and the release.
- **What it is not:** portfolio beta, another strategy, a desktop change, or a change to `/v1` that is not additive.
- **Rules it follows:** `AGENTS.md`, the [local HTTP API rules](../../ARCHITECTURE.md#local-http-api-rules), the Market
  beta decisions BT1 to BT20, and the decisions EN1 to EN12 in [Appendix A](#appendix-a-decisions-en1-to-en12).
- **When:** the units are built on branches and open as draft pull requests before `1.0.0`. They merge after the tag
  `v1.0.0`, because the freeze allows only fixes until then (EN2).

## 2. Sequence and status

| Order | Unit | Status | Completed |
| :--- | :--- | :--- | :--- |
| 1 | [Plan record](#plan-record) | Complete | 2026-12-23 |
| 2 | [BT.1a Exchange-rate range and spans](#bt1a--exchange-rate-range-and-spans) | Complete | 2026-12-28 |
| 3 | [BT.1b Monthly returns](#bt1b--monthly-returns) | Complete | 2026-12-28 |
| 4 | [FX.1 The exchange-rate endpoint](#fx1--the-exchange-rate-endpoint) | Next | |
| 5 | [BT.1c Price-series conversion](#bt1c--price-series-conversion) | Planned | |
| 6 | [BT.2 Market beta strategy](#bt2--market-beta-strategy) | Planned | |
| 7 | [REL11 Release 1.1.0](#rel11--release-110) | Planned | |

The units run in four waves (EN4). Units in one wave run at the same time:

| Wave | Units | Needs |
| :--- | :--- | :--- |
| 1 | BT.1a, BT.1b | the plan record |
| 2 | FX.1, BT.1c | BT.1a |
| 3 | BT.2 | BT.1b, BT.1c |
| 4 | REL11 | every unit above, and the tag `v1.0.0` |

## 3. The units

### Plan record

- **Problem:** release `1.1.0` had no plan, and the exchange-rate endpoint had no decisions.
- **Decision:** this plan, with EN1 to EN12. It is docs only, so it may merge during the release-candidate round of
  `1.0.0` (EN3).
- **Scope:** this plan, the Market beta plan's sequence table, the Master Plan and the milestones index.
- **Branch:** `docs/plan-1-1-0`.
- **Detail:** [Appendix A](#appendix-a-decisions-en1-to-en12).

### BT.1a — Exchange-rate range and spans

- **Problem:** no code returns a range of exchange rates. The stored rates cannot tell a day that has no rate from a
  day that was never read.
- **Decision:** `ExchangeRates` returns the published rates of a series between two dates. A new table
  `exchange_rate_spans`, added by migration `0019`, records each span read from the Bank of Canada; a range request
  reads only the spans that no record covers (EN5).
- **Scope:** `data/exchange_rate.py`, `data/repositories/exchange_rates.py`, `data/repositories/schema.py`, the
  migration, and tests with a fake source and synthetic rates.
- **Branch:** `feat/bt-1a-rate-range`.
- **Detail:** [Market beta plan, BT.1a](../strategy-growth/MARKET_BETA_PLAN.md#bt1a--exchange-rate-range-and-spans).

### BT.1b — Monthly returns

- **Problem:** no shared code builds monthly returns from a daily price series.
- **Decision:** a shared module for month-end closes, monthly simple returns and pairing by calendar month (BT5, BT7,
  BT15).
- **Scope:** `analysis/shared/monthly_returns.py` and its tests with synthetic closes.
- **Branch:** `feat/bt-1b-monthly-returns`.
- **Detail:** [Market beta plan, BT.1b](../strategy-growth/MARKET_BETA_PLAN.md#bt1b--monthly-returns).

### FX.1 — The exchange-rate endpoint

- **Problem:** Investment Analysis Portfolio needs Bank of Canada rates, and no endpoint serves them.
- **Decision:** `GET /v1/exchange-rates`, scope `read`: the newest published rate, or every published rate from
  `start` to `end` (EN6 to EN8), with the feature name `exchange_rates`, a JSON Schema, the command
  `ian exchange-rates` and the MCP tool `get_exchange_rates` (EN9).
- **Scope:** an application operation, a document model, the route and its handler, the feature name, the command,
  the MCP tool rule and regenerated `operations.json`, the regenerated schemas, `docs/user/API.md`,
  `docs/user/USAGE.md`, and tests.
- **Branch:** `feat/fx-1-exchange-rates`.
- **Detail:** [Appendix A](#appendix-a-decisions-en1-to-en12), EN6 to EN9.

### BT.1c — Price-series conversion

- **Problem:** no shared code converts a dated price series into another currency.
- **Decision:** a shared module beside `analysis/shared/quote_conversion.py` that converts each dated close with the
  rate of BT12, with typed evidence for each conversion.
- **Scope:** the module and its tests with synthetic closes and rates.
- **Branch:** `feat/bt-1c-series-conversion`.
- **Detail:** [Market beta plan, BT.1c](../strategy-growth/MARKET_BETA_PLAN.md#bt1c--price-series-conversion).

### BT.2 — Market beta strategy

- **Problem:** the engine computes no beta.
- **Decision:** the strategy of the Market beta plan, built on the stronger model because it holds the statistics and
  the Golden Suite's expected values (EN12).
- **Scope:** as the Market beta plan says.
- **Branch:** `feat/bt-2-market-beta`.
- **Detail:** [Market beta plan, BT.2](../strategy-growth/MARKET_BETA_PLAN.md#bt2--market-beta-strategy).

### REL11 — Release 1.1.0

- **Problem:** the units above reach users only in a release.
- **Decision:** release `1.1.0` with no release candidate (EN10). Release checks 1 to 5, 7 and 8 of the
  [release checks](../v0.2/release/REL_CONTRACT_AND_SLICE_PLAN.md#4-the-release-checks) hold on the tagged commit.
  Check 6 is not required, because every change is additive. The project owner pushes the tag `v1.1.0`.
- **Scope:** the version in `pyproject.toml`, `mcp_adapter/pyproject.toml`, the two version lines of `uv.lock`,
  `schemas/openapi.json` and `operations.json`; `docs/releases/1.1.0.md`; the baseline copied from
  `schemas/openapi.json`; this plan; then one suite pull request that adds `1.1.0` to the installer catalogue.
- **Branch:** `feat/rel-11-release-1-1-0`.
- **Detail:** [Appendix A](#appendix-a-decisions-en1-to-en12), EN10 and EN11.

## 4. Scope limits

- No change to `/v1` that is not additive. The additive check compares with the `1.0.0` baseline until REL11.
- No new data provider, no paid service and no new dependency.
- No portfolio operation, no holdings in a request, and no blended benchmark.
- No rate for a list of given dates and no second currency pair in `GET /v1/exchange-rates` (EN6, EN8).
- No unit merges into `main` before the tag `v1.0.0`, except the plan record (EN2, EN3).
- Tests use synthetic prices and rates only, with a note that says so.

## 5. Acceptance criteria

- The acceptance criteria of the [Market beta plan](../strategy-growth/MARKET_BETA_PLAN.md#acceptance-criteria) hold.
- `GET /v1/exchange-rates` gives the newest rate, and every published rate of a range, with the source, the license
  class and the time each rate was read. A range it cannot read in full keeps the stored rates and names the reason.
- `GET /v1/info` lists `exchange_rates`, and the command and the MCP tool give the same rates as the endpoint.
- A range already read makes no request to the Bank of Canada.
- The additive check passes against the `1.0.0` baseline on every pull request of this plan.
- Release checks 1 to 5, 7 and 8 hold on the commit tagged `v1.1.0`.

## 6. Background

Investment Analysis Portfolio values its holdings in Canadian dollars and needs the engine's Bank of Canada rates
(Portfolio decision PF14, approved on 2026-12-23). Market beta was planned on 2026-12-17 for the first release after
`1.0.0`. The project owner asked on 2026-12-23 for as much work as possible to run in parallel, with little need for
the owner's time. That is why the units are cut into waves and built before the tag.

## Appendix A: decisions EN1 to EN12

Approved by the project owner on 2026-12-23 without change. The decision list, kept word for word, with its headings one level lower.

### What is true today

- The freeze (N20) allows only fixes on `main` after `1.0.0rc1`. REL's scope limits say a gap found now "waits for
  `1.1.0`". No rule stops work on a branch.
- The engine reads Bank of Canada `FXUSDCAD` rates and keeps them in the `exchange_rates` table of the workspace's
  database. `ExchangeRates.rate_for` gives one rate for one quote day. No code returns a range of rates.
- The table records each rate, but not which date spans were already read. A gap between two stored rates can be a
  weekend, a holiday, or days that were never read. So a range of rates cannot be served from the table alone.
- `GET /v1/prices` is the model for the new endpoint: scope `read`, keeps fetched data in a cache, feature `prices` in
  `GET /v1/info`, command `ian prices`, MCP tool `get_prices` with the change kind "cache".
- The desktop lists strategies from `GET /v1/strategies`, and the Portfolio app's minimum engine is 1.1.0 (PF20).

### A. Scope and timing

#### EN1. What does 1.1.0 contain?

- **Recommended:** BT.1 (shared capabilities), BT.2 (Market beta), the exchange-rate endpoint, the fixes merged after
  `1.0.0`, and nothing else. A strategy from the simulated contributor run ships in the first `1.x` release after it
  merges; 1.1.0 does not wait for it.
- **Why:** the Portfolio app (PF.3) waits on the endpoint. A small release ships sooner.

#### EN2. When does the building start?

- **Recommended:** as soon as this list is approved, on branches. Each unit pushes its branch, makes CI green with a
  manual run, and opens its pull request as a **draft**. GitHub cannot merge a draft, so nothing reaches `main` by
  accident. The thread marks it ready on the day `v1.0.0` is tagged, after a rebase on the tagged `main`.
- Alternative: start building on the day `v1.0.0` is tagged. This loses this week's spare capacity.
- **Why:** it uses the parallel capacity of 23 and 24 December without touching the freeze. The risk is a small
  rebase if a `1.0.0` fix touches the same files. The open `1.0.0` fix (#478) changes Momentum's as-of handling; BT.1b only reads the same price history, in a new shared module.

#### EN3. When does the plan document merge?

- **Recommended:** now, during the release-candidate round. It is a docs-only pull request under `docs/project/`. It
  changes no code, no `/v1` and no served user document, so it does not change what the release candidate does.
- Alternative: hold it as a draft until `v1.0.0` is tagged. The implementing threads then read the plan from a branch.
- **Why:** the freeze protects the release candidate's behaviour, and plan text does not affect it. Threads read their
  scope from `main`.

#### EN4. In which order are the units built?

- **Recommended:** four waves. Units in one wave run in parallel threads.

| Wave | Unit | Needs |
| :--- | :--- | :--- |
| 1 | BT.1a: a range of exchange rates, with a record of which dates were read (EN5) | this list |
| 1 | BT.1b: month-end closes and monthly simple returns from an adjusted daily series | this list |
| 2 | FX.1: `GET /v1/exchange-rates`, its command and its MCP tool | BT.1a |
| 2 | BT.1c: conversion of a dated price series into another currency (rule BT12) | BT.1a |
| 3 | BT.2: the Market beta strategy | BT.1b, BT.1c |
| 4 | REL11: release 1.1.0 | all above, and `v1.0.0` tagged |

- **Why:** this splits BT.1 into three parts so that two threads can start at once. FX.1 needs only the range of
  rates, so the Portfolio app's dependency is ready in wave 2, before beta is done.

### B. The exchange-rate range (BT.1a)

#### EN5. How does the engine know which dates it has already read?

- **Recommended:** a new table `exchange_rate_spans` (series, first date, last date, when read), added by migration
  `0019`. Each read from the Bank of Canada records the span it asked for. Overlapping and adjacent spans merge. A range
  request reads only the parts of the range that no span covers. The existing one-quote reads (`rate_for`) record
  their spans too. The table is new, so no stored row changes shape and no reader of older data is needed.
- Alternative: treat any gap of more than 7 days between stored rates as "not read". Rejected: a gap of 5 unread days
  looks like a holiday, and the range then misses rates without saying so.
- Alternative: read the whole requested range from the Bank of Canada every time. Rejected: it ignores the stored
  rates, and the provider terms ask us to read each rate once.
- **Why:** only a record of spans can tell "no rate that day" from "never asked". This is a new stored table, so the
  owner's approval of this decision covers it (stored formats need the owner).

### C. The exchange-rate endpoint (FX.1)

#### EN6. What does the endpoint serve?

- **Recommended:** `GET /v1/exchange-rates`, scope `read`, in two forms, as PF14 says:
  1. With no parameter: the newest published rate.
  2. With `start` and `end` (dates, `YYYY-MM-DD`, `end` no later than today in UTC, at most 3,653 days apart): every
     published daily rate from `start` to `end` inclusive, oldest first.
- The document names the series `FXUSDCAD`, the base currency `USD`, the quote currency `CAD`, the source
  `bank_of_canada`, the label "indicative daily average", and `license_classes` (`attribution_required`). Each item
  has `rate_date`, `rate` (Canadian dollars per one US dollar), `usable_from` (the day after `rate_date`) and
  `fetched_at`.
- No `series` parameter: the engine reads one series, and an option that can hold one value is not added
  (`AGENTS.md` §9). A second pair can be added later as an additive parameter.
- No paging: the list cannot grow with use, because the client chooses the range and the range is capped. The Bank of
  Canada series starts on 2017-01-03, so one request can return the whole series.
- **Why:** this is PF14 as approved, in the shape of `GET /v1/prices`.

#### EN7. What does the endpoint do when rates are missing or old?

- **Recommended:** it reads the spans it lacks from the Bank of Canada and keeps them, as `GET /v1/prices` keeps a
  price in its cache. If the Bank of Canada cannot be read, the answer still lists the stored rates in the range and
  sets `reason_code` to `exchange_rate_unavailable`. In the first form, a newest rate more than 7 days old is returned
  with `reason_code` `exchange_rate_stale`; no rate at all gives an empty list with `exchange_rate_unavailable`. A
  range before 2017-01-03 is not an error: its items start at the first published rate. The request fails only when a
  parameter is invalid, with the existing request-validation failure.
- **Why:** a partial answer with a code is more useful than a failed request, and the codes already exist (CAN.2).

#### EN8. Which rate applies to a given date?

- **Recommended:** the endpoint lists published rates and chooses none. Its description states the rule that the
  engine uses for a value dated on a day: the rate dated that day, or the newest earlier one at most 7 days older, as
  BT12 says. The Portfolio app applies the same rule and cites it. A form that returns the rate for each given date can
  be added later as an additive parameter, if the Portfolio app finds the rule hard to apply.
- Alternative: add a `dates` form now (at most 100 dates, the engine applies the rule). Better encapsulated, but larger
  than PF14 and not yet needed.
- **Why:** it keeps 1.1.0 to what PF14 approved, and it still writes the rule down in one place.

#### EN9. Which surfaces does FX.1 add?

- **Recommended:** all that the API rules require, and nothing more:
  - feature name `exchange_rates` in `GET /v1/info`;
  - the document's JSON Schema, version 1, and the regenerated `schemas/openapi.json`;
  - command `ian exchange-rates`, with `--start`, `--end` and `--json`, calling the same application operation;
  - MCP tool `get_exchange_rates`, scope `read`, change kind "cache". The data-use mode passes the rates through,
    because their license class is `attribution_required`, and the tool's description names the Bank of Canada;
  - an "Exchange rates" section in `docs/user/API.md`, the command in `docs/user/USAGE.md`, a glossary entry for the
    endpoint's terms only if a term is new.
- **Why:** this follows the "one front door" rule and the pattern of `GET /v1/prices`.

### D. Release and process

#### EN10. How is 1.1.0 released?

- **Recommended:** straight to `1.1.0`, with no release candidate. The release change sets the version, writes the
  notes, and copies `schemas/openapi.json` over the baseline so that the additive check compares with 1.1.0. Release
  checks 1 to 5, 7 and 8 must hold on the tagged commit, as for `1.0.0`. Check 6 (desktop acceptance) is not required:
  every change is additive, the additive check proves it, and the desktop keeps its pinned engine until its own unit
  pins 1.1.0. The release thread also makes the suite catalogue pull request, as every engine release does. The owner
  pushes the tag `v1.1.0`.
- Alternative: a `1.1.0rc1` first. It adds a tag and a round for changes that cannot break a client.
- **Why:** additive changes have no client to wait for, and one tag needs the least of the owner's time.

#### EN11. What happens to a fix for 1.0.0 after the tag?

- **Recommended:** no maintenance branch. A fix merges to `main` and ships in 1.1.0. Only if a fix cannot wait for
  1.1.0, a `1.0.1` is cut from a branch made from the tag `v1.0.0`, and that is decided then.
- **Why:** this matches the release-train rule (a fix ships with the next release unless it blocks), and 1.1.0 is
  close.

#### EN12. Who files the exchange-rate issue, and which model builds each unit?

- **Recommended:** the owner files the issue with a prefilled link, as for every issue. FX.1 closes it; BT.2 closes #441. BT.2 is built on
  Opus, because it holds the statistics and the Golden Suite's expected values. BT.1a, BT.1b, BT.1c, FX.1 and REL11
  are built on Sonnet.
- Alternative: this thread files the issue through the GitHub API. It saves one click, but it changes the standing
  rule that the owner files issues.
- **Why:** U5 keeps Opus for decisions and review and Sonnet for mechanical work. BT.2 is the one unit where a wrong
  number could pass its own tests, so it gets the stronger model. The owner approves Opus here once.

### Not decided here

- How the desktop shows Market beta: a desktop unit in its own plan, after the desktop pins 1.1.0.
- Portfolio beta: the Portfolio plan (BT18).
- A rate for each given date (EN8) and a second currency pair (EN6): later additive changes if needed.
