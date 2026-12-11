# Contributor Walkthrough: One Analysis from CLI to Result

This walkthrough follows one currently supported route: a user runs Momentum directly from the command line with `ian momentum AAPL`. It shows the main handoffs in that route, with links to the code that owns each one. Other strategies and execution modes can compose their work differently; this example is not a description of every route through IAN.

## 1. The command becomes a strategy selection

The root Typer application in [`investment_analysis_engine/cli.py`](../../investment_analysis_engine/cli.py) adds strategy commands through the CLI tier. That tier pairs Momentum's command with its strategy behavior in [`investment_analysis_engine/cli_strategy_wiring.py`](../../investment_analysis_engine/cli_strategy_wiring.py). The Momentum command itself is in [`investment_analysis_engine/strategies/momentum/cli.py`](../../investment_analysis_engine/strategies/momentum/cli.py).

For `ian momentum AAPL`, the command reads the ticker and any options, then turns the options into a validated [`MomentumSelection`](../../investment_analysis_engine/strategies/momentum/selection.py). If window or RSI options are omitted, their values come from Momentum's settings. The command passes the ticker and selection to the shared `analyze_for_command` helper, which calls the direct-analysis application operation.

## 2. The application dispatches and composes the run

[`investment_analysis_engine/application/analysis.py`](../../investment_analysis_engine/application/analysis.py) normalizes the ticker, asks the application tier for the runner that owns the selection, and records the run's execution time. The selection's analysis and method identifiers lead to Momentum's runner in [`investment_analysis_engine/application/tier.py`](../../investment_analysis_engine/application/tier.py), which delegates to Momentum's `run` function in [`investment_analysis_engine/strategies/momentum/application.py`](../../investment_analysis_engine/strategies/momentum/application.py).

That function composes run-scoped dependencies and calls [`execute_momentum`](../../investment_analysis_engine/strategies/momentum/workspace.py). It supplies the history start date from Momentum settings, opens the production historical client through the shared provider builder, and composes an instrument profile. If the user requested `--save-run`, the shared direct-analysis operation also opens the workspace database and persists the captured run; without that option, this direct route does not persist it.

## 3. The analyzer resolves price history and calculates

For this Momentum route, historical prices come from Yahoo Finance through the [`yfinance` adapter](../../investment_analysis_engine/data/yfinance/client.py). The shared [`MarketDataProvider`](../../investment_analysis_engine/data/market_data.py) boundary returns normalized historical data; the production builder in [`investment_analysis_engine/application/providers.py`](../../investment_analysis_engine/application/providers.py) can wrap the provider with the historical-price cache. The selected cache setting controls that behavior. The analyzer does not call the data source directly.

`execute_momentum` passes the provider and a point-in-time `AnalysisContext` to [`MomentumAnalyzer`](../../investment_analysis_engine/strategies/momentum/analyzer.py). Its input resolver fetches history, applies the requested `as_of` boundary, checks data quality, and retains the resolution trace and per-price provenance. When the required inputs are usable, `compute_momentum_metrics` in the same module calculates the moving averages, crossover state, and supporting RSI from the normalized `Close` series. This is deterministic Python calculation. The engine has no language-model code on any route.

## 4. A strategy-owned result is presented to the user

The analyzer returns a typed `MomentumRun` containing status, metrics when available, the data context, and retained input-resolution evidence. The workspace adapter captures the run and display inputs. Momentum's application function wraps that capture in a [`StrategyRun`](../../investment_analysis_engine/application/strategy_run.py), with callbacks for Momentum's own typed document and text presentation.

The shared application operation returns an `AnalysisOutcome` that carries the strategy document, run outcome, optional saved-run ID, and text renderer. The CLI helper selects concise text, details, diagnostics, or JSON and writes it to the terminal. Momentum's presentation and document mapping live in [`investment_analysis_engine/strategies/momentum/presenter.py`](../../investment_analysis_engine/strategies/momentum/presenter.py) and its result contract lives in [`investment_analysis_engine/strategies/momentum/envelope.py`](../../investment_analysis_engine/strategies/momentum/envelope.py). These preserve relevant provenance such as the data source, observation dates, cache origin, and resolution events, alongside explanation or an explicit unavailable/failure reason.

## Continue exploring

- [Architecture](ARCHITECTURE.md) describes the system boundaries, strategy boundary, and data ownership.
- [Analysis Strategy Development Guide](STRATEGY_DEVELOPMENT.md) explains strategy-owned behavior and the execution trace in more depth.
- [Momentum Strategy Guide](../user/strategies/MOMENTUM.md) describes the method, inputs, output, and its limitations for users.
- [Financial Math & Data Conventions](../user/FINANCE_MATH.md#momentum-strategy) defines the calculation semantics.
