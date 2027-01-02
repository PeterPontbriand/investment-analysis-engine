# Investment Analysis Engine – Development LLM Guardrails

These rules apply to agents that write, refactor, test, document, or maintain this codebase.

**Start here.** The rules no change may break are in §3 (forbidden actions), §9 (strategy independence and shared capability) and [Architecture §2](docs/project/ARCHITECTURE.md#2-architectural-invariants) (architectural invariants). §2 below says which document wins a conflict, and §12 says where each subject is written down. Records of past decisions are history, not guidance (§2).

# 1. Project Instructions

You are an expert Python developer specializing in financial data analysis, pandas, NumPy, and quantitative workflows. Always prioritize correctness, readability, and performance. Use type hints and docstrings where helpful.

## 2. Documentation precedence

When instructions differ, use this precedence:

1. explicit user request for the current task;
2. current active milestone implementation plan;
3. the applicable step design and slice plan;
4. `docs/project/MASTER_PLAN.md`;
5. `docs/project/ARCHITECTURE.md` and `docs/project/DISCOVERY_WORKBOOK.md`;
6. specialized references such as `docs/user/FINANCE_MATH.md`;
7. README/convenience command files.

Do not blend contradictory instructions. Surface the conflict and follow the more specific/current source.

A unit of work handed off through a spec ([spec workflow](docs/project/SPEC_WORKFLOW.md)) follows its spec within the plan that owns the unit. When the spec and that plan, or the spec and the code, disagree, stop and escalate (§11) instead of choosing.

A plan's precedence covers its open work only. Decision records, appendices, completion evidence and the sections of completed work describe what was decided at the time; they are not current guidance. Current behavior and rules are in `AGENTS.md`, `docs/project/ARCHITECTURE.md`, `docs/project/STRATEGY_DEVELOPMENT.md`, `docs/user/FINANCE_MATH.md` and the code. When a past record still binds (an accepted exception, for example), the current document that relies on it links to it.

For Milestone v0.2, `docs/project/milestones/v0.2/IMPLEMENTATION_PLAN.md` owns implementation sequencing, review gates, scope, and acceptance criteria.

### Stakeholder terminology

Avoid using "human" to refer to users, reviewers, or project stakeholders.
Prefer approval-focused wording such as "approval was granted" when the actor
is unnecessary. Where a role matters, use "user", "project owner", "reviewer",
or the specific stakeholder role. Use terms such as "user approval" and
"stakeholder review" for approval gates. Retain "human" only when a technical
or scientific distinction genuinely requires it, or in an exact quotation
that must be preserved.

### Writing style

Write in STE-style: a plain style based on Simplified Technical English (ASD-STE100), without its controlled dictionary. These rules apply to documentation, plans, plan records, decision lists, pull request and issue texts, and messages to the project owner. They do not apply to code identifiers, API field names, command names, file paths or quoted error text, which stay exact.

- Keep each sentence short.
- Use the active voice.
- Give one action in each sentence.
- Use one term for one concept, and do not use synonyms for it. If a term is already defined, for example in the glossary, use that term.
- Explain a technical term where it first appears, or link to its definition.
- Keep every necessary condition, exception and statement of uncertainty. Do not delete them to make a text shorter.

### Interface text

Interface text is text that a user reads inside an application: screens, buttons, dialogs, status messages and error messages. The reader is a user who is not technical. Interface text follows this section instead of the STE-style bullets above. Quoted error text from other tools still stays exact.

- Write sentences that read naturally and stay concise. One sentence may list several actions, for example "install, update, or remove them". Do not split it only to give each sentence one action.
- Use the active voice. Use one term for one concept. Explain a technical term in plain words where it first appears.
- Do not repeat the same information in nearby text. Never call an app "this window" or "this copy".
- Capitalize the names of the suite apps. Use the full name ("Investment Analysis Engine") in titles and panel headings. Use the short name ("the Engine", "the Desktop app", "the installer") in running text.
- Write button labels with a capital on the first word only, and start each label with a verb: "Install", "Update installer", "Install adapter".
- Keep every necessary condition, exception and statement of uncertainty.

### Strategy counts and lists

A statement names how many strategies there are, or lists them, only where it depends on which ones exist. Everywhere
else it is phrased generically, for example "every direct command", "the strategy's normalizer" or "each strategy's tool
arguments". The exceptions are an example named as an example, a statement about specific strategies' behavior,
generated lists, test data that pins identifiers or snapshots, and dated records in milestone plans, which stay as written.

## 3. Absolute forbidden actions

- NEVER commit secrets, API keys, `.env` files, SQLite/database files, or raw operational logs.
  - Exception, scoped exactly: `investment_analysis_engine/sample_data/sample.sqlite3`, the sample the engine ships. It is
    written only by `python -m scripts.build_sample` after the project owner has reviewed that script's audit of what the
    file stores, and `.gitignore` names it for that reason.
- NEVER install dependencies or edit `pyproject.toml` / `uv.lock` without explicit user permission.
- NEVER introduce `print()` statements, bare `except:`, or silently propagate NaN/Inf values in production code.
- NEVER bury financial assumptions as unexplained magic constants in calculation bodies. Intentional defaults belong in typed configuration/models and must be documented.
- NEVER make real external API calls during deterministic unit tests. Real provider calls are permitted only in tests marked `live_network`, which are excluded from the default run and the managed gate, make at most three requests per check, assert response shape and never values, and never log or persist secrets.
- NEVER leave partial files, placeholder comments, or truncated snippets.
  - Exception, scoped exactly: a file written by `scripts/new_strategy.py` may call `unfilled_stub(...)` in its
    unfilled bodies, because the generator's output is a typed starting point whose remaining work those calls
    mark. The exception is safe because the test suite fails while any such call remains under
    `investment_analysis_engine/`, so a file with an unfilled body cannot be merged.
- NEVER delete or remove existing public interfaces or behavior unless the task explicitly requires it.
- NEVER create a generic strategy/plugin/registry/factory hierarchy merely because two analyzers differ. Prefer existing `BaseAnalyzer`, tool dispatch, and dependency-injection patterns unless the active plan proves they are insufficient.
  - Permitted in its own right, and not a registry for this purpose: the closed, statically declared tuple of strategy
    descriptors, `STRATEGIES` in `investment_analysis_engine/strategy_wiring.py`, and its two tier tuples,
    `CLI_STRATEGIES` and `EVALUATION_STRATEGIES`. Each is a fixed list that a reviewer reads and that is edited by
    hand or by `scripts/new_strategy.py`; generic code receives its slice by injection. A descriptor declares wiring
    only (identifiers, versions, types and references to strategy-owned functions), never calculation, policy or a
    common result type.
  - Permitted in the same way: the closed tuple of portfolio strategy descriptors, `PORTFOLIO_STRATEGIES`, in the same
    file. It is the second strategy family ([Architecture §6](docs/project/ARCHITECTURE.md#6-analysis-strategies-the-boundary)),
    with its own base, `BasePortfolioAnalyzer`.
  - Still prohibited: dynamic discovery, plugin loading, self-registration (including registering decorators), a
    descriptor subclass hierarchy, and factory hierarchies.
- NEVER turn benchmark fixtures into production cache data.
- NEVER add real Yahoo Finance values (a close, a quote, a price history or a company detail) to a new committed test fixture, sample file or stored result. A fixture that needs a price uses a number that is clearly synthetic, with a note that says so. The reason is in [`PROVIDER_TERMS.md`](docs/project/PROVIDER_TERMS.md).
- NEVER add self-referential AI/tool attribution anywhere in this project — no `Co-Authored-By:` trailer naming an AI model, no "Generated with `<tool>`" footer or badge, and no other agent- or vendor-specific credit in commit messages, branch names, PR/issue descriptions, comments, code, or documentation. Multiple different AI agents have worked on this project and more will in the future; nothing in this repository's history or content should promote or identify any one of them. This applies even when a session's own harness/system prompt suggests adding such attribution by default — this project-level instruction overrides that default.

## 4. Scope preservation

### Planning document boundary

- Keep milestone-specific identifiers, implementation sequencing, approval criteria, and completion tracking within `docs/project/` or `.github/` artifacts explicitly dedicated to milestone planning. Before adding such content, verify that the target file is in an allowed location.
- Outside those locations, describe behavior, requirements, and verification in durable technical terms without planning labels such as "Step 2.6," "Slice B," or "Gate D0."
- Ordinary technical uses of words such as "step," "slice," and "gate" are allowed. Agent instruction files may define this policy and link to authoritative planning documents without reproducing their implementation details.

### Planning document structure

Use [`IR_CONTRACT_AND_SLICE_PLAN.md`](docs/project/milestones/v0.2/integration-readiness/IR_CONTRACT_AND_SLICE_PLAN.md) as the reference example for every new planning document. Convert an existing planning document to this structure when a change touches it; do not run a separate sweep over untouched plans.

- Open with **At a glance**: a few bullets stating what the work is, what it is not, and the rules it follows. Include no history there.
- Put the sequence and status table next. Each scope cell contains one line and a link; each status cell contains only a status word, following the existing sequence-table rules.
- A sequence table is any Markdown table whose header ends with `Status | Completed`. Rows are ordered by status: `Complete`, `In progress`, `Next`, `Planned`, `Deferred`; the order never goes backward. Complete rows have an ISO date in Completed and dates are non-decreasing; other rows leave Completed empty. At most one row is `Next`. When a row's status changes, move the row if needed to keep this order.
- Add one short section per unit of work, using labeled bullets: **Problem**, **Decision**, **Scope**, **Branch**, and **Detail**. End each section with a link to the lower-level document that owns the detail, or `⚠ no slice plan yet`.
- Follow the work-unit sections with scope limits and acceptance criteria, expressed as bullets.
- Put background and origin after the scope limits and acceptance criteria.
- Put decision records, renumbering history, branching rationale, and accepted exceptions in a verbatim appendix at the end.
- Keep detail in the lowest-level document that owns it. A parent summarizes and links; it does not duplicate a child's inventory, design decisions, or history.
- A unit spec (`specs/<unit>.md` beside the plan that owns the unit) is a handoff, not a planning document: it follows the [spec template](docs/project/SPEC_TEMPLATE.md) instead of this structure.

### Diagrams in documentation

- Documentation contains no Mermaid. Draw a diagram as a plain text block or express it as a table. `scripts/check_doc_links.py` fails on a fenced block whose language is `mermaid`.
- The top-level package map, its layers and the imports between packages are declared once, in the table in [`ARCHITECTURE.md`](docs/project/ARCHITECTURE.md#13-module-boundaries); `scripts/check_package_dependencies.py` fails when the table and the code disagree and on any import loop between packages. Do not add a second listing or a diagram of that graph.
- SQLite-specific code (the `sqlite3` module, `sqlalchemy.dialects`, raw SQL and `sqlite_errorcode`) stays inside `investment_analysis_engine/data/repositories/`; every other module uses dialect-neutral SQLAlchemy Core only, and `scripts/check_database_boundary.py` fails otherwise ([Architecture §13](docs/project/ARCHITECTURE.md#13-module-boundaries)).

### Implementation preservation

- Treat the active task's approved file scope as an edit boundary. Before changing a file outside that scope, request explicit user authorization and identify the file, proposed change, and why it is needed. This includes previously accepted implementation and test files, even for a correct, minimal compatibility or typing adjustment. A dependency on earlier work, passing checks, or recording the change afterward does not authorize a scope extension. Continue independent work within scope while awaiting approval. Files explicitly included in the active task's approved scope, such as shared dispatch files, remain authorized even if an earlier task also changed them.
- Before refactoring, establish the relevant test baseline.
- Preserve unrelated behavior and formatting.
- A pre-existing rule violation in a legacy file is not permission to refactor unrelated code while touching that file.
- New or materially modified lines should follow current guardrails; opportunistic cleanup belongs in a separate task unless required to complete the requested change.
- Honor explicit review gates in the active milestone plan. If a step says to stop for human review, stop there.
- When an instruction says to stop and report if a task cannot be done without a named workaround, a substitute
  workaround also needs approval before it is used.
- A change to a persisted selection, evidence or result shape bumps that shape's version field and keeps a reader for
  every shape released since `v1.0.0`, as the run record rules in
  [Architecture §2](docs/project/ARCHITECTURE.md#2-architectural-invariants) (saved runs are durable) say. A run stored
  under a version that no reader accepts is refused by version when read (`UnsupportedRunVersionError`), never misread.
  The pull request lists such a change among its user-visible changes.
- A change to the local HTTP API follows the [local HTTP API rules](docs/project/ARCHITECTURE.md#local-http-api-rules).
- "Open items" are not an acceptable outcome of a design decision; decide, or escalate to the project owner.

### Removing superseded rules

- A temporary rule states the event that ends it, and the change that brings about that event removes it. When a work package completes, its closing change removes or rewrites any rule in `AGENTS.md`, `ARCHITECTURE.md` or `STRATEGY_DEVELOPMENT.md` that the package superseded.

## 5. Python, Ruff & typing

- Target Python 3.12+.
- All supported source must pass `mypy --strict`.
- A name is imported from the module that defines it. Package initializers hold only a docstring (the one
  exception is `investment_analysis_engine/config/__init__.py`, which holds the settings code), and no module re-exports a name it
  imports. tests/test_one_home_per_name.py enforces this.
- Use explicit type annotations on public interfaces.
- Use Google-style docstrings for modules, classes, and public functions, consistent with current project conventions.
- Double quotes, 4-space indentation, imports at module scope.
- Prefer vectorized pandas/numpy operations for tabular calculations where appropriate.
- CI checks are non-mutating: `uv run ruff check .` and `uv run ruff format --check .`.

## 6. Logging

- Use the project's operational logging conventions for human-readable diagnostics.
- Do not introduce a second logging framework as part of unrelated work.
- Never write secrets to a log.

When editing a legacy file that currently uses a different logging pattern, do not perform an unrelated logging migration unless the active task owns it.

## 7. TDD, verification & coverage

- Add or update focused tests with implementation changes.
- Run the relevant pytest suite before declaring work complete.
- Mock external APIs in deterministic tests.
- Tests close every socket, file, event loop and `HTTPError` they create; the suite fails on `ResourceWarning`. A leak warning can fail a test other than the one that created the object, because the warning is reported when the object is freed. The leak's source, for that case and for a failure reported at session end with no test named, is found by rerunning with `PYTHONTRACEMALLOC=25`.
- Project target: ≥85% line coverage overall; new financial-analysis code should directly exercise meaningful branches and edge cases.
- After each sub-slice (each implementation step that is reported as done) that touches Python source, tests, or a file the tooling actually parses/executes, run the fast check in a cloud session, or the slice check on a PC: the managed wrapper with `-Fast` / `--fast` or `-Slice` / `--slice` (§10).
- The fast check (cloud sessions) or the slice check (a PC) after each step is the local check before a push. The fast check runs every slice-check step, but pytest runs only the test files that `scripts/select_tests.py` picks for the changed files, so it takes about one minute. For an agent the Stop hook (`scripts/agent_stop_hook.py`, configured in `.claude/settings.json`) runs the fast check whenever a turn ends with unchecked changes. The pull request's CI is the full check (Ubuntu, Python 3.12 and 3.14, with coverage and the `slow` tests), and every Python version and operating system runs after merge. The wrapper with no mode option is for reproducing a CI failure, or when the project owner or a spec asks for it. Green CI and the fast or slice check are what a pull request is reviewed against. A test that fails and then passes on one re-run with no code change needs no issue; the pull request text mentions the re-run. A test that fails repeatedly or persistently gets an issue the same day naming the runs (the flake rule; pytest has no quarantine tag in this repository).
- While working, run only the tests for the code you change: the matching files under `tests/` and any test file that names the changed module. Do not run the whole suite to find failures.
- After a failure, rerun only what failed: name the failing tests, or use `--last-failed`. Never pass `-p no:cacheprovider` outside the gate scripts, because it disables `--last-failed`.
- Run the fast or slice check once at the end of each sub-slice. After a failed check, fix and rerun only the failing tests, then run the check once more.
- A thread that waits for a check longer than three minutes, or for CI, first writes a checklist line that names the check, its start time in the project owner's time zone and its expected duration. It then ends its turn and lets the CI event wake it, or runs the check in the background. It never runs a command that only waits, such as `gh run watch` or a sleep loop, because the project owner then sees one silent "Running a command" for many minutes. A thread opens a pull request only after CI is green on its branch, started with `workflow_dispatch` when CI runs only on pull requests. A pull request that must exist earlier, for example to test a workflow, is opened as a draft and marked ready once CI is green, because an open pull request shows as ready for review.
- The `-ExtraPython 3.14` / `--extra-python 3.14` pass is not part of either tier. CI on a pull request runs Ubuntu with Python 3.12 and 3.14, or, for a docs-only change, the documentation checks and pytest without `slow` tests; a manual run takes the same path as a pull request; a push to `main`, or a manual run with the `full` input, runs Python 3.12, 3.13 and 3.14 on Ubuntu and Windows, and a failure there is reported in the open `main-red` issue. macOS is a preview platform and its checks are advisory: the separate `macOS (advisory)` workflow runs on a push to `main` and by hand, is not a required check, and never holds a merge or a release. It cancels itself when GitHub gives no macOS runner within 20 minutes, and a macOS failure that really ran opens or updates one `macos-advisory` issue instead of `main-red`. Do not wait for it or re-run it. Use the extra pass only to reproduce a version-specific CI failure locally.
- A change confined to non-executable declarative metadata (e.g. a single `pyproject.toml` project-metadata field such as `license`) or a prose-only documentation edit does not require the full pytest run — see `docs/project/README.md`'s Quality gates section for the exact boundary. When in doubt, run the slice check.
- For a documentation-only change, run `python scripts/check_doc_links.py`, `python scripts/check_sequence_tables.py`, `python scripts/check_package_dependencies.py`, and both Ruff checks (`uv run ruff check .` and `uv run ruff format --check .`). Ruff also lints and formats Python code blocks in Markdown. CI runs pytest for every pull request and MyPy for every pull request that is not docs-only; the documentation-only local gate may omit those unless the change also affects code or test behavior. A change to a served document must also pass the commands that the [Quality gates](docs/project/README.md#quality-gates) section of `docs/project/README.md` names for it.

## 8. Financial-analysis guardrails

- Financial math is deterministic Python.
- `docs/user/FINANCE_MATH.md` is the project authority for currently implemented/project-selected formula semantics.
- Preserve current Momentum semantics unless the task explicitly changes them.
- Historical-series data and current-market quotes are distinct capabilities. Do not implement a current quote by pretending a one-day historical download is a quote API when the active plan requires a first-class quote boundary.
- Missing financial data must be explicit; do not silently substitute zero.
- Never extract figures from free-form PDF files. Fundamentals come from structured SEC filing data. A company that files only in Canada is not supported.
- Do not add RSI, MACD, Sharpe, valuation models, or other algorithms merely because an older convenience document mentions them.

## 9. Heterogeneous strategy independence

Strategies differ in what they compute, not in how they are invoked.

- Before writing or changing a strategy, or shared code a strategy uses, read `docs/project/ARCHITECTURE.md` §2 and §6, `docs/project/STRATEGY_DEVELOPMENT.md`, and one existing strategy end to end: the one closer in form, as the guide's "Copy structure, not rules" section describes.
- Select/implement analyzers according to the task, not according to which analyzer existed first. Do not treat Momentum, or any existing analyzer, as the template for a new strategy's configuration, inputs, calculation, or result.
- Each strategy owns its typed configuration, data inputs, calculation, and result type, and may legitimately differ from existing strategies in all four.
- A portfolio strategy is a second family with a second envelope, not an exception to the first. It subclasses
  `BasePortfolioAnalyzer[ResultT, ConfigT]`, receives its dependencies at construction, and is invoked as
  `run_analysis(portfolio, context, config)`. It follows every other rule of this section: it owns its settings,
  selection, calculation and result, shares what the shared layers hold, and is listed in `PORTFOLIO_STRATEGIES`.
- Every instrument strategy shares one invocation envelope: it subclasses `BaseAnalyzer[ResultT]` when it has no configuration or `BaseAnalyzer[ResultT, ConfigT]` when it has one typed configuration (never more than one), receives its dependencies (resolvers, providers, policies, clock) at construction, and is invoked as `run_analysis(ticker, context)` or `run_analysis(ticker, context, config)`, where `AnalysisContext` carries cross-cutting execution concerns (point-in-time boundary, effective execution time, cache use, instrument profile). `ResultT` is the complete evidence type production callers consume.
- Do not add per-strategy parameters for concerns `AnalysisContext` already carries, and do not bypass a strategy's analyzer by calling its service or calculation functions from composition, orchestration, CLI, or workspace code.
- When a strategy needs a capability that another strategy could use (a provider request, a data capability, a metric, an input assembly, or a cache or presentation helper) and no shared layer supplies it, the capability is added to the shared layer that should own it, never built inside the strategy. When that file is outside the task's approved scope, stop and report the gap and the proposed shared addition (§4). A strategy keeps a resolver of its own only for evidence specific to its own method.
- A strategy's user-tunable defaults live in the `settings.toml` beside the module that defines its settings model; a user's `strategies/<alias>.toml` in the settings folder overrides it per key ([ARCHITECTURE §6](docs/project/ARCHITECTURE.md#6-analysis-strategies-the-boundary)). Strategies never read settings; composition loads them and passes them in. A settings model has no defaults.
- Every strategy follows the shared outcome conventions: `MetricResult` for metrics, explicit reason codes instead of silent defaults, and retained provenance.
- An option, tool argument or stored field that can hold only one value is not added; a fixed choice is a
  named constant in the strategy that owns it. Single-value type tags such as `AnalysisId` and `MethodId` are
  discriminators, not options.
- Change the envelope or conventions only through an explicit plan change, never by working around them in one strategy. Do not build registries, plugin loaders, or factories on top of the envelope speculatively.

## 10. OS, shell & execution

- Primary development environment: Windows 11 + PowerShell.
- Prefer portable path handling through `pathlib.Path`.
- In Git Bash, give settings and CLI options Windows-form (`E:/...`) or relative paths; the settings loader
  rejects a path with a root but no drive letter (`/e/...`). For throwaway smoke databases, prefer a relative
  URL such as `sqlite:///.tmp/<name>/x.sqlite3`, which resolves under the project folder.
- An agent that runs `ian` by hand sets `IAN_CONFIG_DIR`, `IAN_DATA_DIR` and `IAN_LOG_DIR` to absolute folders under
  the repository's `.tmp/`, derived from the repository root, so a manual run never writes to the real profile or to a
  packaged application's redirected copy of it. The settings loader rejects relative folders, and under Git Bash the
  paths are in Windows form, as above (`git rev-parse --show-toplevel` prints that form).
  Set the variables in the same command invocation that runs `ian`; a later invocation does not inherit them.

  PowerShell:

  ```powershell
  $root = git rev-parse --show-toplevel
  $env:IAN_CONFIG_DIR = "$root/.tmp/manual/config"
  $env:IAN_DATA_DIR = "$root/.tmp/manual/data"
  $env:IAN_LOG_DIR = "$root/.tmp/manual/logs"
  uv run ian --help
  ```

  Git Bash:

  ```bash
  root="$(git rev-parse --show-toplevel)"
  export IAN_CONFIG_DIR="$root/.tmp/manual/config"
  export IAN_DATA_DIR="$root/.tmp/manual/data"
  export IAN_LOG_DIR="$root/.tmp/manual/logs"
  uv run ian --help
  ```

- Execute project tools through `uv run ...` from the repository root.
- Recommended local repair/check order:
  `uv run ruff check --fix .` → `uv run ruff format .` → type check → tests.

### Managed-agent quality-gate execution

Managed agents must not use the Windows user-profile temp or UV cache paths for
repository verification. Those locations may be inaccessible even when the
interactive developer account can use them.

There are three tiers (§7), all run by the wrapper matching the active shell from
any repository subdirectory.

The full gate, to reproduce a CI failure or when asked:

- PowerShell: `& (Join-Path (git rev-parse --show-toplevel) 'scripts/run-quality-gates.ps1')`
- Git Bash/Cline: `bash "$(git rev-parse --show-toplevel)/scripts/run-quality-gates.sh"`

The fast check, after each sub-slice in a cloud session. It runs every step of the slice check, except that pytest runs only the test files that `scripts/select_tests.py` picks for the files changed against `origin/main`: none, a list, or the whole slice when the change can affect any test. Pull request CI runs the whole suite:

- PowerShell: `& (Join-Path (git rev-parse --show-toplevel) 'scripts/run-quality-gates.ps1') -Fast`
- Git Bash/Cline: `bash "$(git rev-parse --show-toplevel)/scripts/run-quality-gates.sh" --fast`

The slice check, after each sub-slice on a PC. It runs every step of the full gate except
that pytest runs with no coverage and leaves out tests marked `slow`, and it never
runs the extra-interpreter pass:

- PowerShell: `& (Join-Path (git rev-parse --show-toplevel) 'scripts/run-quality-gates.ps1') -Slice`
- Git Bash/Cline: `bash "$(git rev-parse --show-toplevel)/scripts/run-quality-gates.sh" --slice`

Pytest runs on up to four worker processes by default (`-Workers <n>` /
`--workers <n>` changes the cap; `-Workers 0` / `--workers 0` runs it serially in
one process). The mypy cache is shared by every run at `.tmp/mypy-cache`, so only
the first run after a change is slow; deleting that folder resets it. A failure
with `winerror` 10055, or a `socket snapshot` section in the output, is evidence
for issue #116, which is closed because the failure did not recur: copy the whole run directory outside `.tmp/quality-runs/` before 20
more gate runs, report the evidence to the project owner, and re-run nothing
instead of retrying.

The wrappers derive the repository root at runtime and create a unique ignored
directory below `/.tmp/quality-runs/` for that invocation. They isolate pytest
temporary files, coverage output, Ruff caches, and the UV cache so
concurrent agent runs cannot clear or overwrite one another. Never replace the
unique run directory with a shared fixed `--basetemp`; pytest deletes its base
temp directory at startup. The wrappers use `uv run --no-sync` against the
already-synchronized project environment so managed verification neither
mutates dependencies nor requires network access. Standard-library-only gate
scripts run with system Python (`py -3` on Windows), not through `uv run` or the
project virtualenv.

Each wrapper keeps its complete, unfiltered output (every command's standard
output and standard error, in order) in `gate-output.txt` in the run's own
directory below `/.tmp/quality-runs/` while also printing it, and the last line
it prints is the path of that file. Keep that file as the evidence of a run; do
not filter or retype the output. Each step prints its elapsed time when it
ends, each pytest pass lists its failing and erroring tests by full name, and a
closing summary shows every step with its time and result and the total time.

A run keeps only what it needs afterwards. When every step has passed, the step
`clean run folder` deletes everything in the run's own directory except
`gate-output.txt` (pytest's base temp, the UV and Ruff caches, `.coverage`,
`htmlcov`, `step-output.txt`), just before the closing summary; the coverage
report and missing lines are already in `gate-output.txt`. A run that fails at
any step keeps its whole directory. At the start of each run the step
`prune old runs` deletes whole run directories under `.tmp/quality-runs/` beyond
the newest 20, except any directory less than 24 hours old and any whose name is
not a gate run directory's (a hand-made folder is left alone). Newest and age come
from modification times. Both steps are in `scripts/prune_quality_runs.py`, run
with system Python; a deletion that fails (a locked file, for example) is a
warning and never fails the gate. The path a run prints for `gate-output.txt`
stays valid only until its directory is pruned, so quote or copy the output you
need as evidence before 20 more runs.

Run the complete gate, and any other long verification such as the live
provider checks, to completion within the same turn: start it, wait for it to
finish, and read its result before going on. When the tool that runs it cannot
wait that long, start it in the background and keep checking it in the same
turn until it finishes. Never end a turn while a command you started is still
running, or with a slice's remaining steps undone: a turn that ends mid-run
leaves no visible sign that work is still in progress, and the remaining steps
(reading the result, committing, reporting) happen only if the agent is
prompted again. Stop only when the work is complete or you are blocked on a
decision that needs the project owner; then say which.

Interactive developers and CI environments with normal user-directory access
may continue to run the underlying `uv run ...` commands directly. Focused
agent checks may also use direct commands when they do not require writable
temp/cache paths; use the wrapper for the complete gate and whenever a direct
command fails because a managed path is inaccessible.

### Codex Windows sandbox test limitations

These rules apply only to Codex running under its Windows sandbox. Other agents and interactive developers do not follow them.

- For a focused rerun of tests that use `pytester` subprocesses, pass a short temporary base on the command line, for example `uv run pytest --basetemp=C:\t\pytest-ian <test ids>`, to avoid Windows path-length failures. Do not change pytest configuration, scripts or tests to do this.
- If tests fail because Windows CIM/WMI resources, `netsh` or other host-level facilities are unavailable inside the sandbox, classify these as sandbox limitations when the error evidence supports that conclusion.
- Do not retry such failures repeatedly in the same sandbox environment.
- Do not modify tests, skip tests, weaken quality gates or change application code to accommodate sandbox restrictions.
- Report the exact affected tests, their error messages and the environmental limitation.
- List every check that could not be verified inside the sandbox in the pull request description, under a heading "Not verified in the sandbox", and recommend running those checks in a normal PowerShell session.
- A full test suite that passes in the project owner's normal Windows environment is valid verification evidence. Do not describe a sandbox-restricted run as a project test failure when the evidence establishes an environmental restriction.

### Repository search & file inspection

Use the simplest search mechanism that matches the question. A search that
returns no matches is information, not a reason to repeatedly invent more
complex patterns.

- If the exact file is known, read that file directly before searching.
- For exact text, Markdown links, identifiers, headings, paths, CLI flags, or
  punctuation-heavy strings, prefer a **literal search**, not a regular
  expression.
- Treat strings containing Markdown or code punctuation such as `#`, `[`, `]`,
  `(`, `)`, backticks, `/`, `\`, `_`, `*`, `+`, `?`, or `.` as literal by
  default unless regex semantics are explicitly required.
- On Windows/PowerShell, prefer:
  `Select-String -SimpleMatch '<literal text>'`
  for exact text searches.
- For a repository-wide literal Markdown search, prefer a simple pipeline such
  as:
  `Get-ChildItem -Recurse -Filter *.md | Select-String -SimpleMatch 'GLOSSARY.md#'`
  rather than constructing a speculative regex.
- Use regex only when the task genuinely requires pattern matching. Start with
  the smallest regex that can work and escape literal punctuation correctly.
- Do not retry a failing/no-match search by making the pattern progressively
  more elaborate without first verifying:
  1. the target file/path exists;
  2. the expected text actually appears in a directly inspected file; and
  3. the search tool is interpreting the pattern as literal text or regex as
     intended.
- After one unexpected no-match result, inspect a likely file directly or use a
  simpler literal search. After two no-match attempts, stop changing patterns
  and reassess the search assumption.
- After one failed exact patch/edit match, directly reread the target section
  and either retry once with exact current text or use a deterministic asserted
  file-edit script. Never progressively shorten or fuzz an edit search pattern.
- When auditing links or references, enumerate the source material first
  (for example, headings and literal links), then compare the resulting lists.
  Do not try to encode the entire audit into one complex search expression.
- Never interpret "no search matches" as proof that a file or concept does not
  exist when direct file inspection is available.

### Non-interactive commands and pagers

Agent-run shell commands must be safe for non-interactive execution. Do not
invoke commands that may wait for pager input, editor input, confirmation, or
other interactive terminal state unless the task explicitly requires it.

For Git commands that can invoke a pager, explicitly disable paging:

- use `git --no-pager diff` instead of `git diff`;
- use `git --no-pager log ...` instead of `git log ...`;
- use `git --no-pager show ...` instead of `git show ...`;
- use `git --no-pager branch ...` when branch output may page.
- Commands run by an agent should be non-interactive and bounded by default;
  explicitly disable pagers and avoid prompts that require terminal input.

Prefer per-command pager suppression rather than changing the user's global Git
configuration.

Examples:

```powershell
git --no-pager diff
git --no-pager diff --stat
git --no-pager diff -- path/to/file
git --no-pager log -10 --oneline
git --no-pager show --stat HEAD
```

For large output, do not dump an unbounded repository-wide result merely because
paging has been disabled. Narrow the command first:

1. inspect `--stat`, `--name-only`, or `--name-status`;
2. identify the relevant files;
3. inspect targeted diffs or bounded log history.

Do not use `less`, `more`, `Out-Host -Paging`, or another pager in agent-driven
commands.

If a command unexpectedly enters a pager or other interactive state:

1. exit it once (`q` for common Git pagers);
2. do not rerun the same command unchanged;
3. rerun it in explicitly non-interactive form, normally with `git --no-pager`
   or a narrower bounded command.

A tool appearing to hang after producing output should be treated as a possible
pager/interactive-state problem before assuming the underlying command failed.

## 11. User approval gates

Require explicit user confirmation before:
- destructive file deletion;
- git reset/force-push;
- database migrations against user data;
- merging PRs, and opening a PR, except that in a spec-driven unit the implementer opens the unit's PR once the spec author's review is clean, because the owner's approval of the decision list covers it ([spec workflow](docs/project/SPEC_WORKFLOW.md));
- structural repository changes not already authorized by the active implementation plan.

Dependabot pull requests are never merged: reapply the same version bump on a project branch, and Dependabot then closes its own pull request. Commits on `main` are authored by project contributors only.

### Escalation in a spec-driven unit

It applies to every unit handed off through a spec ([spec workflow](docs/project/SPEC_WORKFLOW.md)). The implementer handles each situation as the table says; the roles are defined in the spec workflow.

| Situation | What the implementer does |
| :--- | :--- |
| A step's checks pass and only allowed files changed | Commits and goes on to the next step |
| A check fails because of an implementation mistake (a failing test, a lint, type or formatting error) | Fixes it within the allowed files and re-runs only what failed (§7). After three attempts at the same failure, stops and escalates to the spec author |
| The spec is ambiguous, misses a decision, or contradicts the code, its plan or another current document | Stops that step and escalates to the spec author, who corrects the spec before work continues. Never settles it in code |
| The work needs a file outside the spec's allowed files | Stops and escalates to the spec author (§4, implementation preservation), who may add the file to the spec |
| The work would change an architectural invariant, a financial formula or convention, provenance, or a persisted shape or the local HTTP API beyond what the spec names | Stops and escalates to the spec author, who takes it to the project owner |
| The work needs a new dependency, a `pyproject.toml` or `uv.lock` change, a migration against user data, or a step this section or §3 reserves for the project owner | Stops and escalates to the spec author, who takes it to the project owner |
| The work needs a GitHub action other than pushing the unit's branch, opening its pull request after a clean review, starting or cancelling a CI run on that branch, or filing an issue for a repeated or persistent flake (the flake rule, §7) | Stops and escalates to the spec author, who takes it to the project owner |
| A run shows evidence for issue #116 (§10) | Stops and keeps the evidence (§10) |

An escalation names the table row, the step, and what was found. The spec author settles what the approved decisions already cover and records it in the spec, including spec corrections and added allowed files; a change to a decision, a stored format, a dependency, the API contract or a step that cannot be undone goes to the project owner.

### Commit and pull request titles

`main` is squash-merged, so a pull request's title is the first line of its commit. Titles follow Conventional Commits, as
`main` used them through #170: `type(scope): description (unit)`.

- `type` is one of `feat`, `fix`, `docs`, `refactor`, `test`, `chore`, `ci`, `build` or `perf`.
- `scope` is a short lowercase tag for the package or work stream, such as `swc`, `lay`, `ph` or `step-3.5`.
- `unit` is the plan's identifier, such as `3.5.1c`, when there is one.
- The description is lowercase, imperative or descriptive, with no trailing period.

Example: `feat(step-3.5): annual period fields and the depreciation evidence (3.5.1c)`. Commits on a branch may use any
wording, since they are squashed.

## 12. Sources of truth

Each subject below is written down in exactly one place; anything else that mentions it summarizes and links, and loses to it in a conflict.

- To find current or next work, start at the sequence table in
  `docs/project/MASTER_PLAN.md` and follow its links.
- When a unit of work completes, update its row in the nearest sequence table (status and
  completion date) as part of the same change, and set the next row to Next, moving it as needed to
  preserve sequence-table order. Change a parent
  table only when a parent's status actually changes.
- Active milestone implementation → `docs/project/milestones/v0.2/IMPLEMENTATION_PLAN.md`
- Roadmap → `docs/project/MASTER_PLAN.md`
- Cross-application boundaries and shared direction → the [Investment Analysis Suite](https://github.com/PeterPontbriand/investment-analysis-suite), especially its [Direction](https://github.com/PeterPontbriand/investment-analysis-suite/blob/main/docs/DIRECTION.md) and [Product Boundaries](https://github.com/PeterPontbriand/investment-analysis-suite/blob/main/docs/PRODUCT_BOUNDARIES.md) documents.
- Rationale / decision history → `docs/project/DISCOVERY_WORKBOOK.md`
- Architecture → `docs/project/ARCHITECTURE.md`
- Architectural invariants → `docs/project/ARCHITECTURE.md` §2
- Packages and the imports between them → `docs/project/ARCHITECTURE.md` §13
- Adding or changing a strategy → `docs/project/STRATEGY_DEVELOPMENT.md`
- Handing off a unit of work through a spec → `docs/project/SPEC_WORKFLOW.md` (the spec's shape: `docs/project/SPEC_TEMPLATE.md`; escalation: §11)
- Document precedence → `AGENTS.md` §2
- Financial mathematics → `docs/user/FINANCE_MATH.md`
- Domain terms → `docs/user/GLOSSARY.md` (investor terms, plus an excluded command-line section) and `docs/project/CONTRIBUTOR_GLOSSARY.md` (contributor terms); entry rules in `docs/project/README.md`'s "Glossary entries" section
- Hardware → `docs/user/HARDWARE.md`
- Agent skills → `.agents/skills/` (the source) and `.claude/skills/` (a copy that `uv run python -m scripts.sync_skills` writes, and a test keeps equal); convenience slash commands → `.claude/commands/`. Both have lower authority than the documents above.
