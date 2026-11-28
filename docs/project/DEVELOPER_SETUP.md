# Developer Setup

This guide prepares a local checkout for development. For installing IAN for ordinary use, see the [Installation & Configuration Guide](../user/INSTALLATION.md) or the shorter [Quick Start](../user/QUICKSTART.md).

## Prepare a checkout

Install [Git](https://git-scm.com/) and [`uv`](https://docs.astral.sh/uv/getting-started/installation/). The project requires Python 3.12 or newer; `.python-version` selects 3.12 for the default local environment. The project uses `uv` to manage its virtual environment and dependencies.

In PowerShell, clone the repository (or open a terminal in an existing checkout), then install the locked project and development dependencies:

```powershell
git clone https://github.com/PeterPontbriand/investment-analysis-engine.git
Set-Location investment-analysis-engine
uv sync --frozen
```

`uv sync --frozen` creates or updates the checkout's `.venv` from `uv.lock`, including the development tools in the `dev` dependency group. CI uses the same frozen sync command. `uv run` below runs commands in that environment; there is no need to install the `ian` launcher globally for development.

## Configuration

No API key or provider setup is needed to install the project, run its help, or run deterministic tests. SEC EDGAR requests require a genuine `SEC_USER_AGENT` identity; set it only when working with an operation that reads SEC data. For the settings-folder location, SEC identity examples, and other optional application settings, see [Installation & Configuration — Configuration](../user/INSTALLATION.md#2-configuration).

The application stores its settings, database, and logs in per-user folders by default. `IAN_CONFIG_DIR`, `IAN_DATA_DIR`, and `IAN_LOG_DIR` can move those folders when needed; each value must be an absolute path. See [Where the application keeps its files](../user/INSTALLATION.md#where-the-application-keeps-its-files) before changing them. Local-AI configuration is optional and is not needed for direct analysis or development checks.

## Run IAN from the checkout

Run the application module from the checkout with `uv run`:

```powershell
uv run python -m investment_analysis_engine.main --help
```

This is a small smoke check: it confirms that the project environment can start the application and load its command-line interface. It does not contact a market-data or SEC service. A live analysis is a separate provider check: it needs network access, and any analysis that reads SEC data also needs `SEC_USER_AGENT`. Live market data can change and is not suitable for deterministic tests.

## Run tests

Run a focused test file while working on a specific area:

```powershell
uv run pytest tests/test_cli_help_output.py
```

Choose a test file relevant to the area being changed. To run the complete test suite locally:

```powershell
uv run pytest -n auto
```

CI runs the full test suite with coverage and requires at least 85% overall line coverage. Its full command is:

```powershell
uv run pytest -rs -n auto --cov=investment_analysis_engine --cov-report=term-missing --cov-fail-under=85
```

Tests marked `slow` are included in the full suite and excluded from the docs-only fast CI test run. Tests must not make live provider or LLM calls; those are reserved for separately marked live-network checks.

## Run development checks

These are the configured formatting, lint, and strict type checks:

```powershell
uv run ruff format --check .
uv run ruff check .
uv run mypy --strict
```

The formatting check reports files that Ruff would change. The lint check enforces the project's configured Ruff rules. MyPy checks the configured source, tests, scripts, and launcher with strict typing.

The repository also checks Markdown links, help content, planning tables, package boundaries, generated API/help files, and the test suite. The [Quality gates](README.md#quality-gates) section lists these checks and explains which tier to run for code changes and documentation-only changes. On Windows, the managed PowerShell wrapper is:

```powershell
& (Join-Path (git rev-parse --show-toplevel) 'scripts/run-quality-gates.ps1') -Slice
```

The slice check is the routine local gate for code changes. For documentation-only changes, follow the documented docs-only checks in the quality-gates section. The wrapper records complete output under `.tmp/quality-runs/`.

## Next steps

- [Analysis Strategy Development Guide](STRATEGY_DEVELOPMENT.md) — workflow for changing or adding an analysis strategy.
- [Architecture](ARCHITECTURE.md) — current module boundaries and design contracts.
- [Project & Technical Documentation Index](README.md) — plans, quality gates, and other technical references.
