# Market Beta Strategy

Market beta measures how strongly an investment's monthly returns moved with a benchmark's monthly returns. A beta of 1 means that the investment moved, on average, as much as the benchmark. A beta of 1.5 means that it moved one and a half times as much. A beta of 0.5 means that it moved half as much. A negative beta means that it tended to move the other way.

The strategy reads daily price histories only. It reads no SEC data, so it also works for an ETF and for a company that files only in Canada. The result describes past months. It is not a forecast, a valuation or an investment recommendation.

## Quick start
<!-- help:exclude -->

```bash
ian beta AAPL
```

Measure in Canadian dollars against the Canadian default benchmark, or choose the benchmark and the window:

```bash
ian beta AAPL --return-currency CAD
ian beta SHOP.TO --benchmark SPY --return-currency USD
ian beta MSFT --periods 36 --minimum-periods 24
```

Inspect the evidence or the machine-readable result:

```bash
ian beta AAPL --details
ian beta AAPL --diagnostics
ian beta AAPL --json
```

### Command options

| Option | Purpose |
|---|---|
| `--periods N` | The calendar months of the window, from 24 to 120. The window ends with the last complete month. |
| `--minimum-periods N` | The fewest months with a return for both the investment and the benchmark, from 12 up to the window. |
| `--benchmark TICKER` | The benchmark ticker. Left out, it follows the return currency. |
| `--return-currency USD\|CAD` | The currency the returns are measured in. Left out, it is the investment's quote currency. |
| `--as-of DATE_OR_TIMESTAMP` | Set a point-in-time information boundary. Only months that ended before it are used. |
| `--no-cache` | Bypass the historical price cache for this run. |
| `--details` | Show the monthly return pairs, the months left out and each converted month-end close. |
| `--diagnostics` | Show how the result was assembled. |
| `--json` | Emit the complete versioned typed result. |
| `--save-run` | Persist this attempt as a durable Analysis Run. |

Run `ian beta --help` for the command's current option help. The three presentation switches are mutually exclusive.

## What the strategy calculates

The strategy reads the daily adjusted closes of the investment and of the benchmark. An adjusted close includes splits and dividends, so a return from it is a total return. For each calendar month, the strategy takes the adjusted close of the month's last trading day. The return of a month is the simple return from the previous month's close to that month's close.

The strategy pairs the two series by calendar month, not by exact date. A month with no close breaks the chain: the return into that month and the return out of it are both missing. A month is used only when both the investment and the benchmark have a return for it.

From the month pairs, the strategy calculates these values:

| Value | Meaning |
|---|---|
| Beta | The ordinary least-squares slope of the investment's returns on the benchmark's returns: their sample covariance divided by the benchmark's sample variance. This is "raw beta". |
| Adjusted beta | 0.67 × beta + 0.33. This Blume adjustment moves the beta one third of the way toward 1, because measured betas tend to move toward 1 over time. |
| Correlation | How closely the month pairs follow a straight line, from −1 to 1. |
| R-squared | The square of the correlation: the share of the investment's monthly variation that the benchmark's returns explain. |
| Standard error of beta | How precisely the months determine the beta. A beta ± two standard errors is a rough range for the true value. |

The returns are total returns. No risk-free rate is subtracted, and no intercept ("alpha") is reported. See [Financial Math & Data Conventions](../FINANCE_MATH.md#market-beta-strategy) for the normative formulas and the edge-case rules.

### The window

The window is a number of calendar months, 60 by default. It ends with the last complete month before the boundary: a month is complete when its last day is before the boundary's date. A run on 2025-01-15 therefore ends with December 2024. A daily close from a trading session that may not have ended is never used.

A price history that fails a data-quality check makes the beta unavailable, with a reason and no reason code. A newest day, at most five days old, that has no open, high, low or close yet is left out and does not fail the check.

If fewer months than the minimum have a return for both series, the beta is unavailable with the reason `insufficient_history`. The minimum is 36 months by default. If some months of the window are missing but enough remain, the beta uses the remaining months, and a warning says how many months it used.

### The benchmark

The benchmark is one ticker, read in the same way as the investment. If you name none, the default follows the return currency: SPY for US dollars and XIC.TO for Canadian dollars. The result records the benchmark and whether it was the default. An ETF's adjusted close includes its distributions, so its returns are on the same basis as the investment's. An index level such as the S&P 500 index has no dividends, so the strategy does not use it as a default.

### The return currency

The returns are measured in one currency. You can name US dollars or Canadian dollars. If you name none, it is the investment's [quote currency](../GLOSSARY.md#quote-currency). A series whose quote currency differs from the return currency is converted month by month before its returns are calculated. For example, a Canadian investor can measure `AAPL` in Canadian dollars against XIC.TO.

Each month-end close is converted with the [Bank of Canada daily average rate](../GLOSSARY.md#bank-of-canada-daily-rate) of the close's own day, or the latest earlier rate that is at most 7 days older. A rate is used only if it was published before the boundary. The Bank of Canada series starts on 2017-01-03, so a month-end close before that date has no rate, and its months are missing. A month-end close without a usable rate breaks the chain in the same way as a month without a close.

The beta is unavailable with the reason `incompatible_currency` in these cases: a series needs a conversion between other currencies than US and Canadian dollars; no rate could be read for any of a series' month-end closes; or the return currency has no default benchmark and you named none. An investment quoted in another currency can still be measured in that currency against a benchmark that you name in the same currency, because no conversion is needed.

## Reading the result

The example below uses synthetic prices from the test fixtures. It does not describe a real investment.

```text
BETAX — Market beta: 1.12 (adjusted 1.08) against SPY
Window: 2023-01 to 2024-12 · 24 months, 24 with both returns (minimum 12) · returns in USD · benchmark SPY (default)
Correlation 0.96 · R-squared 0.92 · standard error of beta 0.07
Adjusted beta = 0.67 × beta + 0.33 (Blume adjustment toward 1)
Source: Yahoo Finance (adjusted daily closes)
Limitation: Beta describes how the investment's monthly returns moved with the benchmark's in past months. It measures only the part of the risk that moves with that market, it changes over time, and it is not a forecast or an investment recommendation.
```

A beta is one number or none. A missing price is never replaced by zero, and a missing month never becomes a two-month return.

A beta with a low R-squared describes a weak relationship: the benchmark explains little of the investment's movement. A large standard error means that the months do not determine the beta well. A beta measured against one benchmark is not comparable with a beta measured against another, or over another window.

A run that has a beta can still have no correlation, R-squared or standard error. An example is an investment whose price did not move in the window. The run then explains each missing statistic in the four parts of [why a result can be unavailable](../GLOSSARY.md#unavailable-by-design).

In a side-by-side comparison of runs, the strategy offers three cells. The **Beta** cell shows the raw beta. The **Adjusted beta** cell shows the adjusted value. The **Benchmark** cell shows the benchmark ticker.

#### On the command line
<!-- help:exclude -->

`ian runs compare` shows the three cells side by side.

## Presentation modes
<!-- help:exclude -->

| Mode | Content |
|---|---|
| Concise (default) | The beta and adjusted beta, the benchmark, the window, the correlation, R-squared, the standard error, warnings and the sources. |
| `--details` | Adds each month's pair of returns, the months without a return and why, and each converted month-end close with its rate and the rate's date. |
| `--diagnostics` | Adds the execution status and the notes from the assembly of the inputs. |
| `--json` | The complete versioned typed result. |

## Data sources

The daily adjusted closes of the investment and of the benchmark come from the default price source. The exchange rates come from the Bank of Canada. The Bank of Canada does not endorse this application. A beta derived from the price source's data has the [license class](../GLOSSARY.md#license-class) of that data.

## Limitations

- **Past months only.** Beta describes how the investment moved with the benchmark in the window. It changes over time.
- **Market risk only.** Beta measures only the part of the movement that follows the benchmark. An investment with a low beta can still be very volatile.
- **One benchmark.** The value depends on the benchmark. A blended benchmark is not supported.
- **Total returns.** No risk-free rate is subtracted, so the result is a total-return beta.
- **Two currencies.** Only US and Canadian dollars are converted.

## Settings
<!-- help:exclude -->

The defaults ship with the application and may be overridden key by key in the strategy's settings file, `strategies/beta.toml` in your settings folder. See [Strategy settings files](../INSTALLATION.md#strategy-settings-files).

| Key | Default | Meaning |
|---|---|---|
| `periods` | 60 | The calendar months of the window, from 24 to 120. |
| `minimum_periods` | 36 | The fewest months with a return for both series, from 12 up to `periods`. |
| `usd_benchmark` | `SPY` | The default benchmark for returns in US dollars. |
| `cad_benchmark` | `XIC.TO` | The default benchmark for returns in Canadian dollars. |

## Watchlist options
<!-- help:exclude -->

`watchlist add-selection beta` accepts `--periods`, `--minimum-periods`, `--benchmark`, `--return-currency`, `--as-of` and `--no-cache`. A window value that you leave out takes the value in the Market beta settings, and the selection keeps it. A benchmark that you leave out is chosen from the settings each time the selection runs, because it depends on the return currency. See [Local Research Workspace](../WORKSPACE.md#strategies-and-their-watchlist-options) for the command that takes them.

## Design decisions

These are the choices that can change a beta or whether you get one. The choices that other strategies share are under [shared design decisions](../FINANCE_MATH.md#shared-design-decisions).

### Beta is the slope of the line that fits the monthly returns best

The line is fitted with [ordinary least squares](../FINANCE_MATH.md#market-beta-strategy), the usual method.

- **Why:** This is the standard definition of beta.
- **Rejected:** averaging the ratio of the two returns, which a single quiet month can distort.
- **Source:** [Wikipedia, "Beta (finance)"](https://en.wikipedia.org/wiki/Beta_(finance)): beta is "defined by (and best obtained via) a linear regression" of the investment's returns on those of the market.

### The returns are monthly, over five years

You can choose a window from 24 to 120 months. At least 36 months are needed unless you choose otherwise.

- **Why:** Monthly returns over several years are a common choice. They are less disturbed by the different trading hours and holidays of two markets than daily returns.
- **Rejected:** daily or weekly returns.
- **Source:** [Wikipedia, "Beta (finance)"](https://en.wikipedia.org/wiki/Beta_(finance)): the line can be fitted "on 1–5 years worth of daily, weekly or monthly stock returns." Sixty months and the minimum of 36 are project choices.
- **Limit:** Research finds that daily returns predict future betas better than monthly returns do. See [Levi and Welch, "Best Practice for Cost-of-Capital Estimates", 2017](https://www.cambridge.org/core/services/aop-cambridge-core/content/view/AD8B94381E86DCD7F03A73E1DF472BF4/S0022109017000114a.pdf/best_practice_for_costofcapital_estimates.pdf).

### Returns include dividends and are not reduced by a risk-free rate

- **Why:** Dividends are part of what an investor earns. Subtracting a risk-free rate needs another data source and usually changes beta very little.
- **Rejected:** price changes only, or returns above a risk-free rate.
- **Source:** [McGraw-Hill, "How to estimate beta"](https://highered.mheducation.com/sites/dl/free/0077151569/977773/c09a_How_to_estimate_beta.pdf) describes both ways and says that the resulting betas are "generally very similar."

### The adjusted beta moves the beta one third of the way toward 1

Both numbers are shown. The adjusted beta is 0.67 times the beta, plus 0.33.

- **Why:** Measured betas tend to move toward 1 over time. Marshall Blume described this in the 1970s. The two weights are a rounded form that data services use.
- **Rejected:** showing only one of the two numbers, or estimating new weights.
- **Source:** [Corporate Finance Institute, "Adjusted Beta"](https://corporatefinanceinstitute.com/resources/valuation/adjusted-beta/), for Blume's method and for the weights that Bloomberg uses.

### The default benchmark is a fund that follows the broad stock market

It is SPY for returns in US dollars and XIC.TO for returns in Canadian dollars. You can name another one.

- **Why:** The price history of a fund includes its dividends. That of an index usually does not, and the returns would then not be comparable.
- **Rejected:** an index as the default.
- **Source:** [Wikipedia, "Beta (finance)"](https://en.wikipedia.org/wiki/Beta_(finance)) names the S&P 500 as the usual benchmark. SPY follows that index. Choosing these two funds is a project choice.

### A missing month is left out and never filled in

- **Why:** An estimated price would add a return that did not happen.
- **Rejected:** using the last known price, or one return for two months.
- **Source:** No published source. This is a project choice.

### Prices in another currency are converted before the returns are calculated

Only Canadian and US dollars are converted, with the daily rate of the Bank of Canada.

- **Why:** You then see the movement that an investor in that currency had, including changes of the exchange rate.
- **Rejected:** comparing returns in two different currencies.
- **Source:** No published source. This is a project choice.

## Related documentation
<!-- help:exclude -->

- [Financial Math & Data Conventions](../FINANCE_MATH.md#market-beta-strategy) — normative formulas and conventions.
- [Glossary](../GLOSSARY.md#beta-strategy) — terms used in this guide.
- [Analysis strategy guides](README.md)
