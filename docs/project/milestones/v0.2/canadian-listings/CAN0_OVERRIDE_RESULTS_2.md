# CAN.0 - Identifier-override results

Run 2026-12-04 19:32 UTC by `scripts/can0_override_check.ps1`.
Protocol question 5: [CAN0_EVIDENCE_PROTOCOL.md](CAN0_EVIDENCE_PROTOCOL.md).

## Graham Growth with the override file

### NTR.TO

#### `ian graham-growth NTR.TO --expected-growth 5 --aaa-yield 4.5` (exit code 0)

```text
Nutrien Ltd. (NTR.TO) — Graham Growth Value: 51.55 USD
Expected growth assumption: 5.00 percentage points
Latest available quote: 97.60 CAD
Quote retrieved: 2026-12-04 19:32 UTC
Quote response age: 0 seconds
Market observation time not supplied.
Price comparison: unavailable (valuation and quote currencies differ)

Sources / freshness: EPS — SEC EDGAR (saved input) (available 2026-02-27); Current AAA yield — user override (user supplied; not provider verified)
Warning: AAA yield is user-supplied rather than provider-verified.
Limitation: The Graham growth value is forecast-dependent and sensitive to the user-supplied growth assumption; it is not an investment recommendation.

```

### TD.TO

#### `ian graham-growth TD.TO --expected-growth 5 --aaa-yield 4.5` (exit code 1)

```text
The Toronto-Dominion Bank (TD.TO) — Graham Growth Value
Status: input unavailable
Reason: Earnings per share is unavailable: Insufficient eligible fiscal-year EPS observations: found 0 distinct period(s), need 3.
What the analysis needs: Graham's growth formula starts from earnings per share, on the basis set in the strategy's settings.
What was found: The earnings per share that SEC EDGAR gave for The Toronto-Dominion Bank covers less time than the method needs.
Why there is no result: A shorter history would measure something other than what the method is defined on.
What you can do: Choose a later analysis date, or a setting that needs less history where the strategy has one.

Sources / freshness: unavailable
Limitation: The Graham growth value is forecast-dependent and sensitive to the user-supplied growth assumption; it is not an investment recommendation.

```

### RY.TO

#### `ian graham-growth RY.TO --expected-growth 5 --aaa-yield 4.5` (exit code 1)

```text
Royal Bank of Canada (RY.TO) — Graham Growth Value
Status: input unavailable
Reason: Earnings per share is unavailable: Insufficient eligible fiscal-year EPS observations: found 0 distinct period(s), need 3.
What the analysis needs: Graham's growth formula starts from earnings per share, on the basis set in the strategy's settings.
What was found: The earnings per share that SEC EDGAR gave for Royal Bank of Canada covers less time than the method needs.
Why there is no result: A shorter history would measure something other than what the method is defined on.
What you can do: Choose a later analysis date, or a setting that needs less history where the strategy has one.

Sources / freshness: unavailable
Limitation: The Graham growth value is forecast-dependent and sensitive to the user-supplied growth assumption; it is not an investment recommendation.

```

### ENB.TO

#### `ian graham-growth ENB.TO --expected-growth 5 --aaa-yield 4.5` (exit code 1)

```text
Enbridge Inc. (ENB.TO) — Graham Growth Value
Status: input unavailable
Reason: Earnings per share is unavailable: Insufficient eligible fiscal-year EPS observations: found 0 distinct period(s), need 3.
What the analysis needs: Graham's growth formula starts from earnings per share, on the basis set in the strategy's settings.
What was found: The earnings per share that SEC EDGAR gave for Enbridge Inc. covers less time than the method needs.
Why there is no result: A shorter history would measure something other than what the method is defined on.
What you can do: Choose a later analysis date, or a setting that needs less history where the strategy has one.

Sources / freshness: unavailable
Limitation: The Graham growth value is forecast-dependent and sensitive to the user-supplied growth assumption; it is not an investment recommendation.

```

### CNR.TO

#### `ian graham-growth CNR.TO --expected-growth 5 --aaa-yield 4.5` (exit code 1)

```text
Canadian National Railway Company (CNR.TO) — Graham Growth Value
Status: input unavailable
Reason: Earnings per share is unavailable: Insufficient eligible fiscal-year EPS observations: found 0 distinct period(s), need 3.
What the analysis needs: Graham's growth formula starts from earnings per share, on the basis set in the strategy's settings.
What was found: The earnings per share that SEC EDGAR gave for Canadian National Railway Company covers less time than the method needs.
Why there is no result: A shorter history would measure something other than what the method is defined on.
What you can do: Choose a later analysis date, or a setting that needs less history where the strategy has one.

Sources / freshness: unavailable
Limitation: The Graham growth value is forecast-dependent and sensitive to the user-supplied growth assumption; it is not an investment recommendation.

```

### T.TO

#### `ian graham-growth T.TO --expected-growth 5 --aaa-yield 4.5` (exit code 0)

```text
TELUS Corporation (T.TO) — Graham Growth Value: 11.88 CAD
Expected growth assumption: 5.00 percentage points
Latest available quote: 14.70 CAD
Quote retrieved: 2026-12-04 19:33 UTC
Quote response age: 0 seconds
Market observation time not supplied.
Price comparison: unavailable (share-unit evidence is unsupported by this provider)

Sources / freshness: EPS — SEC EDGAR (saved input) (available 2026-02-12); Current AAA yield — user override (user supplied; not provider verified)
Warning: AAA yield is user-supplied rather than provider-verified.
Limitation: The Graham growth value is forecast-dependent and sensitive to the user-supplied growth assumption; it is not an investment recommendation.

```

### SHOP.TO

#### `ian graham-growth SHOP.TO --expected-growth 5 --aaa-yield 4.5` (exit code 1)

```text
Shopify Inc. (SHOP.TO) — Graham Growth Value
Status: input unavailable
Reason: Earnings per share is unavailable: Insufficient eligible fiscal-year EPS observations: found 0 distinct period(s), need 3.
What the analysis needs: Graham's growth formula starts from earnings per share, on the basis set in the strategy's settings.
What was found: The earnings per share that SEC EDGAR gave for Shopify Inc. covers less time than the method needs.
Why there is no result: A shorter history would measure something other than what the method is defined on.
What you can do: Choose a later analysis date, or a setting that needs less history where the strategy has one.

Sources / freshness: unavailable
Limitation: The Graham growth value is forecast-dependent and sensitive to the user-supplied growth assumption; it is not an investment recommendation.

```

### CP.TO

#### `ian graham-growth CP.TO --expected-growth 5 --aaa-yield 4.5` (exit code 1)

```text
Canadian Pacific Kansas City Limited (CP.TO) — Graham Growth Value
Status: input unavailable
Reason: Earnings per share is unavailable: Insufficient eligible fiscal-year EPS observations: found 0 distinct period(s), need 3.
What the analysis needs: Graham's growth formula starts from earnings per share, on the basis set in the strategy's settings.
What was found: The earnings per share that SEC EDGAR gave for Canadian Pacific Kansas City Limited covers less time than the method needs.
Why there is no result: A shorter history would measure something other than what the method is defined on.
What you can do: Choose a later analysis date, or a setting that needs less history where the strategy has one.

Sources / freshness: unavailable
Limitation: The Graham growth value is forecast-dependent and sensitive to the user-supplied growth assumption; it is not an investment recommendation.

```

### BN.TO

#### `ian graham-growth BN.TO --expected-growth 5 --aaa-yield 4.5` (exit code 1)

```text
Brookfield Corporation (BN.TO) — Graham Growth Value
Status: input unavailable
Reason: Earnings per share is unavailable: Insufficient eligible fiscal-year EPS observations: found 0 distinct period(s), need 3.
What the analysis needs: Graham's growth formula starts from earnings per share, on the basis set in the strategy's settings.
What was found: The earnings per share that SEC EDGAR gave for Brookfield Corporation covers less time than the method needs.
Why there is no result: A shorter history would measure something other than what the method is defined on.
What you can do: Choose a later analysis date, or a setting that needs less history where the strategy has one.

Sources / freshness: unavailable
Limitation: The Graham growth value is forecast-dependent and sensitive to the user-supplied growth assumption; it is not an investment recommendation.

```

### TECK-B.TO

#### `ian graham-growth TECK-B.TO --expected-growth 5 --aaa-yield 4.5` (exit code 1)

```text
Teck Resources Limited (TECK-B.TO) — Graham Growth Value
Status: input unavailable
Reason: Earnings per share is unavailable: Insufficient eligible fiscal-year EPS observations: found 0 distinct period(s), need 3.
What the analysis needs: Graham's growth formula starts from earnings per share, on the basis set in the strategy's settings.
What was found: The earnings per share that SEC EDGAR gave for Teck Resources Limited covers less time than the method needs.
Why there is no result: A shorter history would measure something other than what the method is defined on.
What you can do: Choose a later analysis date, or a setting that needs less history where the strategy has one.

Sources / freshness: unavailable
Limitation: The Graham growth value is forecast-dependent and sensitive to the user-supplied growth assumption; it is not an investment recommendation.

```

## Control: the US tickers, no override file

### NTR

#### `ian momentum NTR ` (exit code 0)

```text
Nutrien Ltd. (NTR) — Momentum
Status: Bearish Trend
Price used (adjusted Close): 68.75 USD
50-day SMA: 69.35 USD
200-day SMA: 70.22 USD
RSI (14 observations): 42.27
SMA spread: -0.87 USD (-1.24%)
Signal: 50-day SMA is below the 200-day SMA, indicating bearish price momentum
Data: Yahoo Finance · daily · through 2026-12-04
Limitation: SMA momentum describes recent price trend; it is not a valuation, fundamental-quality conclusion, or investment recommendation.

```

#### `ian graham-number NTR ` (exit code 1)

```text
Nutrien Ltd. (NTR) — Graham Number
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

#### `ian graham-growth NTR --expected-growth 5 --aaa-yield 4.5` (exit code 0)

```text
Nutrien Ltd. (NTR) — Graham Growth Value: 51.55 USD
Expected growth assumption: 5.00 percentage points
Latest available quote: 68.75 USD
Quote retrieved: 2026-12-04 19:33 UTC
Quote response age: 0 seconds
Market observation time not supplied.
Price comparison: unavailable (share-unit evidence is unsupported by this provider)

Sources / freshness: EPS — SEC EDGAR (saved input) (available 2026-02-27); Current AAA yield — user override (user supplied; not provider verified)
Warning: AAA yield is user-supplied rather than provider-verified.
Limitation: The Graham growth value is forecast-dependent and sensitive to the user-supplied growth assumption; it is not an investment recommendation.

```

#### `ian fcf-growth NTR ` (exit code 0)

```text
Nutrien Ltd. (NTR) — Free Cash Flow & Earnings Growth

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

#### `ian piotroski NTR ` (exit code 0)

```text
Nutrien Ltd. (NTR) — Piotroski F-Score: 7 of 7 (partial: tests 5, 7 unavailable)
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

### TD

#### `ian momentum TD ` (exit code 0)

```text
The Toronto-Dominion Bank (TD) — Momentum
Status: Bullish Trend
Price used (adjusted Close): 112.38 USD
50-day SMA: 119.73 USD
200-day SMA: 112.40 USD
RSI (14 observations): 25.88
SMA spread: 7.33 USD (6.52%)
Signal: 50-day SMA is above the 200-day SMA, indicating bullish price momentum
Data: Yahoo Finance · daily · through 2026-12-04
Limitation: SMA momentum describes recent price trend; it is not a valuation, fundamental-quality conclusion, or investment recommendation.

```

#### `ian graham-number TD ` (exit code 1)

```text
TORONTO DOMINION BANK (TD) — Graham Number
Graham Number could not be calculated.
Status: input unavailable
Reason: Earnings per share is unavailable: Insufficient eligible fiscal-year EPS observations: found 0 distinct period(s), need 3.
What the analysis needs: The Graham Number needs earnings per share: the average of diluted earnings per share over the last three fiscal years.
What was found: The earnings per share that SEC EDGAR gave for TORONTO DOMINION BANK covers less time than the method needs.
Why there is no result: A shorter history would measure something other than what the method is defined on.
What you can do: Choose a later analysis date, or a setting that needs less history where the strategy has one.

Price comparison was not performed because the Graham Number could not be calculated.
Current price: not requested because required calculation inputs could not be resolved.
Sources / freshness: unavailable
Limitation: The Graham Number is a maximum indicated price / screening ceiling, not a complete intrinsic-value conclusion or investment recommendation.

```

#### `ian graham-growth TD --expected-growth 5 --aaa-yield 4.5` (exit code 1)

```text
TORONTO DOMINION BANK (TD) — Graham Growth Value
Status: input unavailable
Reason: Earnings per share is unavailable: Insufficient eligible fiscal-year EPS observations: found 0 distinct period(s), need 3.
What the analysis needs: Graham's growth formula starts from earnings per share, on the basis set in the strategy's settings.
What was found: The earnings per share that SEC EDGAR gave for TORONTO DOMINION BANK covers less time than the method needs.
Why there is no result: A shorter history would measure something other than what the method is defined on.
What you can do: Choose a later analysis date, or a setting that needs less history where the strategy has one.

Sources / freshness: unavailable
Limitation: The Graham growth value is forecast-dependent and sensitive to the user-supplied growth assumption; it is not an investment recommendation.

```

#### `ian fcf-growth TD ` (exit code 1)

```text
TORONTO DOMINION BANK (TD) — Free Cash Flow & Earnings Growth

Screen: INDETERMINATE
Classification basis: Total company free cash flow
Reason: No usable operating_cash_flow facts were returned.
What the analysis needs: Free cash flow is operating cash flow less capital expenditures, so the analysis needs operating cash flow for each year of the span.
What was found: SEC EDGAR gave no operating cash flow for TORONTO DOMINION BANK that this analysis can use.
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

#### `ian piotroski TD ` (exit code 1)

```text
TORONTO DOMINION BANK (TD) — Piotroski F-Score: unavailable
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
What was found: Too few of the tests could be decided for TORONTO DOMINION BANK.
Why there is no result: A score from too few tests would not be comparable with a full score.
What you can do: Nothing for this run; see which tests were unavailable and why.
Source: unavailable; latest evidence available unavailable
Limitation: Follows the Piotroski nine-test structure, with the net change in shares outstanding in place of the paper's equity-issuance test; not an investment recommendation.

```

### RY

#### `ian momentum RY ` (exit code 0)

```text
Royal Bank of Canada (RY) — Momentum
Status: Bullish Trend
Price used (adjusted Close): 189.35 USD
50-day SMA: 196.29 USD
200-day SMA: 190.46 USD
RSI (14 observations): 31.31
SMA spread: 5.83 USD (3.06%)
Signal: 50-day SMA is above the 200-day SMA, indicating bullish price momentum
Data: Yahoo Finance · daily · through 2026-12-04
Limitation: SMA momentum describes recent price trend; it is not a valuation, fundamental-quality conclusion, or investment recommendation.

```

#### `ian graham-number RY ` (exit code 1)

```text
ROYAL BANK OF CANADA (RY) — Graham Number
Graham Number could not be calculated.
Status: input unavailable
Reason: Earnings per share is unavailable: Insufficient eligible fiscal-year EPS observations: found 0 distinct period(s), need 3.
What the analysis needs: The Graham Number needs earnings per share: the average of diluted earnings per share over the last three fiscal years.
What was found: The earnings per share that SEC EDGAR gave for ROYAL BANK OF CANADA covers less time than the method needs.
Why there is no result: A shorter history would measure something other than what the method is defined on.
What you can do: Choose a later analysis date, or a setting that needs less history where the strategy has one.

Price comparison was not performed because the Graham Number could not be calculated.
Current price: not requested because required calculation inputs could not be resolved.
Sources / freshness: unavailable
Limitation: The Graham Number is a maximum indicated price / screening ceiling, not a complete intrinsic-value conclusion or investment recommendation.

```

#### `ian graham-growth RY --expected-growth 5 --aaa-yield 4.5` (exit code 1)

```text
ROYAL BANK OF CANADA (RY) — Graham Growth Value
Status: input unavailable
Reason: Earnings per share is unavailable: Insufficient eligible fiscal-year EPS observations: found 0 distinct period(s), need 3.
What the analysis needs: Graham's growth formula starts from earnings per share, on the basis set in the strategy's settings.
What was found: The earnings per share that SEC EDGAR gave for ROYAL BANK OF CANADA covers less time than the method needs.
Why there is no result: A shorter history would measure something other than what the method is defined on.
What you can do: Choose a later analysis date, or a setting that needs less history where the strategy has one.

Sources / freshness: unavailable
Limitation: The Graham growth value is forecast-dependent and sensitive to the user-supplied growth assumption; it is not an investment recommendation.

```

#### `ian fcf-growth RY ` (exit code 1)

```text
ROYAL BANK OF CANADA (RY) — Free Cash Flow & Earnings Growth

Screen: INDETERMINATE
Classification basis: Total company free cash flow
Reason: No usable operating_cash_flow facts were returned.
What the analysis needs: Free cash flow is operating cash flow less capital expenditures, so the analysis needs operating cash flow for each year of the span.
What was found: SEC EDGAR gave no operating cash flow for ROYAL BANK OF CANADA that this analysis can use.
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

#### `ian piotroski RY ` (exit code 1)

```text
ROYAL BANK OF CANADA (RY) — Piotroski F-Score: unavailable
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
What was found: Too few of the tests could be decided for ROYAL BANK OF CANADA.
Why there is no result: A score from too few tests would not be comparable with a full score.
What you can do: Nothing for this run; see which tests were unavailable and why.
Source: unavailable; latest evidence available unavailable
Limitation: Follows the Piotroski nine-test structure, with the net change in shares outstanding in place of the paper's equity-issuance test; not an investment recommendation.

```

### ENB

#### `ian momentum ENB ` (exit code 0)

```text
Enbridge Inc. (ENB) — Momentum
Status: Bearish Trend
Price used (adjusted Close): 48.53 USD
50-day SMA: 46.95 USD
200-day SMA: 50.67 USD
RSI (14 observations): 57.24
SMA spread: -3.72 USD (-7.33%)
Signal: 50-day SMA is below the 200-day SMA, indicating bearish price momentum
Data: Yahoo Finance · daily · through 2026-12-04
Limitation: SMA momentum describes recent price trend; it is not a valuation, fundamental-quality conclusion, or investment recommendation.

```

#### `ian graham-number ENB ` (exit code 1)

```text
ENBRIDGE INC (ENB) — Graham Number
Graham Number could not be calculated.
Status: input unavailable
Reason: Earnings per share is unavailable: Insufficient eligible fiscal-year EPS observations: found 0 distinct period(s), need 3.
What the analysis needs: The Graham Number needs earnings per share: the average of diluted earnings per share over the last three fiscal years.
What was found: The earnings per share that SEC EDGAR gave for ENBRIDGE INC covers less time than the method needs.
Why there is no result: A shorter history would measure something other than what the method is defined on.
What you can do: Choose a later analysis date, or a setting that needs less history where the strategy has one.

Price comparison was not performed because the Graham Number could not be calculated.
Current price: not requested because required calculation inputs could not be resolved.
Sources / freshness: unavailable
Limitation: The Graham Number is a maximum indicated price / screening ceiling, not a complete intrinsic-value conclusion or investment recommendation.

```

#### `ian graham-growth ENB --expected-growth 5 --aaa-yield 4.5` (exit code 1)

```text
ENBRIDGE INC (ENB) — Graham Growth Value
Status: input unavailable
Reason: Earnings per share is unavailable: Insufficient eligible fiscal-year EPS observations: found 0 distinct period(s), need 3.
What the analysis needs: Graham's growth formula starts from earnings per share, on the basis set in the strategy's settings.
What was found: The earnings per share that SEC EDGAR gave for ENBRIDGE INC covers less time than the method needs.
Why there is no result: A shorter history would measure something other than what the method is defined on.
What you can do: Choose a later analysis date, or a setting that needs less history where the strategy has one.

Sources / freshness: unavailable
Limitation: The Graham growth value is forecast-dependent and sensitive to the user-supplied growth assumption; it is not an investment recommendation.

```

#### `ian fcf-growth ENB ` (exit code 1)

```text
ENBRIDGE INC (ENB) — Free Cash Flow & Earnings Growth

Screen: INDETERMINATE
Classification basis: Total company free cash flow
Reason: No usable operating_cash_flow facts were returned.
What the analysis needs: Free cash flow is operating cash flow less capital expenditures, so the analysis needs operating cash flow for each year of the span.
What was found: SEC EDGAR gave no operating cash flow for ENBRIDGE INC that this analysis can use.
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

#### `ian piotroski ENB ` (exit code 1)

```text
ENBRIDGE INC (ENB) — Piotroski F-Score: unavailable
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
What was found: Too few of the tests could be decided for ENBRIDGE INC.
Why there is no result: A score from too few tests would not be comparable with a full score.
What you can do: Nothing for this run; see which tests were unavailable and why.
Source: unavailable; latest evidence available unavailable
Limitation: Follows the Piotroski nine-test structure, with the net change in shares outstanding in place of the paper's equity-issuance test; not an investment recommendation.

```

### CNI

#### `ian momentum CNI ` (exit code 0)

```text
Canadian National Railway Company (CNI) — Momentum
Status: Bullish Trend
Price used (adjusted Close): 128.84 USD
50-day SMA: 123.57 USD
200-day SMA: 117.76 USD
RSI (14 observations): 55.77
SMA spread: 5.81 USD (4.93%)
Signal: 50-day SMA is above the 200-day SMA, indicating bullish price momentum
Data: Yahoo Finance · daily · through 2026-12-04
Limitation: SMA momentum describes recent price trend; it is not a valuation, fundamental-quality conclusion, or investment recommendation.

```

#### `ian graham-number CNI ` (exit code 1)

```text
CANADIAN NATIONAL RAILWAY CO (CNI) — Graham Number
Graham Number could not be calculated.
Status: input unavailable
Reason: Earnings per share is unavailable: Insufficient eligible fiscal-year EPS observations: found 0 distinct period(s), need 3.
What the analysis needs: The Graham Number needs earnings per share: the average of diluted earnings per share over the last three fiscal years.
What was found: The earnings per share that SEC EDGAR gave for CANADIAN NATIONAL RAILWAY CO covers less time than the method needs.
Why there is no result: A shorter history would measure something other than what the method is defined on.
What you can do: Choose a later analysis date, or a setting that needs less history where the strategy has one.

Price comparison was not performed because the Graham Number could not be calculated.
Current price: not requested because required calculation inputs could not be resolved.
Sources / freshness: unavailable
Limitation: The Graham Number is a maximum indicated price / screening ceiling, not a complete intrinsic-value conclusion or investment recommendation.

```

#### `ian graham-growth CNI --expected-growth 5 --aaa-yield 4.5` (exit code 1)

```text
CANADIAN NATIONAL RAILWAY CO (CNI) — Graham Growth Value
Status: input unavailable
Reason: Earnings per share is unavailable: Insufficient eligible fiscal-year EPS observations: found 0 distinct period(s), need 3.
What the analysis needs: Graham's growth formula starts from earnings per share, on the basis set in the strategy's settings.
What was found: The earnings per share that SEC EDGAR gave for CANADIAN NATIONAL RAILWAY CO covers less time than the method needs.
Why there is no result: A shorter history would measure something other than what the method is defined on.
What you can do: Choose a later analysis date, or a setting that needs less history where the strategy has one.

Sources / freshness: unavailable
Limitation: The Graham growth value is forecast-dependent and sensitive to the user-supplied growth assumption; it is not an investment recommendation.

```

#### `ian fcf-growth CNI ` (exit code 1)

```text
CANADIAN NATIONAL RAILWAY CO (CNI) — Free Cash Flow & Earnings Growth

Screen: INDETERMINATE
Classification basis: Total company free cash flow
Reason: No usable operating_cash_flow facts were returned.
What the analysis needs: Free cash flow is operating cash flow less capital expenditures, so the analysis needs operating cash flow for each year of the span.
What was found: SEC EDGAR gave no operating cash flow for CANADIAN NATIONAL RAILWAY CO that this analysis can use.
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

#### `ian piotroski CNI ` (exit code 1)

```text
CANADIAN NATIONAL RAILWAY CO (CNI) — Piotroski F-Score: unavailable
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
What was found: Too few of the tests could be decided for CANADIAN NATIONAL RAILWAY CO.
Why there is no result: A score from too few tests would not be comparable with a full score.
What you can do: Nothing for this run; see which tests were unavailable and why.
Source: unavailable; latest evidence available unavailable
Limitation: Follows the Piotroski nine-test structure, with the net change in shares outstanding in place of the paper's equity-issuance test; not an investment recommendation.

```

### TU

#### `ian momentum TU ` (exit code 0)

```text
TELUS Corporation (TU) — Momentum
Status: Bearish Trend
Price used (adjusted Close): 10.35 USD
50-day SMA: 9.00 USD
200-day SMA: 10.59 USD
RSI (14 observations): 67.60
SMA spread: -1.59 USD (-15.02%)
Signal: 50-day SMA is below the 200-day SMA, indicating bearish price momentum
Data: Yahoo Finance · daily · through 2026-12-04
Limitation: SMA momentum describes recent price trend; it is not a valuation, fundamental-quality conclusion, or investment recommendation.

```

#### `ian graham-number TU ` (exit code 1)

```text
TELUS CORP (TU) — Graham Number
Graham Number could not be calculated.
Status: input unavailable
Reason: Book value per share is unavailable: This application does not yet read book value from IFRS filings.
What the analysis needs: The Graham Number needs book value per share: stockholders' equity, less any preferred stock, divided by the common share count.
What was found: TELUS CORP reports under IFRS, and this application does not yet read book value per share from IFRS filings.
Why there is no result: The figures are in the filing, but no reviewed mapping says which IFRS lines make up book value per share, and a wrong line would give a wrong value.
What you can do: If you know the figure, enter book value per share as an override and run the analysis again.

EPS (3-year average): 0.66 CAD
Price comparison was not performed because the Graham Number could not be calculated.
Current price: not requested because required calculation inputs could not be resolved.
Sources / freshness: EPS — derived from SEC EDGAR (available 2026-02-12)
Limitation: The Graham Number is a maximum indicated price / screening ceiling, not a complete intrinsic-value conclusion or investment recommendation.

```

#### `ian graham-growth TU --expected-growth 5 --aaa-yield 4.5` (exit code 0)

```text
TELUS CORP (TU) — Graham Growth Value: 11.88 CAD
Expected growth assumption: 5.00 percentage points
Latest available quote: 10.35 USD
Quote retrieved: 2026-12-04 19:35 UTC
Quote response age: 0 seconds
Market observation time not supplied.
Price comparison: unavailable (valuation and quote currencies differ)

Sources / freshness: EPS — SEC EDGAR (saved input) (available 2026-02-12); Current AAA yield — user override (user supplied; not provider verified)
Warning: AAA yield is user-supplied rather than provider-verified.
Limitation: The Graham growth value is forecast-dependent and sensitive to the user-supplied growth assumption; it is not an investment recommendation.

```

#### `ian fcf-growth TU ` (exit code 1)

```text
TELUS CORP (TU) — Free Cash Flow & Earnings Growth

Screen: INDETERMINATE
Classification basis: Total company free cash flow
Reason: No usable operating_cash_flow facts were returned.
What the analysis needs: Free cash flow is operating cash flow less capital expenditures, so the analysis needs operating cash flow for each year of the span.
What was found: SEC EDGAR gave no operating cash flow for TELUS CORP that this analysis can use.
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

#### `ian piotroski TU ` (exit code 1)

```text
TELUS CORP (TU) — Piotroski F-Score: unavailable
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
What was found: Too few of the tests could be decided for TELUS CORP.
Why there is no result: A score from too few tests would not be comparable with a full score.
What you can do: Nothing for this run; see which tests were unavailable and why.
Source: unavailable; latest evidence available unavailable
Limitation: Follows the Piotroski nine-test structure, with the net change in shares outstanding in place of the paper's equity-issuance test; not an investment recommendation.

```

### SHOP

#### `ian momentum SHOP ` (exit code 0)

```text
Shopify Inc. (SHOP) — Momentum
Status: Bullish Trend
Price used (adjusted Close): 141.40 USD
50-day SMA: 153.67 USD
200-day SMA: 131.49 USD
RSI (14 observations): 45.23
SMA spread: 22.19 USD (16.87%)
Signal: 50-day SMA is above the 200-day SMA, indicating bullish price momentum
Data: Yahoo Finance · daily · through 2026-12-04
Limitation: SMA momentum describes recent price trend; it is not a valuation, fundamental-quality conclusion, or investment recommendation.

```

#### `ian graham-number SHOP ` (exit code 1)

```text
SHOPIFY INC. (SHOP) — Graham Number
Graham Number could not be calculated.
Status: input unavailable
Reason: Earnings per share is unavailable: Insufficient eligible fiscal-year EPS observations: found 0 distinct period(s), need 3.
What the analysis needs: The Graham Number needs earnings per share: the average of diluted earnings per share over the last three fiscal years.
What was found: The earnings per share that SEC EDGAR gave for SHOPIFY INC. covers less time than the method needs.
Why there is no result: A shorter history would measure something other than what the method is defined on.
What you can do: Choose a later analysis date, or a setting that needs less history where the strategy has one.

Price comparison was not performed because the Graham Number could not be calculated.
Current price: not requested because required calculation inputs could not be resolved.
Sources / freshness: unavailable
Limitation: The Graham Number is a maximum indicated price / screening ceiling, not a complete intrinsic-value conclusion or investment recommendation.

```

#### `ian graham-growth SHOP --expected-growth 5 --aaa-yield 4.5` (exit code 1)

```text
SHOPIFY INC. (SHOP) — Graham Growth Value
Status: input unavailable
Reason: Earnings per share is unavailable: Insufficient eligible fiscal-year EPS observations: found 0 distinct period(s), need 3.
What the analysis needs: Graham's growth formula starts from earnings per share, on the basis set in the strategy's settings.
What was found: The earnings per share that SEC EDGAR gave for SHOPIFY INC. covers less time than the method needs.
Why there is no result: A shorter history would measure something other than what the method is defined on.
What you can do: Choose a later analysis date, or a setting that needs less history where the strategy has one.

Sources / freshness: unavailable
Limitation: The Graham growth value is forecast-dependent and sensitive to the user-supplied growth assumption; it is not an investment recommendation.

```

#### `ian fcf-growth SHOP ` (exit code 1)

```text
SHOPIFY INC. (SHOP) — Free Cash Flow & Earnings Growth

Screen: INDETERMINATE
Classification basis: Total company free cash flow
Reason: No usable operating_cash_flow facts were returned.
What the analysis needs: Free cash flow is operating cash flow less capital expenditures, so the analysis needs operating cash flow for each year of the span.
What was found: SEC EDGAR gave no operating cash flow for SHOPIFY INC. that this analysis can use.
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

#### `ian piotroski SHOP ` (exit code 1)

```text
SHOPIFY INC. (SHOP) — Piotroski F-Score: unavailable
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
What was found: Too few of the tests could be decided for SHOPIFY INC.
Why there is no result: A score from too few tests would not be comparable with a full score.
What you can do: Nothing for this run; see which tests were unavailable and why.
Source: unavailable; latest evidence available unavailable
Limitation: Follows the Piotroski nine-test structure, with the net change in shares outstanding in place of the paper's equity-issuance test; not an investment recommendation.

```

### CP

#### `ian momentum CP ` (exit code 0)

```text
Canadian Pacific Kansas City Limited (CP) — Momentum
Status: Bullish Trend
Price used (adjusted Close): 96.29 USD
50-day SMA: 90.08 USD
200-day SMA: 87.70 USD
RSI (14 observations): 58.11
SMA spread: 2.38 USD (2.71%)
Signal: 50-day SMA is above the 200-day SMA, indicating bullish price momentum
Data: Yahoo Finance · daily · through 2026-12-04
Limitation: SMA momentum describes recent price trend; it is not a valuation, fundamental-quality conclusion, or investment recommendation.

```

#### `ian graham-number CP ` (exit code 1)

```text
CANADIAN PACIFIC KANSAS CITY LTD/CN (CP) — Graham Number
Graham Number could not be calculated.
Status: input unavailable
Reason: Earnings per share is unavailable: Insufficient eligible fiscal-year EPS observations: found 0 distinct period(s), need 3.
What the analysis needs: The Graham Number needs earnings per share: the average of diluted earnings per share over the last three fiscal years.
What was found: The earnings per share that SEC EDGAR gave for CANADIAN PACIFIC KANSAS CITY LTD/CN covers less time than the method needs.
Why there is no result: A shorter history would measure something other than what the method is defined on.
What you can do: Choose a later analysis date, or a setting that needs less history where the strategy has one.

Price comparison was not performed because the Graham Number could not be calculated.
Current price: not requested because required calculation inputs could not be resolved.
Sources / freshness: unavailable
Limitation: The Graham Number is a maximum indicated price / screening ceiling, not a complete intrinsic-value conclusion or investment recommendation.

```

#### `ian graham-growth CP --expected-growth 5 --aaa-yield 4.5` (exit code 1)

```text
CANADIAN PACIFIC KANSAS CITY LTD/CN (CP) — Graham Growth Value
Status: input unavailable
Reason: Earnings per share is unavailable: Insufficient eligible fiscal-year EPS observations: found 0 distinct period(s), need 3.
What the analysis needs: Graham's growth formula starts from earnings per share, on the basis set in the strategy's settings.
What was found: The earnings per share that SEC EDGAR gave for CANADIAN PACIFIC KANSAS CITY LTD/CN covers less time than the method needs.
Why there is no result: A shorter history would measure something other than what the method is defined on.
What you can do: Choose a later analysis date, or a setting that needs less history where the strategy has one.

Sources / freshness: unavailable
Limitation: The Graham growth value is forecast-dependent and sensitive to the user-supplied growth assumption; it is not an investment recommendation.

```

#### `ian fcf-growth CP ` (exit code 1)

```text
CANADIAN PACIFIC KANSAS CITY LTD/CN (CP) — Free Cash Flow & Earnings Growth

Screen: INDETERMINATE
Classification basis: Total company free cash flow
Reason: No usable operating_cash_flow facts were returned.
What the analysis needs: Free cash flow is operating cash flow less capital expenditures, so the analysis needs operating cash flow for each year of the span.
What was found: SEC EDGAR gave no operating cash flow for CANADIAN PACIFIC KANSAS CITY LTD/CN that this analysis can use.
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

#### `ian piotroski CP ` (exit code 1)

```text
CANADIAN PACIFIC KANSAS CITY LTD/CN (CP) — Piotroski F-Score: unavailable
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
What was found: Too few of the tests could be decided for CANADIAN PACIFIC KANSAS CITY LTD/CN.
Why there is no result: A score from too few tests would not be comparable with a full score.
What you can do: Nothing for this run; see which tests were unavailable and why.
Source: unavailable; latest evidence available unavailable
Limitation: Follows the Piotroski nine-test structure, with the net change in shares outstanding in place of the paper's equity-issuance test; not an investment recommendation.

```

### BN

#### `ian momentum BN ` (exit code 0)

```text
Brookfield Corporation (BN) — Momentum
Status: Bearish Trend
Price used (adjusted Close): 43.22 USD
50-day SMA: 39.14 USD
200-day SMA: 41.82 USD
RSI (14 observations): 61.03
SMA spread: -2.68 USD (-6.41%)
Signal: 50-day SMA is below the 200-day SMA, indicating bearish price momentum
Data: Yahoo Finance · daily · through 2026-12-04
Limitation: SMA momentum describes recent price trend; it is not a valuation, fundamental-quality conclusion, or investment recommendation.

```

#### `ian graham-number BN ` (exit code 1)

```text
BROOKFIELD Corp /ON/ (BN) — Graham Number
Graham Number could not be calculated.
Status: input unavailable
Reason: Earnings per share is unavailable: Insufficient eligible fiscal-year EPS observations: found 0 distinct period(s), need 3.
What the analysis needs: The Graham Number needs earnings per share: the average of diluted earnings per share over the last three fiscal years.
What was found: The earnings per share that SEC EDGAR gave for BROOKFIELD Corp /ON/ covers less time than the method needs.
Why there is no result: A shorter history would measure something other than what the method is defined on.
What you can do: Choose a later analysis date, or a setting that needs less history where the strategy has one.

Price comparison was not performed because the Graham Number could not be calculated.
Current price: not requested because required calculation inputs could not be resolved.
Sources / freshness: unavailable
Limitation: The Graham Number is a maximum indicated price / screening ceiling, not a complete intrinsic-value conclusion or investment recommendation.

```

#### `ian graham-growth BN --expected-growth 5 --aaa-yield 4.5` (exit code 1)

```text
BROOKFIELD Corp /ON/ (BN) — Graham Growth Value
Status: input unavailable
Reason: Earnings per share is unavailable: Insufficient eligible fiscal-year EPS observations: found 0 distinct period(s), need 3.
What the analysis needs: Graham's growth formula starts from earnings per share, on the basis set in the strategy's settings.
What was found: The earnings per share that SEC EDGAR gave for BROOKFIELD Corp /ON/ covers less time than the method needs.
Why there is no result: A shorter history would measure something other than what the method is defined on.
What you can do: Choose a later analysis date, or a setting that needs less history where the strategy has one.

Sources / freshness: unavailable
Limitation: The Graham growth value is forecast-dependent and sensitive to the user-supplied growth assumption; it is not an investment recommendation.

```

#### `ian fcf-growth BN ` (exit code 1)

```text
BROOKFIELD Corp /ON/ (BN) — Free Cash Flow & Earnings Growth

Screen: INDETERMINATE
Classification basis: Total company free cash flow
Reason: No usable eps facts were returned.
What the analysis needs: The analysis compares free cash flow growth with earnings growth, so it needs diluted earnings per share for each year of the span.
What was found: SEC EDGAR gave no diluted earnings per share for BROOKFIELD Corp /ON/ that this analysis can use.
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

#### `ian piotroski BN ` (exit code 0)

```text
BROOKFIELD Corp /ON/ (BN) — Piotroski F-Score: 5 of 6 (partial: tests 5, 6, 7 unavailable)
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

### TECK

#### `ian momentum TECK ` (exit code 0)

```text
Teck Resources Limited (TECK) — Momentum
Status: Bullish Trend
Price used (adjusted Close): 56.92 USD
50-day SMA: 61.11 USD
200-day SMA: 60.61 USD
RSI (14 observations): 43.38
SMA spread: 0.50 USD (0.82%)
Signal: 50-day SMA is above the 200-day SMA, indicating bullish price momentum
Data: Yahoo Finance · daily · through 2026-12-04
Limitation: SMA momentum describes recent price trend; it is not a valuation, fundamental-quality conclusion, or investment recommendation.

```

#### `ian graham-number TECK ` (exit code 1)

```text
TECK RESOURCES LTD (TECK) — Graham Number
Graham Number could not be calculated.
Status: input unavailable
Reason: Earnings per share is unavailable: Insufficient eligible fiscal-year EPS observations: found 0 distinct period(s), need 3.
What the analysis needs: The Graham Number needs earnings per share: the average of diluted earnings per share over the last three fiscal years.
What was found: The earnings per share that SEC EDGAR gave for TECK RESOURCES LTD covers less time than the method needs.
Why there is no result: A shorter history would measure something other than what the method is defined on.
What you can do: Choose a later analysis date, or a setting that needs less history where the strategy has one.

Price comparison was not performed because the Graham Number could not be calculated.
Current price: not requested because required calculation inputs could not be resolved.
Sources / freshness: unavailable
Limitation: The Graham Number is a maximum indicated price / screening ceiling, not a complete intrinsic-value conclusion or investment recommendation.

```

#### `ian graham-growth TECK --expected-growth 5 --aaa-yield 4.5` (exit code 1)

```text
TECK RESOURCES LTD (TECK) — Graham Growth Value
Status: input unavailable
Reason: Earnings per share is unavailable: Insufficient eligible fiscal-year EPS observations: found 0 distinct period(s), need 3.
What the analysis needs: Graham's growth formula starts from earnings per share, on the basis set in the strategy's settings.
What was found: The earnings per share that SEC EDGAR gave for TECK RESOURCES LTD covers less time than the method needs.
Why there is no result: A shorter history would measure something other than what the method is defined on.
What you can do: Choose a later analysis date, or a setting that needs less history where the strategy has one.

Sources / freshness: unavailable
Limitation: The Graham growth value is forecast-dependent and sensitive to the user-supplied growth assumption; it is not an investment recommendation.

```

#### `ian fcf-growth TECK ` (exit code 1)

```text
TECK RESOURCES LTD (TECK) — Free Cash Flow & Earnings Growth

Screen: INDETERMINATE
Classification basis: Total company free cash flow
Reason: The annual fact has an incompatible or unknown currency.
What the analysis needs: Free cash flow is operating cash flow less capital expenditures, so the analysis needs operating cash flow for each year of the span.
What was found: The values of operating cash flow for TECK RESOURCES LTD are in different currencies.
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

#### `ian piotroski TECK ` (exit code 0)

```text
TECK RESOURCES LTD (TECK) — Piotroski F-Score: 7 of 8 (partial: tests 5 unavailable)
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

