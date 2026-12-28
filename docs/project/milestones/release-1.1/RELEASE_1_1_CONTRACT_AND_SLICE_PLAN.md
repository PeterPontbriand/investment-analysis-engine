# Release 1.1.0: Contract and Slice Plan

The plan for engine release `1.1.0`, the first release after `1.0.0`. It adds Market beta and the exchange-rate
endpoint `GET /v1/exchange-rates`.

Placement among other work: [Master Plan, Strategy growth](../../MASTER_PLAN.md#strategy-growth).

## 1. At a glance

- **What it is:** the shared capabilities and the strategy of the [Market beta plan](../strategy-growth/MARKET_BETA_PLAN.md)
  (issue #441), the endpoint `GET /v1/exchange-rates` that Investment Analysis Portfolio needs to value holdings in
  Canadian dollars (its decision PF14), the agent skills for contributors (issue #496), the explanations of unavailable tests and metrics inside a scored run
  (issue #313), the fixes merged after `1.0.0`, and the release.
- **What it is not:** portfolio beta, another strategy, a desktop change, or a change to `/v1` that is not additive.
- **Rules it follows:** `AGENTS.md`, the [local HTTP API rules](../../ARCHITECTURE.md#local-http-api-rules), the Market
  beta decisions BT1 to BT20, the decisions EN1 to EN12 in [Appendix A](#appendix-a-decisions-en1-to-en12), the
  decisions SK1 to SK9 in [Appendix B](#appendix-b-decisions-sk1-to-sk9-agent-skills-issue-496) and the decisions UX1
  to UX9 in [Appendix C](#appendix-c-decisions-ux1-to-ux9-explain-unavailable-tests-and-metrics-issue-313).
- **When:** the units are built on branches and open as draft pull requests before `1.0.0`. They merge after the tag
  `v1.0.0`, because the freeze allows only fixes until then (EN2).

## 2. Sequence and status

| Order | Unit | Status | Completed |
| :--- | :--- | :--- | :--- |
| 1 | [Plan record](#plan-record) | Complete | 2026-12-23 |
| 2 | [BT.1a Exchange-rate range and spans](#bt1a--exchange-rate-range-and-spans) | Complete | 2026-12-28 |
| 3 | [BT.1b Monthly returns](#bt1b--monthly-returns) | Complete | 2026-12-28 |
| 4 | [FX.1 The exchange-rate endpoint](#fx1--the-exchange-rate-endpoint) | Complete | 2026-12-28 |
| 5 | [BT.1c Price-series conversion](#bt1c--price-series-conversion) | Complete | 2026-12-28 |
| 6 | [SK.1 Agent skills and the proposal skill](#sk1--agent-skills-and-the-proposal-skill) | Complete | 2026-12-28 |
| 7 | [UX.1 Explanations of unavailable tests and metrics](#ux1--explanations-of-unavailable-tests-and-metrics) | Complete | 2026-12-28 |
| 8 | [SK.2 Strategy implementation skill](#sk2--strategy-implementation-skill) | Complete | 2026-12-28 |
| 9 | [BT.2 Market beta strategy](#bt2--market-beta-strategy) | Complete | 2026-12-28 |
| 10 | [REL11 Release 1.1.0](#rel11--release-110) | Complete | 2026-12-28 |

The units run in four waves (EN4). Units in one wave run at the same time:

| Wave | Units | Needs |
| :--- | :--- | :--- |
| 1 | BT.1a, BT.1b, SK.1, UX.1 | the plan record |
| 2 | FX.1, BT.1c, SK.2 | BT.1a for FX.1 and BT.1c; SK.1 merged for SK.2 |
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

### SK.1 — Agent skills and the proposal skill

- **Problem:** a contributor who uses a coding agent has no skill that loads only the rules a task needs, and one
  slash command teaches an outdated option.
- **Decision:** `.agents/skills/` is the source, `scripts/sync_skills.py` writes `.claude/skills/`, a test keeps the
  copies equal and checks each `SKILL.md`; the strategy proposal skill is the first skill; the slash commands
  `analyze-momentum.md` and `run-tests.md` are deleted and `refactor-modernize.md` is corrected (SK1 to SK8).
- **Scope:** the two skill folders, the script, its tests, `.claude/commands/`, and one line each in `AGENTS.md` §12,
  `CONTRIBUTING.md` and `docs/project/README.md`. A trial by an agent with no earlier context is recorded in the pull
  request text (SK7).
- **Branch:** `feat/sk-1-agent-skills`.
- **Detail:** [Appendix B](#appendix-b-decisions-sk1-to-sk9-agent-skills-issue-496), SK1 to SK9. ⚠ no slice plan yet

### UX.1 — Explanations of unavailable tests and metrics

- **Problem:** a scored run can hold a test or metric that is unavailable, and it shows only a short reason (issue
  #313; API.24 decision X2 left these out).
- **Decision:** each unavailable part gets the four-part explanation of a run, built from stored structure, with a
  declared-case conformance check; each changed document's `schema_version` goes up by one; the command line prints
  each distinct explanation once (UX1 to UX7).
- **Scope:** the shared explanation module, each strategy's `explanations.py`, envelope and presenter, the regenerated
  schemas, the glossary entry `unavailable-by-design`, the user documents of the strategies, and tests. The texts are
  carried word for word in the unit's spec (UX5).
- **Branch:** `feat/ux-1-part-explanations`.
- **Detail:** [Appendix C](#appendix-c-decisions-ux1-to-ux9-explain-unavailable-tests-and-metrics-issue-313), UX1 to
  UX9, and the [spec](specs/ux-1.md).

### SK.2 — Strategy implementation skill

- **Problem:** the maintainer's agents load the whole Strategy Development Guide to build a strategy.
- **Decision:** a skill that guides an agent through the generator, the status command, the stubs, the reviewed sites,
  the generated files and the gate, in the form of SK4 and after the trial of SK7 passed for SK.1 (SK5).
- **Scope:** the skill in both folders and its trial record in the pull request text.
- **Branch:** `feat/sk-2-implementation-skill`.
- **Detail:** [Appendix B](#appendix-b-decisions-sk1-to-sk9-agent-skills-issue-496), SK5, and the [spec](specs/sk-2.md).

### BT.2 — Market beta strategy

- **Problem:** the engine computes no beta.
- **Decision:** the strategy of the Market beta plan, built on the stronger model because it holds the statistics and
  the Golden Suite's expected values (EN12).
- **Scope:** as the Market beta plan says. The strategy also declares its own explanation cases, as UX4 requires of
  every strategy.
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
- No change to what a strategy calculates, to a status or reason code, or to a stored shape in SK.1, SK.2 and UX.1.
- No installer for skills (issue #496) and no explanation of a part that has a result.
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
- The skills test passes: both skill folders are equal, and each `SKILL.md` has its front matter, its length, its links
  and its authority sentence (SK4).
- Each unavailable test or metric of a scored run has an explanation, and the conformance test finds no declared case
  without a text (UX4).
- Release checks 1 to 5, 7 and 8 hold on the commit tagged `v1.1.0`.

## 6. Background

On 2026-12-28 the project owner added issues #496 and #313 to the release.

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

Note (2026-12-28): the project owner added issue #496 (agent skills, SK1 to SK9, [Appendix B](#appendix-b-decisions-sk1-to-sk9-agent-skills-issue-496)) and issue #313 (explanations of unavailable tests and metrics, UX1 to UX9, [Appendix C](#appendix-c-decisions-ux1-to-ux9-explain-unavailable-tests-and-metrics-issue-313)) to 1.1.0. The text below stays as approved on 2026-12-23.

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

## Appendix B: decisions SK1 to SK9 (agent skills, issue #496)

Approved by the project owner on 2026-12-28 without change, as the decisions to put issue #496 in release 1.1.0. The decision list, kept word for word, with its headings one level lower.

### E. Agent skills: scope and mechanism

#### SK1. Which agents do the skills support?

- **Recommended:** two: agents that read `.claude/skills/` and agents that read `.agents/skills/`. Both folders are
  tool conventions for where a project's skills sit, not credit to a tool, so §3's attribution rule is not touched.
- Alternative: one folder only. A contributor whose agent reads the other folder gets nothing.
- **Why:** the issue recommends both, and the cost is one generated copy (SK2).

#### SK2. How do the two folders stay the same?

- **Recommended:** `.agents/skills/` is the source. A script `scripts/sync_skills.py` (standard library only) writes
  `.claude/skills/` from it. No symbolic links, because a Windows checkout may not create them.
- **Why:** this needs no dependency and no change to the managed gate wrappers.

#### SK3. How does CI notice that the two copies differ?

- **Recommended:** a pytest test compares the two folders byte for byte and fails with the command that fixes it. The
  test runs in the fast check and in CI with no new workflow step.
- Alternative: a new check script in the gate wrappers. This touches `run-quality-gates.ps1` and `.sh` for no gain.
- **Why:** a test is the cheapest check that already runs everywhere.

#### SK4. What rules does a skill follow?

- **Recommended:** the issue's four rules become a test over every `SKILL.md`: it has `name` and `description` front
  matter (description at most 200 characters); it is at most 120 lines; it links to the document that owns each rule;
  it holds one sentence that says it has lower authority than `AGENTS.md`; it contains no formula, no threshold and no
  number from `FINANCE_MATH.md`. Prose follows the STE-style rule.
- **Why:** the rules in the issue are the only protection against a skill that copies a rule and goes out of date.

### F. The skills and the slash commands

#### SK5. Which skills ship, and in which unit?

- **Recommended:** two units, because the second needs the first.
  - **SK.1:** the mechanism (SK2 to SK4), the **strategy proposal** skill, the slash-command changes (SK6) and the
    documentation (SK8).
  - **SK.2:** the **strategy implementation** skill (the generator, the status command, the stubs, the reviewed sites,
    the generated files and the gate), after SK.1 is merged and the trial of SK7 has passed once.
- **Why:** the project accepts no code pull request from outside yet, so the proposal skill is the one that a
  contributor can use now. The implementation skill serves the maintainer's own agents first.

#### SK6. What happens to each slash command?

- **Recommended:**
  - `analyze-momentum.md`: delete. It teaches an outdated option and names Momentum as the template, which §9 forbids.
    `ian --help` is the source of truth for a command.
  - `run-tests.md`: delete. Its full-suite command conflicts with §7. The implementation skill (SK.2) points to §7 and
    §10 instead.
  - `refactor-modernize.md`: keep and correct its links. It states no outdated rule.
  - Each deletion and edit is listed in the pull request text.
- **Why:** §12 gives the commands the lowest authority, and a wrong command costs more than none. The commands are not
  a public interface.

#### SK7. How is a skill checked before it merges?

- **Recommended:** an agent with no earlier context uses the new skill once, on a throw-away proposal, and the result
  goes in the pull request text. The simulated contributor run is the model, and the trial does not wait for it. For
  SK.1 the agent writes a decision list in the project template; for SK.2 it runs the generator and the status command.
  A finding becomes a fix in the skill, not a note.
- **Why:** the issue asks for this trial, and a skill that the test of SK4 accepts can still mislead.

### G. Documents and timing

#### SK8. Where do the documents say that skills exist?

- **Recommended:** one line each in `AGENTS.md` §12 (where the skills are, and that they rank below the documents) and
  `CONTRIBUTING.md` (where a contributor's agent finds them). `docs/project/README.md` gets the sync command. No other
  document changes.

#### SK9. When are SK.1 and SK.2 built?

- **Recommended:** SK.1 in wave 1, on a branch with a draft pull request before the tag, like every unit of the plan
  (EN2); SK.2 in wave 2. Both use the cheaper model, because the work is writing and a small script and the rules are
  in the test of SK4. REL11 waits for both.
- **Why:** the skills touch no `/v1` and no stored shape, so they risk nothing in the release.

## Appendix C: decisions UX1 to UX9 (explain unavailable tests and metrics, issue #313)

Approved by the project owner on 2026-12-28 without change, as the decisions to put issue #313 in release 1.1.0. The decision list, kept word for word, with its headings one level lower.

### H. Per-part explanations: scope and shape

#### UX1. Which parts get an explanation?

- **Recommended:** every part of a run that has a result and that is unavailable on its own: each Piotroski test,
  each unavailable operand metric of the other scored strategies (for example FCF Growth's FCF yield and the Altman
  ratios), and nothing else. A first step of the unit lists them by a test that walks every strategy's run document
  for a part with an unavailable status and a reason code. A part found there that this list did not name is added in
  the unit's spec.
- **Why:** this is the issue's scope, and a walking test cannot miss a part that a hand-made list would.

#### UX2. What is the shape in the run document?

- **Recommended:** the same `explanation` object as for a run (`needs`, `found`, `why_no_number`, `you_can`, `term`)
  on each unavailable part, and `null` on an available part. Each changed document's `schema_version` goes up by one,
  and the OpenAPI document gains the new nullable property, so the additive check stays green. No stored result,
  evidence codec, method or result-schema version changes.
- **Why:** the desktop already renders this object for a run, so it can reuse the component. A new shape would not
  need a new schema, but would need new desktop work.

#### UX3. How is the explanation built?

- **Recommended:** exactly as API.24 builds it (X5, X6, X8, X9): from stored structure only (the part's reason code,
  its input, the kind of data-source failure), never from a reason string. Each strategy extends its own
  `explanations.py` catalogue with entries for its parts. The shared lookup falls back on the reason code, so no part
  is left without an explanation, including parts of saved runs.
- **Why:** it reuses what was reviewed and approved, and it keeps saved runs working with no migration.

#### UX4. How does the engine prove that every case has a text?

- **Recommended:** each strategy declares the (reason code, input) cases that its parts can have, as for runs (X7). A
  conformance test fails when a declared case has no catalogue entry, and checks that every unavailable part of every
  evaluation case of every strategy is declared.
- **Why:** the issue asks for a declared-case conformance check.

#### UX5. What do the explanation words say?

- **Recommended:** the four parts keep their field names. The texts speak about the test or metric, not the run: "This
  test has no result because…" and "The score still counts the other tests". "Found" states what the data source gave
  this analysis, never what the filings hold (X8). The unit's spec carries every new text word for word, and the
  project owner reviews them in the pull request, as for X10.
- **Why:** the investor sees the sentence beside a test that has a result next to it, so the text must not say that
  the run has no result.

#### UX6. How does the command line show it?

- **Recommended:** the line of an unavailable test keeps its short reason. Below the list of tests, one block "Why some
  tests have no result" prints each distinct explanation once, with the numbers of the tests it applies to, in the four
  labeled lines of X4.
- Alternative: four lines under every unavailable test. Piotroski with three tests that share one cause then prints the
  same text three times.
- **Why:** it keeps the output short and still gives every test its explanation.

#### UX7. Which glossary entry do the explanations link to?

- **Recommended:** the existing `unavailable-by-design` entry (X13) gets one added paragraph for a part of a scored
  run. No new entry, and no change to `reason-unsupported-mapping`.
- **Why:** a second entry for one idea breaks the rule of one word for one concept.

### I. Timing and follow-up

#### UX8. When is it built, and by which model?

- **Recommended:** one unit, **UX.1**, in wave 1, in parallel with BT.1a and BT.1b. It touches the strategies' envelope,
  presenter and `explanations.py` files and the shared explanation module, none of which BT.1 or FX.1 changes. BT.2
  adds a strategy in wave 3 that must declare its own cases (UX4); its spec says so. The cheaper model builds it,
  because the mechanism exists and the texts are reviewed by the project owner.
- **Why:** it needs no other unit. Draft pull request before the tag; ready after a rebase on the tagged `main` (EN2).

#### UX9. What happens in the desktop?

- **Recommended:** after UX.1 merges, one desktop issue: re-vendor the schema and show the explanation beside each
  unavailable test, with its term help (as X15 did for runs). It does not block 1.1.0, because the new property is
  optional. The thread files the desktop issue; the project owner approves its text first.
