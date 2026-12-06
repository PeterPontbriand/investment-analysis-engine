# Milestone v0.3 Implementation Plan — Deterministic Filing Evidence and Filters

**Draft for project-owner review.** Nothing here is approved or scheduled. Each item below needs its
own approval before work starts. The [Master Plan](../../MASTER_PLAN.md#milestone-v03-deterministic-filing-evidence-and-filters)
owns the milestone's place in the roadmap; the [Discovery Workbook](../../DISCOVERY_WORKBOOK.md)
owns the reasons.

## 1. At a glance

- **What this milestone is:** a set of candidate additions to the engine's deterministic evidence:
  dated warning signs taken from SEC filing records, keyword rules for facts that exist only as
  filing prose, the topics each strategy speaks to, and an operation that filters stored runs by
  conditions an investor states.
- **What it is not:** anything that involves a model. On 2026-12-06 the project owner ruled that
  the engine has no interaction with language models. The earlier version of this milestone
  (plain-English questions, model filing readings, Answer Records) moved to the
  [Investment Analysis Assistant's plan](https://github.com/PeterPontbriand/investment-analysis-assistant/blob/main/docs/inherited/V0_3_PLAN.md) with its acceptance bars.
  See [A.3](#a3-model-work-left-the-engine-2026-12-06).
- **Rules every work package follows:** a result is *found*, *not found* or *unavailable* with a
  reason; a request "as of" an earlier date never sees a later filing; the engine makes no claim
  that a filter or a warning sign predicts anything; the managed quality gate runs after every
  slice.
- **Naming:** the milestone keeps the name v0.3 until the project owner approves its items. This
  plan does not renumber anything.

## 2. Sequence and status

| Order | Work | Status | Completed |
| :--- | :--- | :--- | :--- |
| 1 | [Filing events (FR.1)](#fr1--filing-events) | Planned | |
| 2 | [Keyword filing rules (FR.3)](#fr3--keyword-filing-rules) | Planned | |
| 3 | [Strategy topics (TOP.1)](#top1--strategy-topics) | Planned | |
| 4 | [Stated-condition filter (FLT.1)](#flt1--stated-condition-filter) | Planned | |
| Deferred | [Unusual-year flag (candidate)](#candidate-unusual-year-flag) | Deferred | |

The forecast ledger (formerly FL.1) and its deferred scoring moved to the scope of the future
predictive evaluator on 2026-11-01; see [Product boundaries](../../MASTER_PLAN.md#25-product-boundaries)
and [A.2](#a2-forecast-ledger-moved-to-the-future-evaluator-2026-11-01). The ASK and model-reading
packages (ASK.0, ASK.1, ASK.2, FR.2) left on 2026-12-06 ([A.3](#a3-model-work-left-the-engine-2026-12-06)).

**Work-package codes.** `FR` ("filing records") covers new evidence taken from SEC filings. `TOP`
covers the topics a strategy declares. `FLT` covers filtering stored runs. FR.2 was the model
reading and is not reused, so the code never means two things.

## 3. The work packages

### FR.1 — Filing events

- **Problem:** several plain warning signs sit in SEC's filing records and never reach an analysis:
  a notice that a report will be late, a change of auditor, a statement that earlier financial
  statements can no longer be relied on, an amended annual report.
- **Decision:** read them from the filing index and cover-page tags. Each event carries its form
  type, filing date and acceptance time, so a request "as of" an earlier date never sees a later
  filing.
- **Scope:**
  - Delivered as an ordinary analysis strategy, so it appears in direct commands, watchlists,
    Analysis Runs and JSON without new plumbing.
  - Each check answers *found*, *not found* or *unavailable* with a reason, like every other result.
  - Candidate checks: late-filing notices; 8-K items reporting an auditor change, non-reliance on
    earlier statements, or an officer's departure; amended annual reports.
  - First slice confirms, against live SEC records, exactly which fields supply each check and from
    what date they are dependable. A check without dependable source fields is dropped.
- **Relation to existing plans:** approves the filing-index part of the "Filing red flags" candidate
  in the [Evidence Provider Roadmap](../../EVIDENCE_PROVIDER_ROADMAP.md#new-analysis-strategies).
- **Branch:** not opened.
- **Detail:** ⚠ no slice plan yet

### FR.3 — Keyword filing rules

- **Problem:** some facts exist only as prose. The clearest case is an auditor's statement of
  substantial doubt that the company can continue as a going concern.
- **Decision:** a short fixed list of rules, each tied to a named part of a named filing type. A
  rule answers *found*, *not found* or *unavailable* and quotes the passage it matched. It never
  produces a number or a summary.
- **Scope:**
  - Starting candidates, at most three: going-concern doubt in the auditor's report; a reported
    material weakness in internal control; a disagreement reported alongside an auditor change.
  - A rule ships only with a hand-labelled set of passages that fixes its wrong-answer count, kept
    in the repository with its source filings.
  - Filings are fetched through the existing size-limited filing reader.
  - Rule results join FR.1's output as further checks, so analyses use them the same way.
  - A rule is versioned, and a stored run keeps the version it used.
- **Branch:** not opened.
- **Detail:** ⚠ no slice plan yet

### TOP.1 — Strategy topics

- **Problem:** a client that wants to order or group results by what a question is about has no way
  to know which strategies speak to which topic. Only the engine knows its strategies.
- **Decision:** each strategy declares the topics it speaks to, from a short fixed list (for example
  valuation, financial strength, earnings quality, price trend, filing events), as a field of its
  descriptor, served as additive content of the existing strategy listing in the local HTTP API.
- **Scope:** the topic list; the descriptor field and its test; the API document and its schema
  change under the [local HTTP API rules](../../ARCHITECTURE.md#local-http-api-rules).
- **Branch:** not opened.
- **Detail:** ⚠ no slice plan yet

### FLT.1 — Stated-condition filter

- **Problem:** an investor can state what they want ("low debt, and no going-concern doubt"), and
  the engine has no operation that applies such conditions to stored results.
- **Decision:** an operation over stored Analysis Runs. The client supplies typed conditions; the
  engine applies them by rule and returns the passing results.
- **Scope:**
  - A result that is unavailable stays unavailable; it is never counted as a fail.
  - Conditions are joined by "and" only. There are no weights, no scores and no "or".
  - The investor may name one measure to sort the passing results by. The engine sorts by rule and
    lists unavailable values last. With no named measure, results stay in watchlist order.
  - The filter belongs to the investor. The engine makes no claim that passing it is good.
  - This is the smallest useful form of the "three-valued composable screens" candidate in the
    [Evidence Provider Roadmap](../../EVIDENCE_PROVIDER_ROADMAP.md#cross-cutting-platform-features).
  - It is available through the command line and the local HTTP API, as every function is.
- **Branch:** not opened.
- **Detail:** ⚠ no slice plan yet

### Candidate: unusual-year flag

- **Problem:** a multi-year average, such as three-year-average EPS, can hide one year that is far
  from the others. How much to trust the average is then a fair question.
- **Decision proposed:** a rule. The engine flags the unusual year as a warning beside the result.
  The number itself does not change, and nothing decides how much weight a year deserves; that
  would be reweighting a calculation.
- **Scope if approved:** a written definition of "unusual" with its threshold, added through the
  normal method-specification process; the warning in concise and detailed views; fixtures.
- **Why not scheduled:** it touches existing strategies' output, so it needs its own approval.

## 4. Out of scope

- Any interaction with a language model, and anything a model would be needed for: plain-English
  questions, filing readings by a model, written answers, sentence checks and Answer Records.
- Advice to buy, sell or hold, and any score, rank or probability about an instrument's future.
- Composite screens, universe screening and cross-sectional ranking that the project would design or
  validate itself; they belong to the future evaluator ([Product boundaries](../../MASTER_PLAN.md#25-product-boundaries)).
- Filters with weights, scores, "or" conditions, sorting by more than one measure, or conditions
  the investor did not state.
- Reading news, web pages, earnings-call transcripts or anything other than SEC filings.
- A graphical interface or full-screen terminal interface.
- An MCP server, which stays with the
  [deferred delivery-surfaces record](../v0.2/deferred/DEFERRED_STANDARD_DELIVERY_SURFACES.md).

## 5. Acceptance criteria

These apply to each item once the project owner approves it.

- **Explicit outcomes:** every check answers *found*, *not found* or *unavailable*, with a reason
  for *unavailable*. Nothing is silently counted as zero or as a pass.
- **As-of correctness:** a request "as of" a past date never uses a filing accepted after it.
- **Provenance:** every result names the filing, form type, filing date and acceptance time it
  rests on, and a keyword-rule result also names the rule version and quotes the matched passage.
- **Filter:** conditions are applied exactly as stated, with nothing added and nothing dropped;
  unavailable stays unavailable.
- **Interfaces:** every function is available through the command line and the local HTTP API, and
  the API changes follow the [local HTTP API rules](../../ARCHITECTURE.md#local-http-api-rules).
- The managed quality gate passes; deterministic tests make no network calls.

## 6. Background

- The project's settled role is a point-in-time evidence provider. These items add evidence and a
  filter to it without adding any interpretation.
- An earlier version of this milestone asked questions in plain English with local models. The
  reasoning, the model rules and the acceptance bars for that work are kept in the
  [Investment Analysis Assistant's inherited documents](https://github.com/PeterPontbriand/investment-analysis-assistant/blob/main/docs/inherited/V0_3_PLAN.md).

## Appendix A: Decision records and history

### A.1 Acceptance bars and set sizes approved (2026-10-06)

On 2026-10-06 the project owner approved acceptance bars and held-out set sizes for the model-based
packages of the earlier version of this plan. That text, and those packages, moved to the
Investment Analysis Assistant on 2026-12-06 ([A.3](#a3-model-work-left-the-engine-2026-12-06));
the approved numbers are kept there word for word.

### A.2 Forecast ledger moved to the future evaluator (2026-11-01)

The project owner approved the product boundaries in
[Master Plan section 2.5](../../MASTER_PLAN.md#25-product-boundaries) on 2026-11-01. FL.1 (forecast
ledger, recording only) and the deferred forecast-ledger scoring were removed from this milestone.
Both move to the scope of the future predictive evaluator, which holds later outcomes itself so that
the engine never sees the outcomes it would be scored on. The sequence table was renumbered. The
Step 4.3 composite-screen evidence requirement moved to the evaluator at the same time.

### A.3 Model work left the engine (2026-12-06)

On 2026-12-06 the project owner ruled that the engine has no interaction with language models; see
[Master Plan section 2.5](../../MASTER_PLAN.md#models-stay-outside-the-engine) and the suite's
[direction record](https://github.com/PeterPontbriand/investment-analysis-suite/blob/main/docs/DIRECTION.md). For this milestone:

- ASK.0 (feasibility checks), ASK.1 (ask), ASK.2 (answer check) and FR.2 (model filing reading) left
  with their acceptance criteria, the floor-and-full comparison and the Answer Record design.
- The model's share of ASK.1 left; its deterministic parts stayed as TOP.1 (strategy topics) and
  FLT.1 (the filter operation).
- FR.2's keyword fallback stayed, as FR.3.
- The earlier plan text is word for word at the tag
  [`model-loop-snapshot`](https://github.com/PeterPontbriand/investment-analysis-engine/tree/model-loop-snapshot) and in the Assistant's
  [inherited v0.3 plan](https://github.com/PeterPontbriand/investment-analysis-assistant/blob/main/docs/inherited/V0_3_PLAN.md).
