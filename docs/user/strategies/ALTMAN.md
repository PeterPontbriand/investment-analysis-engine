# Altman Z-Score Strategy

This implementation follows the Altman Z-Score models of 1968 (the classic Z) and 1995 (Z″, the model for companies that are not manufacturers). The weights and cut-offs are the published ones. The Z″ safe cut-off of 2.60 is derived from the published cut-offs of the form with a constant.

The Altman Z-Score is a deterministic screen for financial distress. It combines four or five ratios from a company's latest annual report into one score and reads the score as a safe, grey or distress zone. The result is not a forecast of failure, a valuation or an investment recommendation.

## Quick start
<!-- help:exclude -->

```bash
ian altman DUK
```

Inspect the evidence or the machine-readable result:

```bash
ian altman DUK --details
ian altman DUK --diagnostics
ian altman DUK --json
```

### Command options

| Option | Purpose |
|---|---|
| `--as-of DATE_OR_TIMESTAMP` | Set a point-in-time information boundary. Only annual reports accepted by SEC at or before it are used. |
| `--no-cache` | Bypass the cache for this run. |
| `--details` | Show each ratio's operands with their fiscal year-end and value. |
| `--diagnostics` | Show where each operand came from (provider field, accession and filing date). |
| `--json` | Emit the complete versioned typed result. |
| `--save-run` | Persist this attempt as a durable Analysis Run. |

The method has no tunable choice, so the strategy has no settings file and no watchlist options of its own. Run `ian altman --help` for the command's current option help. The three presentation switches are mutually exclusive.

## What the strategy calculates

The strategy reads the statements from SEC EDGAR, finds the company's latest annual report at the boundary and scores that report's fiscal year-end. It first picks the model from the company's [industry class](../GLOSSARY.md#industry-class):

| Industry class | Result |
|---|---|
| Manufacturer (SIC 2000 to 3999) | The classic Z |
| Any other non-financial issuer, including a utility | Z″ |
| Financial (SIC 6000 to 6799, which includes REITs) | Not applicable |
| Unknown | Unavailable. The strategy does not guess a model. |

The ratios are the same for both models where they overlap. Every figure is a value at the fiscal year-end or for the fiscal year:

| Ratio | Formula |
|---|---|
| X1 | working capital ÷ total assets |
| X2 | retained earnings ÷ total assets |
| X3 | EBIT ÷ total assets |
| X4 | Z: market capitalization ÷ total liabilities. Z″: total equity, including noncontrolling interest, ÷ total liabilities |
| X5 | sales ÷ total assets (classic Z only) |

| Model | Score | Safe | Grey | Distress |
|---|---|---|---|---|
| Classic Z | 1.2 X1 + 1.4 X2 + 3.3 X3 + 0.6 X4 + 0.999 X5 | above 2.99 | 1.81 to 2.99 | below 1.81 |
| Z″ | 6.56 X1 + 3.26 X2 + 6.72 X3 + 1.05 X4 | above 2.60 | 1.10 to 2.60 | below 1.10 |

A score exactly on a cut-off is in the grey zone. The calculation uses exact fractions, so a cut-off is never decided by rounding. See [Financial Math & Data Conventions](../FINANCE_MATH.md#altman-z-score-strategy) for the normative definitions and the edge-case rules.

## Reading the result

```text
Duke Energy CORP (DUK) — Altman Z-Score: 0.45 (distress zone, Z″)
Fiscal year-end: 2025-12-31 · 10-K 0001326160-26-000014
Industry class: utility (SIC code as filed)
Model: Z″ — Z″ = 6.56 X1 + 3.26 X2 + 6.72 X3 + 1.05 X4

  X1 Working capital to total assets                                      -0.0482
  X2 Retained earnings to total assets                                    0.0258
  X3 EBIT to total assets                                                 0.0441
  X4 Book equity including noncontrolling interest to total liabilities   0.3715

Zone: distress (safe above 2.6, grey from 1.1 to 2.6, distress below 1.1)
Source: SEC EDGAR; latest evidence available 2026-02-26
Limitation: A screen for financial distress that was fitted on past data. It is not a forecast of failure and not an investment recommendation.
```

The score is one number or none. If any ratio of the model cannot be calculated, the whole score is unavailable and the result names the first ratio that failed and why. A missing value is never replaced by zero, and a ratio is never left out.

A negative retained-earnings or equity value is valid input and lowers the score. A total-assets or total-liabilities value of zero or less makes the score unavailable with the reason `nonpositive_denominator`.

In a side-by-side comparison of runs the strategy offers three cells. The **Score** cell shows the number. The **Zone** cell shows safe, grey or distress. The **Model** cell shows the classic Z or Z″. Scores of different models are not comparable with one another.

The strategy scores only the latest annual report at the boundary. If that year's inputs are missing, the score is unavailable; an older year is never scored in its place.

#### On the command line
<!-- help:exclude -->

`ian runs compare` shows the three cells side by side.

## The classic Z needs a market price

X4 of the classic Z divides the company's market capitalization by its total liabilities. The market capitalization is the shared one: common shares only, at the price on the fiscal year-end. Preferred shares are not added. See [Market Capitalization](../GLOSSARY.md#market-capitalization) for when it is available.

If the market capitalization is unavailable, the classic Z is unavailable with that reason. The strategy does not switch to Z″ for a manufacturer, because the two scores are not comparable.

If the market price is in Canadian dollars and the statements in US dollars, or the other way round, the market capitalization converts the price into the statements' currency with the Bank of Canada's daily average rate. The details show the price as quoted, the rate, its date and the converted price. See [currency conversion](../GLOSSARY.md#currency-conversion). If no usable rate exists, or the price is in any other currency than the statements, the classic Z is unavailable with the reason `incompatible_currency`. The strategy converts no statement values. Z″ uses no market price.

## Presentation modes
<!-- help:exclude -->

| Mode | Content |
|---|---|
| Concise (default) | The score, the zone and model, the fiscal year-end and filing, the industry class, the ratios and the source. |
| `--details` | Adds each ratio's operands with their fiscal year-end and value. |
| `--diagnostics` | Adds the provider field, accession and filing date of every operand. |
| `--json` | The complete versioned typed result. |

## Data sources

The balance-sheet and income figures come from SEC EDGAR structured filings, at the anchor annual report's fiscal year-end. The classic Z also reads sales, the common share count, the split history and the closing price. An IFRS filer of a 20-F is supported where the statements carry the needed concepts; its figures stay in its reporting currency.

## Limitations

- **A fitted screen.** The weights come from statistical studies of past companies. The score says how a company's ratios compare with that history, not whether it will fail.
- **Equity includes noncontrolling interest.** Z″ divides total equity, with the part owned by others, by total liabilities. The published paper does not state this choice. The strategy states it in each result.
- **A filing without a total equity line.** Some US companies tag only stockholders' equity. Z″ then adds the noncontrolling interest to it, and uses the sum only when the balance sheet proves it exactly. See [Financial Math & Data Conventions](../FINANCE_MATH.md#equity-lines-that-a-filing-does-not-tag).
- **Common shares only.** The classic Z uses the market value of common shares and leaves out preferred shares.
- **No financial issuers.** The ratios do not describe a bank, an insurer or a REIT, so those issuers are not applicable.
- **No conversion of statement values.** Only the market price of the classic Z is converted, as described above.

## Watchlist options
<!-- help:exclude -->

`watchlist add-selection altman` accepts only the options every strategy takes, `--as-of` and `--no-cache`: the method has no tunable choice. It always uses SEC EDGAR data, matching the direct `altman` command. See [Local Research Workspace](../WORKSPACE.md#strategies-and-their-watchlist-options) for the command that takes them.

## Related documentation
<!-- help:exclude -->

- [Financial Math & Data Conventions](../FINANCE_MATH.md#altman-z-score-strategy) — normative formulas and conventions.
- [Glossary](../GLOSSARY.md#altman-strategy) — terms used in this guide.
- [Analysis strategy guides](README.md)
