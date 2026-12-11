# Step 3.5 — Slice Inputs

What is already known for each slice, so its slice plan starts from here. Sequence, status and the
slice-plan rule live in the [contract](STEP_3_5_CONTRACT_AND_SLICE_PLAN.md#2-sequence-and-status).
Definitions live in [Shared definitions](STEP_3_5_SHARED_DEFINITIONS.md) (SD) and
[Strategy specifications](STEP_3_5_STRATEGY_SPECIFICATIONS.md) (SS).

## 1. At a glance

- **What this is:** per slice, the new data, the result shape, the tests and edge cases, and the
  non-goals. These follow from the definitions and do not change with the code layout.
- **What this is not:** a slice plan. File lists, interfaces, wiring and CLI integration are
  written after SWC and PKG land, against the `main` of that day.
- **Every strategy slice also delivers:** analyzer, descriptor wiring including its `headline`
  function, presenter with concise, details, diagnostics and JSON views, stored-run replay, user guide,
  `FINANCE_MATH.md` and `GLOSSARY.md` entries, a result carrying the result-level `execution_status`
  that [Shared definitions §2](STEP_3_5_SHARED_DEFINITIONS.md#result-level-status) defines, and its
  `SectorGate`, declared as a named constant in its own package, with a test that pins it to its row of the
  [Shared definitions §1](STEP_3_5_SHARED_DEFINITIONS.md#1-applicability) matrix. This is not repeated per slice below.
- **Every strategy slice also tests:** a financial issuer, an unknown industry class (`input_unavailable` for a sector-gated strategy; Piotroski runs and states it), a missing
  critical input, a boundary before the filing, stored-run replay with provider, cache, clock and
  calculator disabled, and unchanged output of the four existing strategies.
- **Candidate mappings are hypotheses.** A concept named here becomes a production mapping only
  after captured filings show its meaning, units, period behavior and the filers it holds for.
- **Finished prerequisites.** These are built and complete, so a strategy slice does not plan them: the as-filed SIC
  code, the industry class and the `not_applicable` result for a financial issuer (3.5.1a); the balance-sheet instants
  (3.5.1b); the annual period fields (3.5.1c); the split history and the market-cap price basis (3.5.1d); the shared
  metrics, the listing check and the shared input assembly (3.5.2). The status of each is in the contract's
  [sequence table](STEP_3_5_CONTRACT_AND_SLICE_PLAN.md#2-sequence-and-status).
- **Decisions made, and decisions left.** Decisions already made, and their reasons, are in the contract's
  [Appendix A](STEP_3_5_CONTRACT_AND_SLICE_PLAN.md#appendix-a-decision-records-and-history). A slice section
  below lists what its slice plan must still decide under "Left to the slice plan". A slice with no such list
  has no open decision known today.

## 2. 3.5.0 — Side-by-side refresh table

**Starting points in the code and the dependency check**

- It reads the persisted runs of one `refresh_id` and the four existing strategies' decoded evidence, so
  it needs no new data (3.5.1) and no shared metric (3.5.2).
- It depends on the finished SWC work: the behavior bundle, the CLI tier and the injected replay and codec
  mappings.
- The fiscal period end comes from each result: FCF-Growth records its period span; the Graham results
  expose it through their resolved-input provenance; Momentum has no fiscal period and is left out of the
  period-ends block. A strategy with a fiscal period whose run recorded none shows "not recorded". The taxonomy
  is shown where a result names one (the new strategies all do, per SD §3) and is left out of the text while
  no run records one.

**New data:** none.

**Result shape:** one row per ticker; per strategy, the headline cells, the run outcome, the fiscal period
end, the taxonomy and the run ID; text and `--json` forms. The `headline` member returns a `Headline`: a
fixed-order tuple of cells, a period end, the label that says what the period end is and a taxonomy. A cell has a stable key, a label, a kind (number
or text), a finite number or a text, an explicit unit, the metric's own status and the reason code the result
carries for that cell (none where the result carries a text reason only, as the Graham results do). On paper the strategies need only these shapes:

| Strategy | Cells |
| :--- | :--- |
| Momentum | trend (text), RSI (number, points) |
| Graham Number | maximum indicated price (number, USD per share), margin of safety (number, percent) |
| Graham Growth | intrinsic value (number, USD per share), margin of safety (number, percent) |
| FCF-Growth | FCF CAGR (percent), EPS CAGR (percent), classification (text) |
| Piotroski | score (number, points), completeness (text: "x of n") |
| Altman | score (number), zone (text), model (text) |
| Accrual ratio, Shareholder Yield | cells settled in their slice plans |
| Valuation Multiples | EV/EBITDA (number, multiple), FCF yield (number, percent) |
| Interest Coverage | EBIT coverage (number, multiple), band (text) |
| ROIC | trailing ROIC (percent), incremental ROIC (percent) |

**Tests:** built from one `refresh_id` with provider, cache, clock and calculator disabled; each of the
four existing strategies' headline equals the reviewed cells for a stored run; differing fiscal year-ends
shown, not normalized; a strategy with no fiscal period is left out of the period-ends block and one whose run
recorded no period end shows "not recorded"; a failed or unavailable run
shows its outcome and does not drop the row; two runs for one ticker and strategy refuse and name the
duplicates.

**Non-goals:** no new persistence, batch ID or run type; no composite column; no ranking.

## 3. 3.5.1 — Data mappings and applicability

**Starting points in the code (verified on `main`, 2026-10-02)**

- `investment_analysis_engine/data/financial/facts.py`: a new `FinancialField` falls through to the per-share unit by
  default. Each new monetary field needs explicit unit routing.
- `investment_analysis_engine/data/financial/provenance.py`: `PeriodKind` has annual, quarterly and TTM members and no
  instant. No provider produces `quarterly` or `ttm` facts today. Balance-sheet series need an additive instant
  representation, not a relabeled duration.
- `investment_analysis_engine/data/sec_edgar/financial_facts.py`: balance-sheet selection returns the single latest
  fact. Multi-year instants need a series request that leaves the latest-only behavior unchanged.
- `investment_analysis_engine/data/sec_edgar/filing_document.py`: the bounded filing reader accepts primary `.htm`
  documents only, four per run. Reading a filing's SEC header is a new, equally bounded request
  shape.
- No SIC code is read or stored anywhere. The submissions payload is already fetched for
  acceptance times; its `sic` field is the current value and must not be used.
- `investment_analysis_engine/data/yfinance/` supplies quotes and price history only, with no annual fundamentals.

**New fields**

The us-gaap concepts are candidates. The slice plan pins one mapping per field and taxonomy, with
captured evidence, and adds the ifrs-full equivalents.

| Field | Candidate us-gaap concept | Kind | Used by |
| :--- | :--- | :--- | :--- |
| Total assets | `Assets` | Instant | Piotroski, Altman, accrual ratio |
| Total liabilities | `Liabilities` | Instant | Altman |
| Current assets | `AssetsCurrent` | Instant | Piotroski, Altman, IC |
| Current liabilities | `LiabilitiesCurrent` | Instant | Piotroski, Altman, IC |
| Cash and equivalents | `CashAndCashEquivalentsAtCarryingValue` | Instant | EV, IC |
| Short-term investments | `ShortTermInvestments` | Instant | EV, IC |
| Net PP&E | `PropertyPlantAndEquipmentNet` | Instant | IC |
| Retained earnings | `RetainedEarningsAccumulatedDeficit` | Instant | Altman |
| Short-term borrowings | `ShortTermBorrowings` | Instant | Total debt, IC |
| Current portion of long-term debt | `LongTermDebtCurrent` | Instant | Total debt, Piotroski, IC |
| Noncurrent long-term debt | `LongTermDebtNoncurrent` | Instant | Total debt, Piotroski |
| Long-term debt, direct total | `LongTermDebt` | Instant | Reconciliation only |
| Lease liabilities counted as debt | `FinanceLeaseLiability` | Instant | Total debt |
| Preferred stock | `PreferredStockValue` | Instant | EV |
| Noncontrolling interest | `MinorityInterest` | Instant | EV |
| Sales | `RevenueFromContractWithCustomerExcludingAssessedTax`, `Revenues` | Annual | Piotroski, Altman |
| Cost of revenue | `CostOfRevenue`, `CostOfGoodsAndServicesSold` | Annual | Gross profit |
| Gross profit | `GrossProfit` | Annual | Piotroski |
| Operating income | `OperatingIncomeLoss` | Annual | EBIT |
| D&A | `DepreciationDepletionAndAmortization` | Annual | EBITDA |
| Interest expense, gross | `InterestExpense` | Annual | Interest Coverage, total debt |
| Pretax income | `IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest` | Annual | ROIC |
| Income tax expense | `IncomeTaxExpenseBenefit` | Annual | ROIC |
| Net income | `NetIncomeLoss` | Annual | Piotroski, accrual ratio |

Already mapped and reused: operating cash flow, capital expenditures, stockholders' equity, common
shares outstanding. The fields that only the Beneish M-Score used (long-term investments, receivables, SG&A,
depreciation alone, income from continuing operations and discontinued operations) were removed with it
([A.16](STEP_3_5_CONTRACT_AND_SLICE_PLAN.md#a16-strategy-set-revised-2026-11-02)).

**Other new evidence**

- As-filed SIC code from the selected filing's SEC header (SD §1).
- Split and stock-dividend history from the historical market-data boundary.
- Split-adjusted historical close, without dividend adjustment, on or before a requested `as_of` (SD §4). The provider has
  no unadjusted close.

**Entry criterion: SIC evidence**

Checked before any mapping or applicability code is written.

- Confirm from captured filings that a filing's SEC header keeps the `ASSIGNED-SIC` of its filing
  date, using an issuer whose SIC is known to have changed.
- If it does not, sector-gated strategies are `unavailable` for a requested `as_of`. The current
  SIC is not a fallback, and the slice returns to the project owner before continuing.

**Mapping evidence gate**

For every field in the table, the slice captures filing evidence and records, per taxonomy:

- the concept, context, units and scale;
- whether it is a period amount or a balance at a date;
- which filer populations report it, and what the others report instead;
- the disposition: approved, approved with a stated limit, or unsupported.

An unsupported field makes its consumers `unavailable`. It is never approximated by a neighbor.

**Tests**

- Each new field carries its correct unit; existing fields and stored values are unchanged.
- Exact-date selection of three year-ends; the newest balance sheet is never returned for an
  earlier date.
- 52/53-week pairs accepted; quarters, year-to-date and stub years rejected.
- A filing after the boundary, a later comparative restatement, a conflicting duplicate, and a
  wrong CIK, taxonomy or currency are each rejected or reported as the rules require.
- Total revenue is not confused with a segment figure; overlapping revenue concepts are never
  summed.
- Debt: a direct total reconciles with its parts and is never double counted; each row of the
  [total-debt](STEP_3_5_SHARED_DEFINITIONS.md#total-debt) table; commercial paper is not a current
  maturity.
- Leases: a US GAAP operating-lease liability is not debt; an IFRS lease liability is.
- Split and stock-dividend history adjusts a share count without reading as issuance.
- SIC: a known bank, insurer, REIT, utility and manufacturer classify correctly; a code in no
  range is non-financial non-manufacturing; an unreadable header is `unavailable`; a header filed
  after the boundary is rejected.

**Non-goals:** no strategy calculation; no change to Graham's latest-only balance-sheet
selection; no SIC in the instrument profile; no schema migration.

## 4. 3.5.2 — Shared metrics and ranking helper

**New data:** none beyond 3.5.1.

**Sub-slices:** 3.5.2a the slice plan and a ranking helper (removed on 2026-11-02, [A.16](STEP_3_5_CONTRACT_AND_SLICE_PLAN.md#a16-strategy-set-revised-2026-11-02)), 3.5.2b the pure shared metrics, 3.5.2c the listing check, 3.5.2d the shared
input assembly, 3.5.2e FCF-Growth adopts the shared market cap ([slice plan](STEP_3_5_2_SLICE_PLAN.md)).

**Result shape:** each shared metric is a pure function over resolved facts that returns a
`MetricResult` plus the operands and provenance it used. Market cap also returns its share-count
date and price date. EV and total debt return each component and which absent components were
taken as zero.

**Tests**

- Market cap: count at year-end *t* only; no count is `unavailable`; conflicting counts are
  `unavailable`; a split after the filing date of the count's source scales the count and one before it does not; per-class counts with no total
  are `unavailable`; a one-day historical download is never used as a quote.
  - Availability (decision K5″, which supersedes K5): a filing other than a 10-K or 10-K/A gives `incompatible_scope`, a quote
    currency that differs from the filing currency or is unknown gives `incompatible_currency`, and a listing check
    that does not affirm the ticker gives its own code. SAP (a 20-F filer in EUR with a USD ADR) is `incompatible_scope`.
  - Nutrien has no share count and is `unavailable`, never zero.
  - The Walmart and NVIDIA scaling cases of the 3.5.1 plan's B.10, now through the market cap.
- Gross profit (decision K6): the reported figure is used; otherwise sales minus cost of revenue when both are
  reported, with both inputs' provenance; one of the two missing is `unavailable`; it is never taken from operating
  income. Monster (reported) and Walmart (not reported, derived) are the cases.
- EV: each absent-component case; missing cash is `unavailable`; negative EV is a valid number.
  - Short-term investments (decision K7): absent on a classified balance sheet is zero with a diagnostic; absent where
    current assets are not tagged is `unavailable`. Deere's EV is `unavailable`.
  - Total debt: Alphabet is the case where a direct total is reconciled with its parts, as Shared definitions §6
    states; Honeywell is `debt_not_visible` (related concepts beside a direct total);
    Monster has zero debt (it tags `InterestPaidNet`, not interest expense); Nutrien's IFRS total debt is `unavailable`.
- Invested capital: IC ≤ 0 is an `ok` value; a missing critical input is `unavailable`. A ratio that divides by it
  decides what a nonpositive value means (decision L5).
- FCF yield (decision K4): the yield is `unavailable` with `incompatible_period` when FCF-Growth's latest observation
  does not end at year-end *t*; it is never computed from an older year.
- FCF-Growth: FCF yield becomes available through the shared market cap with its formula and
  every existing expected value unchanged (decision K11): the success fixture gains a share-count fixture and a
  split-history fixture so one golden case has the yield `ok`, and a test asserts every other expected value is
  unchanged. A market-data failure makes the yield `unavailable` with `provider_error` and a warning, and leaves the
  run's `execution_status` and the classification unchanged (decision K10).

**Non-goals:** no change to the FCF or FCF-yield formulas.

## 5. 3.5.3 — Piotroski F-Score

**New data:** no new mapping beyond 3.5.1, except the share counts at named year-ends. Needs total assets at three
year-ends and the other inputs SS §1 lists; finding the year-ends *t−1* and *t−2* and assembling the inputs at them
are 3.5.3b ([slice plan](STEP_3_5_3_SLICE_PLAN.md#353b--inputs-at-three-year-ends)).

**Result shape:** nine test results in fixed order, each with status (pass, fail, unavailable),
operands, ratios and provenance; the score as a `MetricResult`; completeness (complete or
partial); the count of available tests and the numbers of the unavailable ones; the result-level `execution_status`; the
industry class and its warning; the taxonomy; the anchor year-end and accession; the method version.

**Tests**

- Every case in the [arithmetic oracle](STEP_3_5_PIOTROSKI_EVIDENCE.md#4-arithmetic-oracle), with
  expected values written as independent fractions, never produced by the calculator.
- Each strict comparison at equality and on either side.
- Shuffled input order gives the identical result. The calculator takes named fields, so this belongs to the
  assembly (3.5.3b) and the analyzer (3.5.3d); the calculator's result constructor refuses a duplicated or
  reordered test (3.5.3a).
- A missing newest-year input never triggers an older-year score.
- Missing *t−2* assets affects exactly tests 3, 5 and 9.
- A complete score of 0 is a completed run; a partial score is `ok` and partial; fewer than six
  tests is `unavailable`.
- A partial score is never shown as a bare number or as "*x* of 9".
- Result invariants: exactly nine tests, points consistent with status, finite numbers only.
- One issuer case from captured fixtures, checked independently
  ([candidate](STEP_3_5_PIOTROSKI_EVIDENCE.md#5-apple-recorded-values-and-worked-example)).

**Net income and `ProfitLoss`:** net income is the parent's (`NetIncomeLoss`, or the IFRS owners-of-parent concept). A filer that
tags only `ProfitLoss`, which includes the noncontrolling share, has no net income: Monster, with no noncontrolling interest, is
the case. Its net-income tests are `unavailable`, and the score is partial when at least six tests remain. Accepted by the
project owner (2026-10-26, [plan A.1, H20](STEP_3_5_1_SLICE_PLAN.md#a1-decisions-f1-to-f10-2026-10-25)); **Monster is a 3.5.3 test
case.**

**Non-goals:** no issuance-proceeds reading; no user-selectable denominators or income basis; no
ranking of partial scores. An envelope change Piotroski needs is applied to every analyzer.

## 6. 3.5.4 — Altman and the accrual ratio

Two sub-slices: 3.5.4a Altman, 3.5.4b the accrual ratio.

**New data:** none beyond 3.5.1.

**Result shape**

- Altman: the model used (Z or Z″), each variable as a `MetricResult`, the score, the zone as
  a result field, and the result-level `execution_status`.
- Accrual ratio: the ratio as a `MetricResult` with its operands and provenance, and the result-level
  `execution_status`. The rest of the shape is settled in its slice plan.

**Tests**

- Altman: model selection by industry class; each zone boundary at equality and on either side;
  negative retained earnings and negative book equity are valid; total assets or total liabilities
  ≤ 0 is `unavailable`; market cap unavailable makes Z `unavailable` and leaves Z″ unaffected.
- Accrual ratio: the formula and inputs are in [Strategy specifications §3](STEP_3_5_STRATEGY_SPECIFICATIONS.md#3-accrual-ratio);
  its tests, edge cases and decisions are settled in its slice plan.

**Non-goals:** no imputation; Z′ (the private-firm model) is not offered.

**Left to the slice plan**

- The definition of working capital for Altman's X₁. The shared metric in [Shared definitions §7](STEP_3_5_SHARED_DEFINITIONS.md#7-invested-capital) removes cash, so it is not Altman's term.
- The basis of book equity for Z″'s X₄: the parent's equity, or equity that includes noncontrolling interest.
- The source of the Z″ coefficients, and whether the model has a constant term. [Strategy specifications §2](STEP_3_5_STRATEGY_SPECIFICATIONS.md#2-altman-z-score) states none.
- The accrual ratio's operands, edge cases, tests, headline cells and applicability row ([A.16](STEP_3_5_CONTRACT_AND_SLICE_PLAN.md#a16-strategy-set-revised-2026-11-02)).
- The issuers of the fixtures and the Golden case.

## 7. 3.5.5 — Valuation multiples, Interest Coverage and ROIC

Three sub-slices: 3.5.5a Valuation Multiples, 3.5.5b Interest Coverage, 3.5.5c ROIC.

**New data:** none beyond 3.5.1. ROIC needs four annual filings.

**Result shape**

- Valuation Multiples: EV/EBITDA and FCF yield as `MetricResult`s, with EV's components and both
  market-cap dates, and the result-level `execution_status`.
- Interest Coverage: EBIT and EBITDA coverage as `MetricResult`s; the band as a result field and the result-level `execution_status`.
- ROIC: trailing ROIC and incremental ROIC as `MetricResult`s; per year, the reported tax rate,
  the rate used and whether it was clamped, and the result-level `execution_status`.

**Tests**

- Valuation Multiples: EBITDA ≤ 0 and EV ≤ 0 are `not_applicable`; a negative FCF yield is
  reported with its sign note; FCF yield equals FCF-Growth's value for the same run. The reason code
  `nonpositive_denominator` is added by the first slice that produces it (decision L5).
- Interest Coverage: each band boundary at equality; zero debt with no interest is
  `not_applicable` with the favorable band; no interest with debt is `unavailable`; net-only
  interest is `unavailable`; negative EBIT is `ok` and Distressed.
- ROIC: a rate above 0.50 and a negative rate are clamped, flagged and keep the reported rate;
  pretax income ≤ 0 gives a zero rate; missing tax expense is `unavailable`; average IC ≤ 0 is
  `not_applicable`; incremental ROIC's four requirements fail in order with the right reason and
  leave trailing ROIC reported; the 10% floor at equality.

**Non-goals:** no FCF / EV; no fixed-charge coverage; no non-recurring adjustments; no lease
normalization; no EBIT-only ROIC variant.

## 8. 3.5.6 — Shareholder Yield

**New data:** dividends paid, a new mapping that the slice plan evidences the way 3.5.1 did. The rest comes from
what the step already assembles: the change in the already-mapped total-debt instants, the split-adjusted share-count
series (3.5.1d), market cap and FCF.

**Result shape:** dividend yield, net buyback yield and net debt-reduction yield, each as a percentage of market cap,
and their sum; total returned capital ÷ FCF as a metric, reported and never a cap or filter. The rest of the shape,
the edge cases and the decisions are settled in the slice plan ([Strategy specifications §5](STEP_3_5_STRATEGY_SPECIFICATIONS.md#5-shareholder-yield)).

**Tests and non-goals:** settled in the slice plan.

## 9. 3.5.7 — Golden suite and cross-cutting docs

**New data:** captured fixtures for the regression issuer set in the contract's acceptance
criteria.

**Tests:** one Golden case per strategy with independently checked expected values; available,
unavailable and `not_applicable` outcomes reproducible without live providers; every existing
Golden value unchanged.

**Non-goals:** no change to the meaning of the existing benchmark; no live calls in the suite.
