# Project & Technical Documentation

This section is for implementation, architectural review, project planning, and engineering evaluation.

Cross-application boundaries and shared direction live in the [Investment Analysis Suite](https://github.com/PeterPontbriand/investment-analysis-suite). This repository owns Engine-specific guidance and plans.

If you want to install or use Investment Analysis Engine, start with the [Investor & User Documentation](../user/README.md).

## Recommended reading paths

Start with the route that matches your goal; the index below remains the catalogue for looking up a specific reference.

- **Understand the project:** read the root [README](../../README.md) for what IAN does, then this index for the engineering documentation map. Follow the [Developer Setup](DEVELOPER_SETUP.md) only when preparing a checkout.
- **Fix a bug or add tests:** begin with [Contributing](../../CONTRIBUTING.md) for the contribution flow, then [Developer Setup](DEVELOPER_SETUP.md) for the local environment and checks. Use [Architecture](ARCHITECTURE.md) to locate the relevant boundary; consult the owning module guide or tests as needed.
- **Add or change an analysis strategy:** to see which strategy slice is next, read the [Step 3.5 sequence table](milestones/v0.2/step-3.5/STEP_3_5_CONTRACT_AND_SLICE_PLAN.md#2-sequence-and-status). Then start with the [Analysis Strategy Development Guide](STRATEGY_DEVELOPMENT.md), which owns the strategy workflow. Read the applicable parts of [Architecture](ARCHITECTURE.md) and [Financial Math & Data Conventions](../user/FINANCE_MATH.md), and use an existing strategy implementation as a form reference only where the guide directs.
- **Understand architecture or data flow:** start with the [Contributor Architectural Walkthrough](CONTRIBUTOR_WALKTHROUGH.md) for one concrete CLI analysis route, then read [Architecture](ARCHITECTURE.md), especially its architectural invariants, strategy boundary, and module boundaries. Use the [Discovery Workbook](DISCOVERY_WORKBOOK.md) for design rationale and alternatives; use the [Master Plan](MASTER_PLAN.md) for product direction.
- **Understand project terminology:** use the [Contributor Glossary](CONTRIBUTOR_GLOSSARY.md) for engineering terms and the [Investor & User Glossary](../user/GLOSSARY.md) for financial and product terms. Consult [Financial Math & Data Conventions](../user/FINANCE_MATH.md) for formula semantics.

These are starting points, not a requirement to read every linked reference. The [Strategy Development Guide](STRATEGY_DEVELOPMENT.md) is specialist guidance for strategy work, not introductory reading for every contribution.

## Documentation areas and current guidance

- **Project guidance and design contracts:** documents directly under `docs/project/` describe setup, current architecture, development workflows, and rationale. [Developer Setup](DEVELOPER_SETUP.md) is operational guidance; [Architecture](ARCHITECTURE.md) describes current boundaries and approved target seams; [Spec Workflow](SPEC_WORKFLOW.md) applies when work is handed off through a spec.
- **Milestone plans and records:** [Milestone Documentation](milestones/README.md) routes to the current implementation plan and its supporting documents. That plan owns active scope and status; its sequencing and status list is linked from the milestone index. Companion plans own details. Reviews, evidence freezes, closeouts, and completed-work records document decisions and results at the time; they are historical context, not general contributor instructions. Draft plans are identified as drafts in their owning index.
- **Specialist and supporting references:** the [Strategy Development Guide](STRATEGY_DEVELOPMENT.md) is for strategy contributors; the [Provider Debugging Runbook](PROVIDER_DEBUGGING.md) is for live provider checks; the [Evaluations & Golden Suite](../EVALUATIONS.md) and its milestone plan are for evaluation work. [Financial Math](../user/FINANCE_MATH.md), [Glossaries](CONTRIBUTOR_GLOSSARY.md), and [Analysis Strategy Guides](../user/strategies/README.md) define user-facing semantics and method details.
- **User documentation:** [Investor & User Documentation](../user/README.md) is for installation, application use, and investor-facing analysis explanations. It is not the source for engineering workflow or project status.
- **Planning indexes:** the [Master Plan](MASTER_PLAN.md) covers project direction and long-term scope. The [Evidence Provider Roadmap](EVIDENCE_PROVIDER_ROADMAP.md) is a non-authoritative candidate backlog. The [Contributor Onboarding Initiative Plan](CONTRIBUTOR_ONBOARDING_PLAN.md) records that initiative's goals and links to its issues; it does not replace current contributor guidance.

## Planning and status

The [current sequencing and status list](milestones/README.md#milestones)
is the work-package status and sequencing source. Companion plans own local
slice tables. Review records retain evidence; Git retains approval and publication
history. Update the owner instead of copying status into indexes or other guides.

## Project-wide documents

- [Contributor Architectural Walkthrough](CONTRIBUTOR_WALKTHROUGH.md) — one representative direct CLI analysis from invocation through result and provenance.
- [Developer Setup](DEVELOPER_SETUP.md) — prepare a checkout, run the application and tests, and use routine development checks.
- [Master Plan](MASTER_PLAN.md) — project direction, milestone ordering, and long-term scope.
- [Evidence Provider Roadmap](EVIDENCE_PROVIDER_ROADMAP.md) — non-authoritative candidate backlog of future strategies and platform features; the Master Plan and implementation plan remain authoritative for scope and sequencing.
- [Architecture](ARCHITECTURE.md) — current architectural boundaries and approved target seams.
- [Analysis Strategy Development Guide](STRATEGY_DEVELOPMENT.md) — strategy-specific contributor workflow and implementation references.
- [Contributor Onboarding Initiative Plan](CONTRIBUTOR_ONBOARDING_PLAN.md) — initiative goals and links to its work-package issues.
- [Simulated Strategy Contributor Run](SIMULATED_CONTRIBUTOR_RUN.md) — the planned test of the contributor route, with an AI agent in the role of an outside contributor.
- [Spec Workflow](SPEC_WORKFLOW.md) — how a unit of work is handed off through a spec and the template used to write it.
- [Decision List Template](DECISION_LIST_TEMPLATE.md) — the shape and depth of a decision list, with an annotated example; an outside contributor writes this document first.
- [Data-Provider Terms](PROVIDER_TERMS.md) — what each data provider's terms allow, the four kinds of use, and the request limits.
- [Yahoo Finance fallback record](YAHOO_FALLBACK_RECORD.md) — what stops if Yahoo stops, and the test a replacement must pass.
- [Smoke Testing Commands](SMOKE_TESTING.md) — commands to run by hand from a checkout, and how to record the result.
- [Provider Debugging Runbook](PROVIDER_DEBUGGING.md) — running live provider checks, reading results, and interpreting failures.
- [Discovery Workbook](DISCOVERY_WORKBOOK.md) — rationale, alternatives, decisions, and product/engineering context.
- [Evaluations & Golden Suite](../EVALUATIONS.md) — benchmark purpose, execution modes, scoring boundaries, fixtures, and maintenance rules.
- [Milestone plans and supporting records](milestones/README.md) — active and draft plans, detailed designs, reviews, evidence, and closeout records by work area.

User-facing financial semantics remain authoritative in:

- [Financial Math & Data Conventions](../user/FINANCE_MATH.md)
- [Investor & User Glossary](../user/GLOSSARY.md)
- [Contributor Glossary](CONTRIBUTOR_GLOSSARY.md)
- [Analysis Strategy Guides](../user/strategies/README.md)
## Documentation authority for implementation work

Precedence between documents is defined once, in [`AGENTS.md` §2](../../AGENTS.md#2-documentation-precedence). Agent skills in `.agents/skills/` rank below those documents. After a change to a skill, run `uv run python -m scripts.sync_skills` to rewrite the copy in `.claude/skills/`; a test fails when the copies differ.

## Diagrams

Documentation uses no diagrams or charts rendered by third-party libraries. Draw a diagram as a plain text block or express it as a table; `scripts/check_doc_links.py` rejects fenced diagram markup. The packages under `investment_analysis_engine/` and the imports between them are declared once, in the table in [Architecture §13](ARCHITECTURE.md#13-module-boundaries).

## Glossary entries

There are three audiences, and each term lives with one of them.

- **Investor terms** are in [`docs/user/GLOSSARY.md`](../user/GLOSSARY.md). An entry is interface-neutral: it contains no command, flag, command-line output convention or closed list of strategies.
- **Command-line terms** are in the user glossary's last section, which carries the exclude marker. They explain the command line and are not served as help content. No investor entry links to one.
- **Contributor terms** are in [`CONTRIBUTOR_GLOSSARY.md`](CONTRIBUTOR_GLOSSARY.md). It may link to investor terms; no investor entry links to it.

Every entry in both glossaries follows these rules, which `python scripts/check_help_content.py` checks:

- **Id:** a permanent id, lowercase ASCII words joined by single hyphens, written as `<a id="<id>"></a>` on its own line directly above the entry's heading. It is unique within its glossary and may equal its own entry's heading slug but not a different entry's. Every link to an entry targets the id, never the heading slug; `scripts/check_doc_links.py` fails a link that targets a slug.
- **Name:** the heading is plain text, with no code span. A combined heading stays one entry unless one short definition cannot cover its parts.
- **Short definition:** the first paragraph is at most 200 characters and two sentences, in plain text with no link, backtick, `*`, `_` or `[`. It stands alone; that is a review rule, not a checked one. Formulas and links belong in the paragraphs that follow.
- **Investor wording:** an investor entry speaks about markets, companies, data and methods, not about this software. Its name and text, outside code spans and link destinations, never use the words engine or provider: write this application where its behavior matters to an investor, and data source, or the source's name, for where data comes from.
- **Exclude marker:** `<!-- help:exclude -->` on the line directly after a heading excludes that section and its subsections from served content. There are no inline ranges.
- **Where a term sits and who names it:** an entry that explains a shared outcome, status or reason goes in the user glossary's "Outcomes, statuses and reasons" section, and an entry that belongs to one strategy goes in that strategy's section. Every served term is named by a code set's term table, a headline cell, a strategy or a selection field, or linked from served content; `tests/test_term_references.py` fails on an orphan, and on a value of any code set in `schemas/openapi.json` that names no term.

## Served documents

The help bundle serves some user documents. Their rules are decided in [H24](milestones/v0.2/api/API_5_SLICE_PLAN.md#h24-served-sections-are-interface-neutral-2026-11-07), [H25](milestones/v0.2/api/API_5_SLICE_PLAN.md#h25-command-line-material-stays-in-its-guide-2026-11-07), [H27](milestones/v0.2/api/API_5_SLICE_PLAN.md#h27-the-leak-rules-2026-11-07) and [H28](milestones/v0.2/api/API_5_SLICE_PLAN.md#h28-command-names-in-code-spans-2026-11-07) of the API.5 slice plan.

- **Which documents:** the [Beginner Guide](../user/BEGINNER_GUIDE.md), [Finance Math](../user/FINANCE_MATH.md), the investor entries of the [user glossary](../user/GLOSSARY.md), and one guide per strategy, found as every `docs/user/strategies/*.md` except `README.md`.
- **Interface-neutral:** a served section contains no command, flag, option, environment variable, exit code or command-line output mode. It says "an analysis", not "a command".
- **Command-line material:** a section that is entirely command-line material carries the exclude marker. A mixed section ends with an excluded "On the command line" subsection, one heading level below it and its last subsection.
- **Leak rules:** `python scripts/check_help_content.py` fails served content on a code span that starts with `ian `, `--`, `uv ` or `IAN_`; a fenced block with an `ian` command line or in a shell language; and a link to a file that is not served, to an excluded section, to a term that is not served, or to the user glossary without an entry id.
- **Investor wording:** a served section speaks about markets, companies, data and methods, not about this software. Its title and text, fenced blocks included, outside code spans and link destinations, never use the words engine or provider: write this application where its behavior matters to an investor, and data source, or the source's name, for where data comes from. `python scripts/check_help_content.py` fails otherwise; the glossary's own rule is under Glossary entries.
- **Command names:** `tests/scripts/test_served_content.py` fails on a served code span that starts with the name of an `ian` command or command group, read from the Typer application.
- **The help bundle:** after editing a served document, regenerate the bundle with `uv run python -m scripts.generate_help`; the gate fails on drift. The generator refuses to write while scripts/check_help_content.py reports any problem, glossary entry rules included.

## The documentation website

The website describes the engine for command-line and developer readers. Its pages are generated from every Markdown file in `docs/user/`; nobody edits a generated page.

- **Build:** `uv run python -m scripts.build_docs_site --out <empty folder> [--zip <file>]`. It needs the `docs` dependency group, which `dev` includes. The release workflow builds the pages into `docs-site-<version>.zip` and attaches it to the release. The Suite repository publishes the zip under `/docs/` on its GitHub Pages site.
- **Page list:** each file in `docs/user/` must be in a page group in `scripts/build_docs_site.py` (`EXPLICIT_GROUPS`). Every file in `docs/user/strategies/` joins the strategy group by itself. The build fails for an unlisted file.
- **Links:** a link to another user document becomes a link to its page. A link to a file outside `docs/user/` becomes a link to that file at the release tag on GitHub. The build fails on a link whose file or heading does not exist, on two files with the same page address, and on raw HTML other than an `<a id="..."></a>` anchor or a comment.
- **Tests:** `tests/scripts/test_build_docs_site.py` builds the whole site, so a pull request that breaks a link in `docs/user/` fails.

## Quality gates

There are three local tiers, all for a change that touches Python source, tests, or any file the gate's own tooling actually parses or executes (this includes `pyproject.toml` fields that affect dependency resolution, build, or tool configuration). The **slice check** runs after each sub-slice: every step below, except that pytest runs with no coverage and leaves out tests marked `slow`. The **fast check** is the same, except that pytest runs only the test files that `scripts/select_tests.py` picks for the changed files; a cloud session runs it after each sub-slice, and the Stop hook (`scripts/agent_stop_hook.py`) runs it whenever a turn ends with files changed since its last passing run. The pull request's CI is the full check (Ubuntu, Python 3.12 and 3.14, with coverage and the `slow` tests), and every Python version and operating system runs after merge. The **full gate** (the wrapper with no mode option) is for reproducing a CI failure, or when the project owner or a spec asks for it. Green CI and the slice check are what a pull request is reviewed against. The complete non-mutating repository gate:

```bash
python3 scripts/check_doc_links.py
python3 scripts/check_help_content.py
python3 scripts/check_sequence_tables.py
python3 scripts/check_package_dependencies.py
python3 scripts/check_database_boundary.py
python3 scripts/check_api_additive.py
uv run python -m scripts.generate_openapi --check
uv run python -m scripts.generate_help --check
uv run ruff check .
uv run ruff format --check .
uv run mypy --strict
uv run pytest -n auto --cov=investment_analysis_engine --cov-report=term-missing --cov-fail-under=85
```

Standard-library-only gate scripts run with system Python (`py -3` on Windows), not through `uv run` or the project virtualenv.

These commands verify that every local link and heading anchor across every Markdown file resolves (files git tracks and new files git does not ignore, staged or not), that every planning sequence table is well formed and correctly ordered, that the package table in the Architecture Guide matches the imports between the top-level `investment_analysis_engine/` packages, that no SQLite-specific code is outside `investment_analysis_engine/data/repositories/`, lint, formatting, strict typing (over the folders listed in the `[tool.mypy]` section of `pyproject.toml`), deterministic unit/integration behavior, and at least 85% aggregate line coverage, which the gate measures with options it passes itself. The project target is at least 85% aggregate line coverage; new financial-analysis code should directly cover meaningful branches and edge cases. Automated tests must not make real external API or LLM calls. Real provider calls are permitted only in tests marked `live_network`, which are excluded from the default run and the managed gate, make at most three requests per check, assert response shape and never values, and never log or persist secrets.

A documentation-only change must pass `python scripts/check_doc_links.py`, `python scripts/check_help_content.py`, `python scripts/check_sequence_tables.py`, `python scripts/check_package_dependencies.py`, and both Ruff checks (`uv run ruff check .` and `uv run ruff format --check .`). A change to a served document must also pass `uv run pytest tests/scripts/test_served_content.py` and `uv run python -m scripts.generate_help --check`. Ruff lints and formats Python code blocks in Markdown, so prose-only edits can still affect Ruff results. CI runs pytest for every pull request and MyPy for every pull request that is not docs-only; those checks remain part of CI, but a documentation-only local gate may omit them unless the change also affects code or test behavior. A change confined to non-executable declarative metadata with no import-time or runtime effect — for example, a single project-metadata field such as `license` — does not require the full pytest run. Confirm the file still parses (e.g. the relevant `uv`/build command succeeds) and note in the record that no source changed; that is sufficient. If there is any doubt whether a change is actually confined in this sense, run the full gate.

The commands above are the ordinary developer and CI interface. Managed agents whose sandbox cannot write to Windows user-profile temp/cache directories should run the portable wrapper for their active shell instead:

```powershell
& (Join-Path (git rev-parse --show-toplevel) 'scripts/run-quality-gates.ps1')
```

```bash
bash "$(git rev-parse --show-toplevel)/scripts/run-quality-gates.sh"
```

Add `-Slice` (PowerShell) or `--slice` (shell) for the slice check, or `-Fast` or `--fast` for the fast check.

The wrappers run the same gates in both modes with `uv run --no-sync`; the slice check differs only in pytest (no coverage, `-m "not slow"`, a step named `pytest slice`). They isolate writable pytest, coverage, Ruff, and UV artifacts under a unique ignored `/.tmp/quality-runs/` directory, and share one mypy cache at `/.tmp/mypy-cache`, so only the first run after a change is slow (deleting that folder resets it). They are safe for concurrent managed-agent runs and contain no machine-specific repository path. Developers with normal user-directory access do not need the wrappers.

Each wrapper writes its complete, unfiltered output (every command's standard output and standard error, in order) to `gate-output.txt` in that run's own directory, while still printing it; the last line it prints is the path of that file. Each step (each check, and each pytest pass separately) prints its elapsed time when it ends. Each pytest pass lists its failing and erroring tests by full name at the end of its output, read from the FAILED and ERROR lines of pytest's short summary, every skipped test by full name with its reason (`-rfEs`; `-rs` alone would replace pytest's default `-r fE` and drop the FAILED and ERROR lines), and its 20 slowest tests (`--durations=20`). A closing summary lists every step with its time and result, and the total time; a failing step stops the gate there, and the summary still prints. The PowerShell and shell wrappers print the same summary.

Housekeeping keeps `/.tmp/quality-runs/` small. When every step has passed, the step `clean run folder` deletes everything in the run's own directory except `gate-output.txt` (pytest's base temp, the UV and Ruff caches, `.coverage`, `htmlcov`, `step-output.txt`) just before the closing summary; the coverage report and missing lines are already in `gate-output.txt`. A run that fails at any step keeps its whole directory. At the start of each run, the step `prune old runs` deletes whole run directories under `/.tmp/quality-runs/` beyond the newest 20, except any directory less than 24 hours old and any whose name is not a gate run directory's name in either wrapper's format (a hand-made folder is left alone); the run's own directory counts as one of the 20, and newest and age come from modification times. Both steps are implemented in `scripts/prune_quality_runs.py`, run with system Python. A deletion that fails, such as a locked file on Windows, prints a warning and never fails the gate. The first run after the backlog accumulated by earlier runs prunes it all at once, so its `prune old runs` step is slow just that once. The path a run prints for `gate-output.txt` stays valid only until its directory is pruned; for an issue investigating a gate failure, copy the whole run directory outside `/.tmp/quality-runs/` before 20 more gate runs. See [#116](https://github.com/PeterPontbriand/investment-analysis-engine/issues/116) for an example.

The default gate runs on the interpreter pinned in `.python-version` (3.12, the floor of the supported range), so eager-annotation regressions fail locally; the reasoning is in [IR.4](milestones/v0.2/integration-readiness/IR4_PYTHON_VERSION_REPRODUCIBILITY.md#3-python-policy). Pass `-ExtraPython 3.14` to the PowerShell wrapper (`--extra-python 3.14` to the shell wrapper) to also run the test suite on that interpreter after the default gate, in a separate ignored environment under `/.tmp/envs/` that is built once from the lock file and leaves `.venv` untouched. The pass is optional and not part of either tier. CI on a pull request runs Ubuntu with Python 3.12 and 3.14, or, for a docs-only change, the documentation checks and pytest without `slow` tests; a push to `main` or a manual run runs Python 3.12, 3.13 and 3.14 on all three operating systems, and a failure there is reported in the open `main-red` issue. Use the extra pass only to reproduce a version-specific CI failure locally. It cannot be combined with the slice check.

Pytest runs in parallel (pytest-xdist) in both tiers and in CI. The wrappers pass `-n auto --maxprocesses 4` by default: as many workers as the machine has cores, never more than four, because each worker opens its own sockets. The Windows socket-buffer exhaustion documented in [#116](https://github.com/PeterPontbriand/investment-analysis-engine/issues/116) is one example of the issue this cap helps prevent. `-Workers <n>` (PowerShell) or `--workers <n>` (shell) changes the cap, and `-Workers 0` / `--workers 0` runs pytest serially in one process. Every worker collects the test ids itself and they must agree, so a parametrize id must not hold a random or time-dependent value. A test that must not share the machine with other workers belongs in the `slow` marker discussion with the project owner, not in an xdist-specific workaround.

Coverage is measured on one pass per run. With the extra pass, the extra pass carries it (terminal report with missing lines, and the HTML report) and the default pass runs without coverage; without the extra pass, the default pass carries it. coverage.py measures with `sys.monitoring` on Python 3.14, which costs far less than on 3.12. The gate fails below 85% total coverage on the pass that measures it, and CI's test step fails below 85% as well. `pyproject.toml` sets no threshold, so a focused run such as `uv run pytest tests/<file>` is not failed by it.

The test suite forces coloured CLI output itself (`tests/conftest.py` sets `FORCE_COLOR=1`), so every pytest run sees the same ANSI styling as a CI runner. CLI help and output assertions must therefore go through `normalize_cli_output` (`tests/_cli_helpers.py`) rather than compare raw text.

The suite fails on a `ResourceWarning` and on an unraisable exception, so a socket, file or `HTTPError` a test leaves open fails a test, which may be a different test from the one that created it because the warning is reported when the object is freed. An event loop left open is reported at the end of the session with no test named. In both cases rerun with `PYTHONTRACEMALLOC=25` to see where the object was created.

When a test fails in its setup, call or teardown with an `OSError` whose `winerror` is 10055 (Windows ran out of socket buffers) anywhere in the exception's cause chain, a pytest hook (`tests/_socket_snapshot.py`) records the machine's state at that moment and prints it in that test's failure output as a `socket snapshot` section: TCP connections by state, the ten processes owning the most connections, the dynamic TCP port range, non-paged pool and available memory, and the number of Python processes with their total handle count. It appears once per pytest session, on the first such failure, so it is in `gate-output.txt` under either wrapper and in CI logs. It needs no admin rights and makes no network call. Off Windows the hook does nothing, and if the snapshot cannot be collected the section says why; the test's result never changes. Keep the `gate-output.txt` of a run that shows the section and attach it to the issue tracking the failure; [#116](https://github.com/PeterPontbriand/investment-analysis-engine/issues/116) is an example.

When local repair is required, the recommended order is:

```bash
uv run ruff check --fix .
uv run ruff format .
uv run mypy --strict
uv run pytest
```

The first two repair commands intentionally mutate files. Review their diff before rerunning the non-mutating gate. Do not install or update dependencies, edit `pyproject.toml` or `uv.lock`, or weaken a gate merely to obtain a passing result without explicit authorization.

### Offline persistence verification

The integrated persistence test creates and migrates a temporary database, writes a resolved financial input and historical observations, closes and reopens storage, checks exact readback and database integrity, and verifies downgrade and re-upgrade. It blocks socket connections and uses synthetic data. It never targets the configured operational database or contacts a data source.

The complete managed gate above includes this test and the migration lifecycle, rollback, cache and CLI composition suites. The live-provider checks in [Smoke Testing Commands](SMOKE_TESTING.md) are separate user-run checks and are not part of this offline verification.

## Documentation conventions

- Planning document structure: follow the [planning document structure rules](../../AGENTS.md#planning-document-structure), using the [IR contract and slice plan](milestones/v0.2/integration-readiness/IR_CONTRACT_AND_SLICE_PLAN.md) as the reference example.
- The root README and `docs/user/` describe the product without duplicating active milestone/step/slice status.
- This index links to planning owners; it does not maintain work status.
- User-facing analysis details belong in strategy guides; project design contracts belong here.
- Every implemented deterministic analysis strategy should have its own user-facing guide under `docs/user/strategies/`.
- General documentation should give each analysis strategy only a short overview and link to its strategy guide. Formula details, assumptions, data-source choices, interpretation, reasons other calculators may disagree, and method-specific limitations belong in that strategy guide and/or Financial Math.
- Relative links must be updated whenever documentation is moved.
- When two or more glossary-defined terms appear together as an adjacent list, sequence, or contrast, and any term in that group is linked to the Glossary, link **all** glossary-defined terms in that adjacent group. This consistency rule overrides the normal preference to link only a term's first occurrence in a document.
- Human-readable terminology must not be mechanically derived from internal machine identifiers when explicit display wording is required.
- Use the word **path** when it literally means a filesystem path, URL path, or another technically precise path. Avoid using it as vague shorthand for a data source, provider configuration, workflow, operating mode, or implementation choice.
- Intentional Markdown hard line breaks in changed material use `<br/>` rather than trailing spaces.
