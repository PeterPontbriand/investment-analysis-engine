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
| X4 | Z: market value of common and preferred shares ÷ total liabilities. Z″: total equity, including noncontrolling interest, ÷ total liabilities |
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

X4 of the classic Z divides the market value of the company's shares by its total liabilities. Common shares count with their [market capitalization](../GLOSSARY.md#market-capitalization), at the current price or, with an as-of date, at the last closing price up to that date. Preferred shares count with the amount that the annual report states for them. See [Market Capitalization](../GLOSSARY.md#market-capitalization) for when it is available.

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
- **A filing without a total equity line.** Some US companies tag only stockholders' equity. Z″ then adds the noncontrolling interest to it, and uses the sum only when the balance sheet supports it. See [Financial Math & Data Conventions](../FINANCE_MATH.md#equity-lines-that-a-filing-does-not-tag).
- **Preferred shares at the reported amount.** An annual report gives no market price for preferred shares, so the classic Z uses the amount that it states. Without an amount that can be relied on, preferred shares are left out and a warning says so.
- **No financial issuers.** The ratios do not describe a bank, an insurer or a REIT, so those issuers are not applicable.
- **No conversion of statement values.** Only the market price of the classic Z is converted, as described above.

## Watchlist options
<!-- help:exclude -->

`watchlist add-selection altman` accepts only the options every strategy takes, `--as-of` and `--no-cache`: the method has no tunable choice. It always uses SEC EDGAR data, matching the direct `altman` command. See [Local Research Workspace](../WORKSPACE.md#strategies-and-their-watchlist-options) for the command that takes them.

## Design decisions

These are the choices that can change a Z-Score or whether you get one. The choices that other strategies share are under [shared design decisions](../FINANCE_MATH.md#shared-design-decisions).

### The industry decides which of Altman's models is used

A manufacturer gets the classic Z of 1968. Another company that is not financial gets Z″.

- **Why:** Altman built the classic Z from manufacturers. Z″ leaves out sales, because sales compared with assets differ widely between industries.
- **Rejected:** one model for every company, or letting you choose the model.
- **Source:** [Edward Altman, "Predicting Financial Distress of Companies", 2000](https://moodle2.units.it/pluginfile.php/322514/mod_resource/content/0/Zscores.pdf): the original sample was manufacturers, and the model without sales is for "non-manufacturers," to "minimize the potential industry effect." Using the industry code of the annual report is a project choice.

### The weights are Altman's own

The weight of sales in the classic Z is 0.999. Altman also prints it rounded to 1.0.

- **Why:** The weights and the cut-offs belong together. Changing one makes the zones wrong.
- **Rejected:** the rounded weight of sales.
- **Source:** [Edward Altman, "Predicting Financial Distress of Companies", 2000](https://moodle2.units.it/pluginfile.php/322514/mod_resource/content/0/Zscores.pdf), in the section on the Z-Score model for the classic Z, and in the section on non-manufacturers for Z″.

### The zones are Altman's, and the Z″ cut-offs are adjusted for the missing constant

Altman prints one form of Z″ that adds 3.25 to every score. The form used here does not add it, so the same 3.25 is subtracted from the two cut-offs: 5.85 becomes 2.60, and 4.35 becomes 1.10.

- **Why:** Both forms then put every company in the same zone.
- **Rejected:** adding the constant, or using the cut-offs of one form with the other.
- **Source:** [Edward Altman's slides of 2017](https://www.hofstra.edu/pdf/community/bdc/breslin/breslin-evolution-of-altman-z-score.pdf), slide 11 for the classic Z and slide 27 for Z″. The slides round the lower cut-off of the classic Z to 1.80, and [Edward Altman, "Predicting Financial Distress of Companies", 2000](https://moodle2.units.it/pluginfile.php/322514/mod_resource/content/0/Zscores.pdf) gives 1.81, which is used here.

### The classic Z counts preferred shares in the market value of equity

Annual reports give no market price for preferred shares, so the amount that the report states for them is added to the market value of the common shares. When the report states an amount for each class of preferred shares, the amounts are added together. Preferred shares of a subsidiary are not counted. See [companies with preferred shares](../FINANCE_MATH.md#companies-with-preferred-shares).

- **Why:** This is Altman's own definition.
- **Rejected:** common shares only.
- **Source:** [Edward Altman, "Predicting Financial Distress of Companies", 2000](https://moodle2.units.it/pluginfile.php/322514/mod_resource/content/0/Zscores.pdf): "Equity is measured by the combined market value of all shares of stock, preferred and common." Using the amount in the annual report is a project choice.
- **Changed:** in the first release after 1.5.0. Release 1.5.0 and earlier releases count common shares only. A result saved by one of them keeps its number.
- **Limit:** When a company has preferred shares but its report gives no amount that can be relied on, the score counts common shares only and a warning says so. The score is then slightly too low.

### Earnings before interest and taxes are the operating income

When a company reports no operating income, its interest expense is added back to its income before taxes. When it reports no interest expense either, there is no score.

- **Why:** Most companies report operating income directly. The other way gives the same kind of figure from two lines that the company reports.
- **Rejected:** adding interest back for every company. Companies do not all report interest in the same way. Leaving interest out when it is not reported is also rejected, because the figure would then be too low.
- **Source:** [Edward Altman, "Predicting Financial Distress of Companies", 2000](https://moodle2.units.it/pluginfile.php/322514/mod_resource/content/0/Zscores.pdf): the ratio is "earnings before interest and taxes/total assets." Using operating income for it is a project choice.
- **Limit:** Income from outside the main business, such as gains on investments, is not counted in operating income. It is counted when the figure is worked out from income before taxes.

### The classic Z uses the latest share price

Without an as-of date, it is the current price. With one, it is the last closing price up to that date. The other figures are from the annual report.

- **Why:** The market value then shows what investors think of the company now.
- **Rejected:** the price on the last day of the fiscal year.
- **Source:** No published source. This is a project choice.

### Z″ counts the equity that other owners hold in subsidiaries

- **Why:** The assets and the liabilities of these subsidiaries are counted in full, so the equity must be too.
- **Rejected:** only the equity that belongs to the company's own shareholders.
- **Source:** [Edward Altman, "Predicting Financial Distress of Companies", 2000](https://moodle2.units.it/pluginfile.php/322514/mod_resource/content/0/Zscores.pdf) uses "the book value of equity" and does not say which one. Counting all of it is a project choice.

### A bank, an insurer or a real estate trust gets no score

- **Why:** Their balance sheets work differently, and the model was not built for them.
- **Rejected:** using Z″ for them.
- **Source:** [Wikipedia, "Altman Z-score"](https://en.wikipedia.org/wiki/Altman_Z-score): the models are not "recommended for use with financial companies."

### Total liabilities are worked out when the balance sheet gives no total

They are then the balance sheet total less the equity of all owners. When an amount that belongs to outside owners has no clear place, there is no score.

- **Why:** Some large companies list their debts line by line and state no total. The two sides of a balance sheet are equal, so the rest is what the company owes.
- **Rejected:** refusing a score for these companies, or adding up the separate debts. A debt under an unusual name would be missed.
- **Source:** No published source. This is a project choice.

### A score needs every ratio

- **Why:** The weights were fitted to all of the ratios together. A score without one cannot be read against the zones.
- **Rejected:** a partial score.
- **Source:** No published source. This is a project choice.

## Related documentation
<!-- help:exclude -->

- [Financial Math & Data Conventions](../FINANCE_MATH.md#altman-z-score-strategy) — normative formulas and conventions.
- [Glossary](../GLOSSARY.md#altman-strategy) — terms used in this guide.
- [Analysis strategy guides](README.md)
