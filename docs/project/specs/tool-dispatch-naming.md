# Spec tool-dispatch-naming: rename the retired orchestration package

- **Owning plan:** [Tool dispatch naming and current ownership](../TOOL_DISPATCH_NAMING_PLAN.md#tdn1-rename-the-tool-dispatch-package-and-update-current-guidance).
- **Branch:** `docs/tool-dispatch-naming`, from `main` at `3db1f114fb0a72dd7053958b78a7181923dfe116`.
- **Decisions approved:** 2026-12-10; see [D1–D6](../TOOL_DISPATCH_NAMING_DECISION_LIST.md#decisions).
- **Lane:** normal.

## Goal

The Engine names its deterministic tool-dispatch package `tool_dispatch`. Current Engine guidance says that the Assistant owns model-based question work and planned multi-step work, and that the Suite repository owns cross-application direction.

## Decisions

- **D1:** Rename `orchestrator` to `tool_dispatch` ([decision list](../TOOL_DISPATCH_NAMING_DECISION_LIST.md#decisions)).
- **D2:** Keep the active tool-dispatch names.
- **D3:** Remove the old Python import path without an alias.
- **D4:** Update current architecture and strategy guidance, including the stale local-model settings wording.
- **D5:** Keep historical loop and Assistant archive paths unchanged. State where the loop's planned function belongs.
- **D6:** Name the Suite repository as authoritative for cross-application direction.

## Out of scope

- Any change to strategy calculations, handler behavior, CLI commands, stored shapes, or HTTP API routes.
- A compatibility alias for `investment_analysis_engine.orchestrator`.
- Changes to the `model-loop-snapshot` tag or the Assistant's archived loop files.
- Rewriting completed milestone text, except to repair a path link broken by this package move.
- Changes to the Assistant or Suite repositories.
- General uses of orchestration to mean composition or coordination outside the renamed package.

## Allowed files

- `AGENTS.md`: add the Suite repository to cross-application sources of truth.
- `docs/project/TOOL_DISPATCH_NAMING_DECISION_LIST.md`: record approval and D6.
- `docs/project/TOOL_DISPATCH_NAMING_PLAN.md`: this unit's scope, status and decision record.
- `docs/project/specs/tool-dispatch-naming.md`: this spec.
- `docs/EVALUATIONS.md`: update package paths broken by the rename.
- `docs/project/README.md`: identify Suite documentation as the source for cross-application direction; remove the moved deployment index entry.
- `docs/project/ARCHITECTURE.md`: rename the package, state current model-work ownership, link Suite authority, and correct strategy-settings wording.
- `docs/project/STRATEGY_DEVELOPMENT.md`: update active package paths.
- `docs/project/milestones/v0.2/p2-profiles/P2_PROFILES_SLICE_D_INVENTORY.md`: update the source link broken by the package move.
- `docs/project/DISCOVERY_WORKBOOK.md`: label the old package outline as historical and link to the current architecture and Suite direction.
- `docs/project/deploy/ollama/Modelfile.cline-step-2.5`: delete; the project owner moved this historical artifact to the Assistant.
- `docs/project/deploy/ollama/README.md`: delete; the project owner moved this historical record to the Assistant.
- `investment_analysis_engine/orchestrator/`: rename the package directory to `investment_analysis_engine/tool_dispatch/` without changing module behavior.
- `investment_analysis_engine/data/quality.py`
- `investment_analysis_engine/evaluation/catalog.py`
- `investment_analysis_engine/evaluation/composition.py`
- `investment_analysis_engine/evaluation/cases/fcf_growth.py`
- `investment_analysis_engine/evaluation/cases/graham_growth.py`
- `investment_analysis_engine/evaluation/cases/graham_number.py`
- `investment_analysis_engine/evaluation/cases/momentum.py`
- `investment_analysis_engine/evaluation/cases/piotroski.py`
- `investment_analysis_engine/evaluation/models.py`
- `investment_analysis_engine/evaluation/runner.py`
- `investment_analysis_engine/evaluation/strategy_fixtures.py`
- `investment_analysis_engine/strategies/_shared/tool.py`
- `investment_analysis_engine/strategies/fcf_growth/tool.py`
- `investment_analysis_engine/strategies/graham_growth/tool.py`
- `investment_analysis_engine/strategies/graham_number/tool.py`
- `investment_analysis_engine/strategies/momentum/tool.py`
- `investment_analysis_engine/strategies/piotroski/tool.py`
- `investment_analysis_engine/strategy_wiring.py`
- `scripts/new_strategy.py`
- `scripts/strategy_conformance.py`
- `scripts/strategy_sites.toml`
- `scripts/strategy_templates/tool.py.tmpl`
- `tests/orchestrator/`: rename the test directory to `tests/tool_dispatch/`.
- `tests/analysis/test_tool_context.py`
- `tests/analysis/piotroski/test_piotroski_wiring.py`
- `tests/data/test_company_about.py`
- `tests/data/test_quality.py`
- `tests/evaluation/cases/test_fcf_growth.py`
- `tests/evaluation/cases/test_graham_g3.py`
- `tests/evaluation/cases/test_graham_number.py`
- `tests/evaluation/cases/test_momentum.py`
- `tests/evaluation/test_catalog.py`
- `tests/evaluation/test_composition.py`
- `tests/evaluation/test_fixture_context.py`
- `tests/evaluation/test_models.py`
- `tests/evaluation/test_runner.py`
- `tests/evaluation/test_strategy_evaluation.py`
- `tests/scripts/generator_fills/cases.py.fill`
- `tests/scripts/test_new_strategy_end_to_end.py`
- `tests/scripts/test_strategy_status.py`
- `tests/specimen/behavior.py`
- `tests/specimen/closed_types.py`
- `tests/specimen/site_context.py`
- `tests/specimen/tool.py`
- `tests/test_specimen_strategy.py`
- `tests/test_strategy_wiring.py`
- `tests/test_strategy_wiring_conformance.py`

## Steps

1. **Update approved records.** Set the decision list to approved status. Record D6 for Suite authority. Write this plan and spec. Commit these unit records before implementation. Check that this commit contains the plan, decision list and spec.
2. **Rename package paths.** Rename the source package and its test directory. Update active imports, test paths, strategy-generator paths and current strategy guidance. Keep tool-dispatch identifiers unchanged. Check that no active source, test or script refers to `investment_analysis_engine.orchestrator` or `tests/orchestrator`.
3. **Correct current guidance.** Remove the local-model handler statement. Update the architecture package section and module table. State that the Assistant owns model-based question work and planned multi-step work. Link the retired code archive in the Assistant. State that Suite documentation owns cross-application direction. Keep dated milestone records unchanged.
4. **Complete the Engine deployment move.** Keep the two deployment files absent from the Engine and remove their index entry. They now live in the Assistant repository. Check that the index has no broken `deploy/` link.
5. **Check the change.** Run `python scripts/check_package_dependencies.py`, `python scripts/check_doc_links.py`, and focused tests for `tests/tool_dispatch`, strategy wiring, evaluation composition, and the strategy generator. Review `git diff --check` and the final allowed-file diff.
6. **Finish.** Commit implementation with the PR title below. Do not push or open a pull request until the spec author has completed a clean review.

## Norms and safeguards

- Escalate by [`AGENTS.md` §11](../../../AGENTS.md#escalation-in-a-spec-driven-unit).
- Do not change `pyproject.toml`, `uv.lock`, dependencies, the HTTP API, or persisted shapes.
- Preserve completed milestone records. They describe the package name that existed when that work completed.
- Keep the retired loop snapshot at its current tag and keep the Assistant archive paths unchanged.
- Do not add model or tool attribution.

## Acceptance checks

- `python scripts/check_package_dependencies.py` passes and lists `tool_dispatch` in the architecture module table.
- `python scripts/check_doc_links.py` passes.
- Focused tests pass for the dispatch package, its callers, strategy wiring, evaluation composition and the strategy generator.
- `rg -n "investment_analysis_engine\.orchestrator|tests/orchestrator|local-model tool handler" investment_analysis_engine tests scripts docs/project/ARCHITECTURE.md docs/project/STRATEGY_DEVELOPMENT.md` prints no matches.
- Current architecture links to the Assistant archive and the Suite's Direction and Product Boundaries documents.
- The shared Engine checkout stays untouched. The final diff contains only allowed files.

## Report

Report the implementation commit, the diff stat, every acceptance-check result, and any escalation. State if a check was not run.

## Handoff

None. The Suite documentation owns future cross-application direction. The Assistant repository owns model-based question work and planned multi-step work.

## PR text

Title: `refactor(dispatch): rename orchestration package`

Description:

```markdown
Rename the Engine's retired orchestration package to `tool_dispatch`.

- Update the source, test, generator, and current documentation paths.
- Keep tool-dispatch contracts and deterministic analysis behavior unchanged.
- State that model-based question work and planned multi-step work belong to the Assistant.
- State that the Suite repository owns cross-application direction.
- Keep the retired loop code as a historical Assistant reference.

Decision list: `docs/project/TOOL_DISPATCH_NAMING_DECISION_LIST.md`.
```

## Change log

- 2026-12-10: initial spec from the approved decision list.
- 2026-12-10: added the Discovery Workbook package outline after the active source search found an obsolete section labeled current.
- 2026-12-10: allowed one milestone source-link repair after the package move broke its target.
