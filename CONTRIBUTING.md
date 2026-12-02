# Contributing

Thanks for helping improve Investment Analysis Engine (IAN). Contributions can include documentation, tests, bug fixes, improvements to development tools and workflows, platform compatibility, financial research, or analysis strategy work.

## A short route to a contribution

1. **Choose a focused task.** Start from an issue or describe the problem you want to solve. Check that the proposed change fits the task and the project's current behavior.
2. **Read the guidance that applies.** For a fresh checkout, follow [Developer Setup](docs/project/DEVELOPER_SETUP.md). Start with the [Contributor Architectural Walkthrough](docs/project/CONTRIBUTOR_WALKTHROUGH.md) for one concrete analysis route, then use the [Project & Technical Documentation Index](docs/project/README.md) to find current technical references, including the [Architecture](docs/project/ARCHITECTURE.md). The [Glossary](docs/user/GLOSSARY.md) explains project terminology.
3. **Make a focused change.** Follow the existing design and keep unrelated cleanup out of the change. For strategy work, consult the specialist [Strategy Development Guide](docs/project/STRATEGY_DEVELOPMENT.md); it is not required for other contributions.
4. **Run relevant verification.** Follow the documentation's [quality gates](docs/project/README.md#quality-gates). For documentation-only changes, run the docs-only checks listed there; for code changes, use the applicable focused tests and slice check.
5. **Open a pull request.** Explain the problem and the change, and report the checks you ran and their results. The project’s CI provides the pull-request checks described in the technical documentation index.

## Project instructions

[`AGENTS.md`](AGENTS.md) contains detailed instructions for coding agents working in this repository. It is authoritative for those agents, but it is not a prerequisite for understanding every contribution. Contributors should use the relevant project documentation and the task’s scope; consult `AGENTS.md` when its instructions apply to agent-assisted work.

The [Project & Technical Documentation Index](docs/project/README.md) is the starting point for deeper engineering guidance.
