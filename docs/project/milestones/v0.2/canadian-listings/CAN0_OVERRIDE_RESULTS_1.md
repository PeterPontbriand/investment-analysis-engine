# CAN.0 - Identifier-override results

Run 2026-12-04 19:25 UTC by `scripts/can0_override_check.ps1`.
Note: the first run's Graham Growth lines show a missing-option error because the script did not yet pass that strategy's required inputs; the second file repeats them with the inputs. Two symbols that the console captured in a different encoding were restored.

Protocol question 5: [CAN0_EVIDENCE_PROTOCOL.md](CAN0_EVIDENCE_PROTOCOL.md).

## Without the override file

### NTR.TO

#### `ian momentum NTR.TO` (exit code 0)

```text
Nutrien Ltd. (NTR.TO) — Momentum
Status: Bullish Trend
Price used (adjusted Close): 97.48 CAD
50-day SMA: 98.30 CAD
200-day SMA: 97.89 CAD
RSI (14 observations): 46.75
SMA spread: 0.40 CAD (0.41%)
Signal: 50-day SMA is above the 200-day SMA, indicating bullish price momentum
Data: Yahoo Finance · daily · through 2026-12-04
Limitation: SMA momentum describes recent price trend; it is not a valuation, fundamental-quality conclusion, or investment recommendation.

```

#### `ian graham-number NTR.TO` (exit code 1)

```text
SEC EDGAR answered a test request normally. The failure may be specific to this request.
Nutrien Ltd. (NTR.TO) — Graham Number
Graham Number could not be calculated.
Status: input unavailable
Reason: SEC EDGAR's ticker list does not include NTR.TO, so the company's financial statements could not be read from SEC filings. SEC EDGAR lists companies under their US ticker symbols only.
What the analysis needs: The Graham Number reads earnings and book value from the company's latest annual report filed by the analysis date, so it first needs that report.
What was found: SEC EDGAR gave no latest annual report for Nutrien Ltd. under this ticker.
Why there is no result: A missing value is never replaced by zero or an estimate: a guessed figure would give a result that looks precise but is not.
What you can do: Check the ticker. SEC EDGAR lists companies under their US ticker symbols only, so a company listed outside the United States is found there only by its US ticker.

Price comparison was not performed because the Graham Number could not be calculated.
Current price: not requested because required calculation inputs could not be resolved.
Sources / freshness: unavailable
Limitation: The Graham Number is a maximum indicated price / screening ceiling, not a complete intrinsic-value conclusion or investment recommendation.

```

#### `ian graham-growth NTR.TO` (exit code 2)

```text
Usage: ian graham-growth [OPTIONS] [ticker]
Try 'ian graham-growth --help' for help.
Missing option '--expected-growth' / '--expected-growth-rate' / '-g'.

```

#### `ian fcf-growth NTR.TO` (exit code 1)

```text
SEC EDGAR answered a test request normally. The failure may be specific to this request.
Nutrien Ltd. (NTR.TO) — Free Cash Flow & Earnings Growth

Screen: INDETERMINATE
Classification basis: Total company free cash flow
Reason: SEC EDGAR's ticker list does not include NTR.TO, so operating cash flow could not be read from SEC filings. SEC EDGAR lists companies under their US ticker symbols only.
What the analysis needs: Free cash flow is operating cash flow less capital expenditures, so the analysis needs operating cash flow for each year of the span.
What was found: SEC EDGAR gave no operating cash flow for Nutrien Ltd. under this ticker.
Why there is no result: A missing value is never replaced by zero or an estimate: a guessed figure would give a result that looks precise but is not.
What you can do: Check the ticker. SEC EDGAR lists companies under their US ticker symbols only, so a company listed outside the United States is found there only by its US ticker.
Period: unavailable
Free cash flow CAGR: unavailable — SEC EDGAR's ticker list does not include NTR.TO, so operating cash flow could not be read from SEC filings. SEC EDGAR lists companies under their US ticker symbols only.
FCF per diluted share CAGR: unavailable — SEC EDGAR's ticker list does not include NTR.TO, so operating cash flow could not be read from SEC filings. SEC EDGAR lists companies under their US ticker symbols only.
Diluted EPS CAGR: unavailable — SEC EDGAR's ticker list does not include NTR.TO, so operating cash flow could not be read from SEC filings. SEC EDGAR lists companies under their US ticker symbols only.
Trend: Growth is insufficient or mathematically nonmeaningful for this screen.
Source: unavailable; latest evidence available unavailable
Warning: FCF yield is unavailable: No completed fiscal year of free cash flow was resolved.
Limitation: Historical financial strength does not establish market opportunity, scarcity, durability of moat, or an investment recommendation.

```

#### `ian piotroski NTR.TO` (exit code 1)

```text
SEC EDGAR answered a test request normally. The failure may be specific to this request.
Nutrien Ltd. (NTR.TO) — Piotroski F-Score: unavailable
Reason: SEC EDGAR's ticker list does not include NTR.TO, so the company's financial statements could not be read from SEC filings. SEC EDGAR lists companies under their US ticker symbols only.
What the analysis needs: The F-Score's tests compare the company's latest annual report filed by the analysis date with the one before, so it first needs that report.
What was found: SEC EDGAR gave no latest annual report for Nutrien Ltd. under this ticker.
Why there is no result: A missing value is never replaced by zero or an estimate: a guessed figure would give a result that looks precise but is not.
What you can do: Check the ticker. SEC EDGAR lists companies under their US ticker symbols only, so a company listed outside the United States is found there only by its US ticker.
Limitation: Follows the Piotroski nine-test structure, with the net change in shares outstanding in place of the paper's equity-issuance test; not an investment recommendation.

```

## With the override file

### NTR.TO

#### `ian momentum NTR.TO` (exit code 0)

```text
Nutrien Ltd. (NTR.TO) — Momentum
Status: Bullish Trend
Price used (adjusted Close): 97.48 CAD
50-day SMA: 98.30 CAD
200-day SMA: 97.89 CAD
RSI (14 observations): 46.75
SMA spread: 0.40 CAD (0.41%)
Signal: 50-day SMA is above the 200-day SMA, indicating bullish price momentum
Data: Yahoo Finance · daily · through 2026-12-04
Limitation: SMA momentum describes recent price trend; it is not a valuation, fundamental-quality conclusion, or investment recommendation.

```

#### `ian graham-number NTR.TO` (exit code 1)

```text
Nutrien Ltd. (NTR.TO) — Graham Number
Graham Number could not be calculated.
Status: input unavailable
Reason: Book value per share is unavailable: This application does not yet read book value from IFRS filings.
What the analysis needs: The Graham Number needs book value per share: stockholders' equity, less any preferred stock, divided by the common share count.
What was found: Nutrien Ltd. reports under IFRS, and this application does not yet read book value per share from IFRS filings.
Why there is no result: The figures are in the filing, but no reviewed mapping says which IFRS lines make up book value per share, and a wrong line would give a wrong value.
What you can do: If you know the figure, enter book value per share as an override and run the analysis again.

EPS (3-year average): 2.85 USD
Price comparison was not performed because the Graham Number could not be calculated.
Current price: not requested because required calculation inputs could not be resolved.
Sources / freshness: EPS — derived from SEC EDGAR (available 2026-02-27)
Limitation: The Graham Number is a maximum indicated price / screening ceiling, not a complete intrinsic-value conclusion or investment recommendation.

```

#### `ian graham-growth NTR.TO` (exit code 2)

```text
Usage: ian graham-growth [OPTIONS] [ticker]
Try 'ian graham-growth --help' for help.
Missing option '--expected-growth' / '--expected-growth-rate' / '-g'.

```

#### `ian fcf-growth NTR.TO` (exit code 0)

```text
Nutrien Ltd. (NTR.TO) — Free Cash Flow & Earnings Growth

Screen: PASS
Classification basis: Total company free cash flow
Period: FY2020–FY2025 (5 elapsed years; 6 annual observations)
Free cash flow (FY2025): 2,125,000,000.00 USD
FCF per diluted share (FY2025): 4.37 USD
Free cash flow CAGR: +2.26%
FCF per diluted share CAGR: +5.54%
Diluted EPS CAGR: +41.90%
Trend: Both free cash flow and diluted EPS increased over the measured period.
Source: SEC EDGAR; latest evidence available 2026-02-27
Warning: FCF yield is unavailable: The anchor filing is a 40-F, not one of ['10-K', '10-K/A']: the listing may be a depositary receipt at a ratio the structured data cannot show.
Limitation: Historical financial strength does not establish market opportunity, scarcity, durability of moat, or an investment recommendation.

```

#### `ian piotroski NTR.TO` (exit code 0)

```text
Nutrien Ltd. (NTR.TO) — Piotroski F-Score: 7 of 7 (partial: tests 5, 7 unavailable)
Fiscal year-end: 2025-12-31 · 40-F 0001193125-26-081326 · ifrs-full
Industry class: manufacturer (SIC code as filed)

Profitability
  1 Positive ROA          pass         ROA 4.37% > 0
  2 Positive CFO          pass         CFO / assets 7.73% > 0
  3 Improving ROA         pass         ROA 4.37%, prior 1.28%
  4 Cash exceeds income   pass         CFO 4,007,000,000 USD > net income 2,267,000,000 USD
Leverage and liquidity
  5 Falling leverage      unavailable  Long-term debt for 2025-12-31 is unavailable: noncurrent long term debt is absent at 2025-12-31: No approved ifrs-full mapping exists for noncurrent long-term debt, so the value is unavailable, not zero.
  6 Improving liquidity   pass         current ratio 1.34x, prior 1.15x
  7 No dilution           unavailable  Shares outstanding for 2025-12-31 is unavailable: No ifrs-full share count, direct or issued less treasury, at 2025-12-31.
Efficiency
  8 Improving margin      pass         gross margin 31.05%, prior 28.99%
  9 Improving turnover    pass         asset turnover 0.52x, prior 0.49x

Note: The usual reading of high and low scores applies to complete scores only.
Source: SEC EDGAR; latest evidence available 2026-02-27
Limitation: Follows the Piotroski nine-test structure, with the net change in shares outstanding in place of the paper's equity-issuance test; not an investment recommendation.

```

### TD.TO

#### `ian momentum TD.TO` (exit code 0)

```text
The Toronto-Dominion Bank (TD.TO) — Momentum
Status: Bullish Trend
Price used (adjusted Close): 159.64 CAD
50-day SMA: 169.74 CAD
200-day SMA: 156.97 CAD
RSI (14 observations): 26.28
SMA spread: 12.76 CAD (8.13%)
Signal: 50-day SMA is above the 200-day SMA, indicating bullish price momentum
Data: Yahoo Finance · daily · through 2026-12-04
Limitation: SMA momentum describes recent price trend; it is not a valuation, fundamental-quality conclusion, or investment recommendation.

```

#### `ian graham-number TD.TO` (exit code 1)

```text
The Toronto-Dominion Bank (TD.TO) — Graham Number
Graham Number could not be calculated.
Status: input unavailable
Reason: Earnings per share is unavailable: Insufficient eligible fiscal-year EPS observations: found 0 distinct period(s), need 3.
What the analysis needs: The Graham Number needs earnings per share: the average of diluted earnings per share over the last three fiscal years.
What was found: The earnings per share that SEC EDGAR gave for The Toronto-Dominion Bank covers less time than the method needs.
Why there is no result: A shorter history would measure something other than what the method is defined on.
What you can do: Choose a later analysis date, or a setting that needs less history where the strategy has one.

Price comparison was not performed because the Graham Number could not be calculated.
Current price: not requested because required calculation inputs could not be resolved.
Sources / freshness: unavailable
Limitation: The Graham Number is a maximum indicated price / screening ceiling, not a complete intrinsic-value conclusion or investment recommendation.

```

#### `ian graham-growth TD.TO` (exit code 2)

```text
Usage: ian graham-growth [OPTIONS] [ticker]
Try 'ian graham-growth --help' for help.
Missing option '--expected-growth' / '--expected-growth-rate' / '-g'.

```

#### `ian fcf-growth TD.TO` (exit code 1)

```text
The Toronto-Dominion Bank (TD.TO) — Free Cash Flow & Earnings Growth

Screen: INDETERMINATE
Classification basis: Total company free cash flow
Reason: No usable operating_cash_flow facts were returned.
What the analysis needs: Free cash flow is operating cash flow less capital expenditures, so the analysis needs operating cash flow for each year of the span.
What was found: SEC EDGAR gave no operating cash flow for The Toronto-Dominion Bank that this analysis can use.
Why there is no result: A missing value is never replaced by zero or an estimate: a guessed figure would give a result that looks precise but is not.
What you can do: Check that the ticker names the company you mean.
Period: unavailable
Free cash flow CAGR: unavailable — No usable operating_cash_flow facts were returned.
FCF per diluted share CAGR: unavailable — No usable operating_cash_flow facts were returned.
Diluted EPS CAGR: unavailable — No usable operating_cash_flow facts were returned.
Trend: Growth is insufficient or mathematically nonmeaningful for this screen.
Source: unavailable; latest evidence available unavailable
Warning: FCF yield is unavailable: No completed fiscal year of free cash flow was resolved.
Limitation: Historical financial strength does not establish market opportunity, scarcity, durability of moat, or an investment recommendation.

```

#### `ian piotroski TD.TO` (exit code 1)

```text
The Toronto-Dominion Bank (TD.TO) — Piotroski F-Score: unavailable
Fiscal year-end: 2026-10-31 · 40-F 0000947263-26-000100
Industry class: financial (SIC code as filed)
Warning: The F-Score was designed for non-financial firms; the gross-margin and current-ratio tests are typically unavailable for a financial issuer.

Profitability
  1 Positive ROA          unavailable  Net income for 2026-10-31 is unavailable: The filings report none for that fiscal year.
  2 Positive CFO          unavailable  Operating cash flow for 2026-10-31 is unavailable: The filings report none for that fiscal year.
  3 Improving ROA         unavailable  Net income for 2026-10-31 is unavailable: The filings report none for that fiscal year.
  4 Cash exceeds income   unavailable  Operating cash flow for 2026-10-31 is unavailable: The filings report none for that fiscal year.
Leverage and liquidity
  5 Falling leverage      unavailable  Long-term debt for 2026-10-31 is unavailable: The mapping is unsupported for short term borrowings, current portion of long term debt, noncurrent long term debt, lease liabilities as debt, so total debt cannot be assembled.
  6 Improving liquidity   unavailable  Current assets for 2026-10-31 is unavailable: The balance sheet reports none at 2026-10-31: The anchor filing does not tag exactly one of us-gaap and ifrs-full.
  7 No dilution           unavailable  Shares outstanding for 2026-10-31 is unavailable: The anchor filing does not tag exactly one of us-gaap and ifrs-full.
Efficiency
  8 Improving margin      unavailable  Gross profit for 2026-10-31 is unavailable: Gross profit is not reported, and cannot be derived without sales and cost of revenue.
  9 Improving turnover    unavailable  Sales for 2026-10-31 is unavailable: The filings report none for that fiscal year.

Reason: 0 of 9 tests are available; at least 6 are required.
What the analysis needs: The F-Score needs enough of its nine tests to be decided for the score to compare with a full one.
What was found: Too few of the tests could be decided for The Toronto-Dominion Bank.
Why there is no result: A score from too few tests would not be comparable with a full score.
What you can do: Nothing for this run; see which tests were unavailable and why.
Source: unavailable; latest evidence available unavailable
Limitation: Follows the Piotroski nine-test structure, with the net change in shares outstanding in place of the paper's equity-issuance test; not an investment recommendation.

```

### RY.TO

#### `ian momentum RY.TO` (exit code 0)

```text
Royal Bank of Canada (RY.TO) — Momentum
Status: Bullish Trend
Price used (adjusted Close): 269.15 CAD
50-day SMA: 278.20 CAD
200-day SMA: 265.89 CAD
RSI (14 observations): 30.63
SMA spread: 12.31 CAD (4.63%)
Signal: 50-day SMA is above the 200-day SMA, indicating bullish price momentum
Data: Yahoo Finance · daily · through 2026-12-04
Limitation: SMA momentum describes recent price trend; it is not a valuation, fundamental-quality conclusion, or investment recommendation.

```

#### `ian graham-number RY.TO` (exit code 1)

```text
Royal Bank of Canada (RY.TO) — Graham Number
Graham Number could not be calculated.
Status: input unavailable
Reason: Earnings per share is unavailable: Insufficient eligible fiscal-year EPS observations: found 0 distinct period(s), need 3.
What the analysis needs: The Graham Number needs earnings per share: the average of diluted earnings per share over the last three fiscal years.
What was found: The earnings per share that SEC EDGAR gave for Royal Bank of Canada covers less time than the method needs.
Why there is no result: A shorter history would measure something other than what the method is defined on.
What you can do: Choose a later analysis date, or a setting that needs less history where the strategy has one.

Price comparison was not performed because the Graham Number could not be calculated.
Current price: not requested because required calculation inputs could not be resolved.
Sources / freshness: unavailable
Limitation: The Graham Number is a maximum indicated price / screening ceiling, not a complete intrinsic-value conclusion or investment recommendation.

```

#### `ian graham-growth RY.TO` (exit code 2)

```text
Usage: ian graham-growth [OPTIONS] [ticker]
Try 'ian graham-growth --help' for help.
Missing option '--expected-growth' / '--expected-growth-rate' / '-g'.

```

#### `ian fcf-growth RY.TO` (exit code 1)

```text
Royal Bank of Canada (RY.TO) — Free Cash Flow & Earnings Growth

Screen: INDETERMINATE
Classification basis: Total company free cash flow
Reason: No usable operating_cash_flow facts were returned.
What the analysis needs: Free cash flow is operating cash flow less capital expenditures, so the analysis needs operating cash flow for each year of the span.
What was found: SEC EDGAR gave no operating cash flow for Royal Bank of Canada that this analysis can use.
Why there is no result: A missing value is never replaced by zero or an estimate: a guessed figure would give a result that looks precise but is not.
What you can do: Check that the ticker names the company you mean.
Period: unavailable
Free cash flow CAGR: unavailable — No usable operating_cash_flow facts were returned.
FCF per diluted share CAGR: unavailable — No usable operating_cash_flow facts were returned.
Diluted EPS CAGR: unavailable — No usable operating_cash_flow facts were returned.
Trend: Growth is insufficient or mathematically nonmeaningful for this screen.
Source: unavailable; latest evidence available unavailable
Warning: FCF yield is unavailable: No completed fiscal year of free cash flow was resolved.
Limitation: Historical financial strength does not establish market opportunity, scarcity, durability of moat, or an investment recommendation.

```

#### `ian piotroski RY.TO` (exit code 1)

```text
Royal Bank of Canada (RY.TO) — Piotroski F-Score: unavailable
Fiscal year-end: 2026-10-31 · 40-F 0001193125-26-485878
Industry class: financial (SIC code as filed)
Warning: The F-Score was designed for non-financial firms; the gross-margin and current-ratio tests are typically unavailable for a financial issuer.

Profitability
  1 Positive ROA          unavailable  Net income for 2026-10-31 is unavailable: The filings report none for that fiscal year.
  2 Positive CFO          unavailable  Operating cash flow for 2026-10-31 is unavailable: The filings report none for that fiscal year.
  3 Improving ROA         unavailable  Net income for 2026-10-31 is unavailable: The filings report none for that fiscal year.
  4 Cash exceeds income   unavailable  Operating cash flow for 2026-10-31 is unavailable: The filings report none for that fiscal year.
Leverage and liquidity
  5 Falling leverage      unavailable  Long-term debt for 2026-10-31 is unavailable: The mapping is unsupported for short term borrowings, current portion of long term debt, noncurrent long term debt, lease liabilities as debt, so total debt cannot be assembled.
  6 Improving liquidity   unavailable  Current assets for 2026-10-31 is unavailable: The balance sheet reports none at 2026-10-31: The anchor filing does not tag exactly one of us-gaap and ifrs-full.
  7 No dilution           unavailable  Shares outstanding for 2026-10-31 is unavailable: The anchor filing does not tag exactly one of us-gaap and ifrs-full.
Efficiency
  8 Improving margin      unavailable  Gross profit for 2026-10-31 is unavailable: Gross profit is not reported, and cannot be derived without sales and cost of revenue.
  9 Improving turnover    unavailable  Sales for 2026-10-31 is unavailable: The filings report none for that fiscal year.

Reason: 0 of 9 tests are available; at least 6 are required.
What the analysis needs: The F-Score needs enough of its nine tests to be decided for the score to compare with a full one.
What was found: Too few of the tests could be decided for Royal Bank of Canada.
Why there is no result: A score from too few tests would not be comparable with a full score.
What you can do: Nothing for this run; see which tests were unavailable and why.
Source: unavailable; latest evidence available unavailable
Limitation: Follows the Piotroski nine-test structure, with the net change in shares outstanding in place of the paper's equity-issuance test; not an investment recommendation.

```

### ENB.TO

#### `ian momentum ENB.TO` (exit code 0)

```text
Enbridge Inc. (ENB.TO) — Momentum
Status: Bearish Trend
Price used (adjusted Close): 68.97 CAD
50-day SMA: 66.57 CAD
200-day SMA: 70.69 CAD
RSI (14 observations): 59.02
SMA spread: -4.13 CAD (-5.84%)
Signal: 50-day SMA is below the 200-day SMA, indicating bearish price momentum
Data: Yahoo Finance · daily · through 2026-12-04
Limitation: SMA momentum describes recent price trend; it is not a valuation, fundamental-quality conclusion, or investment recommendation.

```

#### `ian graham-number ENB.TO` (exit code 1)

```text
Enbridge Inc. (ENB.TO) — Graham Number
Graham Number could not be calculated.
Status: input unavailable
Reason: Earnings per share is unavailable: Insufficient eligible fiscal-year EPS observations: found 0 distinct period(s), need 3.
What the analysis needs: The Graham Number needs earnings per share: the average of diluted earnings per share over the last three fiscal years.
What was found: The earnings per share that SEC EDGAR gave for Enbridge Inc. covers less time than the method needs.
Why there is no result: A shorter history would measure something other than what the method is defined on.
What you can do: Choose a later analysis date, or a setting that needs less history where the strategy has one.

Price comparison was not performed because the Graham Number could not be calculated.
Current price: not requested because required calculation inputs could not be resolved.
Sources / freshness: unavailable
Limitation: The Graham Number is a maximum indicated price / screening ceiling, not a complete intrinsic-value conclusion or investment recommendation.

```

#### `ian graham-growth ENB.TO` (exit code 2)

```text
Usage: ian graham-growth [OPTIONS] [ticker]
Try 'ian graham-growth --help' for help.
Missing option '--expected-growth' / '--expected-growth-rate' / '-g'.

```

#### `ian fcf-growth ENB.TO` (exit code 1)

```text
Enbridge Inc. (ENB.TO) — Free Cash Flow & Earnings Growth

Screen: INDETERMINATE
Classification basis: Total company free cash flow
Reason: No usable operating_cash_flow facts were returned.
What the analysis needs: Free cash flow is operating cash flow less capital expenditures, so the analysis needs operating cash flow for each year of the span.
What was found: SEC EDGAR gave no operating cash flow for Enbridge Inc. that this analysis can use.
Why there is no result: A missing value is never replaced by zero or an estimate: a guessed figure would give a result that looks precise but is not.
What you can do: Check that the ticker names the company you mean.
Period: unavailable
Free cash flow CAGR: unavailable — No usable operating_cash_flow facts were returned.
FCF per diluted share CAGR: unavailable — No usable operating_cash_flow facts were returned.
Diluted EPS CAGR: unavailable — No usable operating_cash_flow facts were returned.
Trend: Growth is insufficient or mathematically nonmeaningful for this screen.
Source: unavailable; latest evidence available unavailable
Warning: FCF yield is unavailable: No completed fiscal year of free cash flow was resolved.
Limitation: Historical financial strength does not establish market opportunity, scarcity, durability of moat, or an investment recommendation.

```

#### `ian piotroski ENB.TO` (exit code 1)

```text
Enbridge Inc. (ENB.TO) — Piotroski F-Score: unavailable
Fiscal year-end: 2025-12-31 · 10-K/A 0001193125-26-100426
Industry class: other (SIC code as filed)

Profitability
  1 Positive ROA          unavailable  Net income for 2025-12-31 is unavailable: The filings report none for that fiscal year.
  2 Positive CFO          unavailable  Operating cash flow for 2025-12-31 is unavailable: The filings report none for that fiscal year.
  3 Improving ROA         unavailable  Net income for 2025-12-31 is unavailable: The filings report none for that fiscal year.
  4 Cash exceeds income   unavailable  Operating cash flow for 2025-12-31 is unavailable: The filings report none for that fiscal year.
Leverage and liquidity
  5 Falling leverage      unavailable  Long-term debt for 2025-12-31 is unavailable: The mapping is unsupported for short term borrowings, current portion of long term debt, noncurrent long term debt, lease liabilities as debt, so total debt cannot be assembled.
  6 Improving liquidity   unavailable  Current assets for 2025-12-31 is unavailable: The balance sheet reports none at 2025-12-31: The anchor filing does not tag exactly one of us-gaap and ifrs-full.
  7 No dilution           unavailable  Shares outstanding for 2025-12-31 is unavailable: The anchor filing does not tag exactly one of us-gaap and ifrs-full.
Efficiency
  8 Improving margin      unavailable  Gross profit for 2025-12-31 is unavailable: Gross profit is not reported, and cannot be derived without sales and cost of revenue.
  9 Improving turnover    unavailable  Sales for 2025-12-31 is unavailable: The filings report none for that fiscal year.

Reason: 0 of 9 tests are available; at least 6 are required.
What the analysis needs: The F-Score needs enough of its nine tests to be decided for the score to compare with a full one.
What was found: Too few of the tests could be decided for Enbridge Inc.
Why there is no result: A score from too few tests would not be comparable with a full score.
What you can do: Nothing for this run; see which tests were unavailable and why.
Source: unavailable; latest evidence available unavailable
Limitation: Follows the Piotroski nine-test structure, with the net change in shares outstanding in place of the paper's equity-issuance test; not an investment recommendation.

```

### CNR.TO

#### `ian momentum CNR.TO` (exit code 0)

```text
Canadian National Railway Company (CNR.TO) — Momentum
Status: Bullish Trend
Price used (adjusted Close): 183.11 CAD
50-day SMA: 175.46 CAD
200-day SMA: 164.42 CAD
RSI (14 observations): 50.95
SMA spread: 11.04 CAD (6.71%)
Signal: 50-day SMA is above the 200-day SMA, indicating bullish price momentum
Data: Yahoo Finance · daily · through 2026-12-04
Limitation: SMA momentum describes recent price trend; it is not a valuation, fundamental-quality conclusion, or investment recommendation.

```

#### `ian graham-number CNR.TO` (exit code 1)

```text
Canadian National Railway Company (CNR.TO) — Graham Number
Graham Number could not be calculated.
Status: input unavailable
Reason: Earnings per share is unavailable: Insufficient eligible fiscal-year EPS observations: found 0 distinct period(s), need 3.
What the analysis needs: The Graham Number needs earnings per share: the average of diluted earnings per share over the last three fiscal years.
What was found: The earnings per share that SEC EDGAR gave for Canadian National Railway Company covers less time than the method needs.
Why there is no result: A shorter history would measure something other than what the method is defined on.
What you can do: Choose a later analysis date, or a setting that needs less history where the strategy has one.

Price comparison was not performed because the Graham Number could not be calculated.
Current price: not requested because required calculation inputs could not be resolved.
Sources / freshness: unavailable
Limitation: The Graham Number is a maximum indicated price / screening ceiling, not a complete intrinsic-value conclusion or investment recommendation.

```

#### `ian graham-growth CNR.TO` (exit code 2)

```text
Usage: ian graham-growth [OPTIONS] [ticker]
Try 'ian graham-growth --help' for help.
Missing option '--expected-growth' / '--expected-growth-rate' / '-g'.

```

#### `ian fcf-growth CNR.TO` (exit code 1)

```text
Canadian National Railway Company (CNR.TO) — Free Cash Flow & Earnings Growth

Screen: INDETERMINATE
Classification basis: Total company free cash flow
Reason: No usable operating_cash_flow facts were returned.
What the analysis needs: Free cash flow is operating cash flow less capital expenditures, so the analysis needs operating cash flow for each year of the span.
What was found: SEC EDGAR gave no operating cash flow for Canadian National Railway Company that this analysis can use.
Why there is no result: A missing value is never replaced by zero or an estimate: a guessed figure would give a result that looks precise but is not.
What you can do: Check that the ticker names the company you mean.
Period: unavailable
Free cash flow CAGR: unavailable — No usable operating_cash_flow facts were returned.
FCF per diluted share CAGR: unavailable — No usable operating_cash_flow facts were returned.
Diluted EPS CAGR: unavailable — No usable operating_cash_flow facts were returned.
Trend: Growth is insufficient or mathematically nonmeaningful for this screen.
Source: unavailable; latest evidence available unavailable
Warning: FCF yield is unavailable: No completed fiscal year of free cash flow was resolved.
Limitation: Historical financial strength does not establish market opportunity, scarcity, durability of moat, or an investment recommendation.

```

#### `ian piotroski CNR.TO` (exit code 1)

```text
Canadian National Railway Company (CNR.TO) — Piotroski F-Score: unavailable
Fiscal year-end: 2025-12-31 · 40-F 0001104659-26-010352
Industry class: other (SIC code as filed)

Profitability
  1 Positive ROA          unavailable  Net income for 2025-12-31 is unavailable: The filings report none for that fiscal year.
  2 Positive CFO          unavailable  Operating cash flow for 2025-12-31 is unavailable: The filings report none for that fiscal year.
  3 Improving ROA         unavailable  Net income for 2025-12-31 is unavailable: The filings report none for that fiscal year.
  4 Cash exceeds income   unavailable  Operating cash flow for 2025-12-31 is unavailable: The filings report none for that fiscal year.
Leverage and liquidity
  5 Falling leverage      unavailable  Long-term debt for 2025-12-31 is unavailable: The mapping is unsupported for short term borrowings, current portion of long term debt, noncurrent long term debt, lease liabilities as debt, so total debt cannot be assembled.
  6 Improving liquidity   unavailable  Current assets for 2025-12-31 is unavailable: The balance sheet reports none at 2025-12-31: The anchor filing does not tag exactly one of us-gaap and ifrs-full.
  7 No dilution           unavailable  Shares outstanding for 2025-12-31 is unavailable: The anchor filing does not tag exactly one of us-gaap and ifrs-full.
Efficiency
  8 Improving margin      unavailable  Gross profit for 2025-12-31 is unavailable: Gross profit is not reported, and cannot be derived without sales and cost of revenue.
  9 Improving turnover    unavailable  Sales for 2025-12-31 is unavailable: The filings report none for that fiscal year.

Reason: 0 of 9 tests are available; at least 6 are required.
What the analysis needs: The F-Score needs enough of its nine tests to be decided for the score to compare with a full one.
What was found: Too few of the tests could be decided for Canadian National Railway Company.
Why there is no result: A score from too few tests would not be comparable with a full score.
What you can do: Nothing for this run; see which tests were unavailable and why.
Source: unavailable; latest evidence available unavailable
Limitation: Follows the Piotroski nine-test structure, with the net change in shares outstanding in place of the paper's equity-issuance test; not an investment recommendation.

```

### T.TO

#### `ian momentum T.TO` (exit code 0)

```text
TELUS Corporation (T.TO) — Momentum
Status: Bearish Trend
Price used (adjusted Close): 14.72 CAD
50-day SMA: 12.84 CAD
200-day SMA: 14.79 CAD
RSI (14 observations): 58.98
SMA spread: -1.95 CAD (-13.19%)
Signal: 50-day SMA is below the 200-day SMA, indicating bearish price momentum
Data: Yahoo Finance · daily · through 2026-12-04
Limitation: SMA momentum describes recent price trend; it is not a valuation, fundamental-quality conclusion, or investment recommendation.

```

#### `ian graham-number T.TO` (exit code 1)

```text
TELUS Corporation (T.TO) — Graham Number
Graham Number could not be calculated.
Status: input unavailable
Reason: Book value per share is unavailable: This application does not yet read book value from IFRS filings.
What the analysis needs: The Graham Number needs book value per share: stockholders' equity, less any preferred stock, divided by the common share count.
What was found: TELUS Corporation reports under IFRS, and this application does not yet read book value per share from IFRS filings.
Why there is no result: The figures are in the filing, but no reviewed mapping says which IFRS lines make up book value per share, and a wrong line would give a wrong value.
What you can do: If you know the figure, enter book value per share as an override and run the analysis again.

EPS (3-year average): 0.66 CAD
Price comparison was not performed because the Graham Number could not be calculated.
Current price: not requested because required calculation inputs could not be resolved.
Sources / freshness: EPS — derived from SEC EDGAR (available 2026-02-12)
Limitation: The Graham Number is a maximum indicated price / screening ceiling, not a complete intrinsic-value conclusion or investment recommendation.

```

#### `ian graham-growth T.TO` (exit code 2)

```text
Usage: ian graham-growth [OPTIONS] [ticker]
Try 'ian graham-growth --help' for help.
Missing option '--expected-growth' / '--expected-growth-rate' / '-g'.

```

#### `ian fcf-growth T.TO` (exit code 1)

```text
TELUS Corporation (T.TO) — Free Cash Flow & Earnings Growth

Screen: INDETERMINATE
Classification basis: Total company free cash flow
Reason: No usable operating_cash_flow facts were returned.
What the analysis needs: Free cash flow is operating cash flow less capital expenditures, so the analysis needs operating cash flow for each year of the span.
What was found: SEC EDGAR gave no operating cash flow for TELUS Corporation that this analysis can use.
Why there is no result: A missing value is never replaced by zero or an estimate: a guessed figure would give a result that looks precise but is not.
What you can do: Check that the ticker names the company you mean.
Period: unavailable
Free cash flow CAGR: unavailable — No usable operating_cash_flow facts were returned.
FCF per diluted share CAGR: unavailable — No usable operating_cash_flow facts were returned.
Diluted EPS CAGR: unavailable — No usable operating_cash_flow facts were returned.
Trend: Growth is insufficient or mathematically nonmeaningful for this screen.
Source: unavailable; latest evidence available unavailable
Warning: FCF yield is unavailable: No completed fiscal year of free cash flow was resolved.
Limitation: Historical financial strength does not establish market opportunity, scarcity, durability of moat, or an investment recommendation.

```

#### `ian piotroski T.TO` (exit code 1)

```text
TELUS Corporation (T.TO) — Piotroski F-Score: unavailable
Fiscal year-end: 2025-12-31 · 40-F 0001104659-26-013854
Industry class: other (SIC code as filed)

Profitability
  1 Positive ROA          unavailable  Net income for 2025-12-31 is unavailable: The filings report none for that fiscal year.
  2 Positive CFO          unavailable  Operating cash flow for 2025-12-31 is unavailable: The filings report none for that fiscal year.
  3 Improving ROA         unavailable  Net income for 2025-12-31 is unavailable: The filings report none for that fiscal year.
  4 Cash exceeds income   unavailable  Operating cash flow for 2025-12-31 is unavailable: The filings report none for that fiscal year.
Leverage and liquidity
  5 Falling leverage      unavailable  Long-term debt for 2025-12-31 is unavailable: noncurrent long term debt is absent at 2025-12-31: No approved ifrs-full mapping exists for noncurrent long-term debt, so the value is unavailable, not zero.
  6 Improving liquidity   unavailable  Current assets for the fiscal year before it is unavailable: None of net income, sales, operating cash flow reports a completed annual period ending 2025-12-31.
  7 No dilution           unavailable  Shares outstanding for 2025-12-31 is unavailable: No ifrs-full share count, direct or issued less treasury, at 2025-12-31.
Efficiency
  8 Improving margin      unavailable  Gross profit for 2025-12-31 is unavailable: Gross profit is not reported, and cannot be derived without sales and cost of revenue.
  9 Improving turnover    unavailable  Sales for 2025-12-31 is unavailable: The filings report none for that fiscal year.

Reason: 0 of 9 tests are available; at least 6 are required.
What the analysis needs: The F-Score needs enough of its nine tests to be decided for the score to compare with a full one.
What was found: Too few of the tests could be decided for TELUS Corporation.
Why there is no result: A score from too few tests would not be comparable with a full score.
What you can do: Nothing for this run; see which tests were unavailable and why.
Source: unavailable; latest evidence available unavailable
Limitation: Follows the Piotroski nine-test structure, with the net change in shares outstanding in place of the paper's equity-issuance test; not an investment recommendation.

```

### SHOP.TO

#### `ian momentum SHOP.TO` (exit code 0)

```text
Shopify Inc. (SHOP.TO) — Momentum
Status: Bullish Trend
Price used (adjusted Close): 200.86 CAD
50-day SMA: 216.57 CAD
200-day SMA: 183.25 CAD
RSI (14 observations): 43.73
SMA spread: 33.32 CAD (18.19%)
Signal: 50-day SMA is above the 200-day SMA, indicating bullish price momentum
Data: Yahoo Finance · daily · through 2026-12-04
Limitation: SMA momentum describes recent price trend; it is not a valuation, fundamental-quality conclusion, or investment recommendation.

```

#### `ian graham-number SHOP.TO` (exit code 1)

```text
Shopify Inc. (SHOP.TO) — Graham Number
Graham Number could not be calculated.
Status: input unavailable
Reason: Earnings per share is unavailable: Insufficient eligible fiscal-year EPS observations: found 0 distinct period(s), need 3.
What the analysis needs: The Graham Number needs earnings per share: the average of diluted earnings per share over the last three fiscal years.
What was found: The earnings per share that SEC EDGAR gave for Shopify Inc. covers less time than the method needs.
Why there is no result: A shorter history would measure something other than what the method is defined on.
What you can do: Choose a later analysis date, or a setting that needs less history where the strategy has one.

Price comparison was not performed because the Graham Number could not be calculated.
Current price: not requested because required calculation inputs could not be resolved.
Sources / freshness: unavailable
Limitation: The Graham Number is a maximum indicated price / screening ceiling, not a complete intrinsic-value conclusion or investment recommendation.

```

#### `ian graham-growth SHOP.TO` (exit code 2)

```text
Usage: ian graham-growth [OPTIONS] [ticker]
Try 'ian graham-growth --help' for help.
Missing option '--expected-growth' / '--expected-growth-rate' / '-g'.

```

#### `ian fcf-growth SHOP.TO` (exit code 1)

```text
Shopify Inc. (SHOP.TO) — Free Cash Flow & Earnings Growth

Screen: INDETERMINATE
Classification basis: Total company free cash flow
Reason: No usable operating_cash_flow facts were returned.
What the analysis needs: Free cash flow is operating cash flow less capital expenditures, so the analysis needs operating cash flow for each year of the span.
What was found: SEC EDGAR gave no operating cash flow for Shopify Inc. that this analysis can use.
Why there is no result: A missing value is never replaced by zero or an estimate: a guessed figure would give a result that looks precise but is not.
What you can do: Check that the ticker names the company you mean.
Period: unavailable
Free cash flow CAGR: unavailable — No usable operating_cash_flow facts were returned.
FCF per diluted share CAGR: unavailable — No usable operating_cash_flow facts were returned.
Diluted EPS CAGR: unavailable — No usable operating_cash_flow facts were returned.
Trend: Growth is insufficient or mathematically nonmeaningful for this screen.
Source: unavailable; latest evidence available unavailable
Warning: FCF yield is unavailable: No completed fiscal year of free cash flow was resolved.
Limitation: Historical financial strength does not establish market opportunity, scarcity, durability of moat, or an investment recommendation.

```

#### `ian piotroski SHOP.TO` (exit code 1)

```text
Shopify Inc. (SHOP.TO) — Piotroski F-Score: unavailable
Fiscal year-end: 2025-12-31 · 10-K/A 0001594805-26-000011
Industry class: other (SIC code as filed)

Profitability
  1 Positive ROA          unavailable  Net income for 2025-12-31 is unavailable: The filings report none for that fiscal year.
  2 Positive CFO          unavailable  Operating cash flow for 2025-12-31 is unavailable: The filings report none for that fiscal year.
  3 Improving ROA         unavailable  Net income for 2025-12-31 is unavailable: The filings report none for that fiscal year.
  4 Cash exceeds income   unavailable  Operating cash flow for 2025-12-31 is unavailable: The filings report none for that fiscal year.
Leverage and liquidity
  5 Falling leverage      unavailable  Long-term debt for 2025-12-31 is unavailable: The mapping is unsupported for short term borrowings, current portion of long term debt, noncurrent long term debt, lease liabilities as debt, so total debt cannot be assembled.
  6 Improving liquidity   unavailable  Current assets for 2025-12-31 is unavailable: The balance sheet reports none at 2025-12-31: The anchor filing does not tag exactly one of us-gaap and ifrs-full.
  7 No dilution           unavailable  Shares outstanding for 2025-12-31 is unavailable: The anchor filing does not tag exactly one of us-gaap and ifrs-full.
Efficiency
  8 Improving margin      unavailable  Gross profit for 2025-12-31 is unavailable: Gross profit is not reported, and cannot be derived without sales and cost of revenue.
  9 Improving turnover    unavailable  Sales for 2025-12-31 is unavailable: The filings report none for that fiscal year.

Reason: 0 of 9 tests are available; at least 6 are required.
What the analysis needs: The F-Score needs enough of its nine tests to be decided for the score to compare with a full one.
What was found: Too few of the tests could be decided for Shopify Inc.
Why there is no result: A score from too few tests would not be comparable with a full score.
What you can do: Nothing for this run; see which tests were unavailable and why.
Source: unavailable; latest evidence available unavailable
Limitation: Follows the Piotroski nine-test structure, with the net change in shares outstanding in place of the paper's equity-issuance test; not an investment recommendation.

```

### CP.TO

#### `ian momentum CP.TO` (exit code 0)

```text
Canadian Pacific Kansas City Limited (CP.TO) — Momentum
Status: Bullish Trend
Price used (adjusted Close): 136.89 CAD
50-day SMA: 127.95 CAD
200-day SMA: 122.44 CAD
RSI (14 observations): 54.58
SMA spread: 5.51 CAD (4.50%)
Signal: 50-day SMA is above the 200-day SMA, indicating bullish price momentum
Data: Yahoo Finance · daily · through 2026-12-04
Limitation: SMA momentum describes recent price trend; it is not a valuation, fundamental-quality conclusion, or investment recommendation.

```

#### `ian graham-number CP.TO` (exit code 1)

```text
Canadian Pacific Kansas City Limited (CP.TO) — Graham Number
Graham Number could not be calculated.
Status: input unavailable
Reason: Earnings per share is unavailable: Insufficient eligible fiscal-year EPS observations: found 0 distinct period(s), need 3.
What the analysis needs: The Graham Number needs earnings per share: the average of diluted earnings per share over the last three fiscal years.
What was found: The earnings per share that SEC EDGAR gave for Canadian Pacific Kansas City Limited covers less time than the method needs.
Why there is no result: A shorter history would measure something other than what the method is defined on.
What you can do: Choose a later analysis date, or a setting that needs less history where the strategy has one.

Price comparison was not performed because the Graham Number could not be calculated.
Current price: not requested because required calculation inputs could not be resolved.
Sources / freshness: unavailable
Limitation: The Graham Number is a maximum indicated price / screening ceiling, not a complete intrinsic-value conclusion or investment recommendation.

```

#### `ian graham-growth CP.TO` (exit code 2)

```text
Usage: ian graham-growth [OPTIONS] [ticker]
Try 'ian graham-growth --help' for help.
Missing option '--expected-growth' / '--expected-growth-rate' / '-g'.

```

#### `ian fcf-growth CP.TO` (exit code 1)

```text
Canadian Pacific Kansas City Limited (CP.TO) — Free Cash Flow & Earnings Growth

Screen: INDETERMINATE
Classification basis: Total company free cash flow
Reason: No usable operating_cash_flow facts were returned.
What the analysis needs: Free cash flow is operating cash flow less capital expenditures, so the analysis needs operating cash flow for each year of the span.
What was found: SEC EDGAR gave no operating cash flow for Canadian Pacific Kansas City Limited that this analysis can use.
Why there is no result: A missing value is never replaced by zero or an estimate: a guessed figure would give a result that looks precise but is not.
What you can do: Check that the ticker names the company you mean.
Period: unavailable
Free cash flow CAGR: unavailable — No usable operating_cash_flow facts were returned.
FCF per diluted share CAGR: unavailable — No usable operating_cash_flow facts were returned.
Diluted EPS CAGR: unavailable — No usable operating_cash_flow facts were returned.
Trend: Growth is insufficient or mathematically nonmeaningful for this screen.
Source: unavailable; latest evidence available unavailable
Warning: FCF yield is unavailable: No completed fiscal year of free cash flow was resolved.
Limitation: Historical financial strength does not establish market opportunity, scarcity, durability of moat, or an investment recommendation.

```

#### `ian piotroski CP.TO` (exit code 1)

```text
Canadian Pacific Kansas City Limited (CP.TO) — Piotroski F-Score: unavailable
Fiscal year-end: 2025-12-31 · 10-K/A 0001193125-26-173665
Industry class: other (SIC code as filed)

Profitability
  1 Positive ROA          unavailable  Net income for 2025-12-31 is unavailable: The filings report none for that fiscal year.
  2 Positive CFO          unavailable  Operating cash flow for 2025-12-31 is unavailable: The filings report none for that fiscal year.
  3 Improving ROA         unavailable  Net income for 2025-12-31 is unavailable: The filings report none for that fiscal year.
  4 Cash exceeds income   unavailable  Operating cash flow for 2025-12-31 is unavailable: The filings report none for that fiscal year.
Leverage and liquidity
  5 Falling leverage      unavailable  Long-term debt for 2025-12-31 is unavailable: The mapping is unsupported for short term borrowings, current portion of long term debt, noncurrent long term debt, lease liabilities as debt, so total debt cannot be assembled.
  6 Improving liquidity   unavailable  Current assets for 2025-12-31 is unavailable: The balance sheet reports none at 2025-12-31: The anchor filing does not tag exactly one of us-gaap and ifrs-full.
  7 No dilution           unavailable  Shares outstanding for 2025-12-31 is unavailable: The anchor filing does not tag exactly one of us-gaap and ifrs-full.
Efficiency
  8 Improving margin      unavailable  Gross profit for 2025-12-31 is unavailable: Gross profit is not reported, and cannot be derived without sales and cost of revenue.
  9 Improving turnover    unavailable  Sales for 2025-12-31 is unavailable: The filings report none for that fiscal year.

Reason: 0 of 9 tests are available; at least 6 are required.
What the analysis needs: The F-Score needs enough of its nine tests to be decided for the score to compare with a full one.
What was found: Too few of the tests could be decided for Canadian Pacific Kansas City Limited.
Why there is no result: A score from too few tests would not be comparable with a full score.
What you can do: Nothing for this run; see which tests were unavailable and why.
Source: unavailable; latest evidence available unavailable
Limitation: Follows the Piotroski nine-test structure, with the net change in shares outstanding in place of the paper's equity-issuance test; not an investment recommendation.

```

### BN.TO

#### `ian momentum BN.TO` (exit code 0)

```text
Brookfield Corporation (BN.TO) — Momentum
Status: Bearish Trend
Price used (adjusted Close): 61.39 CAD
50-day SMA: 55.57 CAD
200-day SMA: 58.37 CAD
RSI (14 observations): 62.85
SMA spread: -2.79 CAD (-4.79%)
Signal: 50-day SMA is below the 200-day SMA, indicating bearish price momentum
Data: Yahoo Finance · daily · through 2026-12-04
Limitation: SMA momentum describes recent price trend; it is not a valuation, fundamental-quality conclusion, or investment recommendation.

```

#### `ian graham-number BN.TO` (exit code 1)

```text
Brookfield Corporation (BN.TO) — Graham Number
Graham Number could not be calculated.
Status: input unavailable
Reason: Earnings per share is unavailable: Insufficient eligible fiscal-year EPS observations: found 0 distinct period(s), need 3.
What the analysis needs: The Graham Number needs earnings per share: the average of diluted earnings per share over the last three fiscal years.
What was found: The earnings per share that SEC EDGAR gave for Brookfield Corporation covers less time than the method needs.
Why there is no result: A shorter history would measure something other than what the method is defined on.
What you can do: Choose a later analysis date, or a setting that needs less history where the strategy has one.

Price comparison was not performed because the Graham Number could not be calculated.
Current price: not requested because required calculation inputs could not be resolved.
Sources / freshness: unavailable
Limitation: The Graham Number is a maximum indicated price / screening ceiling, not a complete intrinsic-value conclusion or investment recommendation.

```

#### `ian graham-growth BN.TO` (exit code 2)

```text
Usage: ian graham-growth [OPTIONS] [ticker]
Try 'ian graham-growth --help' for help.
Missing option '--expected-growth' / '--expected-growth-rate' / '-g'.

```

#### `ian fcf-growth BN.TO` (exit code 1)

```text
Brookfield Corporation (BN.TO) — Free Cash Flow & Earnings Growth

Screen: INDETERMINATE
Classification basis: Total company free cash flow
Reason: No usable eps facts were returned.
What the analysis needs: The analysis compares free cash flow growth with earnings growth, so it needs diluted earnings per share for each year of the span.
What was found: SEC EDGAR gave no diluted earnings per share for Brookfield Corporation that this analysis can use.
Why there is no result: A missing value is never replaced by zero or an estimate: a guessed figure would give a result that looks precise but is not.
What you can do: Check that the ticker names the company you mean.
Period: unavailable
Free cash flow CAGR: unavailable — No usable eps facts were returned.
FCF per diluted share CAGR: unavailable — No usable eps facts were returned.
Diluted EPS CAGR: unavailable — No usable eps facts were returned.
Trend: Growth is insufficient or mathematically nonmeaningful for this screen.
Source: unavailable; latest evidence available unavailable
Warning: FCF yield is unavailable: No completed fiscal year of free cash flow was resolved.
Limitation: Historical financial strength does not establish market opportunity, scarcity, durability of moat, or an investment recommendation.

```

#### `ian piotroski BN.TO` (exit code 0)

```text
Brookfield Corporation (BN.TO) — Piotroski F-Score: 5 of 6 (partial: tests 5, 6, 7 unavailable)
Fiscal year-end: 2025-12-31 · 40-F 0001001085-26-000006 · ifrs-full
Industry class: financial (SIC code as filed)
Warning: The F-Score was designed for non-financial firms; the gross-margin and current-ratio tests are typically unavailable for a financial issuer.

Profitability
  1 Positive ROA          pass         ROA 0.27% > 0
  2 Positive CFO          pass         CFO / assets 2.23% > 0
  3 Improving ROA         pass         ROA 0.27%, prior 0.13%
  4 Cash exceeds income   pass         CFO 10,958,000,000 USD > net income 1,307,000,000 USD
Leverage and liquidity
  5 Falling leverage      unavailable  Long-term debt for 2025-12-31 is unavailable: noncurrent long term debt is absent at 2025-12-31: No approved ifrs-full mapping exists for noncurrent long-term debt, so the value is unavailable, not zero.
  6 Improving liquidity   unavailable  Current assets for 2025-12-31 is unavailable: The balance sheet reports none at 2025-12-31: None of CurrentAssets is tagged at 2025-12-31.
  7 No dilution           unavailable  Shares outstanding for 2025-12-31 is unavailable: No ifrs-full share count, direct or issued less treasury, at 2025-12-31.
Efficiency
  8 Improving margin      pass         gross margin 62.25%, prior 53.35%
  9 Improving turnover    fail         asset turnover 0.15x, prior 0.18x

Note: The usual reading of high and low scores applies to complete scores only.
Source: SEC EDGAR; latest evidence available 2026-03-17
Limitation: Follows the Piotroski nine-test structure, with the net change in shares outstanding in place of the paper's equity-issuance test; not an investment recommendation.

```

### TECK-B.TO

#### `ian momentum TECK-B.TO` (exit code 0)

```text
Teck Resources Limited (TECK-B.TO) — Momentum
Status: Bullish Trend
Price used (adjusted Close): 80.89 CAD
50-day SMA: 86.17 CAD
200-day SMA: 84.53 CAD
RSI (14 observations): 48.65
SMA spread: 1.63 CAD (1.93%)
Signal: 50-day SMA is above the 200-day SMA, indicating bullish price momentum
Data: Yahoo Finance · daily · through 2026-12-04
Limitation: SMA momentum describes recent price trend; it is not a valuation, fundamental-quality conclusion, or investment recommendation.

```

#### `ian graham-number TECK-B.TO` (exit code 1)

```text
Teck Resources Limited (TECK-B.TO) — Graham Number
Graham Number could not be calculated.
Status: input unavailable
Reason: Earnings per share is unavailable: Insufficient eligible fiscal-year EPS observations: found 0 distinct period(s), need 3.
What the analysis needs: The Graham Number needs earnings per share: the average of diluted earnings per share over the last three fiscal years.
What was found: The earnings per share that SEC EDGAR gave for Teck Resources Limited covers less time than the method needs.
Why there is no result: A shorter history would measure something other than what the method is defined on.
What you can do: Choose a later analysis date, or a setting that needs less history where the strategy has one.

Price comparison was not performed because the Graham Number could not be calculated.
Current price: not requested because required calculation inputs could not be resolved.
Sources / freshness: unavailable
Limitation: The Graham Number is a maximum indicated price / screening ceiling, not a complete intrinsic-value conclusion or investment recommendation.

```

#### `ian graham-growth TECK-B.TO` (exit code 2)

```text
Usage: ian graham-growth [OPTIONS] [ticker]
Try 'ian graham-growth --help' for help.
Missing option '--expected-growth' / '--expected-growth-rate' / '-g'.

```

#### `ian fcf-growth TECK-B.TO` (exit code 1)

```text
Teck Resources Limited (TECK-B.TO) — Free Cash Flow & Earnings Growth

Screen: INDETERMINATE
Classification basis: Total company free cash flow
Reason: The annual fact has an incompatible or unknown currency.
What the analysis needs: Free cash flow is operating cash flow less capital expenditures, so the analysis needs operating cash flow for each year of the span.
What was found: The values of operating cash flow for Teck Resources Limited are in different currencies.
Why there is no result: Combining them would need a currency conversion this analysis does not make.
What you can do: Nothing for this run.
Period: unavailable
Free cash flow CAGR: unavailable — The annual fact has an incompatible or unknown currency.
FCF per diluted share CAGR: unavailable — The annual fact has an incompatible or unknown currency.
Diluted EPS CAGR: unavailable — The annual fact has an incompatible or unknown currency.
Trend: Growth is insufficient or mathematically nonmeaningful for this screen.
Source: unavailable; latest evidence available unavailable
Warning: FCF yield is unavailable: No completed fiscal year of free cash flow was resolved.
Limitation: Historical financial strength does not establish market opportunity, scarcity, durability of moat, or an investment recommendation.

```

#### `ian piotroski TECK-B.TO` (exit code 0)

```text
Teck Resources Limited (TECK-B.TO) — Piotroski F-Score: 7 of 8 (partial: tests 5 unavailable)
Fiscal year-end: 2025-12-31 · 40-F 0000886986-26-000004 · ifrs-full
Industry class: other (SIC code as filed)

Profitability
  1 Positive ROA          pass         ROA 2.98% > 0
  2 Positive CFO          pass         CFO / assets 3.14% > 0
  3 Improving ROA         pass         ROA 2.98%, prior 0.72%
  4 Cash exceeds income   pass         CFO 1,479,000,000 CAD > net income 1,401,000,000 CAD
Leverage and liquidity
  5 Falling leverage      unavailable  Long-term debt for 2025-12-31 is unavailable: noncurrent long term debt is absent at 2025-12-31: No approved ifrs-full mapping exists for noncurrent long-term debt, so the value is unavailable, not zero.
  6 Improving liquidity   fail         current ratio 2.54x, prior 2.88x
  7 No dilution           pass         shares 488,500,000, prior 506,300,000
Efficiency
  8 Improving margin      pass         gross margin 24.70%, prior 17.73%
  9 Improving turnover    pass         asset turnover 0.23x, prior 0.16x

Note: The usual reading of high and low scores applies to complete scores only.
Source: SEC EDGAR; latest evidence available 2026-02-19
Limitation: Follows the Piotroski nine-test structure, with the net change in shares outstanding in place of the paper's equity-issuance test; not an investment recommendation.

```

