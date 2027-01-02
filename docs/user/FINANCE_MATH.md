# Financial Math & Data Conventions

This document defines the deterministic financial formulas and data conventions used by the analysis strategies that this application currently implements.

It is not a catalogue of every financial indicator this application may someday support. Strategy-specific usage and interpretation live in each strategy's guide.

## Shared data conventions

### Data sources are capabilities, not interchangeable labels

This application uses different sources for different kinds of information:

- **SEC EDGAR** — completed annual company financial facts, for every strategy that reads company statements. Reviewed [US GAAP](GLOSSARY.md#us-gaap) duration concepts accept `10-K`/`20-F`/`40-F` annual forms. An [IFRS](GLOSSARY.md#ifrs) figure is read only where its concept is reviewed; any other is unavailable with `unsupported_mapping`. An IFRS filer's book value per share is supported only when the filing [states its share capital by class](#book-value-per-common-share), or has one share class and states its par value.
- **Yahoo Finance data via [`yfinance`](https://ranaroussi.github.io/yfinance/)** — historical market prices and current quotes. `yfinance` is an independent open-source library and is not affiliated with, endorsed by, or vetted by Yahoo.
- **Bank of Canada** — the daily average rate that converts between Canadian and US dollars.
- **AAA corporate-bond yield** — currently supplied explicitly by the user for Graham Growth Value; no automatic live series is integrated.

A source is used only for financial values whose meaning and time behavior are understood well enough for the selected calculation.

### Historical series and current quotes are different

A historical price series is an ordered set of observations used for time-series calculations. A current quote is a point-in-time market price used for comparison.

A data source that supplies a current quote does not automatically provide a historically valid quote for an earlier `as_of` date.

### Prices without an analysis

A price lookup gives the price of one or more tickers without running an analysis. Its current price is the current quote above. Its price as of a date is the split-adjusted close of the last [finished session](#finished-closes) on or before that date, the same price that market capitalization uses for an `as_of` date. A session is read by its exchange-local date and compared with the requested date. The history it is read from starts 14 days before the date, so a ticker with no session in those days has no price as of the date, and a close from long before is never shown as the price on it. The price is in the listing's own quote currency and is not converted. When the market had no session on the date, the price's date is the earlier session and the item says so.

### Finished closes

A daily price history can hold a row for a session that has not ended. During market hours, the data source writes the latest trade in that row. So, for an `as_of` date, a row dated on or after the UTC day on which the data source gave the history is never read as a close. The price lookup, market capitalization and Momentum all follow this rule.

- The UTC day is the day of the history's retrieval, not the day of the run. A stored history keeps the time at which the data source first gave it.
- For an `as_of` date of today, the result uses the last finished session, normally yesterday's. The date of the session that was used is in the result.
- The rule is conservative. A session that ended before midnight UTC, such as a session in Toronto or New York, waits for the next UTC day. A run after midnight UTC for the same date reads that day's close.
- A run without an `as_of` date does not use this rule. Momentum then keeps the last row, and market capitalization uses the current quote.

A close is set when its session ends, so an `as_of` timestamp inside a session must not read that session's close. The application does not know when an exchange closes. It uses the end of the UTC day instead, because every supported exchange closes before midnight UTC. So, for an `as_of` timestamp, a row dated D counts only when the timestamp is at or after the end of UTC day D. Market capitalization and Momentum follow this rule.

- An `as_of` date is the end of its UTC day, so a date includes that day's close.
- An `as_of` timestamp inside a UTC day uses the last row before that day. For example, `2026-12-22T15:00-05:00` uses the close of 21 December.
- The rule is conservative. A timestamp after the close but before midnight UTC, such as 17:00 in New York, also uses the close of the day before.

### Resolution and provenance

Where a strategy resolves financial facts, each required value follows the documented precedence:

```text
explicit override → valid cache → configured data source → unavailable
```

Resolved financial values retain enough [provenance](GLOSSARY.md#provenance) to explain their source, measurement basis, relevant dates, and derivation.

### as_of and publication timing

A requested [`as_of`](GLOSSARY.md#as-of-date) date is a hard information boundary.

A company's fiscal year may end on December 31 while the corresponding filing is not published until weeks or months later. A historical analysis dated January 15 must not use a filing that did not become public until February.

This distinction helps prevent [look-ahead bias](GLOSSARY.md#look-ahead-bias).

### An annual report that SEC's structured data lacks

SEC publishes the figures of most filings as structured data, called Company Facts. Some annual reports are missing
from it for months, mostly reports of companies that use IFRS (international accounting standards). The report itself
carries the same figures in an XBRL data file. When Company Facts holds no figures of the newest fiscal year, the
application reads that file:

- It takes only figures stated for the company as a whole, under the `us-gaap` or `ifrs-full` concepts. These are the
  figures that Company Facts holds.
- Every strategy then reads them under its usual rules. Older years come from Company Facts.
- A result that uses them has this warning: `Some figures were read from the company's annual report, because SEC's
  structured data does not have it yet.`
- The application does not use the file when it is missing, is larger than 96 MB, is not the only data file of the
  filing, names another company or period, or states no total assets. A figure that the file states twice with
  different values is left out. The result then says that the newest annual report is not yet in SEC's structured
  data. It does not use an earlier year in its place.
- The database keeps the figures read from a filing, so one read serves later runs.

### Filings that state two currencies

A company that reports in its own currency may also state the latest year in US dollars, at one exchange rate (a
convenience translation). In one filing, the application takes the currency stated for more periods as the reporting
currency. It leaves out an amount in another currency where the filing states the same amount in the reporting currency.
When two currencies cover the same number of periods, nothing is left out, and the two values are refused as different
values. Results stay in the reporting currency.

Per-share figures of a company that files form 20-F have this warning: `Figures are per ordinary share. The listed
share may stand for more than one.` Such a company often lists depositary shares, and the application has not checked
how many ordinary shares one stands for.

### A company that moved to a new holding company

A company can move its shares to a new holding company. Exxon Mobil did this on July 1, 2026. SEC's ticker list then
names the new company, which has no annual report of its own for up to a year. The application uses the earlier
company's annual report only when all of these hold:

- The new company has filed no annual report.
- One quarterly report is filed under both companies.
- A quarterly report of the new company alone states the same stockholders' equity and the same number of common shares
  as the earlier company's last annual report, for the date of that report. The business is then the same, and each old
  share became one new share.

Every strategy then reads the earlier company's reports under its usual rules. The result names both companies and says
why the earlier report was used. When one of the conditions fails, the result says that the company has filed no annual
report. A [CIK that you set yourself](GLOSSARY.md#cik) for the ticker is read as you set it.

After the new company files its first annual report, only its own filings are read. A strategy that needs more years than
those filings state then has fewer years to work with.

### Missing data

Unknown or unavailable financial data does not silently become zero.

A calculation may instead report that:

- required data is unavailable;
- supplied data is invalid; or
- the method is not applicable to otherwise valid facts.

A data source can answer and have nothing for a required input. This makes the input unavailable. It is not an error of the data source. An unknown ticker is the common case. The run is `input_unavailable` with the reason code `provider_no_data`, and its reason names the data source. Momentum reads `Yahoo Finance returned no price history for ZZZZQ.` A strategy that reads SEC EDGAR reads one of two messages. For a ticker that the list does not hold, it reads `SEC EDGAR's ticker list does not include ZZZZQ, so the company's financial statements could not be read from SEC filings. SEC EDGAR lists companies under their US ticker symbols only.` (the message names the input that needed the company identifier, or the company's financial statements when that input is the annual reports themselves). For a listed company that SEC has no data for, it reads `SEC EDGAR returned no <input> for ZZZZQ.` If a data source did not answer, limited requests or answered in a form that this application does not read, the run is a `provider_error` instead. A run with both kinds among its failed required inputs is also a `provider_error`.

## Momentum Strategy

Momentum currently implements a deterministic simple-moving-average/crossover calculation.

### Inputs

The strategy uses:

- a short moving-average window;
- a long moving-average window; and
- an RSI lookback period; and
- historical closing prices.

The short window must be smaller than the long window.

### Simple moving average

For a window of `n` observations:

```text
SMA_t(n) = mean(P[t-n+1 : t])
```

The current implementation calculates:

```text
short_sma = rolling_mean(Close, short_window)
long_sma  = rolling_mean(Close, long_window)
signal    = 1 if short_sma > long_sma else 0
crossover = signal[t] - signal[t-1]
```

A crossover requires valid short and long SMAs at both `t` and `t-1`. At the first valid long-SMA observation, the current trend can be classified while crossover remains unavailable. Zero means no transition between two valid states.

By default, RSI uses Wilder's smoothed averages of gains and losses, and every price in the history counts:

```text
average[n] = mean of the first n gains (or losses)
average[t] = (average[t-1] × (n - 1) + gain[t] (or loss[t])) / n      for each later change
RSI        = 100 - 100 / (1 + average_gain / average_loss)
```

With [Cutler's method](GLOSSARY.md#rsi-cutler), only the last `n` changes count, and the formula of the RSI is the same:

```text
average[t] = mean of the last n gains (or losses)
```

A history that only rises produces 100, one that only falls produces 0, and an entirely flat one produces 50. For Cutler's method, this applies to the last `n` changes. A period of `n` requires at least `n+1` prices. Invalid observations are rejected in both fetched and preloaded frames; they are not dropped or filled.

Interpretation:

- `signal == 1` → short SMA above long SMA → bullish price-momentum state;
- otherwise → bearish state under the configured rule;
- positive crossover → transition into the bullish relationship;
- negative crossover → transition out of the bullish relationship;
- insufficient history → unavailable moving averages / unknown state rather than invented zeroes.

Machine-readable JSON uses `null` for unavailable numeric outputs rather than non-standard `NaN`.

Historical observations are truncated to `bar_timestamp <= as_of` before any metric is calculated. With an `as_of` date, a bar dated on or after the day on which the data source gave the history is also left out (see [finished closes](#finished-closes)). The short SMA, long SMA, and RSI use typed metric results: insufficient history produces `status = unavailable`, `reason_code = insufficient_history`, and no numeric value. The short window, the long window and the RSI period are each configurable.

See the [Momentum Strategy Guide](strategies/MOMENTUM.md).

## Graham Number Strategy

```text
maximum indicated price = sqrt(22.5 × EPS × BVPS)
```

The factor `22.5` combines the conventional limits:

```text
maximum P/E = 15
maximum P/B = 1.5
15 × 1.5 = 22.5
```

Because:

```text
P/E × P/B = price² / (EPS × BVPS)
```

solving the combined limit for price produces the square-root formula.

The output is a **maximum indicated price / screening ceiling** based on earnings and book value. It is not a complete defensive-investor qualification and is not presented as an unquestionable intrinsic value.

### Earnings convention

The standard Graham Number basis is a three-year average of completed fiscal-year diluted EPS:

```text
three-year-average EPS =
    (fiscal EPS 1 + fiscal EPS 2 + fiscal EPS 3) / 3
```

The three observations must be compatible in financial meaning/share basis and must have been available by the requested historical boundary.

Compatibility requires the same reported concept, diluted/basic basis, currency, units, and fiscal basis across distinct fiscal years. Share-class and split-treatment evidence reported by the data source must agree. Ambiguous restatements or compatibility gaps make the series unavailable rather than triggering a guessed normalization.

The Graham Number has no other EPS basis: it always uses the three-year average, and a trailing-twelve-month EPS is not offered.

### Book value per common share

```text
BVPS = (common shareholders' equity - goodwill and other intangible assets) / period-end common shares outstanding

common shareholders' equity = stockholders' equity - preferred equity
```

This is tangible book value per share, because Benjamin Graham did not count intangible assets in book value. Only the Graham Number uses it.

A BVPS reported by a data source is usable only when its definition is understood. The SEC EDGAR calculation derives fiscal-year-end BVPS from compatible accounting evidence when a safe direct value is unavailable.

#### Companies without preferred shares

A missing preferred share count is never assumed to be zero. The SEC EDGAR calculation accepts zero preferred shares only on evidence from the newest annual report. A count from an older report is never used. Each of these is evidence:

- **A stated zero.** The report states zero preferred shares outstanding or issued, or a preferred stock amount of zero, at the fiscal year-end. No other line may state preferred shares, an amount for them, or preferred dividends for the year.
- **Equity lines that add up.** The equity lines at the fiscal year-end add up exactly to total stockholders' equity. The lines are common stock (with additional paid-in capital, stated together or as two lines), retained earnings and accumulated other comprehensive income, less treasury stock. The sum is exact, with no tolerance. It is not used when a line is missing or would be counted twice, or when the filing states any preferred stock concept. Noncontrolling interest is not a line, because total stockholders' equity excludes it.
- **Authorized shares only.** The filing states only how many preferred shares are authorized, or their par value.
- **Issued and treasury common shares.** The filing states no preferred stock concept, and gives both the issued and the treasury common shares.
- **No figure at all.** The filing's own data file gives no figure above zero about preferred shares for the year or its end: no share, no amount and no dividend, for any share class or part of the company. The number of authorized shares and the par value do not count as such a figure.

Company Facts leaves out what a filing states for each share class. Except when the equity lines add up, the calculation therefore also reads the filing's own data file, and it refuses zero when that file shows preferred shares of the company. A line of zero, such as a repurchase of nothing, does not point to preferred shares. The evidence names the rule that was used. This applies to filings tagged in US GAAP only.

#### Companies with preferred shares

Stockholders' equity includes preferred shares, so the SEC EDGAR calculation subtracts them. The preferred equity amount comes from the same annual report as stockholders' equity, for the same date and in the same currency. A filing can state two amounts:

- the liquidation preference, which is what preferred shareholders are owed if the company closes; and
- the balance sheet amount.

The balance sheet amount that includes additional paid-in capital is accepted as stated. The plain preferred stock amount can be the par value only, so it is accepted only when both of these hold: the equity lines, with preferred stock as one of them, add up exactly to total stockholders' equity; and the additional paid-in capital line is for common shares only.

Many companies state these amounts only for each class or series of preferred shares, and Company Facts leaves such amounts out. When Company Facts gives no amount that can be used, and it does not show that the company has no preferred shares, the calculation reads the filing's own data file (its XBRL instance). These rules apply to it:

- The amounts of all classes are added. An amount that covers a kind of preferred stock, beside the amounts of its series, must equal their total.
- Only the company's own shares count. An amount for a subsidiary, a pension plan or another part of the company is left out.
- The liquidation preference must cover every class that has shares. It must not be smaller than a balance sheet amount that is not accepted.
- The plain preferred stock amount of a class is also accepted when it is more than the par value of the shares of that class, by more than the rounding of the filing. It then includes paid-in capital. The shares are those outstanding, or else those issued, or else those authorized.
- A report can state the liquidation preference of one share and no total. The price is then multiplied by the shares outstanding of each series, and the results are added. Every series that has shares must state its price, in the currency of the report.
- The plain preferred stock amount is also accepted when the report says that the preferred shares have no par value, because the line then holds what investors paid. The report must also state a redemption price or a liquidation preference per share. The amount must be at least 90 percent of the lowest such price times the shares. The 90 percent leaves room for the costs of issuing the shares, and it rules out a token amount.

The calculation subtracts the larger of the liquidation preference and the accepted balance sheet amount, or the one that is available. The result names the amount that was used. When the filing shows preferred shares and neither amount is available, or the filing states two different values for one amount, there is no book value and the result says that the preferred amount could not be established.

Unpaid cumulative preferred dividends are added to the preferred equity amount, so they are subtracted too. They come from the same annual report, for the same date. Only an amount for the company as a whole is found. When a report states the unpaid dividends of each series of preferred shares and no total, they are not subtracted, and common shareholders' equity is lower than the figure shown. A stated liquidation preference can already include unpaid dividends. They are then subtracted twice, and the book value is lower than it should be.

This applies to filings tagged in US GAAP. IFRS filers have their own rule, described below.

#### Companies with several classes of common stock

Some companies state a share count only for each class of common stock, such as Class A and Class B. Company Facts leaves such counts out, so the calculation reads them from the filing's own data file and adds them up. It does this only when all of these hold:

- The company states one diluted earnings per share for the whole company. Each share then has the same claim on the earnings, whatever its class.
- The ticker is the company's only common share that is traded, by the rule of [per-share figures of a company with several tickers](#per-share-figures-of-a-company-with-several-tickers).
- Two or more classes each have one count for that date, and the filing states no count for the whole company.

A count named only "common stock" is the company's whole when it equals the sum of the other classes, and a class of its own otherwise. The evidence lists the count of each class. Market capitalization values all the classes at the price of the traded one.

#### A filing with no share count at the year-end

When the annual report states no share count at the fiscal year-end, in any of the ways above, book value per share uses the count on the cover page of the same report. Its date must be on or after the fiscal year-end, by at most 185 days. The result gives the count's date. Shares bought back or issued between the two dates make the book value per share slightly different from its value at the year-end.

#### Goodwill and other intangible assets

The amount comes from the same annual report as stockholders' equity, for the same date and in the same currency. A filing can state the same assets more than once, so each asset is counted once:

- Goodwill plus a complete amount of the other intangible assets is used when the filing states both. A complete amount is the total of the other intangible assets, or the assets that are amortized plus those that are not. When both are stated, the larger one is used.
- Otherwise the line that includes goodwill is used, unless the separate amounts add up to more.
- When there is no such line, the amounts that the filing does state are used.

When the filing states none of these amounts, nothing is subtracted, and the evidence says that the zero is inferred. US accounting rules give goodwill a balance sheet line of its own, and the SEC requires each class of intangible assets above five percent of total assets to be stated. An asset that a company reports only under a name of its own is not recognized, and is not subtracted.

When the filing states two different values for one amount, or a negative one, there is no book value and the result says that the amount could not be established. Related deferred taxes are not added back. The part of goodwill that belongs to other owners of a subsidiary is not separated. Software that a company reports as equipment, and mortgage servicing rights with a line of their own, are not subtracted.

An IFRS filing is read the same way, from its lines for goodwill, for other intangible assets, and for both together.

#### Equity lines that a filing does not tag

A US GAAP filing can tag only one of two equity lines: stockholders' equity, which excludes the noncontrolling interest, or total equity, which includes it. The SEC EDGAR calculation derives the missing line only where the filing's own figures support it:

```text
total equity          = stockholders' equity + noncontrolling interest (0 where none is tagged)
  accepted only when    total liabilities + temporary equity + total equity = total liabilities and equity

stockholders' equity  = total equity - noncontrolling interest (where it is tagged, a zero included)
                      = total equity                          (where nothing points to outside owners)
```

A filing can also tag no total of its liabilities, and then nothing can prove the sum. In that case, and only when nothing in the filing points to outside owners that the noncontrolling interest does not cover:

```text
total equity          = stockholders' equity + noncontrolling interest (0 where none is tagged)
total liabilities     = total liabilities and equity - total equity
```

A filing points to outside owners when it tags an amount other than zero, at that date or for the year, for a noncontrolling interest, a minority interest, a redeemable interest or temporary equity. The missing line is then `unavailable`.

Every figure comes from one filing, for one date, in one currency. Where a sum is the proof, it is exact, with no tolerance. A tagged line always wins over a derived one. A derived figure lists the figures it comes from. Nothing is derived for IFRS filings, because their lines are often rounded. Stockholders' equity can include preferred stock, so the rules for preferred stock above still apply.

An IFRS filer's book value per share is the ordinary shareholders' equity per ordinary share, read from the XBRL instance of its anchor annual filing, because Company Facts does not keep the share class of an amount. All of these must hold, with exact equality and no tolerance, or the book value is `unavailable` with `unsupported_mapping`:

- Total equity, and the equity components stated by name (retained earnings, reserves, contributed surplus, non-controlling interests), are stated in one currency at the balance-sheet date.
- Share capital is stated by class, issued capital less treasury shares for each class, or the outstanding capital where the filing states it, and the ordinary class is one of them.
- All share capital is total equity less the components. The calculation subtracts the capital of the ordinary class from it. What is left is the preference shares and other equity instruments. This remainder is zero or equals the capital of exactly one stated class. A combined class, or a class that already contains its series such as limited recourse capital notes, is therefore never counted twice.
- The ordinary share count is the one stated for the ordinary class at the balance-sheet date; an undimensioned count and the cover-page count are never used.

Book value per share is then (total equity less non-controlling interests, less the preference share capital and other equity instruments, less goodwill and other intangible assets) divided by the ordinary shares outstanding. A class that is not stated is never taken as zero: a filing that does not state its capital by class gives no value, except for a company with one share class as described below. Before intangible assets are subtracted, Toronto-Dominion Bank at 2025-10-31 has (127,827 - 11,621) million CAD over 1,689.496 million shares, 68.78 CAD; Royal Bank of Canada has (139,092 - 11,675) million CAD over 1,400.114 million shares, 91.00 CAD.

A company with one share class, such as TSMC, states its share capital without a class. All of these must then hold:

- The filing names no share class other than ordinary shares and depositary shares, and states no preferred shares.
- The stated share capital equals the share capital in the equity components.
- The company holds no treasury shares.
- The shares outstanding equal the shares issued and paid.
- The share capital equals the par value times the shares, within the rounding that the filing states. This shows that
  no second class is part of the share capital.

Book value per share is then total equity less non-controlling interests, goodwill and other intangible assets, divided
by the ordinary shares outstanding. It is per ordinary share. A filing without a par value, such as Nutrien's, gives no
value.

### Fiscal year of the inputs

Both inputs are taken at the fiscal year-end *t* of the [anchor filing](#the-anchor-filing). The newest of the three EPS years and the balance sheet behind BVPS must each end on *t*, exactly. There is no tolerance. An input whose newest year ends on another day is `input_unavailable`, and the method never uses an older year. The three EPS years must be *t*, *t−1* and *t−2*: each period starts the day after the previous one ends, and a missing year makes the input unavailable. A cached input for another fiscal year is set aside and the data source asked once. An overridden input has no year and is exempt, and when both inputs are overridden no filing is read. A stale anchor filing leaves the status unchanged and is reported with a warning.

### Applicability

Positive EPS and BVPS are required for the Graham Number. Non-positive EPS or BVPS means the method is not applicable rather than producing a zero or complex-number valuation.

### Price comparison

See [Reference-value price comparison](#reference-value-price-comparison) — the Graham Number is one such reference value.

See the [Graham Number Strategy Guide](strategies/GRAHAM_NUMBER.md).

## Graham Growth Value Strategy

```text
growth value = EPS
    × (base P/E + growth multiplier × g)
    × baseline AAA yield / current AAA yield
```

Current conventional constants:

```text
base P/E = 8.5
growth multiplier = 2.0
baseline AAA yield = 4.4
```

Where:

- `EPS` is the diluted earnings per share of the latest completed fiscal year, or the three-year average when that is chosen (see [EPS basis](#eps-basis));
- `g` is the expected annual growth over the next seven to ten years in **percentage points** (`6.5` means 6.5%, not `0.065`);
- `baseline AAA yield` is a historical formula constant, also in percentage points; and
- `current AAA yield` is the user-supplied current AAA corporate-bond yield, in percentage points.

This is a forecast-dependent growth-stock estimate. It is not the Graham Number.

### EPS basis

- Graham Number always uses three-year-average diluted EPS; it has no EPS-basis option.
- Graham Growth uses the diluted EPS of the latest completed fiscal year by default, for every data source. The three-year average is an option.

An unsupported basis is rejected rather than silently transformed into a different calculation.

### Per-share figures of a company with several tickers

SEC diluted EPS and weighted-average diluted shares are per common share. The SEC ticker list does not say what security each ticker is. When it lists several tickers for one company, the two figures are used only when the cover of the anchor annual report registers the requested ticker as a share, and registers no other common share class. A title that names common, ordinary or capital stock in a form the application does not recognize counts as another class. A ticker renamed since that report is proved by the registrant's latest annual cover, as for market capitalization. A Canadian-listed ticker is checked under its linked US ticker. Without the proof the figures are `unavailable` with `incompatible_scope`, and the reason says why. A company with one ticker needs no proof.

SEC IFRS support does not include a preferred share count or a preferred-zero inference. Book value per share of a company
whose anchor filing is tagged in IFRS is read from the filing's XBRL instance and only when its amounts reconcile exactly
([Book value per common share](#book-value-per-common-share)); otherwise it is `unavailable` with `unsupported_mapping`
and the preferred share count is not read. Filing
per-share values are compared with quotes only when ordinary-share 1:1 unit
evidence and matching currencies are affirmative. A quote in Canadian or US
dollars is first converted into the currency of the filing
([Quotes in another currency](#quotes-in-another-currency)). ADR/ADS conversion
is not performed.

### Fiscal year of the EPS

EPS is taken at the fiscal year-end *t* of the [anchor filing](#the-anchor-filing). Its newest year must end on *t*, exactly, with no tolerance, and the three-year average needs the years *t*, *t−1* and *t−2*, each starting the day after the previous one ends. EPS for another year is `input_unavailable`; the method never uses an older year. A cached EPS for another fiscal year is set aside and the data source asked once. An overridden EPS has no year and is exempt. A stale anchor filing leaves the status unchanged and is reported with a warning.

### Expected growth

The user supplies expected growth explicitly. The software and AI model do not invent, infer, clip, cap, floor, or silently annualize that forecast.

### AAA yield

No automatic current AAA-yield data source is integrated at present. The user therefore supplies the current AAA corporate-bond yield explicitly.

Both baseline and current yields must be strictly positive.

### Price comparison

See [Reference-value price comparison](#reference-value-price-comparison) — the Graham Growth Value estimate is one such reference value.

See the [Graham Growth Value Strategy Guide](strategies/GRAHAM_GROWTH.md).

## Reference-value price comparison

This section applies to every strategy that compares a calculated reference value against a current market price — the Graham Number and Graham Growth Value today.

A compatible current market price is optional to either formula itself.

Automatic share-unit verification currently covers only current requests and SEC
domestic US GAAP `10-K` evidence. The filing must register one class of ordinary
common stock under the ticker, whether the filing calls it common stock, common
shares or subordinate voting shares. The company can also have classes of common
stock that are not traded. The filing must then state one diluted earnings per
share for the whole company, and no class may state a different one. Each share
then has the same claim on the earnings. A company with two traded classes, such
as Alphabet, gets no comparison.
A Canadian-listed ticker qualifies through its linked listing, when the filing
registers the class under the linked US ticker. It checks original source values and contexts without
replacing the financial inputs or changing the formula. Matching the sole
registered common class to entity-wide common-share inputs supports the 1:1
unit inference; an equity classification alone does not. Missing, contradictory,
or unsupported evidence suppresses only the comparison with an explicit reason.
See the [Graham Number guide](strategies/GRAHAM_NUMBER.md#current-price-comparison) or the
[Graham Growth Value guide](strategies/GRAHAM_GROWTH.md#current-price-comparison) for scope,
timing limitations, and legacy-cache handling.

When both a reference value and current price are available:

```text
margin_of_safety_percent =
    (reference_value - current_price)
    / reference_value
    × 100
```

Interpretation:

- positive → current price is below the selected reference value;
- zero → current price equals the reference value;
- negative → current price exceeds the reference value.

### A stock split after the annual report

Earnings and book value per share count the shares of the day the annual report was filed. A later stock split changes the price and leaves the report as it is. Before the two are compared, the application reads the data source's split history from the filing day to the day of the quote. It uses the same split rule as [market capitalization](#market-capitalization):

- **A stock split:** the quote is multiplied by the split ratio, which puts it on the share basis of the report. After a 10-for-1 split, a quote of 71.00 becomes 710.00. The result shows both prices and the split. The reference value does not change.
- **Any other adjustment, such as a spin-off:** the value is shown without a price relationship, and the result says why. The company that the report describes is then no longer the company that the price is for.
- **A split between two of the reports used, or a split when you entered one of the figures yourself:** there is no price relationship, because the figures can be on different share bases.
- **A split history that cannot be read:** there is no price relationship, and the result says so.

A split is applied before a [currency conversion](#quotes-in-another-currency).

The concise investor report describes this as a **price relationship** (for example, “25.00% below the Graham Number”) rather than requiring a reader to interpret an internal sign convention.

The relationship is to the latest available quote response, whose retrieval age is bounded independently from annual financial-fact age. The default maximum reuse age is 300 seconds, including equality; zero disables quote cache reuse. Missing or future retrieval times cannot establish eligibility. Yahoo retrieval time is not treated as an exchange observation or publication timestamp. User price overrides remain explicitly unverified assumptions.

If a current quote is unavailable, the Graham calculation can still remain valid while the price comparison is omitted.

An invalid explicit quote override is instead a fatal input error. An override may omit currency; a quote from a data source may not. Quotes from a data source without verified currency are classified as unavailable. A known cross-currency quote remains visible, but its price relationship is suppressed.

### Quotes in another currency

A quote in a currency other than the currency of the financial statements is not compared as it stands. When one currency is the Canadian dollar and the other is the US dollar, the application [converts](GLOSSARY.md#currency-conversion) the quote into the currency of the statements with the [Bank of Canada daily average rate](GLOSSARY.md#bank-of-canada-daily-rate), then calculates the price relationship in the same way as for a quote that needs no conversion. The percentage is the same whichever side is converted. Any other pair of currencies is not converted, and the price relationship stays unavailable.

- **Which rate:** the Bank of Canada publishes each day's rate after 16:30 Eastern Time, so a rate is known from the next calendar day. A quote observed on a day uses the newest rate dated strictly before that day, and a requested past date never uses a later rate. A quote with no observation time uses the time it was retrieved.
- **A rate that is too old:** if the newest rate is more than 7 days older than the quote's day, the quote is not converted and the price relationship is unavailable, with that reason.
- **No rate:** if no rate can be read, the quote is not converted and the price relationship is unavailable. The valuation itself is unaffected.
- **What is kept:** the converted quote records the original quote and its currency, the rate, the rate's date, the day it became usable, when it was read, and the source. A converted comparison is labelled as using an indicative daily average, credits the Bank of Canada, and says the quote was changed from the original.

## Mathematical validation

NaN, infinity, and mathematically invalid configuration values are rejected deterministically.

This application does not impose arbitrary financial-domain cutoffs merely because a number “looks unusual.” A non-mathematical bound requires an explicit rationale.

See the [Graham Number Strategy Guide](strategies/GRAHAM_NUMBER.md) and the [Graham Growth Value Strategy Guide](strategies/GRAHAM_GROWTH.md).

## Free Cash Flow & Earnings Growth Strategy

This strategy compares a company with its own completed annual history. It reports total-company free cash flow, free cash flow per diluted share, and diluted EPS growth over one compatible, contiguous span.

### Annual measures

For each eligible completed fiscal year:

```text
free_cash_flow = operating_cash_flow - normalized_capital_expenditures

free_cash_flow_per_diluted_share =
    free_cash_flow / weighted_average_diluted_shares
```

Operating cash flow is net cash provided by operating activities. A few companies state no total for some years, only the cash flow of their continuing operations. For those years that figure is used, and a limitation names the years. Capital expenditures are normalized to a positive expenditure amount before subtraction because data sources may report cash outflows with different sign conventions. The normalization and the data source's original field remain in provenance.

The SEC concept for capital expenditures is property, plant and equipment purchases. Some filers, such as NVIDIA, report only the broader purchases of productive assets, which includes intangible assets such as software. For each company the analysis uses one of the two, never both: the one the filer reports for the longer run of consecutive recent years, and property and equipment when they tie. A few filers, such as Verizon, report neither for the newest year, only purchases of other productive assets. That concept is then used, and it counts as a broader one. When a broader concept is used, the result says so in a limitation, because free cash flow can then be lower than with property and equipment alone.

Weighted-average diluted shares must be positive and compatible with the same completed fiscal year. Ending shares outstanding are not silently substituted. A data source's precomputed “free cash flow” is not accepted merely because its label matches; the strategy derives FCF from its resolved components.

### Historical horizon

The automatic `longest_available` policy prefers 5 elapsed years, then 4, then 3. An `N`-year CAGR requires `N + 1` contiguous annual observations:

| Elapsed years | Annual observations |
|---:|---:|
| 5 | 6 |
| 4 | 5 |
| 3 | 4 |

An explicitly requested horizon is strict and never falls back. Facts must also satisfy the analysis `as_of` boundary: a period ending before the boundary is not eligible if its filing became available afterward.

### Compound annual growth

For positive endpoints separated by `N` elapsed years:

```text
cagr_percent = ((ending_value / beginning_value) ** (1 / N) - 1) * 100
```

The beginning and ending values must be strictly positive, and the annual series must be contiguous. Zero or negative endpoints and sign changes make CAGR nonmeaningful under this policy. The raw history remains available, but the metric is unavailable with a reason; the calculation does not apply absolute values or manufacture “growth from loss.”

Both total-company-FCF CAGR and FCF-per-diluted-share CAGR are returned. Total-company FCF controls classification by default. The explicit `fcf_per_share` policy makes per-share FCF controlling; presentation does not infer or change that choice.

### Classification

The selected policy returns:

- `PASS` when the controlling FCF CAGR and diluted-EPS CAGR are meaningful and greater than zero, and any selected forward hard gate is satisfied;
- `FAIL` when required metrics are meaningful and at least one required growth rate is zero or negative; or
- `INDETERMINATE` when required evidence is missing, incompatible, non-contiguous, or mathematically nonmeaningful.

Classification is separate from software execution status. `INDETERMINATE` is not equivalent to financial failure.

### Optional FCF yield

When [market capitalization at the boundary](#market-capitalization) is available:

```text
fcf_yield_percent =
    latest_completed_fiscal_year_fcf / market_capitalization_at_the_boundary * 100
```

The numerator is annual and the denominator is the market capitalization at the boundary, so both dates remain visible. A yield at a stale anchor filing is `unavailable` with `stale_anchor`, because its market capitalization is. The application computes the yield only when the latest completed fiscal year ends at the anchor filing's fiscal year-end *t*, the date at which it also takes the market capitalization. Otherwise the yield is `unavailable` with `incompatible_period`, and the application never uses an older year. When market capitalization is `unavailable`, the yield is `unavailable` with its reason code, and a market-data failure makes it `unavailable` with `provider_error`. FCF yield is informational only and has no pass threshold in the current method version.

### Optional forward EPS evidence

Compatible analyst-consensus diluted EPS for FY1 and FY2 may provide two implied growth intervals: latest actual to FY1 and FY1 to FY2. Each prior value must be positive for the corresponding growth rate to be meaningful.

The `display_only` and `confirmation` policies do not change the historical classification. Under `hard_gate`, both intervals must be available and positive for `PASS`; missing required forward evidence produces `INDETERMINATE`. SEC EDGAR data may not include analyst consensus, and the software does not generate estimates to fill that gap.

See the [Free Cash Flow & Earnings Growth Strategy Guide](strategies/FCF_GROWTH.md).

## Piotroski F-Score Strategy

This implementation follows the Piotroski nine-test structure but substitutes the net change in split-adjusted shares outstanding for the original equity-issuance signal, because issuance cannot be established reliably from structured filings.

The strategy runs nine pass/fail tests on one company's reported statements at three consecutive fiscal year-ends and counts the tests passed. Year *t* is the fiscal year of the anchor annual filing, the latest at the boundary (see [the anchor filing](#the-anchor-filing)). *t−1* is the day before the start of the completed annual period that ends at *t*. *t−2* is derived the same way from the period that ends at *t−1*. A year-end is never taken from a filing date, and an older year is never scored in place of *t*.

### The nine tests

```text
1  net_income(t) / total_assets(t-1) > 0
2  operating_cash_flow(t) / total_assets(t-1) > 0
3  net_income(t) / total_assets(t-1) > net_income(t-1) / total_assets(t-2)
4  operating_cash_flow(t) > net_income(t)
5  long_term_debt(t) / average(total_assets(t), total_assets(t-1))
       < long_term_debt(t-1) / average(total_assets(t-1), total_assets(t-2)),
   or long_term_debt is zero in both years
6  current_assets(t) / current_liabilities(t) > current_assets(t-1) / current_liabilities(t-1)
7  shares_outstanding(t) <= shares_outstanding(t-1)
8  gross_profit(t) / sales(t) > gross_profit(t-1) / sales(t-1)
9  sales(t) / total_assets(t-1) > sales(t-1) / total_assets(t-2)
```

Comparisons are strict and made on unrounded values with no tolerance: each operand is converted to an exact fraction, so an unchanged ratio earns no point. The two exceptions are test 5's zero-debt case and test 7, where an unchanged share count passes. A reported ratio is the float nearest the exact value.

### Conventions fixed by the method

None of these is a user option.

- **Income** is net income as reported. The paper uses income before extraordinary items; US GAAP removed extraordinary items in 2015, so net income is the modern equivalent. Income from continuing operations is not used, because many filers never report it.
- **Turnover** uses beginning-of-year total assets, following the paper's method text.
- **Long-term debt** is the current portion of long-term debt plus the noncurrent long-term debt, decided by the rules of [Total debt](#total-debt). Short-term borrowings and lease liabilities are excluded except that they count as a debt concept present at the date. Long-term debt is unavailable where the mapping is unsupported, as for every IFRS filer.
- **Zero debt:** a company with no long-term debt in either year passes test 5 whatever its assets, so a missing *t−2* total assets does not make the test unavailable in that case.
- **Dilution** compares the split-adjusted common share counts at *t* and *t−1* instead of the paper's equity-issuance test. Issuance proceeds include option exercises, which would fail nearly every issuer, and issuance evidence is unreliable in structured filings. The test compares the counts only when two conditions hold. First, both counts come from the same filing. This puts them on one split basis, because a filing restates its counts for splits effective before it is issued. Second, both counts come by the same path (reported directly, or issued less treasury shares). A *t−1* count from another filing, or a direct count with a derived one, makes the test unavailable (`ambiguous_fact`). The test has no price and needs no market data. It measures net dilution: a company can issue shares and still pass when buybacks exceed issuance.

### Outcomes and the score

Each test is `pass`, `fail` or `unavailable`, with its ratios, operands and provenance. A test is unavailable in these cases: an operand is missing, the currencies of its monetary operands differ (`incompatible_currency`), its operands mix us-gaap and ifrs-full (`incompatible_scope`), or a denominator is not positive (`nonpositive_denominator`). An unavailable test is never a fail. Total assets, sales and current liabilities must be positive wherever they are a denominator.

| Tests available | Score | Completeness |
|---|---|---|
| 9 | `ok`, the number passed | complete |
| 6 to 8 | `ok`, the number passed, shown as "*x* of *n*" | partial |
| Fewer than 6 | `unavailable` with `insufficient_tests` | none |

A partial score is always shown as "*x* of *n*" with the unavailable tests named. The usual reading of high and low scores applies to complete scores only, and a partial score never enters a ranking. If year *t−1* or *t−2* is unavailable, every operand of that year carries the reason, so the result always holds nine tests.

### Execution status and applicability

The status is one of these:

- `ok` for a complete or partial score.
- `input_unavailable` below six available tests.
- `provider_error` after a data source failure other than an absent answer while the application assembled the inputs. The result then holds the failure and no tests.
- `input_unavailable` with the reason code `provider_no_data`, when the data source answered with nothing for a required input. The result then holds the failure and no tests.
- `not_applicable` for an ETF that the data source confirms as one.

A financial issuer is applicable with a warning, because the gross-margin and current-ratio tests are typically unavailable for it. The industry class is that of the SIC code on the anchor filing, as filed; an unknown class runs and says so.

The result records one taxonomy, us-gaap or ifrs-full, only when every resolved operand states the same one; otherwise it records none.

See the [Piotroski F-Score Strategy Guide](strategies/PIOTROSKI.md).

## Altman Z-Score Strategy

The strategy calculates the Altman Z-Score of one company at the fiscal year-end of its anchor annual filing (see [the anchor filing](#the-anchor-filing)). It follows two published models: the classic Z (Altman, 1968) for manufacturers and Z″ (Altman, Hartzell and Peck, 1995) for other non-financial issuers. The coefficients and cut-offs below are the published ones, checked against Altman's own texts (Altman 2000, Altman 2002 and Altman's 2017 slides). They are named constants of the strategy, not settings. Two points of the sources: the classic Z uses 0.999 for X5, and Altman also prints 1.0 in the decimal form, which he says does not change the scores; the Z″ distress cut-off 1.10 is printed in Altman 2002, while the safe cut-off 2.60 is derived as 5.85 − 3.25 from the cut-offs of the form with the emerging-market constant 3.25. In the classic Z, the market value of equity covers preferred and common shares, as in Altman's paper.

### The ratios

```text
X1 = (current_assets - current_liabilities) / total_assets
X2 = retained_earnings / total_assets
X3 = ebit / total_assets
X4 = (market_capitalization + preferred_equity) / total_liabilities   (classic Z)
X4 = total_equity / total_liabilities                   (Z'')
X5 = sales / total_assets                               (classic Z only)
```

Every balance-sheet value is taken at the anchor filing's fiscal year-end. EBIT is the operating income of that fiscal year, or pretax income plus interest expense where the filing reports no operating income. Sales is the year's revenue. Working capital is current assets less current liabilities, not an invested-capital figure. Total equity includes the noncontrolling interest (`StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest` in us-gaap, `Equity` in ifrs-full). Where a US GAAP filing does not tag it, it is stockholders' equity plus the noncontrolling interest, where one is tagged, and the balance sheet must support it (see [Equity lines that a filing does not tag](#equity-lines-that-a-filing-does-not-tag)). Total liabilities follow the shared rule of the balance sheet: the tagged total, or total assets less total equity where the filing tags none. The market capitalization is the shared one (see [Market capitalization](#market-capitalization)), which covers common shares. `preferred_equity` is the preferred share amount that the annual report states at its fiscal year-end ([companies with preferred shares](#companies-with-preferred-shares)), because a filing gives no market price for preferred shares. It is zero when the filing shows no preferred shares. When the filing shows preferred shares but no amount that can be relied on, X4 counts common shares only and the result has a warning.

### The models

```text
classic Z:  Z  = 1.2 X1 + 1.4 X2 + 3.3 X3 + 0.6 X4 + 0.999 X5
            safe above 2.99, grey 1.81 to 2.99 inclusive, distress below 1.81
Z'':        Z'' = 6.56 X1 + 3.26 X2 + 6.72 X3 + 1.05 X4   (no constant term)
            safe above 2.60, grey 1.10 to 2.60 inclusive, distress below 1.10
```

Each operand is converted to an exact fraction, so a score exactly on a cut-off is in the grey zone and rounding never decides a zone. A reported ratio and score is the float nearest the exact value.

### Model selection

The model follows the industry class of the anchor filing's as-filed SIC code. A manufacturer (SIC 2000 to 3999) gets the classic Z. A financial issuer (SIC 6000 to 6799) is `not_applicable`. Every other issuer, a utility included, gets Z″. An unknown class is `input_unavailable` with the reason `industry_class_unknown`: the strategy has no default model. An ETF is `not_applicable`.

### Outcomes and the score

The score is `ok` only when every ratio of the model is `ok`. A ratio that is not `ok` makes the score `unavailable` with that ratio's reason; the first ratio in the order X1 to X5 decides. No partial score exists.

- Total assets and total liabilities must be positive; otherwise the ratio is unavailable with `nonpositive_denominator`.
- Negative retained earnings, equity, EBIT and working capital are valid.
- The monetary operands of one ratio must share one currency; otherwise the ratio is unavailable with `incompatible_currency`. Market capitalization is in the filing currency: a price in Canadian dollars with statements in US dollars, or the other way round, is converted by the shared market capitalization (see [Market capitalization](#market-capitalization)). A price in any other currency than the statements makes the classic Z unavailable with `incompatible_currency`. The strategy converts no statement values.
- An unavailable market capitalization makes the classic Z unavailable with its reason code. The strategy does not fall back to Z″.

Execution status is `ok` when the score has a zone, `input_unavailable` when it has none, `provider_error` after a data source failure, and `not_applicable` for a financial issuer or an ETF.

See the [Altman Z-Score Strategy Guide](strategies/ALTMAN.md).

## Market Beta Strategy

The strategy calculates the market beta of one investment against one benchmark from monthly total returns. It uses ordinary least squares, the definition that the capital asset pricing model gives beta (Sharpe, 1964): the covariance of the investment's returns with the benchmark's returns, divided by the variance of the benchmark's returns. The adjusted beta follows Blume (1971, 1975), who found that measured betas move toward 1 over time. Its weights, 0.67 and 0.33, are the rounded form of the adjustment that data services such as Bloomberg show. The weights are named constants of the strategy, not settings.

### Monthly returns

```text
P(m)  = adjusted close of the last trading day of calendar month m
r(m)  = P(m) / P(m-1) - 1          only when months m-1 and m both have a close
```

The close is the daily close adjusted for splits and dividends, so a return is a total return. No risk-free rate is subtracted. Each series takes its own last trading day of a month, and the two series are paired by calendar month, not by exact date. A month without a close breaks the chain: the returns into it and out of it are both missing. A missing month is never bridged by a two-month return, and a missing return is never zero. A month pair is used only when both series have a return for that month.

### The window and the point-in-time rule

The window is `periods` calendar months, 60 by default and from 24 to 120. It ends with the last complete month: the month before the month of the boundary's date in UTC. A month is complete only when its last calendar day is before that date. A daily bar is used only when its trading session had certainly ended when the history was read. Returns from back-adjusted closes do not change when a later split or dividend re-scales earlier prices, so the adjusted history is safe for a past boundary.

With fewer month pairs than `minimum_periods` (36 by default, from 12 up to `periods`), the result is unavailable with `insufficient_history`. With fewer pairs than `periods` but at least the minimum, the beta uses the pairs that exist, and the result carries a warning that names the number of months.

### Currency conversion of a series

Every series whose quote currency differs from the return currency is converted before its returns are calculated. The return currency is US or Canadian dollars when the selection names it, and otherwise the instrument's quote currency.

```text
P_converted(m) = P(m) × rate      (US dollars into Canadian dollars)
P_converted(m) = P(m) / rate      (Canadian dollars into US dollars)
rate           = Bank of Canada FXUSDCAD daily average, Canadian dollars per US dollar
```

The rate is the one dated on the close's own day, or the latest earlier one, at most 7 days older. It is used only if it was published before the boundary: the Bank publishes a day's rate after 16:30 Eastern Time, so a rate is used from the next calendar day. This differs from a converted live quote, which uses the rate strictly before the quote's day, because that day's rate does not exist yet. The Bank's daily series starts on 2017-01-03; a close before it has no rate. A close without a usable rate has no converted value, so its month breaks the chain. The close records the reason: `exchange_rate_unavailable` when no rate was read, or `exchange_rate_stale` when the latest rate is more than 7 days older. If a series cannot be converted at all, because the pair is not US and Canadian dollars or no rate was read, the result is unavailable with `incompatible_currency`.

### The statistics

For the n month pairs `(x_k, y_k)`, with `x` the benchmark's return and `y` the investment's return:

```text
x̄ = Σ x_k / n                    ȳ = Σ y_k / n
Sxx = Σ (x_k - x̄)²               Syy = Σ (y_k - ȳ)²              Sxy = Σ (x_k - x̄)(y_k - ȳ)

beta            = Sxy / Sxx
adjusted beta   = 0.67 × beta + 0.33
correlation     = Sxy / √(Sxx × Syy)
R-squared       = correlation²
standard error  = √( (Syy - beta × Sxy) / (n - 2) / Sxx )
```

The sums are calculated in two passes with exactly rounded summation (`math.fsum`), so the result does not depend on the order of the months. The sample covariance and variance have the same divisor, n − 1, so it cancels in the beta. The standard error is the usual one of an ordinary least-squares slope with an intercept, and it needs at least three pairs. The intercept is not reported.

### Outcomes

- Sxx of zero, a benchmark whose returns never varied, makes the beta unavailable with `nonpositive_denominator`.
- Syy of zero, an investment whose returns never varied, gives a beta of zero and an unavailable correlation and R-squared.
- A statistic whose arithmetic leaves the finite number range is unavailable with `invalid_request`. A close that is not a finite positive number gives its month no return (`invalid_close`).

Execution status is `ok` when the beta has a value, `input_unavailable` when it has none, and `provider_error` after a data source failure for either series.

### Independent check

The Golden Suite holds a series built so that the beta is exactly 1.5 with an R-squared of 1, and a noisy series whose beta, R-squared and standard error were calculated independently: with exact rational arithmetic (Python's `fractions`), with `statistics.linear_regression` and `statistics.correlation`, and with `numpy.polyfit`. The three agree with the strategy to at least 12 significant digits.

See the [Market Beta Strategy Guide](strategies/BETA.md).

## Portfolio Beta Strategy

The strategy calculates the market beta of a whole portfolio against one benchmark. It values each holding in one return currency, weights the holdings by that value, builds the portfolio's monthly returns from the holdings' returns, and fits them with the same ordinary least-squares regression and the same Blume adjustment as the [Market Beta Strategy](#market-beta-strategy). The monthly returns, the window, the point-in-time rule and the currency conversion of each holding's prices are those of the Market Beta Strategy.

### Values and weights

Each line of the portfolio has a ticker, a currency and a value. Each cash amount has a currency. The return currency is US or Canadian dollars. An amount in the other currency is converted with the Bank of Canada FXUSDCAD daily average rate: the latest rate dated strictly before the boundary's calendar day in Eastern Time, at most 7 days older. A day's rate is published after 16:30 Eastern Time, so it is not used on its own day.

```text
V = Σ converted value of the holdings included in the beta
W = Σ converted value of the holdings left out
C = Σ converted cash

weight(i)            = value(i) / V                  (invested weight)
weight_with_cash(i)  = value(i) / (V + C)
coverage             = V / (V + W)
```

Cash is not a holding of the regression. A holding or cash amount that cannot be converted into the return currency is handled by its kind: a holding is left out with `exchange_rate_unavailable`, and cash that cannot be converted stops the run with that reason, because the invested share would be wrong.

### Left-out holdings

A holding is left out, with its reason and its converted value counted in `W`, when it has no ticker (`no_ticker`), when the request asks for it to be left out (`left_out_by_request`), or when its own market beta has no month pairs: `insufficient_history`, `incompatible_currency`, `exchange_rate_unavailable`, `provider_no_data`, `provider_error` or `invalid_request`. A holding whose own beta is unavailable only because the benchmark's returns never varied is not left out for that reason: the benchmark's flat returns fail the whole portfolio with `nonpositive_denominator`. With no included holding the run is unavailable with `no_included_holdings`.

### The portfolio's returns

```text
common months = months with a return for the benchmark and for every included holding
R_p(m)        = Σ weight(i) × r_i(m)            for each common month m
```

The weights are fixed: they are the weights at the time of the run, applied to every common month, not the weights each month would have had. The common months are at least `minimum_periods`, 36 by default, or the result is unavailable with `insufficient_common_months`. The result then names the holdings whose own missing months cost the most common months (`limiting_holdings`, at most 10): for each, the months only that holding lacks and the number of common months without it.

### The statistics

With the n common months, the regression of `R_p` on the benchmark's returns gives the beta, the adjusted beta, the correlation, the R-squared and the standard error exactly as the [Market Beta Strategy](#the-statistics) defines them. These values describe the invested holdings. The whole-portfolio block scales three of them by the invested share of the whole value:

```text
s                           = V / (V + C)
whole-portfolio beta        = s × beta
whole-portfolio adjusted    = s × adjusted beta
whole-portfolio std. error  = s × standard error
```

Cash is treated as a position with a zero return in every month and a zero beta. The correlation and the R-squared are not scaled: a scaled fit would be a different fit.

### Independent check

The tests build portfolios from synthetic holdings whose betas are known, and compare the weights, the coverage, the whole-portfolio scaling and the common months with values worked out by hand.

See the [Portfolio Beta Strategy Guide](strategies/PORTFOLIO_BETA.md).

## Shared metrics

These metrics are defined once and used by every strategy that needs them. Each is a pure calculation over resolved inputs; every result is a typed outcome that is either `ok` with a finite number or `unavailable` with a reason code and a reason. Nothing missing becomes zero, neutral or `NaN`, except the absent components named below. Balance-sheet values are instants at the anchor fiscal year-end *t*; annual values are those of the fiscal year ending at *t*. Free cash flow and the FCF yield keep their entries under [Free Cash Flow & Earnings Growth Strategy](#free-cash-flow--earnings-growth-strategy).

### The anchor filing

The anchor filing is the annual report every input of an analysis rests on. The annual reports (10-K, 20-F, 40-F, and their amendments) accepted at or before the boundary are read from the newest. The first original report fixes the fiscal year, matched on the report date. The anchor filing is the newest filing for that fiscal year: an amendment of that year can be the anchor, and an amendment of an older year never is. An amendment that holds no financial data, such as one that only adds the directors' and officers' information, is passed over: the anchor is then the newest filing of that year that does.

The anchor filing is **stale** when the next annual report was overdue at the boundary and none had been filed. The latest due date is the fiscal year-end plus one year, plus 7 days for a 53-week year, plus the longest regular allowance of the form with its automatic extension. The allowance is:

- 105 days for a 10-K.
- 120 days for a 40-F.
- 4 calendar months and 15 days for a 20-F, or 6 calendar months and 15 days when the fiscal year of the overdue report ends before 2011-12-15.

A report whose original due date fell from 2020-03-01 to 2020-07-01 gets 45 more days, for the regulators' relief of that spring, applied to every filer. The boundary's date must be after the due date; on the due date itself the anchor is not stale. Age is counted from the fiscal year-end, never from the filing date.

A stale anchor filing does not change a result's status. The result reports the filing, its due date for the next report and a warning, and the market capitalization is `unavailable` with `stale_anchor`, so everything built on it is unavailable too. The rule never warns early: a large accelerated filer, whose 10-K is due 60 days after the year-end, gets up to 45 days of grace without a warning.

### Market capitalization

```text
market_cap = scaled_share_count * price_in_filing_currency
price_in_filing_currency = price                      when the quote currency is the filing currency
                         = price / rate               for a price in CAD and a filing in USD
                         = price * rate               for a price in USD and a filing in CAD
scaled_share_count = share_count * product of the ratios of the split adjustments in the price history
                     of the two windows below, with after < ex_date <= adjustment_date
```

- **Share count:** the common shares outstanding at fiscal year-end *t*, reported directly as shares issued minus treasury shares at the same date, or as the sum of [every class of common stock](#companies-with-several-classes-of-common-stock). When no balance-sheet path gives a count at *t*, the cover-page count of the anchor filing is used, by the same rule for classes, and the result says so. A year-end count dated other than *t* (an older year's count) is `unavailable` with `incompatible_period` and is never substituted. Conflicting counts, and per-class counts that may not be added, are `unavailable`. One combined count for several share classes is valued at the requested ticker's price.
- **Price:** the split-adjusted close, without dividend adjustment, on the last trading day on or before the boundary whose session had ended when the data source gave the history (see [finished closes](#finished-closes)).
- **Currency conversion:** `rate` is the Bank of Canada's daily average rate in Canadian dollars per US dollar (`FXUSDCAD`), the newest one dated strictly before the price date, and at most 7 calendar days older. It is the rate rule of the price comparison ([currency conversion](GLOSSARY.md#currency-conversion)). The price date is the session date of the close, or without an as-of date the quote's date. Market capitalization is then in the filing currency. The evidence keeps the price as quoted, the rate, its date, when it was read and the converted price.
- **Split adjustments in the price history:** `after` is the filing date of the filing that a year-end count was taken from, or the date of the cover page for a cover-page count. `adjustment_date` is the date up to which the data source adjusted the price. The split history of the data source reports splits and other adjustments alike (a spin-off appears as a ratio such as 0.9535). Only a split changes the share count, so the events apply in two windows. An event after the price date is always applied, whatever its ratio: it undoes the data source's adjustment of the historical close and never changes the market cap at the boundary. The application applies an event after `after` and not after the price date only when its ratio is a recognizable split ratio. A recognizable ratio is *p*-for-*q* with *p* in 2 to 10, 15, 20, 25, 30, 40, 50 or 100, *q* in 1 to 4 and *p* greater than *q*, or the reciprocal of one. Any other ratio, such as a spin-off or a stock dividend of 1.05, makes market cap `unavailable` with `ambiguous_fact`, naming the event. Without an as-of date the price date is the quote's date, so every event after the count's date is in the second window. A filing restates its counts for a split effective before it is issued, so such a split is not applied again.
- **Availability:** market cap is available only when all of these hold, and each refusal has its reason code.
  1. The anchor annual filing is a 10-K or a 10-K/A (`incompatible_scope`). A 20-F or 40-F filer, or an amendment of either, is a foreign private issuer whose US listing may be a depositary receipt at a ratio the structured data cannot show.
  2. The quote currency equals the filing currency, or one is Canadian and the other US dollars and a usable rate converts the price (`incompatible_currency` otherwise). When either currency is unknown, market cap is `unavailable`. When no rate was read, or the newest is more than 7 days old, the reason says so and the evidence records `exchange_rate_unavailable` or `exchange_rate_stale`.
  3. A listing check on the anchor 10-K's cover affirms the requested ticker, under the issuer's CIK, on a registered title that is a share of the issuer. For a Canadian-listed ticker whose filer was found through its [linked listing](GLOSSARY.md#listing-link), the cover is read for the linked US ticker of the same share class, and the evidence names both tickers. A depositary share, unit, warrant or preferred security is refused (`incompatible_units`), and a missing or unreadable cover is `unavailable` (`missing_fact`).
  4. The anchor filing is not stale (`stale_anchor`): the next annual report was not overdue at the boundary. Otherwise the share count is that of a filing that was due to be replaced, so it is not the count at the boundary.
  5. A share count and a price are present (the code of the missing input).
- **Limitations:** buybacks and issuance between the fiscal year-end and the price date are not reflected. A split announced before the filing but effective just after it is assumed not to be reflected in the filing. A spin-off or stock dividend between the count and the price makes market cap unavailable. A ticker renamed after the anchor filing does not match the cover and is `unavailable`.
- **Critical inputs:** the share count and the price.

### Gross profit, EBIT, depreciation and amortization, EBITDA

```text
gross_profit = reported gross profit, else sales - cost_of_revenue (both reported)
EBIT         = reported operating income, else pretax income + interest expense (both reported; may be negative)
D&A          = depreciation, depletion and amortization of the cash-flow statement
EBITDA       = EBIT + D&A
```

Gross profit is never taken from operating income; a filer that reports neither form has none. EBIT is worked out from pretax income and interest expense only when the filing reports no operating income, and the result says so. It is `unavailable` when either part is missing. It then includes income from outside the main business. EBITDA always uses the reported operating income. When that or D&A is missing, EBITDA is `unavailable` with `missing_fact`. Critical inputs: operating income (EBIT), D&A (EBITDA), and for gross profit either the reported figure or both sales and cost of revenue.

### Total debt

```text
total_debt = short_term_borrowings + current_portion_of_long_term_debt
           + noncurrent_long_term_debt + lease_liabilities_counted_as_debt
```

A missing debt figure is not assumed to be zero. An absent component counts as zero, with a diagnostic, only with supporting evidence:

| What the filing reports for the year-end | Treatment |
| :--- | :--- |
| At least one debt component | An absent component is zero only when no concept is tagged for it (`not_tagged`) and none of its recorded related concepts is tagged at that date. Otherwise total debt is `unavailable`: `debt_not_visible` when a related concept is tagged, `unsupported_mapping` when the mapping is unsupported, and the absence's own code otherwise. |
| No component, no related concept, no unsupported mapping, and interest expense absent or zero | Total debt is zero ("no reported debt"). |
| No component, but a related concept is tagged or interest expense is not zero | `unavailable` with `debt_not_visible`. |
| No component, and a mapping is unsupported | `unavailable` with `unsupported_mapping`, which takes precedence. |

The direct long-term-debt total only reconciles. When the direct total is present, each of the current portion and the noncurrent long-term debt that is absent as `not_tagged` with no related concept counts as zero. The two must equal the total exactly, with no tolerance. A mismatch makes total debt `unavailable`: with `ambiguous_fact` when at least one part is present, both parts being the affected components, and with `debt_not_visible` when neither is. A part absent for any other reason, or with a related concept, keeps its own outcome. This check comes before the other component rules, so a filer that tags only the direct total never has zero debt. The direct total is never added to its parts and never used as a value. An IFRS issuer's total debt is `unavailable` with `unsupported_mapping` while the IFRS noncurrent long-term debt mapping is unsupported.

### Long-term debt

```text
long_term_debt = current_portion_of_long_term_debt + noncurrent_long_term_debt
```

Long-term debt follows the rules of total debt, applied to its two parts. The direct long-term-debt total is reconciled with the two parts first, with the same outcomes, and is never added. An absent part counts as zero, with a diagnostic, only when both conditions hold. First, it is `not_tagged` with no related concept. Second, at least one of the four mapped debt concepts (short-term borrowings, current portion, noncurrent long-term debt, lease liabilities counted as debt) is present at the year-end. Any other absence makes long-term debt `unavailable` with the code that total debt gives. An unsupported mapping decides first. Short-term borrowings and leases are never added: they count only as a debt concept present, so a gap in either does not make long-term debt `unavailable`. With none of the four present, the "no reported debt" row of total debt applies to all four components and the year's interest expense. An IFRS issuer's long-term debt is `unavailable` with `unsupported_mapping` while the IFRS noncurrent long-term debt mapping is unsupported.

### Enterprise value

```text
EV = market_cap + total_debt + preferred_stock + noncontrolling_interest
     - cash_and_equivalents - short_term_investments
```

The critical inputs are market cap, total debt and cash. Preferred stock, noncontrolling interest and short-term investments are zero, with a diagnostic, only when the filing tags no concept for them (`not_tagged`), never when the mapping is unsupported or another concept is tagged. Short-term investments are zero only when current assets are tagged at the year-end: on an unclassified balance sheet (Deere's) a missing line does not show that the filer has none, so EV is `unavailable`. A negative EV is a valid number.

### Invested capital

```text
IC = (current_assets - cash - short_term_investments)
   - (current_liabilities - short_term_borrowings - current_portion_of_long_term_debt)
   + net_ppe
```

The critical inputs are current assets, current liabilities, net PP&E and cash. Short-term investments are zero when `not_tagged`. Short-term borrowings and the current portion of long-term debt follow the debt-component rule of total debt. Net PP&E is taken as reported, and goodwill and intangibles are excluded. An IC at or below zero is an `ok` value; a ratio that divides by it decides what that means.

## Shared design decisions

Several strategies use these choices. A strategy's guide links here.

### An analysis at a past date uses only what was public then

A filing counts from the day it was accepted, not from the end of its fiscal year.

- **Why:** Otherwise a past analysis would know figures that no investor could have known.
- **Rejected:** using figures as they are known today.
- **Source:** No published source. This is a project choice.

### All statement figures come from the newest annual report

Every figure from financial statements must fit the fiscal year of that report, [the anchor filing](#the-anchor-filing). An older year is never used in its place.

- **Why:** Figures from different years do not describe one state of the company.
- **Rejected:** filling a gap with an older figure.
- **Source:** No published source. This is a project choice.

### An overdue annual report gives a warning, not a refusal

The result stays, and the warning names the report and its due date. Market capitalization is not given in this case.

- **Why:** The older figures are still what the company last reported, and you should know their age.
- **Rejected:** refusing every result, or saying nothing.
- **Source:** No published source. This is a project choice.

### A missing required figure is never treated as zero

The result says that it is unavailable, and why.

- **Why:** A zero would look like a fact that the company reported.
- **Rejected:** filling gaps with zero or an estimate.
- **Source:** No published source. This is a project choice.

### Earnings per share are diluted

Diluted earnings per share count the shares that options and convertible securities could add.

- **Why:** Reported diluted figures are the more cautious ones.
- **Rejected:** basic earnings per share, or figures that a company adjusts itself.
- **Source:** [Ben Branch, "The Essence of the Benjamin Graham Approach", AAII Journal, 2018](https://www.aaii.com/journal/article/the-essence-of-the-benjamin-graham-approach): "Fully diluted earnings prepared using generally accepted accounting principles (GAAP) are much less likely to mislead."

### Per-share figures need one common share behind the ticker

When a company has several listed tickers, the cover of its annual report must show that your ticker is its only common share.

- **Why:** Earnings and book value per share belong to common shares, and a wrong match gives a wrong number.
- **Rejected:** using the company's figures for any of its tickers.
- **Source:** No published source. This is a project choice.

### A result needs at least one figure from a data source

When you supply every input yourself, the analysis is not run.

- **Why:** Nothing would connect the result to the company that the ticker names.
- **Rejected:** calculating from your inputs alone.
- **Source:** No published source. This is a project choice.

### Company valuation methods do not apply to a fund

An exchange-traded fund gets no result.

- **Why:** A fund has no earnings or book value of its own in the sense that the methods mean.
- **Rejected:** combining the figures of the fund's holdings.
- **Source:** No published source. This is a project choice.

### The price relationship is measured against the calculated value

See the [formula](#reference-value-price-comparison).

- **Why:** It answers how far the price is below or above that value.
- **Rejected:** measuring the difference against the price.
- **Source:** No published source. This is a project choice.

### A price is compared only when the share unit is verified

The filing must show that the ticker is the company's only traded class of ordinary common stock, and that every class has the same earnings per share. Otherwise the value is shown without a price relationship.

- **Why:** A depositary receipt or a second class can stand for a different number of shares, or have a different claim on the earnings.
- **Rejected:** assuming that one quoted unit is one share.
- **Source:** No published source. This is a project choice.

### After a stock split, the price is put on the share basis of the annual report

After any other adjustment, such as a spin-off, the value is shown without a price relationship. See the [rule](#a-stock-split-after-the-annual-report).

- **Why:** A 10-for-1 split cuts the price to a tenth and leaves the filed earnings per share as they are. Without this step the share would look about 90% cheaper than it is.
- **Rejected:** changing the filed figures, which are the evidence; and giving no comparison after any split, which would hide it for up to a year.
- **Source:** [SEC, Stock Split](https://www.investor.gov/introduction-investing/investing-basics/glossary/stock-split): a split is "an increase in the number of shares of a corporation's stock without a change in the shareholders' equity", and its two-for-one example halves the price. Multiplying the quote is a project choice.

### The price is a recent quote, and a past date gets no comparison

A quote is reused for at most five minutes by default.

- **Why:** The data source of current quotes does not give a dependable quote for an earlier date.
- **Rejected:** comparing a past value with today's price.
- **Source:** No published source. This is a project choice.

### A Canadian or US dollar quote is converted with the previous day's Bank of Canada rate

Other currency pairs are not converted.

- **Why:** A day's rate is published during that day, so only an earlier day's rate is certain to be known.
- **Rejected:** using the same day's rate, or another source of rates.
- **Source:** [Bank of Canada, daily exchange rates](https://www.bankofcanada.ca/rates/exchange/daily-exchange-rates/): rates are "published once each business day by 16:30 ET." Using the previous day's rate, and only for this currency pair, is a project choice.

### An exchange rate more than seven days older than the quote is not used

The price relationship is then not given, and the result says why.

- **Why:** Seven days covers the usual gaps for weekends and holidays.
- **Rejected:** using the newest rate of any age.
- **Source:** No published source. This is a project choice.

## Source notes

- Benjamin Graham, *The Intelligent Investor*, Chapter 14: defensive-investor limits on price relative to average earnings and book value, including the combined product limit of 22.5.
- Benjamin Graham, *The Intelligent Investor*, Chapter 11: simplified growth-stock formula and cautions about the reliability of projected growth.
- William F. Sharpe, "Capital Asset Prices: A Theory of Market Equilibrium under Conditions of Risk", *The Journal of Finance* 19(3), 1964: beta as the covariance of an asset's return with the market's return, divided by the market's variance.
- Marshall E. Blume, "On the Assessment of Risk", *The Journal of Finance* 26(1), 1971, and "Betas and Their Regression Tendencies", *The Journal of Finance* 30(3), 1975: measured betas move toward 1 over time, the basis of the adjusted beta.
- Federal Reserve Bank of St. Louis FRED, [Moody's Seasoned Aaa Corporate Bond Yield (AAA)](https://fred.stlouisfed.org/series/AAA): useful background on a defined AAA corporate-bond-yield series; this application does not currently retrieve it automatically.

Secondary calculators or articles may illustrate common modern usage, but they do not override the formula, input, provenance, and naming conventions documented here.
