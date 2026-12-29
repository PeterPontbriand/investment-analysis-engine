# Investment Analysis Engine

> **Deterministic investment analysis with provenance-aware financial data — usable from the command line and a versioned local HTTP API.**

**New to financial analysis?** You’re not alone. Start with the [plain-language beginner guide](docs/user/BEGINNER_GUIDE.md) to learn what this project measures, how its analyses fit together, and what its results can—and can’t—tell you.

Investment Analysis Engine performs quantitative investment research for investors and for the scripts and AI agents they use, **with no AI model anywhere in its calculations**. Financial calculations are performed by deterministic Python [analysis strategies](docs/user/GLOSSARY.md#analysis-strategy); financial values retain [provenance](docs/user/GLOSSARY.md#provenance), measurement basis, and time boundaries so that a result can be inspected rather than merely accepted.

The [Analysis Strategy Guides](docs/user/strategies/README.md) describe available analytical capabilities, their inputs, data sources, and limitations. Every result is typed and structured so it can be consumed by a script, an agent, or a person reading the terminal directly. An AI assistant can read this [typed evidence](docs/user/GLOSSARY.md#typed-evidence) through the engine's local HTTP API, but the engine contains no AI model and never invents missing values; see [How AI assistants use the engine](#how-ai-assistants-use-the-engine).

**Status:** Released and under active development. See the [releases page](https://github.com/PeterPontbriand/investment-analysis-engine/releases) for the current version.

**Platforms:** Windows and Linux are supported, and the automated test suite runs on both after every merge. macOS is a preview: an advisory check runs the test suite on a Mac runner, no merge or release waits for it, and no person has tested each release on a Mac. The project is developed mainly on Windows, so platform-specific problems on macOS or Linux are possible; please report them.

> Investment Analysis Engine is research/educational software, not investment advice. See [Limitations & disclaimer](#limitations--disclaimer).

---

## See what it does first

A default [Graham Number](docs/user/GLOSSARY.md#graham-number) analysis resolves [EPS](docs/user/GLOSSARY.md#eps) and [BVPS](docs/user/GLOSSARY.md#bvps) from available financial evidence and can compare the resulting [maximum indicated price / screening ceiling](docs/user/GLOSSARY.md#maximum-indicated-price) with a [current market price](docs/user/GLOSSARY.md#current-quote), expressed as a [price relationship](docs/user/GLOSSARY.md#price-relationship):

```bash
ian graham-number KO
```

A representative result captured on 2026-09-11 at 11:18 UTC looks like this:

```text
COCA COLA CO (KO) — Graham Number (maximum indicated price): 21.14 USD
Latest available quote: 87.83 USD
Quote retrieved: 2026-09-11 11:18 UTC
Quote response age: 0 seconds
Market observation time not supplied.
Price relationship: 315.43% above the Graham Number

Basis: 3-year average diluted EPS + latest eligible fiscal-year-end BVPS
EPS (3-year average): 2.66 USD
Book value per common share: 7.48 USD
Sources / freshness: EPS — derived from SEC EDGAR (available 2026-02-20); BVPS — derived from SEC EDGAR (available 2026-02-20)
Limitation: The Graham Number is a maximum indicated price / screening ceiling, not a complete intrinsic-value conclusion or investment recommendation.
```

Live prices and newly published filings change, so the numbers above are illustrative. When evidence from a supported data source supplies an instrument name, the heading uses `Instrument Name (TICKER)`; otherwise it safely falls back to the ticker alone. The important part is the shape of the answer: the result names the method, shows the market comparison, identifies the financial basis, summarizes data sources/freshness, and states the method limitation.

The current share price — a [quote](docs/user/GLOSSARY.md#current-quote) — comes from Yahoo Finance. By default the program reuses a quote for up to five minutes before asking for a fresh one. If a fresh price can’t be obtained, the report leaves out the price comparison rather than showing it with an old price; the Graham Number itself is still shown. “Market observation time not supplied” in the sample means Yahoo doesn’t tell the program when that price was last traded. The [Graham Number Strategy Guide](docs/user/strategies/GRAHAM_NUMBER.md) gives the exact timing rules. `--no-cache` makes the program fetch fresh data instead of reusing stored copies.

Want to inspect more?

```bash
ian graham-number KO --details
ian graham-number KO --diagnostics
ian graham-number KO --json
```

`--json` produces [machine-readable output](docs/user/GLOSSARY.md#machine-readable-output) in [JSON](docs/user/GLOSSARY.md#json), intended for another program rather than primarily for a person.

For ordinary usage, see the [Usage Guide](docs/user/USAGE.md). For the formula, assumptions, data sources, and interpretation, see the [Graham Number Strategy Guide](docs/user/strategies/GRAHAM_NUMBER.md).

---

## Who is this for?

Investment Analysis Engine is being built for several overlapping audiences, with investors first:

- **Experienced investors who already maintain spreadsheets, databases, screens, or scripts** and want calculations whose data and assumptions they can challenge, compare, override, and audit.
- **Experienced investors who are not software specialists** and want a low-friction way to go from a [ticker symbol](docs/user/GLOSSARY.md#ticker) to a useful, intelligible result. The [Suite installer](https://peterpontbriand.github.io/investment-analysis-suite/) installs the Engine and the Desktop app in a few selections, and the installation guide deliberately assumes very little prior software-development knowledge.
- **New to investing or financial analysis** and looking for an approachable explanation before trying the software? Start with the [Beginner’s Guide](docs/user/BEGINNER_GUIDE.md); no prior financial-analysis background is assumed.
- **Technically comfortable people learning investing** who want the running software and its documentation to reinforce one another.
- **AI agents and other programs** that consume typed, provenance-aware results rather than free-form text.
- **Software engineers, architects, AI practitioners, and prospective contributors** who want to review the project design, implementation plans, and reliability boundaries. See [Project & Technical Documentation](docs/project/README.md).

When terms such as [TTM](docs/user/GLOSSARY.md#ttm), [SMA](docs/user/GLOSSARY.md#sma), [margin of safety](docs/user/GLOSSARY.md#margin-of-safety), [look-ahead bias](docs/user/GLOSSARY.md#look-ahead-bias), or [override](docs/user/GLOSSARY.md#override) have a project-specific meaning, the documentation links to the project's definition rather than assuming that every reader uses the term identically.

---

## Getting started

The fastest way to see results is the [Suite installer](https://peterpontbriand.github.io/investment-analysis-suite/). Download it, install the Engine and the Desktop app, then open the sample workspace in the Desktop app. You need no command line, Git or Python, and the sample needs no internet connection. [Install with the Suite installer](docs/user/INSTALLATION.md#install-with-the-suite-installer) describes each step.

If you prefer the command line, choose the guide that matches what you need:

- **New to Git or Python?** Follow the [Installation & Configuration Guide](docs/user/INSTALLATION.md).
- **Already comfortable with Python development?** Use the [Quick Start](docs/user/QUICKSTART.md).
- **Already installed?** Go directly to the [Usage Guide](docs/user/USAGE.md).

The guides cover Windows, Linux, and macOS (a preview). The engine needs no GPU and no AI model.

---

## What you can analyze today

Browse the [Analysis Strategy Guides](docs/user/strategies/README.md) for available strategies and methods. Run `ian --help` to discover commands in your installed version, and use each command's `--help` for its supported options.

[`yfinance`](https://ranaroussi.github.io/yfinance/) is an independent open-source library that Investment Analysis Engine uses to access Yahoo Finance data. It is not affiliated with, endorsed by, or vetted by Yahoo.

An [analysis strategy](docs/user/GLOSSARY.md#analysis-strategy) is a deterministic analytical capability in the application. A [method](docs/user/GLOSSARY.md#method) is a particular calculation within a strategy when that strategy offers more than one approach; every strategy currently implemented has exactly one. Graham Number and Graham Growth Value, for example, are two independent strategies with different formulas, not two methods of one strategy.

Each strategy has its own guide under [Analysis Strategy Guides](docs/user/strategies).

Want to save a result, track a group of tickers, or re-run several tickers at once instead of one-off commands? See [Local Research Workspace](docs/user/WORKSPACE.md).

---

## Understanding and trusting a result

Investment Analysis Engine uses **progressive disclosure** so an ordinary result can stay readable without hiding the evidence needed to inspect or audit it. A result can be expanded from a concise investor-oriented view into progressively deeper layers of information:

- the calculation result, interpretation, important freshness/source context, warnings, and limitations;
- the financial facts, measurement bases, dates, data sources, and derivations behind the calculation;
- technical information about how the software resolved or failed to resolve those facts; and
- a structured [machine-readable representation](docs/user/GLOSSARY.md#machine-readable-output) for integration with other software.

This separation keeps routine analysis approachable while preserving the provenance and technical evidence needed for deeper scrutiny. The [Usage Guide](docs/user/USAGE.md) and individual [Analysis Strategy Guides](docs/user/strategies/README.md) explain how to request the available levels of detail.

Historical analysis also distinguishes when a fact describes from when that fact actually became available. This helps avoid [look-ahead bias](docs/user/GLOSSARY.md#look-ahead-bias).

Two calculations can legitimately disagree because they use different formulas, data sources, measurement conventions, dates, adjustment rules, or assumptions. The individual strategy guides explain the most important comparison points for each analysis.

---

## How AI assistants use the engine

The core rule is simple: **the engine contains no AI model, and no AI model becomes the source of financial truth.**

- Financial calculations, validation, resolution rules, and computed values are always performed by deterministic Python analysis strategies.
- Data sources supply external information through narrow validated boundaries.
- An AI assistant, script, or application reaches the engine only through its versioned local HTTP API (see the [API Guide](docs/user/API.md)). It receives the same typed results as any other client, and the engine never calls it.
- Missing financial facts do not silently become zero.
- Analysis strategies never receive invented financial values.

A GPU is not required.

---

## For technical reviewers and contributors

The investor/user documentation is intentionally separated from project implementation material.

Start with the [Project & Technical Documentation Index](docs/project/README.md) for:

- the architecture;
- the Master Plan and design rationale;
- the active milestone implementation plan;
- active step/slice plans and status;
- [engineering quality gates](docs/project/README.md#quality-gates); and
- deployment/configuration artifacts intended for project reviewers.

### Documentation authority

For implementation work, use:

1. the implementation request, issue, or explicitly agreed task currently being worked on;
2. the **active milestone implementation plan**;
3. the Master Plan;
4. the Architecture Guide and Discovery Workbook;
5. specialized references such as Financial Math and strategy guides; and
6. convenience/readme material.

The [Project & Technical Documentation Index](docs/project/README.md) is the single navigation point for identifying the active milestone, step, and slice documents. The root README does not hard-code that moving project status.

---

## Documentation

- [Investor & User Documentation](docs/user/README.md) — installation, usage, terminology, financial math, hardware, and strategy guides.
- [Project & Technical Documentation](docs/project/README.md) — architecture, roadmap, design rationale, milestone plans, step/slice plans, and engineering review material.
- [Documentation Router](docs/README.md) — choose the documentation set relevant to you.

---

## Limitations & disclaimer

Investment Analysis Engine is not an investment recommendation engine. A deterministic formula can still be inappropriate for a particular company, and accurate data from a data source can still be incomplete, stale, restated, differently defined, or economically misleading without context.

Each strategy answers a bounded analytical question. A historical screen does not establish future performance, and a formula-based estimate depends on its assumptions. Read the selected strategy's guide for the scope and limitations of its results.

Companies that file only in Canada are not supported by the strategies that read company financial statements, because those statements are read from SEC filings. Canadian-listed companies that also file with the SEC are supported.

Nothing in this repository, its documentation, generated output, or related materials constitutes financial, investment, legal, or tax advice. Verify source data, assumptions, methods, and outputs independently before making investment decisions.

---

## License

Distributed under the [Apache License 2.0](LICENSE). The copyright notice is in [NOTICE](NOTICE).

The engine and the desktop application are open source under Apache-2.0. The planned assistant, evaluator and portfolio applications, and any hosted service, may be sold. The [suite direction record](https://github.com/PeterPontbriand/investment-analysis-suite/blob/main/docs/DIRECTION.md#licensing-and-the-openpaid-line-2026-12-09-project-owner) states this rule.

The license covers this project's code. It does not cover data from third-party providers. Each provider's terms apply to its data. The default price source, Yahoo Finance, allows personal use only. The [provider terms record](docs/project/PROVIDER_TERMS.md) states what each provider's terms say.

The engine accepts no code pull requests yet. See [CONTRIBUTING.md](CONTRIBUTING.md).
