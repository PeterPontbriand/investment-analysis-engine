# Contributing

Thanks for helping improve Investment Analysis Engine (IAN). Contributions can include documentation, tests, bug fixes, improvements to development tools and workflows, platform compatibility, financial research, or analysis strategy work.

## Contributor terms

The project does not accept code pull requests yet. The project owner will accept them after a contributor license agreement is published. The agreement lets the project owner keep the right to change the license of future versions. Until then, open an issue first to report a problem, ask a question or propose a change. A code pull request waits for published contribution terms. Do not send code.

## Contribute a strategy

A strategy is a new way of analyzing a company, such as the Altman Z-Score. The project handles strategy work in a fixed order. Follow it, so that your work is not lost.

1. **Open an issue.** Name the strategy and the planned slice of the current plan. Link the plan rows that your proposal follows.
2. **Write a decision list.** Use the [decision list template](docs/project/DECISION_LIST_TEMPLATE.md). Give each open decision its options, one recommendation and the reason. One page of options for each open item is enough. Post the list as a comment on the issue, or as a Markdown file in a pull request that changes no code.
3. **Wait for approval.** The project owner approves or amends each decision. Nothing else starts before then.
4. **The maintainer writes the spec.** The maintainer writes the slice plan and the spec for the approved list, as the [spec workflow](docs/project/SPEC_WORKFLOW.md) says. An outside contributor writes the decision list only.
5. **Code follows the spec.** The spec lists the allowed files and the steps. A code pull request is accepted only when the spec exists, and only after the contributor license agreement is published (see [Contributor terms](#contributor-terms)).

Do not send a code pull request before the spec exists. You may run a private experiment. That choice is yours, and the maintainer does not promise to read or use it.

If you work with a coding agent, the repository holds a skill for steps 1 to 3: `.agents/skills/strategy-proposal/` (`.claude/skills/strategy-proposal/` is a copy). An agent that reads project skills finds it in your checkout. The skill ranks below `AGENTS.md` and this guide.

Read the [Strategy Development Guide](docs/project/STRATEGY_DEVELOPMENT.md) before you write the decision list, and its [Data you may use](docs/project/STRATEGY_DEVELOPMENT.md#data-you-may-use) section before you plan any fixture. [`AGENTS.md`](AGENTS.md) §2 says which document wins when two documents differ.

## A short route to a contribution

This route applies once the project accepts code pull requests.

1. **Choose a focused task.** Start from an issue or describe the problem you want to solve. Check that the proposed change fits the task and the project's current behavior.
2. **Read the guidance that applies.** For a fresh checkout, follow [Developer Setup](docs/project/DEVELOPER_SETUP.md). Start with the [Contributor Architectural Walkthrough](docs/project/CONTRIBUTOR_WALKTHROUGH.md) for one concrete analysis route, then use the [Project & Technical Documentation Index](docs/project/README.md) to find current technical references, including the [Architecture](docs/project/ARCHITECTURE.md). The [Glossary](docs/user/GLOSSARY.md) explains project terminology.
3. **Make a focused change.** Follow the existing design and keep unrelated cleanup out of the change. For strategy work, consult the specialist [Strategy Development Guide](docs/project/STRATEGY_DEVELOPMENT.md); it is not required for other contributions.
4. **Run relevant verification.** Follow the documentation's [quality gates](docs/project/README.md#quality-gates). For documentation-only changes, run the docs-only checks listed there; for code changes, use the applicable focused tests and slice check.
5. **Open a pull request.** Explain the problem and the change, and report the checks you ran and their results. The project’s CI provides the pull-request checks described in the technical documentation index.

## Before you open a pull request

- **Title.** `main` is squash-merged, so the pull request's title becomes the commit message. Write it as `type(scope): description`, with `type` one of `feat`, `fix`, `docs`, `refactor`, `test`, `chore`, `ci`, `build` or `perf`, a short lowercase `scope`, and a lowercase description with no trailing period. For example: `docs(contributing): state the pull request rules`.
- **No attribution.** Commit messages, pull request and issue descriptions, comments and documentation carry no credit for any AI model or tool: no `Co-Authored-By:` line naming one and no "Generated with" footer. This applies to agent-assisted work too.
- **AI tools.** You may use an AI tool. You are the author of what you send, and you answer for it. Check every claim and every number yourself. Set your own name and email as the commit author, and leave any tool's default footer or trailer out.
- **Keep it out of the repository.** Never commit secrets, `.env` files, database files or raw logs.
- **Merging.** The project owner reviews and merges every pull request.

## Project instructions

[`AGENTS.md`](AGENTS.md) contains detailed instructions for coding agents working in this repository. It is authoritative for those agents, but it is not a prerequisite for understanding every contribution. Contributors should use the relevant project documentation and the task’s scope; consult `AGENTS.md` when its instructions apply to agent-assisted work.

The [Project & Technical Documentation Index](docs/project/README.md) is the starting point for deeper engineering guidance.

## Refreshing the sample

The engine ships a sample workspace as a committed file, `investment_analysis_engine/sample_data/sample.sqlite3`, with a
description beside it, `sample.json`. It is prepared once from live data by a maintainer and never built on a user's
computer. Prepare it again when the definition in `investment_analysis_engine/application/sample_definition.py` changes
(CI fails until you do), when a release is within a month of the 180-day limit (a monthly workflow fails at 120 days and
emails the owner), and as a step of the release checklist before a tag is pushed.

1. Set a real SEC identity (`SEC_USER_AGENT`, or `--sec-identity "Your Name you@example.com"`) and be online.
2. Run `uv run python -m scripts.build_sample` from the repository root. It runs every sample entry, prints one line for each
   (`ok` or `FAIL`, with the reason) and writes nothing unless every entry completed. When one fails, change the
   definition (and its version) only with the project owner's approval, then run it again.
3. Read the `AUDIT:` lines it prints: the tables the file holds, and each saved input with the data source it came from. The
   project owner decides whether the remaining data from each source may ship; `--check-only` prints the audit of the
   committed file again. The build switches the Yahoo Finance client off, because the Yahoo terms allow personal use only
   and every user receives this file. The script fails, and writes nothing, when the built file holds anything from Yahoo
   Finance other than a note that it gave no answer. `--check-only` fails on the committed file in the same case, and
   `tests/test_bundled_sample.py` runs the same check.
4. Commit `sample.sqlite3` and `sample.json` together. `uv run python -m scripts.check_sample --max-age-days 180` and
   `uv run pytest tests/test_bundled_sample.py` must pass.

The release workflow runs the same age check, so a release cannot ship a sample older than 180 days.
