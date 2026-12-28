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
- The Graham price comparison, and the forward evidence of FCF Growth (see step 3).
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
2. **FCF Growth (done).** The three growth rates and the yield (`ExplainedMetricResultPart`), document version 19. A
   figure carries an explanation only when its run has a result; a run with no result carries its own. The forward
   evidence and the market capitalization result are not explained: the forward evidence has no data source by design
   and the market capitalization is the evidence behind the yield.
3. **The walk's other findings (done, no change).** The walk over every evaluation case found no unavailable test or
   metric in a scored run of Graham Number, Graham Growth, Momentum or Altman Z-Score. Momentum's unavailable
   relative strength index and crossover occur only in runs with no result, which the run's explanation covers.
   Graham's unavailable price comparison is a relationship with its own reason texts, not a test or a metric (UX1), so
   it is outside this unit.
4. Regenerate schemas, help and stored output after each stage (`scripts.generate_schemas`, `scripts.generate_openapi`,
   `scripts.generate_help`, `tests._strategy_document_output`, `tests._direct_command_output`).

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

The commit hash, the diff stat, the last fast-check result and the acceptance results.

## Handoff

After merge: one desktop issue to show the explanation beside each unavailable part. BT.2's spec declares its own cases.

## PR text

Title: `feat(explanations): explain unavailable tests and metrics inside a scored run (UX.1)`. The description follows the
pull request template, closes issue #313, and lists the document version bumps under
"User-visible changes".

## Change log

- 2026-12-28: stage 1 (Piotroski) built. The command-line block groups tests with identical explanations, but each
  test's "needs" text names the test, so in practice each test has its own entry. Stages 2 to 6 follow.
- 2026-12-28: stage 2 (FCF Growth) built; the walk found no other strategy with a part of this kind. Tests that pin
  FCF Growth's document version 18 now pin 19.
