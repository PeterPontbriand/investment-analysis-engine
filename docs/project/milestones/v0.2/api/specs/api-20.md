# Spec API.20: sample workspace

- **Owning plan:** [API plan](../API_CONTRACT_AND_SLICE_PLAN.md), sequence row `API.20`, section "API.20" in §3 and
  decision record [A.30](../API_CONTRACT_AND_SLICE_PLAN.md#a30-sample-workspace-entries-storage-and-endpoints-2026-12-01).
- **Branch:** `feat/sample-workspace`, from `main` at `ba171cc` (`ci(release): produce engine releases from a version tag
  (API.26) (#334)`).
- **Decisions approved:** 2026-12-01, by the project owner (SW1 to SW14; SW4 and SW9 as proposed, SW11 as amended).
  They sit under [A.18](../API_CONTRACT_AND_SLICE_PLAN.md#a18-sample-workspace-and-the-sec-identity-through-the-api-2026-11-22),
  W1 to W12. Step 1 records the list as A.30.
- **Lane:** normal.
- **Tracking issue:** [#296](https://github.com/PeterPontbriand/investment-analysis-engine/issues/296) (the pull
  request says "Refs #296"; API.21 closes it).

## Goal

A new user can build, open, leave and remove a ready-made sample workspace of well-known US companies through the
command line and the local HTTP API, without touching the user's own workspace, so that the desktop can show something
real on first use.

## Decisions

All of SW1 to SW14 in [A.30](../API_CONTRACT_AND_SLICE_PLAN.md#a30-sample-workspace-entries-storage-and-endpoints-2026-12-01).
The points where the implementation makes them concrete, all inside the approved text:

- **Entries (SW2).** One typed constant with an integer definition version (1): a watchlist "Sample: well-known US
  companies" with six entries, one refresh of it and one saved AAPL momentum run. Runs have no names, so the saved run
  is not "named"; only the watchlist carries the name.
- **Storage (SW3, SW4).** Two files beside the user's database (pristine, working copy), copied with SQLite online
  backup. Table `workspace_state` (one row, `active` in `user` or `sample`) from migration `0008_workspace_state`. The
  pristine file keeps its definition version in `PRAGMA user_version`. All of it lives in `data/repositories/`.
- **Upgrades (SW9).** Each fresh working copy is brought to the current schema when it is made; the pristine file stays
  as built. A stored definition version below the current one is the state `outdated`.
- **Build (SW5).** One background job on a thread, building into a temporary database with its own settings, committed
  by rename only on success; any failure discards it and reports `sample_build_failed`. A build and a refresh exclude
  each other within one server. No cancel.
- **Active workspace.** Read per operation from the user's database (a missing file, table or an unreadable file means
  the user's workspace), so a switch by one process shows in the next operation of another.
- **API and header (SW6, SW11).** `GET` and `POST /v1/workspace`, `GET`, `POST` and `DELETE /v1/sample`; the info
  document is at schema version 4 with a `workspace` field; `IAN-Workspace: user|sample` on every response, errors
  included.
- **Failure codes (SW7).** `sample_not_built`, `sample_build_running`, `sample_active`, `sample_build_failed` and
  `workspace_switch_refused`, all 409, all explained by one glossary term.
- **CLI (SW10, SW11).** `ian workspace show|use`, `ian sample build|remove`; `--yes` is required without a terminal;
  a one-line standard-error notice on every other command while the sample is active; `--json` output is unchanged.

## Out of scope

- The SEC identity through the API (API.21, which closes #296) and database care (API.25).
- A cancel for a build; a build as a side effect of opening; rebuilding on upgrade (SW8, SW9).
- A cross-process refusal of a switch while another process refreshes; the refusal covers this server's own jobs.
- Running a real build against live providers in CI: it is checked on a real engine with Try it (#296, desktop #36).
- Hiding the working-copy path inside a storage error raised while the sample is active (the existing database error
  path); the sample's own operations never name a path.
- Any dependency, `pyproject.toml` or `uv.lock` change (SW13).

## Allowed files

- New: `investment_analysis_engine/data/repositories/workspaces.py`;
  `investment_analysis_engine/data/repositories/migration_scripts/versions/0008_workspace_state.py`;
  `investment_analysis_engine/application/sample_definition.py`, `sample.py`, `sample_builds.py`,
  `sample_documents.py`, `workspaces.py`; `investment_analysis_engine/workspace_documents/sample_workspace.py`;
  `investment_analysis_engine/api/workspace_header.py`; `investment_analysis_engine/cli_sample_workspace.py`;
  `schemas/workspace.schema.json`, `schemas/sample.schema.json`; `tests/data/repositories/test_workspaces.py`,
  `tests/application/test_sample_workspace.py`, `tests/api/test_sample_workspace.py`,
  `tests/test_cli_sample_workspace.py`; this spec.
- Changed: `data/repositories/schema.py` (the table); `core/failure_codes.py` (five codes);
  `api/app.py`, `api/handlers.py`, `api/routes.py`, `api/responses.py`, `api/request_bodies.py`, `api/documents.py`,
  `api/term_references.py`; `application/database.py`, `analysis.py`, `providers.py`, `refresh_jobs.py`; `cli.py`;
  `workspace_documents/json_documents.py`; `scripts/generate_openapi.py`.
- Regenerated: `schemas/*.json`, `investment_analysis_engine/help/help_bundle.en.json`,
  `tests/specimen/specimen-test.schema.json`, `tests/expected_output/cli_help/application.txt` and
  `tests/expected_output/workspace_commands/db-*.txt` (the new revision).
- Tests updated for the new revision, fields and codes: `tests/test_cli_database.py`, `tests/test_strategy_import_layering.py`
  (the application sample module imports the composition root), `tests/_failure_code_table.py`,
  `tests/data/repositories/test_{migrations,readiness,schema}.py`, `tests/api/test_{errors,endpoints,routes_and_description}.py`,
  `tests/application/test_analysis.py`.
- Docs: `docs/user/API.md`, `WORKSPACE.md`, `DATABASE.md`, `GLOSSARY.md` (four entries) and the API plan (A.30, the
  API.20 section, the sequence rows).

## Steps

1. Record A.30 and update the API.20 section and the sequence rows (API.20 Complete 2026-12-01, API.21 Next). Check:
   documentation checks.
2. Add the table, migration and `workspaces.py`; tests. Check: slice check.
3. Add the sample definition, build, job and switch operations; tests with fake providers under the network guard.
4. Add the API routes, documents, header and failure codes; regenerate the schemas and `openapi.json`; tests.
5. Add the CLI commands and notice; regenerate the help bundle and the stored outputs; tests.
6. Update the user documents and the glossary. Check: documentation checks.
7. Run the slice check, commit with the title from PR text, push the branch and report.

## Norms and safeguards

Escalation follows [AGENTS.md §11](../../../../../../AGENTS.md#11-user-approval-gates). A stored format changes only by
migration `0008`; no dependency is added; no AI or tool attribution appears in commits or the pull request. Investor
text says neither "the engine" nor "the provider" and names no data source. A new persisted shape carries a version
field.

## Acceptance checks

- `bash scripts/run-quality-gates.sh --slice` passes; the pull request's CI is green.
- Tests prove: the pristine sample unchanged by edits, a fresh copy at each open, leaving discards changes and leaves
  the user's database byte-for-byte unchanged, a switch refused during a job, the header on every response including
  errors, the notice, and a failed build leaving nothing.
- With `IAN_*` folders under `.tmp/`: `ian workspace show` reports the user's workspace and `ian workspace use sample
  --yes` is refused with `sample_not_built`.
- `git --no-pager diff --stat origin/main...HEAD` lists only allowed files.

## Report

Commit hash, diff stat, the last slice-check result, each acceptance check and any escalation with its table row.

## Handoff

Next is API.21 (the SEC identity through the API), which closes #296. A real build against live providers is
checked with Try it on a real engine after merge; a later pre-release carries this unit.

## PR text

Title: `feat(api): sample workspace to build, open and leave through the CLI and API (API.20)`. The description opens
with the attribution lines the project session sets, summarizes the behavior, lists the user-visible changes (five
failure codes, info document schema version 4, the `IAN-Workspace` header, migration 0008, the `workspace` and `sample`
schemas) and the known limitations above, and says "Refs #296".

## Change log

- 2026-12-01: written with the implementation; corrects the decision list's "saved analysis named ..." (runs have no
  names) and records how SW9 is carried out.
