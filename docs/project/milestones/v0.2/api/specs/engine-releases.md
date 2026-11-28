# Spec engine releases for the desktop: record A.25, units API.25 and API.26

- **Owning plan:** [API plan](../API_CONTRACT_AND_SLICE_PLAN.md), sequence rows API.25 and API.26 and decision record
  A.25, all written by step 2 of this spec.
- **Branch:** `docs/engine-releases-for-desktop`, from `main` at `88b5581` (`feat(api): explain why a result has no
  number (API.24) (#315)`).
- **Decisions approved:** 2026-11-28, by the project owner (decisions R1 to R9 of the GUI.5 fix-up decision list, with
  the desktop application's D385 to D395).
- **Lane:** normal.

## Goal

The engine's plans say how the desktop application gets an engine it can install without Git or a terminal (a
released wheel and hashed dependency list), when the `/v1` additions rule starts, how saved results fare across
updates, and that database backup, upgrade and restore move into the API. Documentation only; API.25 and API.26 are
implemented later, each with its own spec.

## Decisions

- R1: releases are a wheel on a GitHub Release, built in CI; not a Git source, not PyPI for now.
- R2: a release holds the wheel, a hashed dependency list from `uv.lock`, checksums and release notes.
- R3: desktop previews pin pre-releases `0.2.0a1` onward; `v0.2.0` closes v0.2.
- R4: U2's additions rule starts at the first release that is not a pre-release.
- R5: release notes state whether older saved runs still open; from `v0.2.0` they must.
- R6: database care through the API (unit API.25).
- R7: no remove-all-data operation now; an engine issue tracks it, paired with desktop issue 59.
- R8: release production on a version tag (unit API.26).
- R9: order API.24, CAN.0, CAN.1, #307, API.20, API.21, API.25, API.26, CAN.2, then 3.5.5.

The record's full text is in the patch this spec ships with, as A.25.

## Out of scope

- Any code, workflow, `pyproject.toml` version or test change. API.25 and API.26 do those, each after its own
  decision list and spec.
- A slice plan for API.25 or API.26.
- Any other change to U2's text: the dated note under A.7 and R4 amend it.
- The desktop repository. Its fix-up pull request opens after this one merges.

## Allowed files

- `docs/project/milestones/v0.2/api/specs/engine-releases.md` (this spec; changed only by the spec author's
  corrections)
- `docs/project/milestones/v0.2/api/API_CONTRACT_AND_SLICE_PLAN.md` (as the patch changes it, plus the issue number of
  step 3)
- `docs/project/milestones/v0.2/IMPLEMENTATION_PLAN.md` (the `CAN` bullet's engine-order sentence only, as the patch
  changes it)
- `docs/user/API.md` and `docs/user/USAGE.md` (the one sentence each that states when the additions rule starts, as
  the patch changes it)

The patch itself, `.tmp/specs/ian-engine-releases.patch`, is not committed.

## Steps

1. **Branch and spec.** In `E:\Source\investment-analysis-engine`, check that the worktree is clean apart from this
   spec and `.tmp/`; if it is not, stop and report. `git fetch origin`, then
   `git switch -c docs/engine-releases-for-desktop origin/main`. If the branch already exists, or `origin/main` is no
   longer `88b5581` and step 2's patch does not apply, stop and report. Commit this spec alone as
   `docs(spec): engine releases for the desktop spec`. Check: the documentation-only checks of `AGENTS.md`.

2. **The records.** `sha256sum .tmp/specs/ian-engine-releases.patch` must print
   `f186c3173a08b2f42e6960859d3eed8d04b8333be4600ed60cc63796324a6c69`. Then
   `git apply --check .tmp/specs/ian-engine-releases.patch` and `git apply .tmp/specs/ian-engine-releases.patch`. If
   the checksum differs or the patch does not apply, stop and report; do not merge it by hand. Do not commit yet.

3. **The tracking issue (R7).** File it with
   `gh issue create --repo PeterPontbriand/investment-analysis-engine --title "Remove all of a user's data through the API and the command line" --body-file <file>`,
   with the body below written to a file under `.tmp/`. Then replace both occurrences of `ISSUE_NUMBER` in the R7 row
   of A.25 in `API_CONTRACT_AND_SLICE_PLAN.md` with the new issue's number, so the link reads
   `[Engine issue N](https://github.com/PeterPontbriand/investment-analysis-engine/issues/N)`. Check that
   `ISSUE_NUMBER` appears in no file outside this spec. If the machine's permission check refuses `gh issue create`,
   stop and report; the project owner approved filing it with the decision list.

   Issue body:

   ```markdown
   The engine has no operation that removes all of a user's data. The desktop application's first preview offers no such action either: uninstalling keeps the data, and reinstalling finds it again. Desktop issue PeterPontbriand/investment-analysis-desktop#59 tracks the desktop side.

   The data belongs to the engine. The desktop application never deletes a database itself, and must not assume the data is a file it can find, because the engine may run on another computer. So the action needs an engine operation first, through the API and a matching `ian` command, with a confirmation that states what is deleted and that it cannot be undone (as the workspace switch's confirmation does, W4).

   Decision R7 in API plan record A.25 places this issue. It is not scheduled yet.
   ```

4. **Check and commit.** Run the documentation-only checks of `AGENTS.md` (`check_doc_links.py`,
   `check_sequence_tables.py`, `check_package_dependencies.py`, both Ruff checks). `git --no-pager diff --stat` lists
   only the four document files. Commit as `docs(api): plan engine releases for the desktop (A.25)`.

5. **Push and report.** `git push -u origin docs/engine-releases-for-desktop`, then report (see Report) and wait for the
   spec author's review. After a clean review, and when the project owner has typed the go-ahead for the pull request
   in the thread, open it with
   `gh pr create --base main --head docs/engine-releases-for-desktop --title "..." --body-file <file>` and the PR text
   below, with the issue number from step 3 filled in where it says so. If the machine's permission check refuses it,
   report that and wait. Then watch CI and send the spec author the failing lines of any failed job.

## Norms and safeguards

- The escalation table in `AGENTS.md` §11 is authoritative. A patch that does not apply, a checksum that differs, a
  branch that already exists or a file outside the allowed files is an escalation, not something to fix by hand.
- Documentation only: no dependency, code, workflow, version or test change.
- No AI or tool attribution in commits, the branch, the issue or the pull request.
- Do not edit the records' wording. If something in them looks wrong, report it.

## Acceptance checks

1. The spec is the branch's first commit, alone.
2. The documentation-only checks of `AGENTS.md` pass.
3. `git --no-pager diff --stat origin/main...HEAD` lists only the five allowed files.
4. `git grep -n ISSUE_NUMBER -- ':!docs/project/milestones/v0.2/api/specs/engine-releases.md'` finds nothing, and R7
   links the issue filed in step 3.
5. The API plan's §2 table ends with API.20 (Next), API.21, API.25 and API.26 (Planned), and §3 has sections API.25
   and API.26 after API.24.
6. Appendix A ends with record A.25, R1 to R9.

## Report

The branch and its base commit, both commit hashes, the diff stat, each documentation check's result, the issue number
and link, the result of each acceptance check, any escalation with the `AGENTS.md` §11 table row that triggered it, and
a "Pilot measures" line with the counts the spec workflow asks for.

## PR text

**Title**

`docs(api): plan engine releases for the desktop (A.25)`

**Description** (replace `N` with the issue number from step 3 before opening)

```markdown
## Summary

Records how the desktop application gets an engine it can install, and how users' data stays safe across engine updates (record A.25, decisions R1 to R9, approved 2026-11-28 with the desktop's GUI.5 fix-up):

- Releases are a wheel on a GitHub Release, with a hashed dependency list from `uv.lock` and checksums (R1, R2). Desktop previews pin pre-releases `0.2.0a1` onward; `v0.2.0` closes v0.2 (R3).
- The `/v1` additions-only rule starts at the first release that is not a pre-release (R4, amending U2). `docs/user/API.md` and `docs/user/USAGE.md` say so.
- Release notes state whether runs saved under the previous release still open in detail; from `v0.2.0` they must (R5).
- New unit API.25: database status, backup, upgrade and restore through the API and the command line, and `ian serve` starts when the database needs an upgrade (R6).
- New unit API.26: release production on a version tag (R8).
- Engine order: API.25 and API.26 after API.21, before CAN.2 (R9).

Removing all of a user's data is tracked in #N (R7).

## Scope

Documentation only: the API plan, the v0.2 plan's engine order, and one sentence each in `docs/user/API.md` and `docs/user/USAGE.md`.
```

## Change log

None.
