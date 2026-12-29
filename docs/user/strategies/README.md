# Analysis Strategy Guides

An [analysis strategy](../GLOSSARY.md#analysis-strategy) is a deterministic analytical capability in Investment Analysis Engine. A [method](../GLOSSARY.md#method) is a particular calculation within a strategy when the strategy offers more than one approach.

## Available strategies

- [Graham Number](GRAHAM_NUMBER.md) — earnings-and-book-value screening ceiling.
- [Graham Growth Value](GRAHAM_GROWTH.md) — forecast-dependent growth valuation; an independent strategy with its own formula, not a variant of the Graham Number.
- [Momentum Strategy](MOMENTUM.md) — simple-moving-average/crossover analysis over historical prices.
- [Free Cash Flow & Earnings Growth Strategy](FCF_GROWTH.md) — historical total-company FCF, FCF-per-diluted-share, and diluted-EPS growth screening with explicit `PASS`, `FAIL`, or `INDETERMINATE` classification.
- [Piotroski F-Score Strategy](PIOTROSKI.md) — nine pass/fail tests on three years of reported statements, scored from 0 to 9 and shown as complete or partial.
- [Altman Z-Score Strategy](ALTMAN.md) — a screen for financial distress that combines four or five ratios from the latest annual report and reads the score as a safe, grey or distress zone.
- [Market Beta Strategy](BETA.md) — how strongly an investment's monthly returns moved with a benchmark's, from daily price histories, with the adjusted beta and the statistics of the fit.
- [Portfolio Beta Strategy](PORTFOLIO_BETA.md) — how strongly a whole portfolio's monthly returns moved with a benchmark's, weighting each holding's beta by its value, with cash, coverage and the holdings left out.

Each strategy guide follows the same general order where applicable: what the strategy does, quick start, available methods, presentation modes, inputs/assumptions/overrides, data sources, historical behavior, comparison with other calculators, limitations, and related user documentation.
