# Free Cash Flow & Earnings Growth Strategy

The Free Cash Flow & Earnings Growth strategy is a deterministic historical screen. It asks whether a company produced positive, measurable growth in both free cash flow (FCF) and diluted earnings per share (EPS) over a common span of completed fiscal years.

The result is a `PASS`, `FAIL`, or `INDETERMINATE` screen—not a valuation, moat rating, forecast, or investment recommendation.

Explanations follow the selected classification basis: total-company FCF or FCF per diluted share. Those measures can move in opposite directions when share counts change. The detailed evidence retains component currency, source/cache origin, derivation notes and reasons for unavailable optional metrics. The effective analysis time controls input eligibility as well as the reported execution time; filings made after that time are never admitted into an analysis at an earlier date.

## Quick start
<!-- help:exclude -->

```bash
ian fcf-growth MSFT
```

Inspect the evidence or machine-readable result:

```bash
ian fcf-growth MSFT --details
ian fcf-growth MSFT --diagnostics
ian fcf-growth MSFT --json
```

### Command options

| Option | Purpose |
|---|---|
| `--growth-years 3|4|5` | Require an exact elapsed-year horizon; omit it for automatic 5 → 4 → 3 selection. |
| `--classification-basis total-fcf|fcf-per-share` | Select which FCF CAGR controls classification. |
| `--forward-policy display-only|confirmation|hard-gate` | Select how optional forward EPS evidence affects the result. |
| `--as-of DATE_OR_TIMESTAMP` | Set a point-in-time information boundary. |
| `--currency USD` | Require a compatible three-letter ISO 4217 reporting currency for annual facts. |
| `--no-cache` | Bypass resolved-input cache reads and writes for this run. |
| `--details` | Explain annual inputs, calculation formulas and selected classification basis. |
| `--diagnostics` | Show the resolver execution trace. |
| `--json` | Emit the complete versioned typed result. |
| `--save-run` | Persist this attempt as a durable Analysis Run. |

Run `ian fcf-growth --help` for the command's current option help. The three presentation switches are mutually exclusive.

When the SEC's ticker list has several tickers for one company, such as a bank with listed preferred shares, earnings per share and diluted shares are used only when the cover page of the annual report shows that your ticker is the company's only common share. See [companies with several tickers](GRAHAM_NUMBER.md#companies-with-several-tickers).

## Default policy

The default policy:

- selects the longest usable contiguous history, preferring 5 elapsed years, then 4, then 3;
- uses total-company FCF growth as the classification basis;
- requires positive growth in both the controlling FCF measure and diluted EPS for `PASS`; and
- treats optional forward EPS evidence as display-only.

## What the strategy calculates

For each eligible completed fiscal year:

```text
free cash flow = operating cash flow - normalized capital expenditures
FCF per diluted share = free cash flow / weighted-average diluted shares
```

It then calculates compound annual growth rates (CAGRs) for:

- total-company FCF;
- FCF per diluted share; and
- diluted EPS.

Both FCF growth measures are reported. Total-company FCF controls classification by default because it measures growth in the business's aggregate cash generation. The optional per-share basis incorporates the effect of dilution and repurchases.

See [Financial Math & Data Conventions](../FINANCE_MATH.md#free-cash-flow--earnings-growth-strategy) for the normative formulas and edge-case rules.

## FCF yield

The strategy also shows an informational FCF yield: the latest completed fiscal year's free cash flow divided by the company's [market capitalization at the boundary](../FINANCE_MATH.md#market-capitalization), as a percentage. It never changes the classification or the execution status.

- **When it is shown.** The yield is shown only when it is a number. The yield requires the latest fiscal year to end at the fiscal year-end of the most recent annual report at the boundary. This is the year of the share count. Otherwise the yield is unavailable, and the application never uses an older year.
- **When it is unavailable.** A run that has a result but no yield explains why in the four parts of [why a result can be unavailable](../GLOSSARY.md#unavailable-by-design), on the command line and in the `explanation` of the document's `fcf_yield`. A growth rate that has no value in a run that has a result is explained in the same way.
- **What it needs.** The yield needs four items: a share count from the annual report (or its cover page), a split-adjusted closing price, the splits since the count was taken, and a check of the cover of the annual report that the ticker is a share of the company. Without an as-of date the price is the current quote; with one it is the closing price on the last trading day on or before that date.
- **When it is unavailable.** The application leaves the yield out, and a warning, `FCF yield is unavailable:`, gives the reason. Examples of a reason are a filer of a 20-F or 40-F, an [anchor filing](../GLOSSARY.md#anchor-filing) that is stale (the next annual report was overdue at the as-of date and none had been filed), a ticker that is a depositary share, unit or warrant on the cover, a quote and annual figures in different currencies that cannot be converted, and no share count. When a market-data source fails, the warning names the source and the kind of failure (such as `yfinance` and `rate_limited`) and never repeats the source's own message. The run is still a completed run: its status and classification are the same as without the yield. The failure is not recorded as a data source failure of the run.
- **Canadian and US dollars.** A price in Canadian dollars with annual figures in US dollars, or the other way round, is converted into the currency of the annual figures with the Bank of Canada's daily average rate of the day before the price date. See [currency conversion](../GLOSSARY.md#currency-conversion). If no rate was read, or the newest is more than 7 days old, the yield is unavailable and the warning says so.
- **No request when it is not wanted.** For an ETF no market data is requested. When no completed fiscal year could be resolved there is nothing to divide, and none is requested either.

The evidence behind the market capitalization is shown under the calculation notes:

```text
Market capitalization: 1,300.00 USD
  Share count: 200 (year end, dated 2025-01-01; source filed 2025-02-01)
  Share count on the price's basis: 400
  Split adjustments in the price history applied:
    2025-03-03 ×2 (between the share count and the price)
  Price: 3.25 USD (split-adjusted close, 2026-10-28)
  Currencies: filing USD, quote USD
  Listing check: affirmed on 0000000000-25-000001
```

When the price was converted, two more lines follow the currencies, for example:

```text
  Price converted from 140.00 CAD to 100.00 USD at the Bank of Canada's indicative daily average rate of 1.4000 Canadian dollars per US dollar, dated 2026-10-27.
  Source: Bank of Canada. The rate is indicative and the converted price is changed from the original.
```

The market capitalization is then in the currency of the annual figures. The share count line names its basis (`year end` or `cover page`), the date of the count and the date the filing it came from was filed. A linked Canadian ticker is checked under its US ticker, and the line says so: `affirmed on <accession> as WCN, the linked US listing`. A ticker renamed since the annual report is shown with both reports: `affirmed; FB on 10-K <accession>, renamed META on 10-K <accession>`.

### Limits of the yield

- With a date-only as-of boundary, the price includes that day's close, and a session is read by its exchange-local date, as Momentum reads its prices.
- The share count is the count at the fiscal year-end, so buybacks and issuance between the year-end and the price date are not reflected.
- A filing restates its counts for a split effective before it is issued. A split announced before the filing but effective just after it is assumed not to be reflected in the filing.
- The data source's split history reports splits and other adjustments alike. Two kinds of adjustment between the filing and the price make the yield unavailable: an adjustment for a spin-off (Honeywell's appear as ×1.061 and ×0.9535), and a stock dividend outside the recognized split ratios (Commerce Bancshares' ×1.05). The warning gives the date and ratio of the event. The application does not guess the share count. The same adjustment after the price date, which the data source applied to the historical close, is undone and does not make it unavailable. Ordinary splits such as 2-for-1, 3-for-1, 10-for-1 and 3-for-2, and reverse splits, are applied.
- A filer of a 20-F or 40-F (a foreign private issuer) is unavailable, because its US listing may be a depositary receipt at a ratio the structured data cannot show. A listing that is not a share of the company on the annual report's cover (a depositary share, unit, warrant or preferred security) is unavailable.
- The yield uses an annual numerator and a market denominator, so it is context, not a valuation.

### On the command line
<!-- help:exclude -->

The concise view has a `FCF yield:` line only when the yield is a number. When the yield is unavailable, the exit code is the same as without the yield, and the application makes no check of the data source.

`--details` adds the evidence behind the market capitalization under the calculation notes. `--diagnostics` shows the same lines, and `--json` carries the whole `market_capitalization` part, with every field above and the provenance of the share count.

## Historical period

The automatic policy tries these spans in order:

| Elapsed years | Required annual observations |
|---:|---:|
| 5 | 6 |
| 4 | 5 |
| 3 | 4 |

For example, FY2020 through FY2025 contains six observations and five elapsed annual intervals. The observations must be compatible and contiguous. If the automatic policy falls back to a shorter span, the result discloses that fallback.

An exact span can be requested instead.

An explicit span is strict. If the required history is unavailable, the strategy returns `INDETERMINATE` rather than silently choosing a shorter span.

### Years reported only before a restatement

A company restates earlier years when something such as a stock split changes the per-share figures. The filings that restate them usually cover only the latest three years, so older years can remain on the earlier basis. Diluted EPS and the weighted-average diluted shares of those older years are not comparable with the restated years, and they are not converted.

It uses the newest run of years that share one basis and leaves the older years out. The result names each year that it leaves out, the figure, and the reason. The JSON output has this in its `left_out_years` list. The text output has a warning such as "Diluted EPS for FY2020–FY2021 was reported only before a later filing restated other years (for example after a stock split); those years are left out." The reason code is `earlier_basis`. When nothing is left out the list is empty.

A year is also left out when the filings that report it, filed together, give different values. The reason code is `ambiguous_fact`, the warning says that year has different values in filings filed together, and every year older than it is left out with it. If that is the newest year, the result is `INDETERMINATE` with `ambiguous_fact`.

Leaving years out can shorten the history. The automatic policy then uses the longest span that remains and discloses the fallback. An explicit span that needs the years left out is `INDETERMINATE` with the reason `earlier_basis`, and its reason names those years and the years the span needs.

With the FCF-per-share basis, the span is chosen from the years that have a per-share value, so years whose diluted shares were left out do not stop a shorter span from being used.

### On the command line
<!-- help:exclude -->

Request an exact span with `--growth-years`:

```bash
ian fcf-growth MSFT --growth-years 5
```

## Classification

The screen returns:

- `PASS` when the selected FCF CAGR and diluted-EPS CAGR are both meaningful and greater than zero, subject to any selected forward hard gate;
- `FAIL` when the required historical metrics are meaningful and at least one is zero or negative; or
- `INDETERMINATE` when required evidence is missing, incompatible, non-contiguous, or mathematically nonmeaningful.

An `INDETERMINATE` result is not a failed financial screen. It means the software cannot make the requested classification from the admissible evidence. Software execution status is recorded separately from the financial classification.

The presentation of a result does not recalculate or reclassify it. Identity metadata, such as an instrument name, is descriptive and cannot change the screen classification or execution status.

## Classification basis

Total-company FCF is the default classification basis. FCF per diluted share can be made controlling instead.

Changing the basis can change the screen when share issuance or repurchases cause total and per-share FCF growth to differ. The result always identifies the selected basis and still reports both FCF CAGRs.

### On the command line
<!-- help:exclude -->

Use total-company FCF, the default:

```bash
ian fcf-growth MSFT --classification-basis total-fcf
```

Or make FCF per diluted share controlling:

```bash
ian fcf-growth MSFT --classification-basis fcf-per-share
```

## Forward EPS policy

The typed strategy supports analyst-consensus diluted EPS evidence for FY1 and FY2 when compatible evidence is available:

| Policy | Effect |
|---|---|
| `display_only` | Show available forward evidence without changing the historical conclusion. This is the default. |
| `confirmation` | Report whether both forward intervals confirm positive growth without changing the historical conclusion. |
| `hard_gate` | Require both forward intervals to be available and positive for `PASS`; missing required evidence yields `INDETERMINATE`. |

Forward estimates are optional evidence from a data source, not predictions generated by this application. SEC EDGAR data supplies historical company facts but may not include forward analyst consensus. In that case, `display_only` leaves the historical conclusion unchanged, while `hard_gate` produces `INDETERMINATE` as designed.

### On the command line
<!-- help:exclude -->

`--forward-policy` selects the policy, with the values `display-only`, `confirmation` and `hard-gate`:

```bash
ian fcf-growth MSFT --forward-policy hard-gate
```

## Point-in-time analysis

An as-of date is an information boundary. A fiscal year is not eligible merely because it ended before that date; its supporting filing must also have been available by the boundary. This prevents later-published facts from leaking into a historical analysis. A ticker names the registrant that it maps to today. With an as-of date, every input is the evidence of that registrant as filed or priced at the boundary. The boundary limits the information used, and it does not limit which company the analysis studies.

### On the command line
<!-- help:exclude -->

`--as-of` sets the boundary:

```bash
ian fcf-growth MSFT --as-of 2025-12-31
```

## Presentation modes
<!-- help:exclude -->

- The default view shows the classification, basis, period, principal metrics, source summary, warnings, and limitation.
- `--details` adds a compact annual input table, calculation formulas, share counts, the [market capitalization evidence](#fcf-yield) behind the FCF yield, and optional-metric reasons, using readable monetary magnitudes.
- `--diagnostics` retains full annual fields from the data source, dates, notes, recursive lineage, attempts at each data source, candidate selection/rejection, cache behavior, and execution trace information.
- `--json` returns the complete versioned typed result for software integration.

The presentation modes render the same result. They do not recalculate or reclassify it. `--details`, `--diagnostics`, and `--json` are mutually exclusive.

When evidence from a supported data source supplies an instrument name, the heading shows `Instrument Name (TICKER)`; otherwise it uses the ticker alone. JSON includes an explicit nullable security-identity snapshot. Identity metadata is descriptive and cannot change the screen classification or execution status.

## Data sources and provenance

The analysis takes annual financial facts from SEC EDGAR. Required evidence includes:

- net cash provided by operating activities, or that of continuing operations for a year with no total (the result then states a limitation that names the year);
- capital expenditures, normalized to a positive expenditure amount: purchases of property and equipment or, for a filer that reports only the broader purchases of productive assets or of other productive assets, that concept (the result then states a limitation, because a broader concept includes intangible assets);
- diluted EPS; and
- weighted-average diluted shares.

Eligible annual forms are `10-K`, `10-K/A`, `20-F`, `20-F/A`, `40-F`, and
`40-F/A` for the reviewed duration fields. [US GAAP](../GLOSSARY.md#us-gaap) uses the existing exact
concept mappings. [IFRS](../GLOSSARY.md#ifrs) support is deliberately limited to exact diluted EPS,
diluted weighted-average shares, operating cash flow, and physical-PP&E CapEx
concepts. Broader combined investing concepts, custom extensions, fuzzy
matches, negative-to-positive CapEx normalization, and missing-value
substitution remain unsupported.

Issuer-level operating cash flow, CapEx, and derived FCF can remain valid even
when per-share or quote-unit evidence is unavailable. ADR/ADS conversion and
currency conversion of annual figures are not performed. Only the price of the
FCF yield is converted, between Canadian and US dollars.

A three-letter ISO 4217 reporting currency can be required, and annual facts must then be compatible with it.

The calculation does not accept a data source's precomputed “free cash flow” solely because its label matches. It derives FCF from the resolved components and retains their source fields, period dates, publication/availability dates, retrieval times, units, currency, and derivation lineage.

The analysis rejects incompatible facts instead of combining values with mismatched fiscal periods, units, currency, or measurement bases. Amendments and restatements are handled by deterministic selection rules.

## Why another calculator may disagree

Differences can arise when another source:

- defines capital expenditures or FCF differently;
- uses trailing-twelve-month rather than completed annual values;
- mixes basic and diluted EPS or uses ending shares rather than weighted-average diluted shares;
- smooths or normalizes annual values;
- selects different filings, restatements, fiscal periods, or publication cutoffs;
- calculates growth across a different number of elapsed years; or
- reports growth from zero, negative, or sign-changing endpoints using a different convention.

This application preserves the reported annual history and does not use absolute values to manufacture a CAGR from nonpositive endpoints.

## Interpretation and limitations

Positive FCF and diluted-EPS growth can be evidence of strengthening cash-generation economics, but this strategy does not establish:

- a durable competitive moat, scarcity, market opportunity, or management quality;
- relative leadership versus peers;
- fair value, discounted cash flow, terminal value, or cost of capital;
- a minimum acceptable FCF yield;
- future growth; or
- an investment recommendation.

FCF yield may appear as optional context when market capitalization at the boundary is available, but it never changes classification in the current method version.

## Watchlist options
<!-- help:exclude -->

`watchlist add-selection fcf-growth` accepts `--growth-years`, `--forward-policy`, `--classification-basis`, `--currency`, `--as-of` and `--no-cache`. It always uses SEC EDGAR data, matching the direct `fcf-growth` command. See [Local Research Workspace](../WORKSPACE.md#strategies-and-their-watchlist-options) for the command that takes them.

## Design decisions

These are the choices that can change a pass, a fail or a growth rate or whether you get one. The choices that other strategies share are under [shared design decisions](../FINANCE_MATH.md#shared-design-decisions).

### Free cash flow is the cash from operations less capital expenditures

Capital expenditures are what a company spends on buildings, equipment and similar assets.

- **Why:** This is the usual calculation, and both figures are in every cash flow statement.
- **Rejected:** a free cash flow figure that a company or a data service calculates in its own way, or refusing a company because it uses another name for one of the two figures.
- **Limit:** A few companies report a slightly different figure, such as spending that includes software, or cash from continuing operations only. The result then says so.
- **Source:** [SEC staff, "Non-GAAP Financial Measures"](https://www.sec.gov/corpfin/non-gaap-financial-measures), question 102.07: free cash flow "is typically calculated as cash flows from operating activities" less capital expenditures, and it "does not have a uniform definition."

### A pass needs growth in both free cash flow and earnings

Any growth above zero is enough.

- **Why:** Earnings that grow without cash, or cash that grows without earnings, can be a warning sign.
- **Rejected:** requiring a fixed growth rate, such as 10%.
- **Source:** No published source. This is a project choice.

### The free cash flow of the whole company decides

The growth per share is shown too, and you can let it decide instead.

- **Why:** It measures the business itself. Buying back shares does not change it.
- **Rejected:** letting the figure per share decide by default.
- **Source:** No published source. This is a project choice. For comparison, [SEC staff, "Non-GAAP Financial Measures"](https://www.sec.gov/corpfin/non-gaap-financial-measures), question 102.07, does not allow companies to present free cash flow per share in their filings.

### Growth is measured over five years, or over four or three when the history is shorter

When you ask for an exact number of years, no other number is used.

- **Why:** A longer period depends less on one unusual year. Three years is the shortest period that still shows a direction.
- **Rejected:** one-year growth, or a history with missing years.
- **Source:** No published source. This is a project choice.

### There is no growth rate from or to zero or a loss

The result is then called indeterminate, which is not a fail.

- **Why:** A yearly growth rate from a negative number has no meaning.
- **Rejected:** a special formula for negative numbers.
- **Source:** [BetterInvesting](https://betterinvesting.org/help-center/browse-topics/online-tools/ssg-negative-earnings) calls growth from a negative starting point to a positive value "mathematically impossible."

### The free cash flow yield is for information only

- **Why:** It depends on today's share price, and this strategy is about the growth of the business.
- **Rejected:** requiring a minimum yield for a pass.
- **Source:** No published source. This is a project choice.

### Analysts' forecasts do not change the result by default

You can choose to require them.

- **Why:** A forecast is an opinion, and the rest of the strategy uses reported figures only.
- **Rejected:** always including forecasts.
- **Source:** No published source. This is a project choice.

## Related documentation
<!-- help:exclude -->

- [Usage Guide](../USAGE.md)
- [Financial Math & Data Conventions](../FINANCE_MATH.md#free-cash-flow--earnings-growth-strategy)
- [Glossary](../GLOSSARY.md#fcf-growth-strategy)
