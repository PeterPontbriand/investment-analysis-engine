# Portfolio Beta Strategy

Portfolio beta measures how strongly your whole portfolio's monthly returns moved with a benchmark's monthly returns. A beta of 1 means that the portfolio moved, on average, as much as the benchmark. A beta of 1.2 means that it moved one and one fifth times as much. A beta of 0.5 means that it moved half as much.

The strategy takes the [market beta](BETA.md) of each holding, weights the holdings by their value, and measures the portfolio's returns on the months that every holding and the benchmark share. It reads daily price histories only, so it also works for ETFs and for companies that file only in Canada. The result describes past months. It is not a forecast, a valuation or an investment recommendation.

## Quick start
<!-- help:exclude -->

A real portfolio has many holdings, and nobody should type it by hand. An app that already holds your holdings sends the portfolio to the engine through the [local HTTP API](../API.md#portfolio-analyses), as a background job. Investment Analysis Portfolio is that app for the Investment Analysis Suite. The command described here is for trying the strategy on a small sample of two or three holdings, and for scripts that already produce the portfolio file.

For a sample, write the portfolio in a JSON file. Each line has your own reference, a ticker (or `null` for a holding with no ticker), the currency of its value, and its value in that currency. Cash is listed by currency.

```json
{
  "return_currency": "CAD",
  "lines": [
    { "reference": "a1", "label": "Core fund", "ticker": "XIC.TO", "currency": "CAD", "value": "6000.00" },
    { "reference": "a2", "ticker": "AAPL", "currency": "USD", "value": "3000.00" }
  ],
  "cash": [{ "currency": "CAD", "amount": "500.00" }]
}
```

Then run the command with the file:

```bash
ian portfolio-beta --request portfolio.json
```

Choose the window or the benchmark, or inspect the evidence or the machine-readable result:

```bash
ian portfolio-beta --request portfolio.json --periods 36 --minimum-periods 24
ian portfolio-beta --request portfolio.json --benchmark SPY
ian portfolio-beta --request portfolio.json --details
ian portfolio-beta --request portfolio.json --json
```

The command reads one price history for each holding, so it takes longer than a single beta. It prints one progress line for each holding on the error stream.

### Command options

| Option | Purpose |
|---|---|
| `--request FILE` | The JSON file with the return currency, the lines and the cash. Required. |
| `--periods N` | The calendar months of the window, from 24 to 120. The window ends with the last complete month. |
| `--minimum-periods N` | The fewest months that every included holding and the benchmark share, from 12 up to the window. |
| `--benchmark TICKER` | The benchmark ticker. Left out, it follows the return currency. |
| `--as-of DATE_OR_TIMESTAMP` | Set a point-in-time information boundary. Only months that ended before it are used. |
| `--no-cache` | Bypass the historical price cache for this run. |
| `--save` | Keep the completed analysis as a saved portfolio analysis, and print its ID on the error stream. The saved analysis keeps your portfolio as you wrote it. |
| `--details` | Show each holding's weight, beta and contribution, and the month pairs of the portfolio. |
| `--diagnostics` | Show how the result was assembled. |
| `--json` | Emit the complete versioned typed result. |

A saved analysis stays in the active workspace's database. The [local HTTP API](../API.md#portfolio-analyses) lists and reads saved portfolio analyses, and the same API runs an analysis for an app, as a background job. Run `ian portfolio-beta --help` for the command's current option help. The three presentation switches are mutually exclusive.

## What the strategy calculates

Every amount is converted into one return currency, US or Canadian dollars, with the [Bank of Canada daily average rate](../GLOSSARY.md#bank-of-canada-daily-rate). The rate is the latest one dated before the boundary's calendar day, so that the rate of a day is never used on the day it is published.

For each holding, the strategy calculates the holding's market beta over the window, with the same monthly returns, window and conversion as the [Market Beta Strategy](BETA.md). A holding's weight is its converted value divided by the total converted value of the included holdings. The portfolio's return in a month is the sum of each holding's weight times its return in that month. The weights are fixed: they are the weights at the time of the run, applied to every month of the window.

The strategy fits the portfolio's returns on the benchmark's returns on the [common months](../GLOSSARY.md#portfolio-common-months), the months in which the benchmark and every included holding have a return. The fit gives the beta, the adjusted beta, the correlation, the R-squared and the standard error, as for a single investment.

### Cash

Cash has a beta of 0, because it does not move with the benchmark. The result shows two betas. The beta of the invested part describes the included holdings. The beta of the whole portfolio is the first one scaled by the invested share of the whole value, cash included. The correlation and the R-squared describe the invested part only.

### Coverage and left-out holdings

A holding that cannot be included is [left out](../GLOSSARY.md#portfolio-left-out-holding) with its reason, and it is never replaced by a guess. A holding with no ticker, such as a bond or a GIC, is left out. A line that you mark as left out is left out. A holding with too little price history, or whose price data or exchange rate is missing, is left out.

The [coverage](../GLOSSARY.md#portfolio-coverage) is the share of the holdings' value that is in the beta. A beta with low coverage describes only a small part of the portfolio. The result lists each left-out holding with its value and its reason.

### When the common months are too few

A holding with a short history shortens the common months for the whole portfolio. If fewer months than the minimum remain, the beta is unavailable with the reason `insufficient_common_months`. The result then names the holdings that cost the most months, and the number of common months there would be without each of them, so that you can choose to leave one out.

### The benchmark

The benchmark is one ticker. If you name none, the default follows the return currency: SPY for US dollars and XIC.TO for Canadian dollars, as for the Market Beta Strategy.

## Reading the result

The example below uses synthetic prices from the test fixtures. It does not describe a real portfolio.

```text
Portfolio beta against SPY (default)
Window: 2024-12 to 2026-11 · 24 months, 24 common · returns in USD
Beta of the whole portfolio, cash included: 0.84 (adjusted 0.86)
Beta of the invested part: 0.92 (adjusted 0.95)
Cash is 9.1% of the portfolio and has a beta of 0.
Correlation 0.84 · R-squared 0.71
Coverage: 95.2% of the holdings' value is in the beta (10,000.00 USD of 10,500.00 USD)
  Left out: d (no_ticker): The holding has no ticker.
Warning: 1 holding(s) are left out of the beta; see the left-out list.
```

A beta with a low R-squared describes a weak relationship: the benchmark explains little of the portfolio's movement. A large standard error means that the months do not determine the beta well. A beta measured against one benchmark is not comparable with a beta measured against another, or over another window.

#### On the command line
<!-- help:exclude -->

The three presentation modes show the beta and the coverage first. Details adds each holding's weight, beta and contribution, and the month pairs of the portfolio.

## Data sources

The daily adjusted closes of every holding and of the benchmark come from the default price source. The exchange rates come from the Bank of Canada. The Bank of Canada does not endorse this application. A beta derived from the price source's data has the [license class](../GLOSSARY.md#license-class) of that data, and the whole result carries it.

## Limitations

- **Past months only.** Beta describes how the portfolio's holdings moved with the benchmark in the window. It changes over time.
- **Fixed weights.** The weights are those of the run, applied to every month. The portfolio's actual past weights are not known to the strategy.
- **Market risk only.** Beta measures only the part of the movement that follows the benchmark.
- **One benchmark.** The value depends on the benchmark. A blended benchmark is not supported.
- **Total returns.** No risk-free rate is subtracted.
- **Two currencies.** Only US and Canadian dollars are converted. A holding in another currency is left out.
- **Holdings need a ticker.** A holding without a price history cannot be measured.

## Settings
<!-- help:exclude -->

The defaults ship with the application and may be overridden key by key in the strategy's settings file, `strategies/portfolio-beta.toml` in your settings folder. See [Strategy settings files](../INSTALLATION.md#strategy-settings-files). The default benchmarks are those of the Market beta settings.

| Key | Default | Meaning |
|---|---|---|
| `periods` | 60 | The calendar months of the window, from 24 to 120. |
| `minimum_periods` | 36 | The fewest common months, from 12 up to `periods`. |

## Design decisions

These are the choices that can change a portfolio's beta or whether you get one. The choices that other strategies share are under [shared design decisions](../FINANCE_MATH.md#shared-design-decisions). The choices for monthly returns, the adjusted beta, the benchmark and currencies are those of [market beta](BETA.md#design-decisions).

### Each holding counts by its value today

- **Why:** A large holding moves the portfolio more than a small one.
- **Rejected:** counting every holding the same.
- **Source:** [Nasdaq, "Portfolio beta"](https://www.nasdaq.com/glossary/p/portfolio-beta): "the weighted sum of the individual asset betas." [Wall Street Prep](https://www.wallstreetprep.com/knowledge/portfolio-beta/) takes each weight from the market value of the investment.

### Today's weights are used for every past month

The result answers how the portfolio that you hold now would have moved.

- **Why:** You want to know about the portfolio that you have, not the one that you had.
- **Rejected:** rebuilding your past portfolios from your transactions.
- **Source:** No published source. This is a project choice.
- **Limit:** It is not the beta that your portfolio really had in the past.

### The beta is measured on months that all holdings share

When too few months are left, the result names the holdings that cost the most months.

- **Why:** The beta, the R-squared and the standard error then all describe the same months.
- **Rejected:** adding up betas that were measured over different periods.
- **Source:** No published source. This is a project choice.
- **Limit:** One holding with a short history shortens the period for the whole portfolio.

### Cash has a beta of zero

The result shows the beta of the invested part, and the beta of the whole portfolio with cash included.

- **Why:** The value of cash does not move with the stock market.
- **Rejected:** leaving cash out without saying so.
- **Source:** No published source. This is a project choice.

### A holding that cannot be measured is left out and listed

The coverage shows how much of the value of your holdings is in the beta.

- **Why:** A guessed beta would hide that something is missing.
- **Rejected:** giving such a holding a beta of 1 or 0.
- **Source:** No published source. This is a project choice.

## Related documentation
<!-- help:exclude -->

- [Financial Math & Data Conventions](../FINANCE_MATH.md#portfolio-beta-strategy) — normative formulas and conventions.
- [Glossary](../GLOSSARY.md#portfolio-beta-strategy) — terms used in this guide.
- [Market Beta Strategy](BETA.md) — the beta of one investment.
- [Analysis strategy guides](README.md)
