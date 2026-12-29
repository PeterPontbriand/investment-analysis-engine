# Developer Setup

This guide prepares a local checkout for development. For installing IAN for ordinary use, see the [Installation & Configuration Guide](../user/INSTALLATION.md) or the shorter [Quick Start](../user/QUICKSTART.md).

## Prepare a checkout

Install [Git](https://git-scm.com/) and [`uv`](https://docs.astral.sh/uv/getting-started/installation/). The project requires Python 3.12 or newer; `.python-version` selects 3.12 for the default local environment. The project uses `uv` to manage its virtual environment and dependencies. Pull requests run the full coverage suite on Ubuntu with Python 3.12 and 3.14; the push-to-main matrix covers Ubuntu and Windows with Python 3.12 through 3.14. macOS is a preview platform: a separate advisory workflow runs the same checks there after a push to main, and nothing waits for it.

The commands below work in PowerShell, Git Bash, macOS Terminal, and Linux shells. Clone the repository (or open a terminal in an existing checkout), then install the locked project and development dependencies:

```bash
git clone https://github.com/PeterPontbriand/investment-analysis-engine.git
cd investment-analysis-engine
uv sync --frozen
```

`uv sync --frozen` creates or updates the checkout's `.venv` from `uv.lock`, including the development tools in the `dev` dependency group. CI uses the same frozen sync command. `uv run` below runs commands in that environment; there is no need to install the `ian` launcher globally for development.

## Configuration

No API key or provider setup is needed to install the project, run its help, or run deterministic tests. SEC EDGAR requests require a genuine `SEC_USER_AGENT` identity; set it only when working with an operation that reads SEC data. For the settings-folder location, SEC identity examples, and other optional application settings, see [Installation & Configuration — Configuration](../user/INSTALLATION.md#2-configuration).

The application stores its settings, database, and logs in per-user folders by default. `IAN_CONFIG_DIR`, `IAN_DATA_DIR`, and `IAN_LOG_DIR` can move those folders when needed; each value must be an absolute path. See [Where the application keeps its files](../user/INSTALLATION.md#where-the-application-keeps-its-files) before changing them. Local-AI configuration is optional and is not needed for direct analysis or development checks.

## Run IAN from the checkout

Run the application module from the checkout with `uv run`:

```bash
uv run python -m investment_analysis_engine.main --help
uv run python -m investment_analysis_engine.main about
```

These smoke checks confirm that the project environment can start the application and load its command-line interface; `about` also reports the active checkout. They do not contact a market-data or SEC service. A live analysis is a separate provider check: it needs network access, and any analysis that reads SEC data also needs `SEC_USER_AGENT`. Live market data can change and is not suitable for deterministic tests.

## Run tests

Run a focused test file while working on a specific area:

```bash
uv run pytest tests/test_cli_help_output.py
```

Choose a test file relevant to the area being changed. To run the complete test suite locally:

```bash
uv run pytest -n auto
```

For the full suite with the project's coverage threshold, use:

```bash
uv run pytest -n auto --cov=investment_analysis_engine --cov-report=term-missing --cov-fail-under=85
```

This matches the project documentation index. CI currently adds `-rs` to its pytest commands; pytest's `-r` option selects the extra test-summary categories, so this spelling omits pytest's default failure/error summary selection. The managed full-gate wrapper uses `-rfEs` to report failures, errors, and skips. Use the full gate to reproduce a CI failure or when the project owner or a spec requests it:

```powershell
& (Join-Path (git rev-parse --show-toplevel) 'scripts/run-quality-gates.ps1')
```

```bash
bash "$(git rev-parse --show-toplevel)/scripts/run-quality-gates.sh"
```

The wrappers cap pytest at four workers by default. To run serially after a parallel run stalls, use `-Workers 0` in PowerShell or `--workers 0` in a POSIX shell. This retains the full test set and coverage threshold. Tests marked `slow` are included in the full suite and excluded from the docs-only fast CI test run. Tests must not make live provider or LLM calls; those are reserved for separately marked live-network checks.

## Run development checks

These are the configured formatting, lint, and strict type checks:

```bash
uv run ruff format --check .
uv run ruff check .
uv run mypy --strict
```

The formatting check reports files that Ruff would change. The lint check enforces the project's configured Ruff rules. MyPy checks the configured source, tests, scripts, and launcher with strict typing.

The repository also checks Markdown links, help content, planning tables, package boundaries, generated API/help files, and the test suite. The [Quality gates](README.md#quality-gates) section lists these checks and explains which tier to run for code changes and documentation-only changes. The managed wrappers are available for both shell families:

```powershell
& (Join-Path (git rev-parse --show-toplevel) 'scripts/run-quality-gates.ps1') -Slice
```

```bash
bash "$(git rev-parse --show-toplevel)/scripts/run-quality-gates.sh" --slice
```

The slice check is the routine local gate for code changes. For documentation-only changes, follow the documented docs-only checks in the quality-gates section. The wrapper records complete output under `.tmp/quality-runs/`.

## Slow a refresh for an application's tests

An application's tests can act on a refresh while it runs only if the refresh lasts long enough. Set `IAN_TEST_ONLY_REFRESH_ENTRY_DELAY_SECONDS` to a number of seconds, from more than 0 to 60, for the engine process that the tests start. The engine then waits that long before it analyzes each entry of a refresh, in a refresh job of `ian serve` and in `ian refresh`. A stop request ends the wait early.

The engine refuses a positive value unless `IAN_DATA_DIR` or `IAN_DATABASE_URL` is also set, so the setting never slows the refreshes of a user's own database. The engine writes a warning to the log when a refresh waits. Do not set it in normal use.

## Next steps

### Find a suitable first task

Browse the repository's [open issues](https://github.com/PeterPontbriand/investment-analysis-engine/issues) for a task that explains the problem, defines a bounded outcome, and gives a way to verify completion. Read any linked design notes and recent discussion, and check that the issue is still open and is not already completed by a merged pull request. A small-looking task may still depend on an unresolved design choice, specialist financial evidence, or broad architectural context; those are better taken on after the decisions and evidence are settled. If the scope or expected result is unclear, ask a focused question on the issue before starting.

- [Analysis Strategy Development Guide](STRATEGY_DEVELOPMENT.md) — workflow for changing or adding an analysis strategy.
- [Architecture](ARCHITECTURE.md) — current module boundaries and design contracts.
- [Project & Technical Documentation Index](README.md) — plans, quality gates, and other technical references.
