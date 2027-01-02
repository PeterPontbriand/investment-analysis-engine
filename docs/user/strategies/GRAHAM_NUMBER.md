# Graham Number Strategy Guide

This guide explains how the **Graham Number** strategy works, where its financial values come from, and how to interpret its results.

The Graham Number is the earnings-and-book-value screening ceiling. It is a complete, independent strategy — not one of two "Graham methods" sharing a base — and it is not a complete investment decision. For the related but formula-independent Graham Growth Value strategy, see [its own guide](GRAHAM_GROWTH.md).

## What this strategy does

The Graham Number asks whether a market price is above or below a conservative earnings/book-value screening ceiling, using a deterministic calculation based on explicitly defined financial values and conventions.

The exact formula is documented in [Financial Math](../FINANCE_MATH.md#graham-number-strategy).

## Quick start
<!-- help:exclude -->

```bash
ian graham-number KO
```

## The Graham Number

The formula is:

```text
maximum indicated price = sqrt(22.5 × EPS × BVPS)
```

The factor `22.5` combines the conventional maximum P/E of 15 and maximum P/B of 1.5.

This application describes the result as a **maximum indicated price** or **screening ceiling**. It does not present the Graham Number as an unquestionable intrinsic value or as proof that a stock satisfies Graham's complete defensive-investor framework.

### Earnings basis

The standard basis is [Three-Year-Average EPS](../GLOSSARY.md#three-year-average-eps), using three completed fiscal years of [diluted EPS](../GLOSSARY.md#basic-and-diluted-eps).

SEC EDGAR observations are eligible only when the filing information was actually available by the analysis date. An earlier fiscal-year end does not make a later-filed fact historically knowable.

#### Companies with several tickers

Earnings per share belong to common shares. The SEC's ticker list does not say which ticker is a common share, a preferred share or a debt security. When the list has several tickers for a company, such as a bank with listed preferred shares, the cover page of the annual report must show that your ticker is the company's only common share. When it does not, or the cover cannot be read, the per-share figures are unavailable and the result says why. A company with more than one class of common share, such as Alphabet, stays unavailable.

### Book value per common share

The implemented convention is:

```text
BVPS = (common shareholders' equity - goodwill and other intangible assets) / period-end common shares outstanding
```

This is [tangible book value](../GLOSSARY.md#tangible-book-value) per share, because Benjamin Graham did not count intangible assets in book value.

When using [SEC](../GLOSSARY.md#sec) [EDGAR](../GLOSSARY.md#edgar) data, this application derives BVPS conservatively from eligible fiscal-year-end accounting facts rather than pretending that EDGAR provides one universal BVPS field.

[Goodwill and other intangible assets](../FINANCE_MATH.md#goodwill-and-other-intangible-assets) come from the same annual report. When the report states none, nothing is subtracted and the result says so.

When a US company has preferred shares, their amount is subtracted from stockholders' equity, because that part of the equity does not belong to common shareholders. The amount comes from the same annual report: the larger of the liquidation preference and the balance sheet amount. When the report shows preferred shares but gives no amount that can be relied on, there is no book value and the result says so. Unpaid cumulative preferred dividends that the report states for the company as a whole are subtracted too. See [companies with preferred shares](../FINANCE_MATH.md#companies-with-preferred-shares).

Some US companies tag only total equity, which includes the part of subsidiaries that others own. The calculation then subtracts the noncontrolling interest that the same filing states, a stated zero included. Without a stated figure there is no book value. See [Financial Math & Data Conventions](../FINANCE_MATH.md#equity-lines-that-a-filing-does-not-tag).

If the evidence required for a defensible calculation is unavailable, the result reports that limitation rather than guessing.

### The fiscal year of the inputs

Both inputs come from the same annual report: the [anchor filing](../GLOSSARY.md#anchor-filing), the newest annual report filed by the analysis date. The newest of the three years of earnings and the balance sheet that gives book value must both end on that report's fiscal year-end, on exactly that date. When one ends on another day, the Graham Number is unavailable and says which input it is and which dates differ. The analysis never steps back to an older year to produce a number.

The three earnings years must also be consecutive fiscal years. When one is missing, the Graham Number is unavailable and names the missing year. Sometimes a [stock split](../GLOSSARY.md#reason-earlier-basis) or conflicting filings leave years out of the series, and for that reason fewer than three years are left. In this case the message names each year left out and why. The JSON lists them in `left_out_years`.

A value saved from an earlier run is not reused when it is for an older fiscal year: the data source is asked again, once, and keeps the answer. An EPS or book value you supply yourself has no year and is not checked. If you supply both, no filing is read and no anchor filing is reported.

When the anchor filing is stale, because the next annual report was overdue at the analysis date and none had been filed, the status does not change. The result names the filing and the date the next report was due, and a warning says so; it is the first warning shown.

### Applicability

Positive EPS and BVPS are required. A company with large goodwill can report positive equity and still have a negative BVPS here. If either is non-positive, the method reports that it is not applicable rather than forcing a zero, complex number, or misleading price estimate.

### Current-price comparison

A current quote is optional to the Graham Number itself. When a compatible current price is available, this application shows how far the market price is above or below the Graham Number.

If the quote is unavailable, the Graham Number can still remain valid.

The analysis automatically verifies share-unit compatibility for a narrow
set of current SEC US GAAP domestic `10-K` inputs and Yahoo Finance quotes. The
verification matches the original financial source filings and current eligible
annual filing to a single registered ordinary common-stock class, with matching
issuer, ticker, currency, periods, and source values. The class may be written
"Common Stock" or, as Canadian companies write it, "Common Shares" or
"Subordinate Voting Shares". A filing
may also register preferred stock and debt securities, which are not counted as
a second class. Classes of common stock that are not traded are allowed when
the company states one diluted EPS for all its classes. The 1:1
relationship is a documented inference from that evidence, not an upstream ratio
field.

When the company split its stock after the annual report, the quote is first put
on the report's share basis, and the result shows the split. After another
adjustment, such as a spin-off, there is no comparison, and the result says why.
See [A stock split after the annual report](../FINANCE_MATH.md#a-stock-split-after-the-annual-report).

A ticker listed in Canada, such as `WCN.TO`, is matched through its
[linked listing](../GLOSSARY.md#listing-link): the filing must register the
class under the US ticker that the link ties the same share class to. A
registrant named in the settings folder names a company, not a share class, so
it does not support the comparison for a Canadian ticker.

Unsupported classes (including ADR/ADS and two traded common classes), ambiguous
filings, data source failures, and explicit historical requests leave the comparison
unavailable with a reason. They do not invalidate an otherwise valid Graham Number.

Older cached inputs may lack the source lineage needed for verification, and the
output then identifies missing share-unit evidence. Resolving fresh inputs can
supply it; unsupported or inaccessible evidence can still prevent comparison.

Verification reads at most four filings, each limited to 8 MiB and a 20-second
transport timeout, without redirects or automatic retries. Filing evidence is
verified again on each analysis, including when financial inputs are cached.

#### On the command line
<!-- help:exclude -->

`--details` and `--diagnostics` show the comparison decision and filing provenance.

If the output identifies missing share-unit evidence, retry with `--no-cache` to resolve
fresh inputs; this bypass does not rewrite existing cache entries.

To replace older cached inputs as well as bypass them, temporarily set the
existing financial-cache TTL to zero for a normal run. Only entries requested
by that command are refreshed through the normal data source/cache path. For
example, in PowerShell:

```powershell
$previousTtl = $env:IAN_FINANCIAL_CACHE_TTL_SECONDS
try {
    $env:IAN_FINANCIAL_CACHE_TTL_SECONDS = "0"
    ian graham-number KO
} finally {
    $env:IAN_FINANCIAL_CACHE_TTL_SECONDS = $previousTtl
}
```

Then rerun the ordinary command. Zero-TTL refreshes can emit cache-age rejection
notes; those indicate the old entries were bypassed. No database deletion or
schema migration is needed.

## Presentation modes
<!-- help:exclude -->

Both Graham strategies share the same presentation shape.

### Default

Designed to answer:

- What is the result?
- What does it mean?
- What are the most important sources/assumptions?
- Is there an important limitation or warning?

When evidence from a supported data source supplies an instrument name, the heading shows `Instrument Name (TICKER)`; otherwise it uses the ticker alone. Identity metadata is descriptive and cannot change a calculation or its status.

### `--details`

Shows compact financial inputs, reporting dates, bases, sources, calculation formulas and material assumptions. Repeated source components appear once. Where retained, the filing link and its historical exchange evidence are shown separately from current listing verification. Display rounding does not change the calculation. For the Graham Number specifically, an inferred preferred-share zero is also explicitly qualified.

### `--diagnostics`

Retains the full technical input evidence and software resolution behavior: fields from the data source, recursive lineage, notes, retrieval timestamps, share contexts, and override/cache/data source selection or failures. JSON also retains this evidence.

### `--json`

Emits [machine-readable output](../GLOSSARY.md#machine-readable-output) in [JSON](../GLOSSARY.md#json), including the stable result/provenance representation and an explicit nullable security-identity snapshot.

## Inputs, assumptions, and overrides

The analysis supports explicit [overrides](../GLOSSARY.md#override) for values including EPS, BVPS, and current price.

An override is recorded as an override rather than being presented as evidence from a data source.

### On the command line
<!-- help:exclude -->

Examples:

```bash
ian graham-number KO --eps 3.25 --bvps 8.10
ian graham-number KO --current-price 75
```

Use `--details` to inspect what financial values were used and `--diagnostics` to inspect how resolution proceeded.

## Data sources

### SEC EDGAR

[SEC](../GLOSSARY.md#sec) [EDGAR](../GLOSSARY.md#edgar) is the U.S. Securities and Exchange Commission's public filing system.

This application currently uses eligible SEC filing facts for:

- completed annual diluted EPS from reviewed `10-K`/`20-F`/`40-F` forms and
  exact [US GAAP](../GLOSSARY.md#us-gaap) or [IFRS](../GLOSSARY.md#ifrs) concepts; and
- fiscal-year-end accounting components used to derive BVPS conservatively.

For a company that reports under IFRS, BVPS is available only when the filing
states its share capital by class and its amounts reconcile exactly ([the rules](../FINANCE_MATH.md#book-value-per-common-share)).
Preferred-zero inference for IFRS, custom-extension fallbacks, and
broader-concept substitution are not supported. A filing per-share value is
compared with a current quote only when affirmative evidence establishes a
matching-currency ordinary-share 1:1 relationship. A quote in Canadian or US dollars is first
converted into the currency of the filing ([how](../FINANCE_MATH.md#quotes-in-another-currency)). ADR/ADS
conversion is not performed; the valuation can remain available while its
market-price comparison is unavailable.

For market-price comparison, this application obtains current quote data from Yahoo Finance through the third-party [`yfinance`](https://ranaroussi.github.io/yfinance/) library when available. `yfinance` is not affiliated with or endorsed by Yahoo.

### Quotes and filing evidence

Quote responses are reused for at most five minutes by default, independently of annual-fact age. Reports retain retrieval time and distinguish it from market observation time, which Yahoo Finance does not supply. An expired quote is refreshed automatically; a failed refresh cannot produce a stale price relationship.

Detailed provenance distinguishes guarded inferred zeroes from reported zeroes and includes nested derivations. A verified filing listing venue is shown with its filing date, separately from current identity metadata; it is not silently treated as current registration evidence.

### On the command line
<!-- help:exclude -->

`--no-cache` bypasses financial cache reads and writes.

## Point-in-time analysis

An [as-of date](../GLOSSARY.md#as-of-date) creates an information boundary for this strategy.

A fiscal period ending before that date is not automatically eligible. The supporting filing must also have been available by the requested boundary. A ticker names the registrant that it maps to today. With an as-of date, every input is the evidence of that registrant as filed or priced at the boundary. The boundary limits the information used, and it does not limit which company the analysis studies.

This distinction helps prevent [look-ahead bias](../GLOSSARY.md#look-ahead-bias).

Data sources of current quotes only do not manufacture historical quotes. A historical calculation can therefore succeed while the market-price comparison is omitted.

### On the command line
<!-- help:exclude -->

`--as-of` sets the boundary:

```bash
ian graham-number KO --as-of 2025-12-31
```

## Why another Graham Number calculator may disagree

Before treating a difference as a bug, compare the conventions.

### EPS basis

Ask:

- three completed fiscal years averaged together, a trailing twelve months, or a single completed fiscal year?
- basic EPS or diluted EPS?
- were stock-split adjustments handled consistently?
- which exact fiscal periods were used?

This application uses three-year-average diluted EPS as the Graham Number basis, and offers no other. An explicit single-fiscal-year basis is a Graham Growth Value-only capability. See [Financial Math](../FINANCE_MATH.md#eps-basis) for the authoritative formula-level statement.

#### On the command line
<!-- help:exclude -->

There is no `--eps-basis` option, and `ian graham-number --eps-basis ...` fails with "No such option".

### BVPS definition

Ask:

- which balance-sheet date?
- which common-equity definition?
- period-end shares outstanding or another share count?
- ordinary book value or tangible book value?

This application uses tangible book value, following Graham: goodwill and other intangible assets are subtracted. Many calculators use reported book value instead, and show a higher Graham Number for a company that has such assets.

### Publication timing

A filing's fiscal-year end and its public filing date are different things. A historical calculator that uses information not yet available at the requested date can differ because of look-ahead bias.

### Quote timing and currency

Otherwise identical calculations can show different price relationships if they compare against different market prices or incompatible currencies. The application converts a quote in Canadian or US dollars with the [Bank of Canada daily average rate](../GLOSSARY.md#bank-of-canada-daily-rate) of the day before the quote. The same quote can therefore use two different rates when you compare it on two different days.

### Different Graham strategy

The Graham Number and Graham Growth Value are different, independent strategies with different required values and different formulas. A result from one should not be treated as merely another implementation of the other; see [the Graham Growth Value guide](GRAHAM_GROWTH.md).

### Rounding and source revisions

Data source corrections, accounting restatements, and intermediate rounding can create smaller differences.

The goal is not to force every external calculator to match. It is to make this application's formula, evidence, dates, and assumptions inspectable enough that a difference can be explained.

## Important limitations

The Graham Number uses only earnings and book value. It does not test Graham's complete defensive-investor criteria and may be economically inappropriate for some businesses.

Accurate arithmetic does not guarantee that this strategy is appropriate for a particular instrument.

Nothing produced by this strategy is investment advice.

## Watchlist options
<!-- help:exclude -->

`watchlist add-selection graham-number` accepts `--as-of`, `--no-cache`, `--eps`, `--bvps` and `--current-price`. See [Local Research Workspace](../WORKSPACE.md#strategies-and-their-watchlist-options) for the command that takes them.

## Reason codes

Whenever the status is anything other than `ok`, the analysis also gives a reason code and a message that says the same thing in words. A script or the desktop app can act on the code; the message is for reading. A successful analysis has no code. These are the codes this strategy can give, with when each happens:

- [Missing input](../GLOSSARY.md#reason-missing-input) (`missing_fact`): the data source has no value for earnings per share or book value per share, or for the anchor filing.
- [Not available as of](../GLOSSARY.md#reason-not-available-as-of) (`not_available_as_of`): a value exists, but it was not public at the as-of date, or the data source gave no date when it became public.
- [Insufficient history](../GLOSSARY.md#reason-insufficient-history) (`insufficient_history`): fewer than three fiscal years of earnings are available and none was left out for a reason of its own.
- [Earlier basis](../GLOSSARY.md#reason-earlier-basis) (`earlier_basis`): the earnings of the older years are on a different basis from the newest, so they are not combined.
- [Ambiguous fact](../GLOSSARY.md#reason-ambiguous-fact) (`ambiguous_fact`): the filings give two values for one fiscal year, or share counts that cannot be used.
- [Incompatible inputs](../GLOSSARY.md#reason-incompatible-inputs) (`incompatible_period`, `incompatible_currency`, `incompatible_units` or `incompatible_scope`): an input is not for the anchor filing's fiscal year, the book value inputs are not for one period end, not in one currency or in shares, or include preferred shares or intangible assets whose amount cannot be established; or the earnings years differ in currency, units or scope.
- [Data source error](../GLOSSARY.md#status-provider-error) (`provider_error`): the data source could not be reached or its answer was rejected.
- [Instrument not applicable](../GLOSSARY.md#reason-security-not-applicable) (`instrument_kind_not_applicable`): the instrument is an ETF, and the method is a company-level valuation.
- [Override only](../GLOSSARY.md#reason-override-only) (`override_only`): every input was supplied as an override and none came from a data source, so the analysis is not run.
- [Invalid request](../GLOSSARY.md#reason-invalid-request) (`invalid_request`): the product of the earnings and book value is too large to compute.
- [Nonpositive input](../GLOSSARY.md#reason-nonpositive-input) (`nonpositive_input`): earnings per share, or book value per share after intangible assets are subtracted, is zero or negative, so the Graham Number does not apply to this company.

## Design decisions

These are the choices that can change a Graham Number or whether you get one. The choices that other strategies share are under [shared design decisions](../FINANCE_MATH.md#shared-design-decisions).

### The price limit combines a P/E of 15 and a price-to-book ratio of 1.5

The [formula](../FINANCE_MATH.md#graham-number-strategy) solves the combined limit, 22.5, for the price.

- **Why:** These are Graham's two price limits for a defensive investor, and he allows a higher value of one when the other is lower, as long as their product stays within 22.5.
- **Rejected:** two separate limits, each of which a stock must pass on its own.
- **Source:** Benjamin Graham, *The Intelligent Investor*, chapter 14, quoted in [Robert Abbott's review of chapter 14](https://www.gurufocus.com/news/704217): the multiplier times the ratio of price to book value "should not exceed 22.5."

### Only Graham's two price limits are applied

The result is a price ceiling. It does not say that a stock passes Graham's other tests for a defensive investor, such as company size, financial strength and dividend record.

- **Why:** The other tests are separate screens. Mixing them into one price would hide which test a stock failed.
- **Rejected:** calling the result an intrinsic value, or a full defensive-investor screen.
- **Source:** Benjamin Graham, *The Intelligent Investor*, chapter 14, described in [Robert Abbott's review of chapter 14](https://www.gurufocus.com/news/704217), which goes through all of the tests.

### Earnings are the average of the last three fiscal years

The three fiscal years must follow one another, with none missing.

- **Why:** One unusual year then moves the result less.
- **Rejected:** the latest year, or the last twelve months.
- **Source:** Benjamin Graham, *The Intelligent Investor*, chapter 14, quoted in [Robert Abbott's review of chapter 14](https://www.gurufocus.com/news/704217): price no more than 15 times "average earnings of the previous three years." Requiring three consecutive years is a project choice.

### Goodwill and other intangible assets are subtracted from book value

Goodwill, trademarks, patents and similar assets are subtracted in full. A company that has grown by buying others can therefore have a much lower Graham Number than its reported equity suggests, or none.

- **Why:** This is Graham's own definition of book value. He did not count assets that cannot be measured with confidence.
- **Rejected:** shareholders' equity as the company reports it, which many calculators use and which gives a higher Graham Number.
- **Source:** Benjamin Graham, [*The Interpretation of Financial Statements*](https://archive.org/details/interpretationof00grah), chapter 20, page 41: book value is found by adding up all the assets "(excluding intangibles)"; and chapter 22, page 45: "In finding the net book value all the intangibles should be deducted." [GuruFocus](https://www.gurufocus.com/news/180928/graham-number-and-warren-buffett-portfolio) also calculates its Graham Number from tangible book value.
- **Changed:** in the first release after 1.5.0. Release 1.5.0 and earlier releases do not subtract these assets. A result saved by one of them keeps its number.

### Organization expense and bond discount need no subtraction of their own

Graham also leaves out two items that companies of his time could show as assets: the cost of setting up the company, and the part of a bond discount that is not yet written off. Under US accounting rules neither one is an asset today. The cost of setting up a company is an expense at once. A bond discount is shown as a reduction of the debt, and the debt is taken as the balance sheet shows it.

- **Why:** The balance sheet no longer counts these items as assets, so there is no asset to leave out.
- **Rejected:** adding the bond discount back to the debt.
- **Source:** Benjamin Graham, [*The Interpretation of Financial Statements*](https://archive.org/details/interpretationof00grah), chapter 22, page 45: "Such deferred charges as organization expense and unamortized bond discount should also be excluded." The Journal of Accountancy describes the current rules for [startup costs](https://www.journalofaccountancy.com/issues/2015/nov/startup-costs-book-vs-tax-treatment.html) and for [debt discounts](https://www.journalofaccountancy.com/issues/2015/jun/fasb-presentation-of-debt-issuance-costs/). Taking the debt as the balance sheet shows it is a project choice.

### A report that states no goodwill or intangible assets has none to subtract

The result then shows zero and says that the annual report states none. When a report states two different amounts for one item, there is no book value. Deferred taxes related to these assets are not added back.

- **Why:** US accounting rules give goodwill its own line on the balance sheet. The SEC requires each class of intangible assets above five percent of total assets to be stated. What a report leaves out is therefore small.
- **Rejected:** giving no Graham Number to any company that reports no goodwill.
- **Source:** [Accounting standard ASC 350-20-45-1, in Deloitte's guide](https://dart.deloitte.com/USDART/home/codification/assets/asc350-20/goodwill/chapter-5-presentation-disclosure-requirements/5-2-presentation-disclosure-requirements-for): goodwill "shall be presented as a separate line item." [SEC Regulation S-X, section 210.5-02, item 15](https://www.law.cornell.edu/cfr/text/17/210.5-02): "State separately each class of such assets which is in excess of five percent of the total assets."

### Preferred equity is subtracted from shareholders' equity

Book value per share counts only what belongs to common shares. See [companies with preferred shares](../FINANCE_MATH.md#companies-with-preferred-shares).

- **Why:** Preferred holders are paid before common holders.
- **Rejected:** dividing all shareholders' equity by the common shares.
- **Source:** Benjamin Graham, [*The Interpretation of Financial Statements*](https://archive.org/details/interpretationof00grah), chapter 20, page 41: book value per share is found by adding up all the assets "(excluding intangibles), subtracting all liabilities and stock issues ahead of the common, and then dividing by the number of shares."

### The preferred amount is the larger of the liquidation preference and the balance sheet amount

When the annual report states the amounts for each class of preferred shares, they are added together. When it shows preferred shares but gives no amount that can be relied on, there is no book value.

- **Why:** Graham's simplest rule is to value preferred shares at the highest of three amounts: par value, call price or market price. The liquidation preference is the amount that an annual report states for what preferred holders are owed. The report does not give a market value for the preferred shares of the whole company, and it rarely gives a total call price.
- **Rejected:** always using the balance sheet amount, which can be only the par value. Graham's other method, which values a preferred stock with a high dividend from that dividend, is also not used.
- **Source:** Benjamin Graham, [*The Interpretation of Financial Statements*](https://archive.org/details/interpretationof00grah), chapter 20, page 41: "The simplest rule to follow is to value stocks with preference claims at the highest of their par value, call price, or market price." Using the two amounts that annual reports state is a project choice.

### Unpaid preferred dividends are subtracted

Some preferred shares have cumulative dividends: when the company skips a payment, it still owes it. The amount owed is subtracted together with the preferred shares.

- **Why:** Common holders receive nothing until this debt to the preferred holders is paid.
- **Rejected:** leaving the amount out.
- **Source:** Benjamin Graham, [*The Interpretation of Financial Statements*](https://archive.org/details/interpretationof00grah), chapter 20, page 41: "Where there are preferred dividend arrears, these should be deducted as well in arriving at the book value for common."
- **Limit:** The amount is subtracted when a US company states it for the company as a whole. An amount that a report states only for each series of preferred shares is not found, and neither is the amount of a company that reports under IFRS. Book value is then too high by that amount.

### A company has no preferred shares only when its newest annual report shows it

A stated zero shows it. So does a balance sheet whose equity lines add up without preferred shares, and a report that gives no preferred share, amount or dividend anywhere in its data. See [companies without preferred shares](../FINANCE_MATH.md#companies-without-preferred-shares).

- **Why:** Most companies have none, and each says so in its own way. A mistake here would give a book value that partly belongs to others.
- **Rejected:** taking a missing line as zero without looking further, or using the count of an older report.
- **Source:** No published source. This is a project choice.

### Shares of several classes are counted together

A company can have a class of common shares that is not traded, often held by its founders. Its shares are added to the traded ones, but only when the company reports one figure of earnings per share for all of them.

- **Why:** Each share then has the same claim on the company, so each one counts in book value per share.
- **Rejected:** counting only the traded shares, which would make book value per share too high.
- **Source:** No published source. This is a project choice.
- **Limit:** A company with two traded classes of common shares, such as Alphabet, gets no Graham Number.

### Missing equity lines are used only when the filing supports them

This covers a filing that tags only one of its equity totals. See [equity lines that a filing does not tag](../FINANCE_MATH.md#equity-lines-that-a-filing-does-not-tag).

- **Why:** A guess or a rounding tolerance could hide a part that others own.
- **Rejected:** assuming that nobody else owns a part of the company, or allowing a small difference.
- **Source:** No published source. This is a project choice.

### Book value is divided by the shares at the year-end

The number of common shares is the one at the same date as the balance sheet. When the report gives no number for that date, the one on its cover page is used, and the result shows its date.

- **Why:** Both figures then describe the same day. The cover page gives the closest number when there is none for the year-end.
- **Rejected:** the average number of shares over the year, which [some definitions use](https://www.accountingtools.com/articles/book-value-per-share).
- **Source:** No published source. This is a project choice.
- **Limit:** A cover page number is some weeks newer, so shares bought back or sold in that time change the result slightly.

### A company that reports under IFRS gets a book value only when its share classes can be separated

When the report does not state capital by class in a way that adds up, there is no book value. See [book value per common share](../FINANCE_MATH.md#book-value-per-common-share).

- **Why:** A class of shares that is not stated cannot be taken as zero.
- **Rejected:** treating all share capital as common.
- **Source:** No published source. This is a project choice.

### Zero or negative earnings or book value means the method does not apply

No number is shown.

- **Why:** The square root of a negative product has no meaning, and a loss-making company does not meet the limits that the formula comes from.
- **Rejected:** showing zero, or using the absolute value.
- **Source:** No published source. This is a project choice.

## Related user documentation
<!-- help:exclude -->

- [Graham Growth Value Strategy Guide](GRAHAM_GROWTH.md)
- [Usage Guide](../USAGE.md)
- [Financial Math — Graham Number Strategy](../FINANCE_MATH.md#graham-number-strategy)
- [Glossary](../GLOSSARY.md)
- [Installation & Configuration](../INSTALLATION.md)
