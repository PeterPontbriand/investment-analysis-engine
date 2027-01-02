# Piotroski F-Score Strategy

This implementation follows the Piotroski nine-test structure but substitutes the net change in split-adjusted shares outstanding for the original equity-issuance signal, because issuance cannot be established reliably from structured filings.

The Piotroski F-Score is a deterministic financial-strength screen. It runs nine pass/fail tests on a company's reported financial statements for three consecutive fiscal years and counts the tests passed. The result is a score from 0 to 9, not a valuation, a forecast or an investment recommendation.

## Quick start
<!-- help:exclude -->

```bash
ian piotroski AAPL
```

Inspect the evidence or the machine-readable result:

```bash
ian piotroski AAPL --details
ian piotroski AAPL --diagnostics
ian piotroski AAPL --json
```

### Command options

| Option | Purpose |
|---|---|
| `--as-of DATE_OR_TIMESTAMP` | Set a point-in-time information boundary. Only annual reports accepted by SEC at or before it are used. |
| `--no-cache` | Bypass the cache for this run. |
| `--details` | Show each test's operands with their fiscal year-end and value. |
| `--diagnostics` | Show where each operand came from (provider field, accession and filing date) and how the fiscal year-ends were found. |
| `--json` | Emit the complete versioned typed result. |
| `--save-run` | Persist this attempt as a durable Analysis Run. |

The method has no tunable choice, so the strategy has no settings file and no watchlist options of its own. Run `ian piotroski --help` for the command's current option help. The three presentation switches are mutually exclusive.

## What the strategy calculates

The strategy reads the statements from SEC EDGAR, finds the company's latest annual report at the boundary and scores that year against the two years before it.

Year *t* is the fiscal year of the latest annual report at the boundary; *t−1* and *t−2* are the two years before it. Each test is a strict comparison on unrounded values:

| # | Group | Test | Passes when |
|---|---|---|---|
| 1 | Profitability | Positive ROA | net income of *t* ÷ total assets at *t−1* is greater than zero |
| 2 | Profitability | Positive CFO | operating cash flow of *t* ÷ total assets at *t−1* is greater than zero |
| 3 | Profitability | Improving ROA | ROA of *t* is greater than ROA of *t−1* |
| 4 | Profitability | Cash exceeds income | operating cash flow of *t* is greater than net income of *t* |
| 5 | Leverage and liquidity | Falling leverage | long-term debt ÷ average total assets fell, or long-term debt is zero in both years |
| 6 | Leverage and liquidity | Improving liquidity | the current ratio at *t* is greater than at *t−1* |
| 7 | Leverage and liquidity | No dilution | shares outstanding at *t* are not more than at *t−1* |
| 8 | Efficiency | Improving margin | gross margin of *t* is greater than that of *t−1* |
| 9 | Efficiency | Improving turnover | sales ÷ total assets at the start of the year is greater than the year before |

An unchanged ratio earns no point in any test but 5 (zero debt) and 7. See [Financial Math & Data Conventions](../FINANCE_MATH.md#piotroski-f-score-strategy) for the normative definitions, the conventions the method fixes and the edge-case rules.

## Reading the result

```text
Apple Inc. (AAPL) — Piotroski F-Score: 7 of 9 (complete)
Fiscal year-end: 2024-09-28 · 10-K 0000320193-24-000123 · us-gaap
Industry class: manufacturer (SIC code as filed)
Profitability
  1 Positive ROA          pass         ROA 26.59% > 0
  2 Positive CFO          pass         CFO / assets 33.54% > 0
  3 Improving ROA         fail         ROA 26.59%, prior 27.50%
  4 Cash exceeds income   pass         CFO 118,254,000,000 USD > net income 93,736,000,000 USD
Leverage and liquidity
  5 Falling leverage      pass         long-term debt / assets 26.94%, prior 29.80%
  6 Improving liquidity   fail         current ratio 0.87x, prior 0.99x
  7 No dilution           pass         shares 15,116,786,000, prior 15,550,061,000
Efficiency
  8 Improving margin      pass         gross margin 46.21%, prior 44.13%
  9 Improving turnover    pass         asset turnover 1.11x, prior 1.09x
```

Percentages and multiples are shown with two decimals; when two compared values would look equal at two decimals but differ, both are shown with more digits so the comparison can be seen.

### Complete and partial scores

A score is **complete** when all nine tests could be decided. A test that cannot be decided is **unavailable**, never a fail: its line shows `unavailable` and the reason. A score is **partial** when six to eight tests are available. The application always shows it as "*x* of *n*" with the unavailable tests named, never as a bare number and never as "*x* of 9":

```text
MNST — Piotroski F-Score: 5 of 6 (partial: tests 1, 3, 4 unavailable)
Fiscal year-end: 2025-12-31 · 10-K 0001104659-26-020831 · us-gaap
Industry class: manufacturer (SIC code as filed)

Profitability
  1 Positive ROA          unavailable  Net income for 2025-12-31 is unavailable: The filings report none for that fiscal year.
  2 Positive CFO          pass         CFO / assets 27.18% > 0
  3 Improving ROA         unavailable  Net income for 2025-12-31 is unavailable: The filings report none for that fiscal year.
  4 Cash exceeds income   unavailable  Net income for 2025-12-31 is unavailable: The filings report none for that fiscal year.
Leverage and liquidity
  5 Falling leverage      pass         long-term debt / assets 0.00%, prior 4.30%
  6 Improving liquidity   pass         current ratio 3.70x, prior 3.32x
  7 No dilution           fail         shares 978,113,000, prior 973,079,000
Efficiency
  8 Improving margin      pass         gross margin 55.85%, prior 54.04%
  9 Improving turnover    pass         asset turnover 1.07x, prior 0.77x

Note: The usual reading of high and low scores applies to complete scores only.
Source: SEC EDGAR; latest evidence available 2026-02-27
Limitation: Follows the Piotroski nine-test structure, with the net change in shares outstanding in place of the paper's equity-issuance test; not an investment recommendation.
```

The title shows the instrument name before the ticker, as in "Apple Inc. (AAPL)", when the instrument profile gives one; the example above shows the ticker alone because no profile is attached to it.

Below the tests, the command line explains each unavailable test in the four parts of [why a result can be unavailable](../GLOSSARY.md#unavailable-by-design): what the test needs, what was found, why the test has no result, and what you can do. The JSON document carries the same four parts in the `explanation` of each unavailable test, and `null` for a test that was decided.

With fewer than six available tests there is no score. The usual reading of the scale applies to complete scores only: a high score (8 or 9) is conventionally read as financial strength and a low score (0 or 1) as weakness. A partial score gets a note saying so and is not ranked against complete scores.

In a side-by-side comparison of runs the strategy offers two cells. The **Score** cell shows "7 of 9", or "5 of 6" for a partial score. The **Completeness** cell shows "complete" or "partial (1, 3, 4 unavailable)". The comparison also shows the fiscal year-end and the taxonomy of the filing.

The strategy scores only the latest annual report at the boundary. If that year's inputs are missing, the affected tests are unavailable; an older year is never scored in its place.

#### On the command line
<!-- help:exclude -->

`ian runs compare` shows the two cells side by side.

## Industry class

The industry class comes from the SIC code on the annual report the score rests on, as filed, never from the company's current code. Some tests do not fit a financial company, so a financial issuer is scored with a warning: its gross-margin and current-ratio tests are typically unavailable. If the class cannot be established, the strategy still runs and a warning says why. The annual report can be stale: the next one is overdue at the as-of date and none is filed. In this case the score and its status do not change. A warning gives the fiscal year, the form and the latest date that the next report was due. The result also shows the anchor filing (see [anchor filing](../GLOSSARY.md#anchor-filing)). An ETF is not scored: the run is reported as not applicable.

## Presentation modes
<!-- help:exclude -->

| Mode | Content |
|---|---|
| Concise (default) | The score, the fiscal year-end and filing, the industry class, the nine tests and the source. |
| `--details` | Adds each test's operands with their fiscal year-end and value. |
| `--diagnostics` | Adds the provider field, accession and filing date of every operand and the notes on how the inputs were assembled. |
| `--json` | The complete versioned typed result. |

## Data sources

All inputs come from SEC EDGAR structured filings: balance-sheet values at three fiscal year-ends, annual income and cash-flow values for two, common shares outstanding at two year-ends and the as-filed SIC code. The fiscal year-ends are found from the periods the filings report, not from filing dates. A company filing under IFRS has no long-term-debt mapping, so test 5 is unavailable for it. The strategy uses no market data and no quote.

## Limitations

- **Dilution is net.** Test 7 compares share counts. A company can issue shares and still pass when buybacks exceed issuance, as Apple did in fiscal 2024. The two counts are compared only when both come from the same filing and the same path, so a company whose prior-year count comes from an earlier filing has test 7 unavailable.
- **Net income is as reported.** The paper uses income before extraordinary items; net income is the modern equivalent. A company that does not tag net income has tests 1, 3 and 4 unavailable.
- **A screen, not a recommendation.** A pass or fail on a test is a statement about reported statements, not about price, scarcity or durability.

## Watchlist options
<!-- help:exclude -->

`watchlist add-selection piotroski` accepts only the options every strategy takes, `--as-of` and `--no-cache`: the method has no tunable choice. It always uses SEC EDGAR data, matching the direct `piotroski` command. See [Local Research Workspace](../WORKSPACE.md#strategies-and-their-watchlist-options) for the command that takes them.

## Design decisions

These are the choices that can change an F-Score or whether you get one. The choices that other strategies share are under [shared design decisions](../FINANCE_MATH.md#shared-design-decisions).

### The score counts Piotroski's nine tests, and each test counts the same

- **Why:** This is how Piotroski built the score. Nine simple signals are easy to check one by one.
- **Rejected:** giving some tests more weight, or adding tests.
- **Source:** [Joseph Piotroski, "Value Investing: The Use of Historical Financial Statement Information to Separate Winners from Losers", 2000](https://test2.ivey.uwo.ca/media/3775523/value_investing_the_use_of_historical_financial_statement_information.pdf), pages 7 to 9.
- **Limit:** Piotroski studied companies with a low share price relative to their book value. For other companies, the score says less about future returns.

### Income is the net income that the company reports

Piotroski used income before extraordinary items. US accounting rules no longer have that category.

A company that labels only its income for common shareholders has that figure used instead.

- **Why:** Net income is the same figure for a company with no extraordinary items, and almost every company reports it.
- **Rejected:** income from continuing operations, which many companies do not report.
- **Source:** [Joseph Piotroski, "Value Investing: The Use of Historical Financial Statement Information to Separate Winners from Losers", 2000](https://test2.ivey.uwo.ca/media/3775523/value_investing_the_use_of_historical_financial_statement_information.pdf), page 7: "net income before extraordinary items." [The Journal of Accountancy](https://www.journalofaccountancy.com/news/2015/jan/gaap-extraordinary-items-201511630.html) reported in 2015 that a new standard "eliminates the concept of extraordinary items from GAAP."

### Returns and turnover are divided by the assets at the start of the year

- **Why:** It compares what a company earned with the assets that it had to work with.
- **Rejected:** average assets over the year.
- **Source:** [Joseph Piotroski, "Value Investing: The Use of Historical Financial Statement Information to Separate Winners from Losers", 2000](https://test2.ivey.uwo.ca/media/3775523/value_investing_the_use_of_historical_financial_statement_information.pdf), page 7: "scaled by beginning-of-the-year total assets." One table in the paper uses average assets for turnover. The application follows the paper's description of the method.

### The debt test uses long-term debt, including the part due within a year

The debt is divided by the average of the assets at the start and the end of the year. Short-term loans and leases are not counted.

- **Why:** This is Piotroski's definition.
- **Rejected:** total debt.
- **Source:** [Joseph Piotroski, "Value Investing: The Use of Historical Financial Statement Information to Separate Winners from Losers", 2000](https://test2.ivey.uwo.ca/media/3775523/value_investing_the_use_of_historical_financial_statement_information.pdf), page 8: "the historical change in the ratio of total long-term debt to average total assets." The note to table 1 adds "the portion of long-term debt classified as current." Leaving out leases is a project choice.

### A company with no long-term debt in both years passes the debt test

- **Why:** The test looks for a company that depends more on debt than before. A company with none does not.
- **Rejected:** a fail because the ratio did not go down.
- **Source:** [Joseph Piotroski, "Value Investing: The Use of Historical Financial Statement Information to Separate Winners from Losers", 2000](https://test2.ivey.uwo.ca/media/3775523/value_investing_the_use_of_historical_financial_statement_information.pdf), page 8: the signal is one when the ratio "fell" and zero when it "rose." The rule for a company with no debt is a project choice.

### The dilution test compares the number of shares

Piotroski asks whether the company issued common shares. Here, a company passes when it has no more shares than a year before.

- **Why:** Filings do not reliably separate a share sale from shares that employees receive. A test of all issued shares would fail most large companies every year.
- **Rejected:** a fail for every company that reports money from issuing shares.
- **Source:** [Joseph Piotroski, "Value Investing: The Use of Historical Financial Statement Information to Separate Winners from Losers", 2000](https://test2.ivey.uwo.ca/media/3775523/value_investing_the_use_of_historical_financial_statement_information.pdf), page 9: the signal is one "if the firm did not issue common equity." Comparing share counts is a project choice.
- **Limit:** A company can sell new shares and still pass, when it buys back at least as many.

### A figure that did not change earns no point

The debt and dilution tests above have their own rules.

- **Why:** Piotroski gives a point for an improvement, and no change is not one.
- **Rejected:** allowing a small tolerance.
- **Source:** [Joseph Piotroski, "Value Investing: The Use of Historical Financial Statement Information to Separate Winners from Losers", 2000](https://test2.ivey.uwo.ca/media/3775523/value_investing_the_use_of_historical_financial_statement_information.pdf), page 9: the liquidity signal is one "if the firm's liquidity improved, zero otherwise."

### A score needs at least six of the nine tests

A score from six to eight tests is called partial, and its maximum is the number of tests that could be decided.

- **Why:** A missing figure is not a failed test. With fewer than six tests, the score says too little.
- **Rejected:** counting a missing test as failed, or scaling a partial score up to nine.
- **Source:** No published source. This is a project choice.

### A bank or an insurer gets a score with a warning

- **Why:** Most tests still have a meaning, but such a company usually reports no gross margin and no current ratio.
- **Rejected:** refusing a score, or giving no warning.
- **Source:** No published source. This is a project choice.

## Related documentation
<!-- help:exclude -->

- [Financial Math & Data Conventions](../FINANCE_MATH.md#piotroski-f-score-strategy) — normative formulas and conventions.
- [Glossary](../GLOSSARY.md#piotroski-strategy) — terms used in this guide.
- [Analysis strategy guides](README.md)
