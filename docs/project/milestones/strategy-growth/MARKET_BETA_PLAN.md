# Market beta plan

The plan for Market beta, the engine's first per-instrument risk measure (Master Plan
[Step 4.3](../../MASTER_PLAN.md#step-4-analytical-expansion--quantitative-modeling)). It is the first
[Strategy growth](../../MASTER_PLAN.md#strategy-growth) candidate after release 1.0.0.

## At a glance

- **What it is:** a strategy that computes an instrument's beta against one benchmark ticker: the least-squares slope
  of monthly total returns, over 60 months by default. It also reports the adjusted beta, the fit statistics and the
  month-by-month return pairs. Returns can be measured in US or Canadian dollars, with Bank of Canada rates.
- **What it is not:** portfolio beta, a blended benchmark, weekly or daily returns, or a risk-free rate. Portfolio
  beta is a later portfolio operation that Investment Analysis Portfolio's plan designs; this plan fixes only the
  rules it must follow ([BT18](#bt18-how-does-the-engine-get-ready-for-portfolio-beta)).
- **Rules it follows:** `AGENTS.md`, the [Analysis Strategy Development Guide](../../STRATEGY_DEVELOPMENT.md) and the
  decisions BT1 to BT20 in [Appendix A](#appendix-a-decisions-bt1-to-bt20). It adds no data provider and costs $0.
- **When:** after release 1.0.0. The code ships in release 1.1.0
  ([plan](../release-1.1/RELEASE_1_1_CONTRACT_AND_SLICE_PLAN.md)). Before the freeze, the
  [API review](../v0.2/IMPLEMENTATION_PLAN.md#19-api-review-before-the-freeze) confirms that release 1.0.0 blocks
  neither this strategy nor a later portfolio operation.

## Sequence and status

| Order | Work | Status | Completed |
| :--- | :--- | :--- | :--- |
| 1 | [Plan record](#bt0--plan-record) | Complete | 2026-12-17 |
| 2 | [Exchange-rate range and spans (BT.1a)](#bt1a--exchange-rate-range-and-spans) | Complete | 2026-12-28 |
| 3 | [Monthly returns (BT.1b)](#bt1b--monthly-returns) | Complete | 2026-12-28 |
| 4 | [Price-series conversion (BT.1c)](#bt1c--price-series-conversion) | Complete | 2026-12-28 |
| 5 | [Market beta strategy (BT.2)](#bt2--market-beta-strategy) | Complete | 2026-12-28 |

The units ship in release 1.1.0. The [release 1.1.0 plan](../release-1.1/RELEASE_1_1_CONTRACT_AND_SLICE_PLAN.md)
sets their order beside the exchange-rate endpoint: they are built on branches before release 1.0.0 and merge after
it. BT.1 is cut into three units so that two of them can be built at the same time.

## Work units

### BT.0 — Plan record

- **Problem:** the future portfolio application needs portfolio beta early, and the engine has no beta.
- **Decision:** plan beta now and build it after release 1.0.0 (BT1, BT2).
- **Scope:** this plan, the Master Plan entry, and two checks added to the API review before the freeze.
- **Branch:** `docs/bt0-market-beta-plan`.
- **Detail:** [Appendix A](#appendix-a-decisions-bt1-to-bt20).

### BT.1a — Exchange-rate range and spans

- **Problem:** no shared layer returns a range of exchange rates. The stored rates cannot tell a day that has no rate
  from a day that was never read, so a range cannot be served from them alone.
- **Decision:** the first capability of BT14. `ExchangeRates` returns the published rates of a series from a start
  date to an end date, oldest first. A new table `exchange_rate_spans` (series, first date, last date, when read),
  added by migration `0019`, records each span read from the Bank of Canada; overlapping and adjacent spans merge. A
  range request reads only the parts that no span covers. The one-quote reads of `rate_for` record their spans too
  ([EN5](../release-1.1/RELEASE_1_1_CONTRACT_AND_SLICE_PLAN.md#en5-how-does-the-engine-know-which-dates-it-has-already-read)).
- **Scope:** `data/exchange_rate.py` (the range method, span records in the `RateStore` protocol and in
  `InMemoryRateStore`), `data/repositories/exchange_rates.py`, `data/repositories/schema.py`, migration
  `0019_exchange_rate_spans`, and tests with a fake source and synthetic rates: merged spans, a source failure that
  keeps the stored rates, a range before 2017-01-03, and the migration on a database written by `1.0.0rc1`.
- **Branch:** `feat/bt-1a-rate-range`.
- **Detail:** this section and [BT14](#bt14-which-shared-capabilities-does-beta-need).

### BT.1b — Monthly returns

- **Problem:** no shared layer builds monthly returns from a daily price series.
- **Decision:** the second capability of BT14, in a new module `analysis/shared/monthly_returns.py`: the month-end
  close (the last trading day of each calendar month), the simple return between two consecutive calendar months, a
  missing month that breaks the chain (BT7), pairing two series by calendar month, and the rule of BT15 that drops a
  month whose last calendar day is not before the boundary's date. Results are typed and carry reason codes; no value
  is NaN.
- **Scope:** the module and its tests with synthetic closes. No currency and no regression.
- **Branch:** `feat/bt-1b-monthly-returns`.
- **Detail:** BT5, BT7 and BT15.

### BT.1c — Price-series conversion

- **Problem:** no shared layer converts a dated price series into another currency.
- **Decision:** the third capability of BT14, in a new module beside `analysis/shared/quote_conversion.py`. Each dated
  close is converted with the rate of BT12 and gets typed evidence. A close with no usable rate gets
  `exchange_rate_unavailable` or `exchange_rate_stale`. Only USD and CAD. The rule of CAN.2 for a live quote does not
  change.
- **Scope:** the module and its tests with synthetic closes and rates, including a historical boundary that hides a
  rate published later.
- **Branch:** `feat/bt-1c-series-conversion`.
- **Detail:** BT11 to BT13.

### BT.2 — Market beta strategy

- **Problem:** the engine computes no beta.
- **Decision:** a new strategy with alias `beta`, analysis `market_beta` and method `monthly_ols_beta` (BT3 to BT13,
  BT15 to BT17).
- **Scope:** the strategy from the generator; its selection fields `benchmark`, `return_currency`, `periods` and
  `minimum_periods`; its `settings.toml`; presenter, user guide, glossary terms and a `FINANCE_MATH.md` section;
  Golden Suite cases (BT20); regenerated schemas and MCP operations.
- **Review:** the thread checks the expected values of the noisy Golden Suite case with an independent calculation and
  says how in the pull request.
- **Branch:** `feat/bt-2-market-beta`.
- **Detail:** BT3 to BT13, BT15 to BT17 and BT20.

## Scope limits

- No new data provider and no paid service.
- No portfolio operation, no holdings in a request, and no blended benchmark in this plan.
- No intercept (alpha) and no risk-free rate.
- Tests and Golden Suite cases use synthetic prices and rates only.

## Acceptance criteria

- A live run and a run with `--as-of` give a beta, the adjusted beta, the fit statistics and the return pairs for a
  US ticker, a Canadian ticker and an ETF.
- A run with `return_currency` set converts every leg in the other currency with Bank of Canada rates, and records the
  conversion evidence.
- Too few month pairs, a missing rate and an unsupported currency each give a stated reason, never a number.
- A historical run uses no month that ends on or after its boundary and no rate published after it.
- The strategy is reachable through `POST /v1/analyses`, watchlist entries, `POST /v1/refreshes` and the MCP
  adapter's `analyze` tool, with no new endpoint.

## Background

On 2026-12-17 the project owner asked for the engine to be ready for portfolio beta, one of the first features of
Investment Analysis Portfolio. Release 1.0.0 ships without more strategies (decision of 2026-12-12), so beta is
planned now and built after it. The project owner approved BT1 to BT20 on 2026-12-17 without change. The Bank of
Canada's daily `FXUSDCAD` series was checked on the same day: its first value is dated 2017-01-03.

## Appendix A: decisions BT1 to BT20

Approved by the project owner on 2026-12-17. The list is kept word for word, with its headings one level lower.

### What is true today

- The engine has no beta. The [Evidence Provider Roadmap](https://github.com/PeterPontbriand/investment-analysis-engine/blob/main/docs/project/EVIDENCE_PROVIDER_ROADMAP.md)
  lists beta as a "risk profile" candidate. Master Plan Step 4.3 says per-instrument risk measures are ordinary
  deterministic strategies in the engine.
- Release 1.0.0 ships without more strategies (2026-12-12). A new strategy is an additive change, so it ships in a
  `1.x` release ([Strategy growth](https://github.com/PeterPontbriand/investment-analysis-engine/blob/main/docs/project/MASTER_PLAN.md#strategy-growth)).
- Holdings stay with Investment Analysis Portfolio. The engine computes portfolio-level evidence only from holdings that
  a request supplies, and the engine calculates and stores that evidence ([suite record of 2026-11-24](https://github.com/PeterPontbriand/investment-analysis-suite/blob/main/docs/PRODUCT_BOUNDARIES.md#decision-record-portfolio-application-2026-11-24),
  [Direction 2026-12-15](https://github.com/PeterPontbriand/investment-analysis-suite/blob/main/docs/DIRECTION.md#assistant-requests-portfolio-analysis-2026-12-15)).
  No portfolio operation exists in the API yet.
- Price history comes from the default price source (Yahoo through `yfinance`, `provider_id` `yfinance`), daily, with
  `auto_adjust=True`: the close is adjusted for splits and dividends. Momentum uses this series through the cached
  historical boundary. Yahoo data is for personal use only ([PROVIDER_TERMS.md](https://github.com/PeterPontbriand/investment-analysis-engine/blob/main/docs/project/PROVIDER_TERMS.md)).
- Currency conversion exists for one quote only: `ExchangeRates.rate_for` returns the Bank of Canada `FXUSDCAD` rate
  dated strictly before the quote's day, at most 7 days old (CAN.2). No shared capability returns a range of rates or
  converts a price series.
- Every strategy is reachable through `POST /v1/analyses`, watchlist entries and `POST /v1/refreshes` with `entries`
  (many tickers, one selection). The MCP adapter maps each tool to one API operation; its `analyze` and `start_refresh`
  tools take any `method_id`.

### A. Placement

#### BT1. When is beta built?

- **Recommended:** plan it now, build it first after release 1.0.0. The approved list goes into the engine plan
  now (BT20). Row 19, the API review before the freeze, checks the two API needs of BT17 and BT18. The strategy is the
  first Strategy growth item and ships in `1.1.0`.
- Alternative: build it before 1.0.0. This reverses the 2026-12-12 rule and delays the freeze for a feature whose
  only planned client, Investment Analysis Portfolio, is unscheduled and comes after the Assistant work.
- Alternative: give it to the simulated contributor run. Rejected: it needs two new shared capabilities (BT14) and
  sets rules for the portfolio work, which an outside contributor should not settle.
- **Why:** a `1.x` release loses nothing for an additive strategy. The freeze review is what makes the engine ready:
  it confirms that 1.0.0 does not block beta or a later portfolio operation.

#### BT2. Which plan row owns it?

- **Recommended:** Step 4.3 (risk metrics), as its first strategy. Volatility and maximum drawdown stay separate
  Step 4.3 strategies for later; they reuse the monthly-returns capability of BT14.
- **Why:** Step 4.3 already says that per-instrument risk measures are engine strategies.

### B. The method

#### BT3. What is computed?

- **Recommended:** the ordinary least-squares slope of the instrument's returns on the benchmark's returns:
  `beta = cov(r_i, r_m) / var(r_m)`, with sample statistics over the same months. This is "raw beta".
- **Why:** it is the published, fully specified definition that every data service starts from.

#### BT4. Total returns or excess returns?

- **Recommended:** total returns from adjusted closes, with no risk-free rate subtracted.
- Alternative: excess returns over a Treasury bill rate. This needs a new macro series (and a Canadian one), and it
  changes beta by a very small amount.
- **Why:** no new provider; this is the common practice of public data services.

#### BT5. Which return frequency?

- **Recommended:** monthly only. A month's price is the adjusted close of its last trading day. The return is the
  simple return between two consecutive month-end closes. Frequency is a fixed constant of the strategy, not an option.
- Alternative: weekly (two years of weekly returns is another common convention). It can be added later as an
  additive selection field.
- Alternative: daily. Rejected: Toronto and New York holidays differ, and the Bank of Canada rate is a daily average,
  not a closing rate. Both add noise at daily frequency.
- **Why:** monthly is the most common public convention ("Beta (5Y monthly)") and is the most robust to calendars and
  currency timing.

#### BT6. How many months?

- **Recommended:** a selection field `periods`, default 60 (five years), allowed from 24 to 120. A second field
  `minimum_periods`, default 36, allowed from 12 up to `periods`. Both defaults ship in the strategy's `settings.toml`.
  With fewer complete month pairs than `minimum_periods`, the result is unavailable with reason
  `insufficient_history`.
- **Why:** five years is the usual public window. A floor of three years stops a beta from a handful of points.

#### BT7. How are months paired?

- **Recommended:** pair by calendar month, not by exact date. Each series uses its own last trading day of the month.
  A return exists only between two consecutive calendar months that both have a close. A month with no close breaks
  the chain: the return into it and the return out of it are both missing. A pair is used only when both legs have a
  return for that month.
- **Why:** Toronto and New York month-ends can differ by a day. Calendar pairing removes that problem, and a gap never
  becomes a silent two-month return.

#### BT8. What else does the result report?

- **Recommended:** raw beta; adjusted beta `0.67 × raw + 0.33` (the Blume adjustment toward 1, as Bloomberg shows
  it, with both constants named and documented); correlation; R-squared; the standard error of beta; the number of
  month pairs; the first and last month; the benchmark ticker and its currency; the return currency; the conversion
  evidence (BT12); and the month-by-month return pairs. No intercept ("alpha").
- Alternative: raw beta only. Smaller, but users of Bloomberg and similar services expect to see the adjusted value.
- **Why:** the statistics say how reliable the beta is. The return pairs make the run auditable and let a portfolio
  operation aggregate exactly (BT18). The intercept of a total-return regression reads like a performance score, which
  the engine does not give.

#### BT9. Which instruments can be analyzed?

- **Recommended:** any ticker with a daily price history from the default price source, including ETFs and
  companies that file only in Canada. No SEC data is read. The instrument profile is resolved as for every strategy,
  for identity and quote currency.
- **Why:** beta needs prices only. This is also the first strategy that works for Canada-only filers.

### C. Benchmark and currency

#### BT10. What is the benchmark?

- **Recommended:** one ticker, read through the same price boundary as the instrument. A selection field `benchmark`
  is optional. When it is absent, the default follows the return currency (BT11): `SPY` for USD and `XIC.TO` for CAD,
  both in `settings.toml`. The result records the benchmark used and whether it was the default.
- Alternative: the indexes `^GSPC` and `^GSPTSE`. Rejected: an index level has no dividends, but the instrument's
  adjusted close has them, so the two legs would differ. Index levels also carry the index owner's data terms.
- **Why:** an ETF's adjusted close is a total return on the same basis as the instrument. `SPY` and `XIC.TO` have long
  histories. The cache then serves the benchmark to every ticker of a refresh.

#### BT11. In which currency are returns measured?

- **Recommended:** a selection field `return_currency`, optional, `USD` or `CAD`. When it is absent, it is the
  instrument's quote currency. Every leg whose quote currency differs is converted into the return currency, month by
  month (BT12). A pair other than USD and CAD is unavailable with reason `exchange_rate_unavailable`, as in CAN.2.
- Example: a Canadian investor sets `return_currency` to `CAD` for every holding. `AAPL` is converted into Canadian
  dollars and measured against `XIC.TO`. A US investor leaves it absent and gets `SPY`-based betas in US dollars.
- **Why:** a portfolio beta needs one benchmark and one currency for every holding. The default gives the usual local
  beta with no conversion.

#### BT12. Which rate converts a month-end close?

- **Recommended:** the Bank of Canada `FXUSDCAD` rate dated on the close's own day, or the latest earlier one, at most
  7 days older, and only if it was published before the analysis boundary (the existing one-day publication delay).
  This differs from CAN.2, which takes the rate strictly before a live quote's day, because that day's rate does not
  exist yet when a live quote is read. A month-end close of a past month has its own day's rate.
- **Why:** the same-day rate matches the close best, and the publication check keeps the run point-in-time.

#### BT13. What if conversion reaches before 2017?

- **Recommended:** the Bank of Canada daily series starts on 2017-01-03 (confirmed on 2026-12-17 from a Valet request for
  December 2016 to January 2017: no December 2016 value; the first is 2017-01-03). A converted month before that has no rate, so its pair is missing. The legacy noon rates are not added.
- **Why:** with a 60-month window, a live run reaches back to late 2021. Only a historical run before 2020 is affected,
  and it reports `insufficient_history` honestly.

### D. Shared capabilities, point in time and data

#### BT14. Which shared capabilities does beta need?

- **Recommended:** three, each in the shared layer that owns it (`AGENTS.md` §9):
  1. a range of daily rates from `ExchangeRates` (in `data/exchange_rate.py`), stored as today;
  2. month-end closes and monthly simple returns from an adjusted daily series (in `analysis/shared/`);
  3. conversion of a dated price series into another currency with typed evidence (beside `quote_conversion.py`).
- **Why:** volatility, drawdown and any later portfolio operation reuse all three.

#### BT15. How does a historical run stay point-in-time?

- **Recommended:** a month is used only if its last calendar day is before the analysis boundary's date. Observations
  after the boundary are refused, as Momentum does. Returns from back-adjusted closes do not change when a later split
  or dividend re-scales earlier prices, so the adjusted series is safe for a past boundary.
- **Why:** an incomplete month is never used, and later corporate actions cannot change a past result.

#### BT16. Which data sources and terms apply?

- **Recommended:** no new provider and $0. Prices from the default price source; rates from the Bank of Canada. The
  result's license class follows `provider_id`, so it is personal-use data like every Yahoo-derived value, and the MCP
  adapter's data-use mode treats it so. The user guide names the Bank of Canada as the rate source. Tests and the
  Golden Suite use synthetic prices and rates only, with a note that says so.
- Rejected: Stooq, Alpha Vantage, Tiingo and FRED. Each adds a provider whose free terms are no better than Yahoo's
  for this use, or limit history.

### E. API, MCP and portfolio readiness

#### BT17. How do clients reach it?

- **Recommended:** as every strategy: listed by `GET /v1/strategies`, a selection form, `POST /v1/analyses`,
  watchlist entries and `POST /v1/refreshes` with `entries`. No new endpoint. No feature name in `GET /v1/info`: a
  client checks for the method in `GET /v1/strategies`. The MCP adapter gets no new tool; its `analyze` tool covers
  it once `operations.json` is regenerated. The freeze review (row 19) confirms that a selection form can carry an
  optional ticker field and an optional currency field, so nothing in 1.0.0 needs to change later.
- Identifiers: alias `beta`, analysis `market_beta`, method `monthly_ols_beta`, user-facing name "Market beta".
- **Why:** this keeps the API unchanged and makes beta usable for a whole holdings list through one refresh.

#### BT18. How does the engine get ready for portfolio beta?

- **Recommended:** portfolio beta is a later portfolio operation, not part of this strategy. It is planned with
  Investment Analysis Portfolio's plan, as the engine's first operation that takes holdings in a request. This list
  fixes three rules for it now:
  1. Portfolio beta is the weighted beta of the holdings against one benchmark, in one return currency, over the same
     months. The weights come with the request; the engine does not value holdings.
  2. A weighted average of instrument betas equals the beta of the fixed-weight portfolio only when every beta uses
     the same months. So the operation recomputes each holding's beta on the months that all holdings share, from
     their return pairs, and reports which holdings shortened the window. It does not average stored betas computed
     over different months.
  3. The freeze review confirms that such an operation can be added to `/v1` as a new endpoint, which is additive.
- **Why:** the portfolio app gets one correct number from the engine and does no financial calculation itself, as
  the Direction record of 2026-12-15 requires.

#### BT19. What about a blended benchmark (for example 60% TSX, 40% S&P 500)?

- **Recommended:** not in this strategy. One ticker only. A request-supplied blend can be added later as an additive
  field, decided with the portfolio plan.
- **Why:** a blend's weights are the investor's choice; the portfolio plan is where that choice is made.

### F. Delivery

#### BT20. How is the work cut?

- **Recommended:**
  - **Now:** one docs-only engine pull request. It adds Market beta as the first Strategy growth candidate in the
    Master Plan, adds a plan document `docs/project/milestones/strategy-growth/MARKET_BETA_PLAN.md` with this list as
    its appendix, adds the two checks of BT17 and BT18 to row 19's scope, and files the tracking issue text. No suite
    pull request: the portfolio plan links the engine plan when it is written.
  - **After 1.0.0, BT.1:** the three shared capabilities (BT14) with their tests.
  - **After 1.0.0, BT.2:** the strategy (generator, analyzer, selection, settings, presenter, user guide, glossary
    terms, FINANCE_MATH section, Golden Suite cases, regenerated schemas and MCP operations).
  - **Desktop:** shows the new strategy after it pins the release, in a unit of its own plan.
- Golden Suite cases: a series built so that beta is exactly known (R-squared 1); a noisy series whose expected values
  are computed independently and reviewed; a converted case with synthetic rates; a broken month chain; too few months.
- **Why:** the docs PR makes the freeze review aware of beta now; the code waits for 1.0.0 without risk.

### Not decided here

- The portfolio operation's endpoint, request shape, treatment of cash and holdings without a beta, and whether its
  saved run keeps the holdings: decided in the [Portfolio beta plan](PORTFOLIO_BETA_PLAN.md) (decisions PB1 to PB14 and PA1 to PA32, approved 2026-12-29).
- Volatility, maximum drawdown and other Step 4.3 measures: separate lists.
- Weekly returns and blended benchmarks: later additive changes (BT5, BT19).
- How the desktop shows beta: a desktop unit.
