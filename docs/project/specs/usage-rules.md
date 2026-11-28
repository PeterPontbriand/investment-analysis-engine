# Spec usage-rules: the spec workflow adopted with its usage rules, plain glossary wording, and one repeated reason

- **Owning plan:** [Step 3.5 plan, Appendix A](../milestones/v0.2/step-3.5/STEP_3_5_CONTRACT_AND_SLICE_PLAN.md#appendix-a-decision-records-and-history), record A.26, written by step 1 of this spec.
- **Branch:** `docs/usage-rules-and-wording`, from `main` at `c3e87a9` (`docs: add contributor onboarding initiative plan (#325)`).
- **Decisions approved:** 2026-11-28, by the project owner (usage rules U1 to U6, and decisions W1 to W6 of the usage-rules decision list).
- **Lane:** normal.

## Goal

The spec workflow stops being a pilot: it is adopted with the project owner's six usage rules, in this repository's
workflow documents and in record A.26. The investor glossary uses plain language (issue 318), and a run for a ticker SEC
EDGAR does not list no longer says "annual filings could not be read from SEC filings" (issue 314, and the same
repetition in Piotroski).

## Decisions

All are recorded verbatim in record A.26 (see "Record to add"); this spec makes no decision of its own.

- U1 to U6: the usage rules. W1: they are the pilot's outcome, "adopt, with these changes". W2: CI on the pull
  request, ready-to-merge only when green. W3: a Handoff section in the spec. W4: the 15 KB target is not checked by a
  script. W5: a desktop issue for the regenerated help bundle. W6: Piotroski's repeated reason is fixed here too.
- Size: over 15 KB because the spec carries the PR text and record A.26 verbatim, which this unit writes.
- Issue 318's rewrites come from the issue (`gh issue view 318`), plus step 4's sweep.

## Out of scope

- The desktop repository's workflow documents: its own unit, branch `docs/spec-workflow-adopted` there.
- Decision records A.21, A.22 and the API plan's C21: records stay as written.
- "Typed evidence" in `SMOKE_TESTING.md` and `DISCOVERY_WORKBOOK.md` (not investor text).
- Issues 319 to 324; glossary wording beyond steps 3 and 4; any reason code, status, id or API change.

## Allowed files

- `docs/project/specs/usage-rules.md` (this spec).
- `docs/project/milestones/v0.2/step-3.5/STEP_3_5_CONTRACT_AND_SLICE_PLAN.md`: the 3.5.5 line on the pilot's outcome
  (the paragraph above "From 3.5.5 on") and the new record A.26 after A.22.
- `docs/project/SPEC_WORKFLOW.md`, `docs/project/SPEC_TEMPLATE.md`.
- `AGENTS.md`: §11's "Escalation in a spec-driven unit" only.
- `docs/project/README.md`: the Spec Workflow bullet only. `docs/project/MASTER_PLAN.md`: the `SPEC_WORKFLOW.md`
  bullet of §13 only.
- `docs/user/GLOSSARY.md`: the entries steps 3 and 4 name, above "Command-line terms".
- `docs/user/strategies/MOMENTUM.md`: line 121 only.
- `docs/user/FINANCE_MATH.md`, `docs/user/USAGE.md`: the unlisted-ticker example message only (step 5).
- `investment_analysis_engine/reporting/provider_messages.py`, `investment_analysis_engine/strategies/_graham/anchor_years.py`.
- `tests/test_unknown_ticker_unavailable.py`, `tests/core/test_provider_stopped_status.py`.
- `investment_analysis_engine/help/help_bundle.en.json` (regenerated only).
- Any other test that fails only because it pins glossary wording or a reason this spec changes: listed by name in
  the report. Any other failure is an escalation.

## Steps

1. **Commit the spec and the record.** Commit this spec. Append "Record to add" to the Step 3.5 plan after A.22. In the 3.5.5 section, replace the
   line that begins "3.5.5 is handed off through the [spec workflow]" with:
   `3.5.5 is handed off through the [spec workflow](../../../SPEC_WORKFLOW.md), adopted on 2026-11-28 ([A.21](#a21-spec-workflow-pilot-on-355-2026-11-18), [A.22](#a22-spec-workflow-widened-and-ci-as-the-full-check-2026-11-23), [A.26](#a26-spec-workflow-adopted-with-usage-rules-2026-11-28)).`
   Documentation checks.
2. **Workflow documents.** Apply U1 to U6 and W1 to W4, using A.26's wording:
   - `SPEC_WORKFLOW.md`: the introduction says the workflow is adopted (A.21, A.22, A.26), with no pilot wording. §1:
     "Where it applies" becomes every unit in both repositories; add a rule bullet for U3. §2 Roles: Project owner (U2:
     the ready-to-merge message comes after pull-request CI is green); Spec author (U1, U5: currently Opus; a
     docs-only or mechanical unit's review may be done by Sonnet); Implementer unchanged. §3: step 2 adds U3 and W4;
     step 6 adds U2, U4 and the Handoff section (W3); Batching adds U6. §4 adds U1's split: the spec author approves
     spec corrections and added allowed files; a change to a decision, a stored format, a dependency or the API
     contract goes to the project owner. §7 becomes "7. Outcome": two sentences saying the workflow was adopted on
     2026-11-28 with U1 to U6 (A.26) and that the pilot's measures are no longer reported; the measures table goes.
     Keep every section number.
   - `SPEC_TEMPLATE.md`: "How to use it" adds U3 and W4 (a spec over 15 KB says why in one line). The skeleton gains a
     `## Handoff` section after Report: "Filled by the spec author before the pull request opens: what comes next, the
     issues this unit filed, and anything the next unit must know. The next unit starts from it and the owning plan's
     sequence table." The Report drops the "Pilot measures" line. The purpose table gains a Handoff row.
   - `AGENTS.md` §11 escalation: the "Temporary rule" wording becomes "It applies to every unit handed off through a
     spec." The "file outside the spec's allowed files" row says the spec author may add it to the spec (U1). The
     closing paragraph: the spec author settles what the approved decisions cover, including spec corrections and added
     allowed files; a change to a decision, a stored format, a dependency, the API contract or a step that cannot be
     undone goes to the project owner.
   - `docs/project/README.md` Spec Workflow bullet: replace "piloted on Step 3.5 slice 3.5.5" with "used for every
     unit". `MASTER_PLAN.md` §13 bullet: replace "and the pilot's measures" with "and the usage rules".
   Documentation checks; `grep -n -i pilot` on the five files shows only history links (A.21's anchor).
3. **Glossary rewrites (issue 318).** Apply the 25 numbered rewrites of issue 318 exactly as written, with one change:
   in rewrite 3, "an AI model" becomes "an artificial intelligence (AI) model" (acronyms need an explanation where
   investors meet them). Keep every id, every "See …" and "Related terms" link the issue keeps. Documentation checks.
4. **Sweep.** Make these changes in the investor entries, and no others:
   - Analysis Strategy: link text "typed evidence" becomes "structured evidence".
   - Input Source: link text "resolution precedence" becomes "source order".
   - As-Filed SIC Code: the following paragraph starts "SIC stands for Standard Industrial Classification."
   - Bullish / Bearish / Unknown: "The run's status is then `input_unavailable`." becomes "The run's status is then
     `[input unavailable](#status-input-unavailable)`."
   - Free Cash Flow &amp; Earnings Growth Strategy: "It returns `PASS`, `FAIL`, or `INDETERMINATE`, and" becomes "It
     returns pass, fail or indeterminate, and".
   - Data Source Error: "The failure code `provider_error` is used when the data source's failure could not be
     classified;" becomes "It also covers a failure of the data source that could not be classified;".
   - No Data from the Data Source: ", with the reason code `provider_no_data`," becomes ", with this entry as its
     reason,".
   - Unsupported Run Version: "an older version of its shape or method" becomes "an older version of its format or
     method".
   Then `MOMENTUM.md` line 121 becomes: "Keeps a detailed record of each step, the data as first retrieved or reused
   from storage, and how the security was identified and classified. Machine-readable output keeps the same
   information as structured evidence." Check: in `GLOSSARY.md` above "Command-line terms", `grep -n -i -w -E
   'resolver|contract|implementation'` and `grep -n -i "production mapping"` find nothing, and every remaining code
   span is a formula (`P/E × P/B = …`, `g`) or a `text` block. Documentation checks.
5. **The repeated reason (issue 314, W6).** In `provider_messages.py`, name the anchor label once
   (`_ANNUAL_REPORTS: Final = "annual report filings"`, used by `_INPUT_LABELS["anchor_year_end"]`); in the SEC
   unlisted-ticker branch, `read` is `_UNNAMED_INPUT` when `what` is empty or equals `_ANNUAL_REPORTS`, else `what`;
   update the `what` docstring. In `anchor_years.py`, the anchor stop passes `what=input_label("anchor_year_end")`
   instead of `"annual filings"`. Piotroski's call needs no change. Tests: in `test_unknown_ticker_unavailable.py`,
   `_FIRST_INPUT` for graham-number, graham-growth and piotroski becomes "the company's financial statements"; in
   `test_provider_stopped_status.py`, add one test that an SEC unlisted record with `what="annual report filings"`
   reads "…, so the company's financial statements could not be read from SEC filings. …" and one that a listed SEC
   `no_data` record with the same `what` reads "SEC EDGAR returned no annual report filings for ZZZZQ." In
   `FINANCE_MATH.md` and `USAGE.md`, the example becomes "`SEC EDGAR's ticker list does not include ZZZZQ, so the
   company's financial statements could not be read from SEC filings. SEC EDGAR lists companies under their US ticker
   symbols only.`", and Finance Math's "(the message names the input that needed the company identifier)" becomes
   "(the message names the input that needed the company identifier, or the company's financial statements when that
   input is the annual reports themselves)". Stored runs keep their reason. Slice check.
6. **Help bundle.** `uv run python -m scripts.generate_help`, then the served-document checks of
   [Quality gates](../README.md#quality-gates). Slice check.
7. **Desktop issue (W5).** File it in the desktop repository with `gh issue create -R
   PeterPontbriand/investment-analysis-desktop`, title "Re-vendor the engine's help bundle: plain-language glossary
   (engine issue 318)", body: "Engine pull request for issue 318 regenerates the served help bundle: 25 glossary
   entries are reworded, Typed Evidence is now Structured Evidence and Resolution Precedence is now Source Order (term
   ids unchanged), and the unlisted-ticker reason for Graham and Piotroski now says the company's financial statements
   could not be read. Re-vendor to the engine commit that merges it, in the next desktop re-vendor after GUI.5a1. No
   API shape or version change." This filing is approved by W5. Put its number in the PR text's Records line.
8. **Finish.** Fill the Handoff section, push the branch, report. After a clean review, open the pull request with the
   PR text; the project owner is told it is ready to merge once its CI is green.

## Norms and safeguards

- Escalate by [`AGENTS.md` §11](../../../AGENTS.md#escalation-in-a-spec-driven-unit). No new dependency; no API,
  reason code, status or id change; no attribution anywhere on GitHub.
- A glossary short definition over 200 characters or two sentences after step 3 is an escalation, not a rewording.
- A test outside the allowed list that fails for a reason other than pinned wording is an escalation.

## Acceptance checks

- Documentation checks, `uv run pytest tests/scripts/test_served_content.py`, `uv run python -m scripts.generate_help --check` pass.
- `uv run pytest tests/test_unknown_ticker_unavailable.py tests/core/test_provider_stopped_status.py` passes.
- Every term id in `help_bundle.en.json` on `main` is still there: compare `git show origin/main:investment_analysis_engine/help/help_bundle.en.json` with the new file's term ids.
- `grep -rn "annual filings could not\|annual report filings could not" docs/user investment_analysis_engine` finds nothing.
- `git --no-pager diff --stat origin/main...HEAD` lists only allowed files.

## Report

Commit hash, diff stat, last slice check, each acceptance check, escalations with their table rows, the desktop
issue's number, and any extra test changed.

## Handoff

The spec workflow is adopted in this repository; the desktop repository's own unit (branch `docs/spec-workflow-adopted`)
adopts the same rules in its charter. Issue 318 and issue 314 close with this pull request. The desktop issue
PeterPontbriand/investment-analysis-desktop#62 asks for the help bundle to be re-vendored at the next re-vendor after
GUI.5a1. A.21's and A.22's links to the section "7. Pilot" still resolve through an anchor line kept above the renamed
"7. Outcome". Issues 319 to 324 are untouched. The next unit starts from this section and the Step 3.5 plan's sequence table.

## PR text

Title: `docs(workflow): adopt the spec workflow, plain glossary wording and one reason fix (issues 318, 314)`

```markdown
## Summary

The spec workflow is adopted with the project owner's six usage rules (record A.26), the investor glossary is
rewritten in plain language, and a run for a ticker SEC EDGAR does not list no longer says "annual filings could not be
read from SEC filings".

## Workflow

- The pilot ends with the outcome "adopt, with the usage rules" (A.26): the spec author approves spec corrections and
  added allowed files; the owner hears a pull request is ready to merge once CI is green; specs link to records, aim
  for under 15 KB and end with a Handoff section; model roles, closing a unit at merge and batching small fixes are
  written down.

## User-visible changes

- 25 glossary entries are reworded without stored field names, code values or internal component names; Typed
  Evidence is now Structured Evidence and Resolution Precedence is now Source Order. Every term id is unchanged.
- Eight more entries lose code values or jargon (listed in the spec's step 4).
- Graham Number, Graham Growth and Piotroski now say "the company's financial statements could not be read from SEC
  filings" for a ticker SEC EDGAR does not list. Stored runs keep their reason.
- The help bundle is regenerated. No API shape, id, reason code or version changes.

## Records

- Step 3.5 plan: record A.26. Desktop re-vendor: PeterPontbriand/investment-analysis-desktop#62.

Closes #318
Closes #314
```

## Record to add

```markdown
### A.26 Spec workflow adopted, with usage rules (2026-11-28)

Approved by the project owner on 2026-11-28. The pilot of [A.21](#a21-spec-workflow-pilot-on-355-2026-11-18) and
[A.22](#a22-spec-workflow-widened-and-ci-as-the-full-check-2026-11-23) ran on far more than its first three units
without an outcome being recorded; these usage rules are that outcome (W1: adopt, with these changes). The desktop
repository records the same decisions in its charter.

| # | Decision |
| :--- | :--- |
| U1 | The spec author may approve spec corrections and added allowed files. Decisions, stored formats, dependencies and API contracts still go to the project owner. |
| U2 | Approving a decision list also covers opening the unit's pull request once the spec author's review is clean; the project owner is told it is ready to merge once its CI is green (W2: no extra CI run before it opens). Merging stays the owner's. |
| U3 | Specs reference the decision list and records instead of restating them, with a target under 15 KB (W4: a target, not checked by a script; a longer spec says why). |
| U4 | A unit's work ends at merge; the next unit starts fresh from a short handoff note, the spec's Handoff section (W3), and the owning plan's sequence table. |
| U5 | Opus writes decision lists and specs and reviews code; a documentation-only or mechanical unit may be reviewed by Sonnet. |
| U6 | Small wording and documentation fixes are batched into one spec and pull request. |
| W1 | The pilot ends: its measures, the "Pilot measures" report line and the "temporary rule" wording are removed. |
| W5 | Help-bundle changes from this unit reach the desktop through a desktop issue, picked up after GUI.5a1. |
| W6 | Piotroski's unlisted-ticker reason, which repeated "annual report filings … from SEC filings" like issue 314, is fixed in the same change. |
```

## Change log

- 2026-11-28: four uses of the word the documented-conventions test scans for are reworded ("example message", "pins glossary wording", "Temporary rule" wording, "pinned wording"), because that test scans this folder.
