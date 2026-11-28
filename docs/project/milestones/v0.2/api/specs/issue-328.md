# Spec Issue 328: "result", not "number", for an unavailable result

- **Owning plan:** [API plan](../API_CONTRACT_AND_SLICE_PLAN.md), sequence row `Issue 328` and decision record A.27, both
  written by step 1 of this spec (the last existing record, A.26, is checked first and the next free number used).
- **Branch:** `docs/result-wording`, from `main` at `21df4bb` (`docs: Document the developer setup and verification
  workflow (#327)`), or the newest `main` when that has moved.
- **Decisions approved:** 2026-11-28, by the project owner (decisions R1 to R7), recorded by step 1.
- **Lane:** normal. The decisions R1 to R7 are listed in full in record A.27, which step 1 writes from the list below.

## Goal

An investor who sees "Unavailable" and then reads why finds the word "result" throughout, in the glossary, the
explanation of the command line's text output and every explanation text. The served JSON format is unchanged. Desktop
re-vendoring (IAD #64) then picks up the new wording.

## Decisions

R1 to R7, recorded as A.27: scope is #328 only, "result" wherever the text means an analysis's
outcome, served format and identifiers unchanged, wide reach (below), regenerate never hand-edit, historical records
untouched, Sonnet.

## Out of scope

- Any other open issue. #313 (explanations inside a scored run) follows later and uses "result" from the start.
- Renaming `why_no_number`, term ids, the glossary heading or any JSON key; changing explanation meaning or structure.
- Rewriting past specs and records (`specs/api-24.md`, milestone appendices).
- Uses of "number" that mean a count, a price, a calculation figure or a name: "Graham Number", "number of years",
  "a number cell" in the headline-cell documents (a technical kind, not an outcome), JSON numbers, CIK numbers.

## Allowed files

- `docs/user/GLOSSARY.md`: entry "Why a Result Can Be Unavailable" and any other investor entry whose "number" means an
  analysis's result.
- `docs/user/USAGE.md`, `docs/user/API.md`: sentences and the sample output that say "no number" or show the label.
- `docs/project/STRATEGY_DEVELOPMENT.md`: the lines that say a run "has no number" (read the generator note first: a
  line inside a generated block is changed in its source, `scripts/strategy_sites.toml`, then regenerated).
- `scripts/strategy_sites.toml`, `scripts/strategy_templates/explanations.py.tmpl`: the title, `why` and docstring text.
- `investment_analysis_engine/reporting/explanations.py`: label, catalogue and fallback texts, docstrings.
- `investment_analysis_engine/reporting/documents/shared_parts.py`: field descriptions and docstring only.
- `investment_analysis_engine/strategies/{momentum,fcf_growth,graham_growth,graham_number,piotroski}/explanations.py`
  and the five strategies' `presenter.py`: texts and docstrings only (no code change).
- Tests that pin the old wording: `tests/reporting/test_explanations.py`, `test_momentum_presenter.py`,
  `test_graham_presenter.py`, `tests/test_explanation_conformance.py`, `tests/test_failure_messages.py`, plus any other
  file `grep` shows pinning an old text.
- Generated, by script only: `investment_analysis_engine/help/help_bundle.en.json`, `schemas/*.schema.json`,
  `schemas/openapi.json`, `tests/expected_output/strategy_documents/*.json`.
- `docs/project/milestones/v0.2/api/API_CONTRACT_AND_SLICE_PLAN.md`: the new sequence row and record A.27 only.
- `docs/project/milestones/v0.2/api/specs/issue-328.md`: this spec.

Any other file is an escalation.

## Steps

1. Copy this spec to `specs/issue-328.md`, add the sequence row `Issue 328` (status `In progress`, placed per the
   sequence-table rules) and record A.27 (the seven decisions R1 to R7 as listed in the Decision list section of this spec's source, verbatim). Check: documentation checks.
2. Inventory. List every occurrence: `grep -rIn -i "no number\|a number\|the number\|why there is no\|why_no_number"`
   over `investment_analysis_engine docs scripts tests schemas`, excluding `.git`, `.tmp` and generated files. Classify
   each as "an analysis's result" (change) or other (keep, per Out of scope). Keep the list for the PR text.
3. Change the investor-facing texts: the glossary entry sentences "An analysis gives no number rather than one built on
   a guess" to "An analysis gives no result rather than one built on a guess", "why there is no number" to "why there is
   no result", and "entering a value you know can give a number" to "... can give a result"; the label in
   `reporting/explanations.py` to `"Why there is no result"`; every catalogue and fallback text that says a number
   ("a guessed figure would give a number that looks ..." becomes "... would give a result that looks ...", and the
   like). Keep every sentence grammatical; where "a number becomes possible" is the sense, "a result becomes
   possible". Check: `uv run pytest tests/reporting tests/test_explanation_conformance.py -q`, expecting only the
   pinned-text failures of step 5.
4. Change docstrings, comments, the template and `strategy_sites.toml` text that say "no number" about an outcome to
   "no result" (keep `why_no_number` and `Graham Number`). Update `USAGE.md`, `API.md`, `STRATEGY_DEVELOPMENT.md`
   likewise, including the sample output line `Why there is no result: ...`. Check: documentation checks.
5. Update the tests that pin the old wording to the new wording, never loosening an assertion. Check:
   `uv run pytest <those files> -q` passes.
6. Regenerate: `uv run python -m scripts.generate_help`, `uv run python -m scripts.generate_schemas`,
   `uv run python -m scripts.generate_openapi`, `uv run python -m scripts.generate_strategy_docs`,
   `uv run python -m tests._strategy_document_output`. Run each script's `--check` form where it has one. Review
   `git --no-pager diff --stat`: only the allowed generated files changed, and in the JSON outputs only text values
   changed, never keys or structure (`git --no-pager diff` shows no changed key).
7. Slice check (`AGENTS.md` §10), commit, push the branch and report.

## Norms and safeguards

- Escalation table: [`AGENTS.md` §11](../../../../../../AGENTS.md#11-user-approval-gates). No new dependency, no
  attribution of any tool in commits or PR text, no stored shape version bump (field names unchanged, text values only,
  so stored runs are not refused). A run that shows evidence for #116 stops the unit (§10).
- Investor wording: no "engine" or "provider" in any changed investor text; `scripts/check_help_content.py` checks it.
- Particular escalation: a stored output or schema difference other than text values is an escalation to the spec
  author.

## Acceptance checks

- `grep -rIn -i "no number\|why there is no number" investment_analysis_engine docs/user schemas tests --include=*`
  finds nothing outside the historical records and the kept uses listed in the PR; `why_no_number` still appears in
  code and schemas.
- `uv run ian --help` unaffected; with `IAN_CONFIG_DIR`, `IAN_DATA_DIR`, `IAN_LOG_DIR` under `.tmp/`, a Graham Number run
  for a ticker with an unavailable input (the existing fixture case in `tests/reporting/test_graham_presenter.py`)
  prints `Why there is no result:`.
- `python3 scripts/check_help_content.py`, `uv run python -m scripts.generate_help --check`,
  `uv run python -m scripts.generate_openapi --check` pass; slice check green.
- `git --no-pager diff --stat origin/main...HEAD` lists allowed files only.

## Report

Commit hash, diff stat, last slice-check result, each acceptance check, the step 2 inventory (changed and kept, with
reasons), and every escalation with its table row.

## Handoff

Filled by the spec author before the PR opens. Known: desktop PR IAD #64 stays held until this merges; its re-vendor
commit then moves to the engine commit that contains this change (coordinator notifies the desktop thread).

## PR text

Title: `docs(api): say result, not number, for an unavailable result (issue 328)`

Description:

```
Closes #328

An unavailable result explained itself with "no number" while the status said "Unavailable". The explanation now says
"result" throughout.

## User-visible changes

- Glossary entry "Why a Result Can Be Unavailable" reworded to "result".
- Command-line text output label "Why there is no number" is now "Why there is no result".
- Every explanation text, and the field descriptions in the schemas and the OpenAPI file, say "result" where they said
  "number".
- USAGE, API and STRATEGY_DEVELOPMENT quote the new wording.

## Not changed

- JSON field names (`needs`, `found`, `why_no_number`, `you_can`), term ids and the glossary term name: a stored and
  served format. No API shape or version change.
- Past specs and decision records.

## Other uses of "number" reviewed

Every other use of "number" in the glossary, the user documents and the code was reviewed. Uses that mean an
analysis's result were changed (listed above); uses that mean a count, a share price, a figure in a calculation, a
headline cell's kind or a product name ("Graham Number") were kept.

## Checks

Slice check green; help bundle, schemas and OpenAPI regenerated and checked.
```
