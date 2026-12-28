# Spec UX.1: explanations of unavailable tests and metrics inside a scored run

- **Owning plan:** [Release 1.1.0 plan, UX.1](../RELEASE_1_1_CONTRACT_AND_SLICE_PLAN.md#ux1--explanations-of-unavailable-tests-and-metrics).
- **Branch:** `feat/ux-1-part-explanations`, from `main` at `a625e4e2`.
- **Decisions approved:** 2026-12-28 (UX1 to UX9, [Appendix C](../RELEASE_1_1_CONTRACT_AND_SLICE_PLAN.md#appendix-c-decisions-ux1-to-ux9-explain-unavailable-tests-and-metrics-issue-313)).
- **Lane:** normal.

## Goal

An unavailable test or metric inside a run that has a result carries the same four-part explanation as a run with no
result, in the JSON document and on the command line, for new and saved runs alike. The rest of the result stands.

## Decisions

- **UX1** Every part that is unavailable on its own, found by a walking test; the strategy steps below are the walk's result.
- **UX2** `explanation` beside the part's reason, `null` when available; each changed document's `schema_version` plus one; additive.
- **UX3** Built from stored structure by the strategy's `explanations.py` and the shared lookup. No stored shape changes.
- **UX4** Declared cases per part, and a conformance test over the evaluation cases.
- **UX5** Texts speak about the test or metric; "found" says what the data source gave this analysis.
- **UX6** The command line prints one block below the tests, one entry for each distinct explanation, with the numbers of its tests.
- **UX7** The glossary entry `unavailable-by-design` gets one paragraph.
- **UX8** Wave 1, in parallel with BT.1.
- **UX9** One desktop issue after merge.

## Out of scope

- A change to what a strategy calculates, to a status or reason code, or to a stored result, codec or method version.
- Ratios and operands nested inside a test that is itself explained (the test's explanation covers them).
- Strategies added after this unit declare their own part cases (BT.2's spec says so).

## Allowed files

- `investment_analysis_engine/reporting/explanations.py` and `reporting/documents/shared_parts.py` (the `ExplanationPart` description only).
- Each strategy's `explanations.py`, `envelope.py` and `presenter.py` named in the steps.
- `schemas/*.json`, `schemas/openapi.json`, `investment_analysis_engine/help/help_bundle.en.json` (generated).
- `tests/expected_output/**` (regenerated), new tests named in the steps.
- `docs/user/API.md`, `docs/user/GLOSSARY.md`, `docs/user/strategies/*.md` (the explanation sentences only).
- The plan section and this spec.

## Steps

The unit is built in stages on one branch. Each stage ends with the fast check.

1. **Piotroski tests (done).** `PiotroskiTestPart.explanation`; catalogue keys `test_1` to `test_9`, each declared for
   eight codes; document version 9; the command-line block; the walking conformance test
   (`tests/test_part_explanation_conformance.py`) and `tests/analysis/piotroski/test_piotroski_test_explanations.py`.
2. **FCF Growth.** `fcf_yield` (optional, so unavailable inside a scored run), and the CAGR metrics where a scored run
   holds an unavailable one. Same pattern; version plus one.
3. **Graham Number and Graham Growth.** The unavailable price comparison inside a run that has a value.
4. **Momentum.** An unavailable relative strength index or crossover inside a run that has a result.
5. **Altman Z-Score.** An unavailable variable or market capitalization of a scored run, if the walk finds one.
6. Extend the walking test to each strategy of steps 2 to 5, and regenerate schemas, help and stored output.

## Norms and safeguards

- [`AGENTS.md` §11](../../../../../AGENTS.md#escalation-in-a-spec-driven-unit) applies. No new dependency, no attribution.
- A change to a persisted shape bumps the document version and keeps readers for released shapes (§4); here only
  documents change, and they are built from the stored result on every read.
- Each strategy owns its texts (§9). Nothing is copied from another strategy's catalogue.

## Acceptance checks

- `uv run pytest tests/test_part_explanation_conformance.py tests/analysis/piotroski/test_piotroski_test_explanations.py` passes.
- `python scripts/check_api_additive.py` passes.
- `uv run python -m scripts.generate_schemas --check` and `uv run python -m scripts.generate_openapi --check` print nothing.

## Report

The commit hash, the diff stat, the last fast-check result, and which stages are done.

## Handoff

After merge: one desktop issue to show the explanation beside each unavailable part. BT.2's spec declares its own cases.

## PR text

Title: `feat(explanations): explain unavailable tests and metrics inside a scored run (UX.1)`. The description follows the
pull request template, closes issue #313 once every stage is done, and lists the document version bumps under
"User-visible changes".

## Change log

- 2026-12-28: stage 1 (Piotroski) built. The command-line block groups tests with identical explanations, but each
  test's "needs" text names the test, so in practice each test has its own entry. Stages 2 to 6 follow.
