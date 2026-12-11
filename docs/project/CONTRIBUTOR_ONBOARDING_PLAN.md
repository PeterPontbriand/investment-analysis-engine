# Contributor Onboarding Initiative

## At a glance

- **Purpose:** make the route from discovering IAN to a first verified contribution easier to follow.
- **Approach:** connect newcomers to the project's existing documentation and appropriately scoped work.
- **Boundary:** this plan records the initiative; the linked GitHub issues own implementation detail.

## Status

Complete on 2026-12-02. The parent issue and the five work-package issues are closed. The route they built is in [Contributing](../../CONTRIBUTING.md), [Developer Setup](DEVELOPER_SETUP.md) and the [Contributor Architectural Walkthrough](CONTRIBUTOR_WALKTHROUGH.md).

## Purpose and motivation

IAN has substantial user documentation, technical references, architecture material, strategy-development guidance, and coding-agent instructions. A newcomer may still be unsure where to begin, what to read first, or how to progress toward a first contribution. This initiative improves the path through that material rather than creating a competing body of technical documentation.

## Desired contributor experience

A newcomer should be able to understand what IAN does and which contributions are useful, find a clear human-oriented contributor starting point, set up and verify a development environment from a fresh checkout, and find relevant technical documentation without reading everything. They should also be able to identify a genuinely approachable first contribution and follow a representative analysis path to build an initial understanding of the architecture.

## Work packages

The parent issue tracks the initiative. The five linked issues own the work-package details and acceptance criteria.

- [#319 — Improve the first-time contributor experience](https://github.com/PeterPontbriand/investment-analysis-engine/issues/319) — parent initiative and overall contributor experience.
- [#320 — Add a human-oriented contributor entry point](https://github.com/PeterPontbriand/investment-analysis-engine/issues/320) — establish a clear starting point for people contributing to IAN.
- [#321 — Document and verify the development environment and verification workflow](https://github.com/PeterPontbriand/investment-analysis-engine/issues/321) — help newcomers establish a working environment and verify changes.
- [#322 — Improve technical documentation navigation for contributors](https://github.com/PeterPontbriand/investment-analysis-engine/issues/322) — help contributors find relevant supporting material.
- [#323 — Identify and prepare newcomer-friendly contribution opportunities](https://github.com/PeterPontbriand/investment-analysis-engine/issues/323) — connect guidance to real, appropriately scoped issues.
- [#324 — Add an introductory architectural walkthrough for contributors](https://github.com/PeterPontbriand/investment-analysis-engine/issues/324) — provide a representative route through the architecture and make it discoverable from contributor guidance.

## Guiding principles

- Avoid duplicating existing technical documentation.
- Introduce complexity progressively while showing the real architecture.
- Make a first contribution possible without comprehensive architectural knowledge.
- Distinguish general contributor guidance from specialist strategy-development guidance.
- Make developer instructions executable and verifiable.
- Keep `AGENTS.md` authoritative for coding-agent instructions; human contributor documentation should explain its role rather than duplicate it.
- Avoid unnecessary milestone or roadmap overhead.

## Dependencies and sequencing

The contributor entry point (#320) and setup and verification guidance (#321) establish the basic newcomer route. Documentation navigation (#322) helps contributors find supporting material, while newcomer-friendly opportunities (#323) connect that guidance to suitable real issues. The architectural walkthrough (#324) adds a deeper introduction and should be discoverable from the contributor guidance. These relationships guide coordination; work can proceed in parallel where practical, without a rigid sequence.

## Scope boundaries

This initiative does not authorize an architectural redesign, a wholesale documentation rewrite, broad issue-tracker cleanup, or a new project milestone. It does not replace the linked issues as the detailed implementation and acceptance references.

## Completion criterion

A developer new to IAN can follow documented guidance from discovering the repository to making and verifying a small, appropriately scoped contribution without needing the project owner to explain the basic workflow.
