# Spec API.28: a sample prepared once and shipped in the engine

- **Owning plan:** [API plan](../API_CONTRACT_AND_SLICE_PLAN.md), sequence row `API.28`, section "API.28" in §3 and
  decision record [A.32](../API_CONTRACT_AND_SLICE_PLAN.md#a32-a-sample-prepared-once-and-shipped-in-the-engine-2026-12-03)
  (PS1 to PS12, recorded as part of this unit).
- **Branch:** `feat/prebuilt-sample`, from `main` at `bbbcfcb` (`fix(sample): give the Graham growth entry its required
  inputs and release 0.2.0a3 (#346)`).
- **Decisions approved:** 2026-12-03, by the project owner, with the revisions recorded in A.32. PS10's audit of the
  provider data the file stores is the project owner's call before the sample file is committed.
- **Lane:** normal. Written by the implementer on the spec author's instruction; the unit was implemented in the cloud.

## Goal

A user opens the sample workspace with no network, no SEC identity and no build, because the engine ships the sample as a
file prepared once by a maintainer. After merge, the engine has no sample build endpoint or command, a maintainer
refreshes the file with `python -m scripts.build_sample`, CI and the release workflow keep it honest, and pre-release
`0.2.0a4` can be tagged by the project owner.

## Decisions

PS1 to PS12 as in [A.32](../API_CONTRACT_AND_SLICE_PLAN.md#a32-a-sample-prepared-once-and-shipped-in-the-engine-2026-12-03).
This spec makes none of its own. How each is carried out:

- **PS1, PS5:** `POST`, `GET`, `DELETE /v1/sample`, `ian sample build` and `ian sample remove`, the build job and the codes
  `sample_build_running`, `sample_active` and `sample_build_failed` are removed. `sample_not_built` becomes
  `sample_unavailable`. The workspace document is `schema_version` 2 with `sample: {available, definition_version,
  built_on}`. API.md records the incompatible change.
- **PS2, PS11:** the file is committed. CI fails on a changed definition version or on a file the engine cannot read
  (`tests/test_bundled_sample.py`). `scripts/check_sample.py` fails on a missing, damaged or oversize file, a wrong
  definition version, and (with `--max-age-days`) an old one; the release workflow runs it with 180 days and
  `.github/workflows/sample-age.yaml` runs it monthly with 120. `scripts/release_assets.py install-check` opens and leaves
  the sample with the installed engine on all three runners. The wheel check is the `package-data` entries.
- **PS3, PS4:** `investment_analysis_engine/sample_data/sample.sqlite3`, `sample.json` and `NOTICE`. Opening copies the
  bundled file (read as immutable) to `<name>.sample-working.sqlite3` and upgrades it; the pristine file beside the user's
  database, `commit_build`, `remove_pristine` and the build staging go.
- **PS6:** nothing in the sample path reads the identity; the identity screens are the desktop's. **IAN #344** is fixed
  here: the names the settings folder's `.env` supplies are recorded before it is loaded
  (`config.names_supplied_by_dotenv`), and the identity source is `settings_file` when only the file supplied it.
- **PS7, PS8:** `scripts/build_sample.py` runs every entry, prints one line each, writes nothing unless all completed,
  and replaces both files whole.
- **PS9, PS10:** definition version 3: MSFT FCF Growth as of 2025-06-30, KO Graham Number, JNJ Graham Growth (5.3%
  growth, 3.6% AAA yield), CVX Piotroski; the saved analysis is MSFT Piotroski. No Momentum entry. The script prints the
  audit and empties the cache and telemetry tables before writing.
- **PS12:** version `0.2.0a4`, `docs/releases/0.2.0a4.md`.

## Out of scope

- Running the script and committing the sample file: they need the network and the project owner's SEC identity, so they
  run on the project owner's computer after this branch is pushed, and PS10 is decided from the audit first.
- The desktop unit (IAD #77 and the pin of `0.2.0a4`), the XOM SEC-mapping bug (its own issue), IAN #339, #316, and the
  "log which analysis failed" issue, which is not filed.
- Pushing a tag or opening a pull request.

## Allowed files

- `investment_analysis_engine/data/repositories/workspaces.py`, `application/workspaces.py`,
  `application/sample_documents.py`, `application/sample_definition.py`, `application/sec_identity.py`,
  `cli.py`, `cli_sample_workspace.py`, `config/__init__.py`, `core/failure_codes.py`, `api/app.py`, `api/handlers.py`,
  `api/responses.py`, `api/routes.py`, `api/term_references.py`, `workspace_documents/json_documents.py`,
  `workspace_documents/sample_workspace.py` (all under `investment_analysis_engine/`)
- removed: `application/sample.py` (its build moves to `scripts/build_sample.py`), `application/sample_builds.py`,
  `schemas/sample.schema.json`
- new: `investment_analysis_engine/sample_data/NOTICE`, `sample.json`, `sample.sqlite3` (the last two from the script),
  `scripts/build_sample.py`, `scripts/check_sample.py`, `.github/workflows/sample-age.yaml`
- `scripts/release_assets.py` (the sample step of `install-check`), `.github/workflows/release.yaml` (the age step)
- `pyproject.toml` (the `version` line and three `package-data` entries), `uv.lock` (the engine's `version` line),
  `.gitignore` and `.gitattributes` (the bundled file), `AGENTS.md` (§3's scoped exception)
- generated: `schemas/openapi.json`, the JSON Schemas the failure-code change touches,
  `investment_analysis_engine/help/help_bundle.en.json`
- docs: this spec, the API plan, `docs/releases/0.2.0a4.md`, `docs/user/API.md`, `WORKSPACE.md`, `DATABASE.md`,
  `GLOSSARY.md`, `CONTRIBUTING.md`
- tests: `tests/_sample_bundle.py`, `tests/conftest.py` (the fixture), `tests/test_bundled_sample.py`,
  `tests/scripts/test_build_sample.py`, `tests/scripts/test_check_sample.py`, and the existing sample, workspace, API,
  failure-code, SEC identity and settings tests they replace or extend; `tests/test_strategy_import_layering.py` (the
  removed `application.sample` entry), `tests/expected_output/cli_help/application.txt` (the removed `sample` group) and
  `tests/specimen/specimen-test.schema.json` (regenerated: it holds the failure-code list)

## Steps

1. Branch and this spec; the plan's row, section and record A.32 (verbatim PS1 to PS12).
2. Storage: the bundled-sample functions in `data/repositories/workspaces.py`; `make_working_copy` from the bundle.
3. Application, documents, CLI, API: drop the build, the removal and their codes; `workspace_status`; document v2;
   regenerate `openapi.json`, the schemas and the help bundle.
4. Definition version 3; the script and the check; the workflows; `package-data`; the release install check.
5. IAN #344.
6. Documents, release notes, version bump. Tests alongside each step. Check: the slice check.
7. Push the branch; the project owner runs the script, decides PS10 from the audit and commits the two files.

## Norms and safeguards

The escalation table in [`AGENTS.md` §11](../../../../../../AGENTS.md#escalation-in-a-spec-driven-unit) applies. No new
dependency; no attribution of any kind in commits or the PR text; commits are authored with the project owner's identity;
no pull request is opened by the implementer. The real-bundle tests (`tests/test_bundled_sample.py`) fail until the file is
committed, which is intended: they keep an unprepared sample from merging.

## Acceptance checks

- `uv run pytest tests/test_bundled_sample.py tests/scripts/test_check_sample.py tests/scripts/test_build_sample.py`
  passes once the file is committed.
- `uv run python -m scripts.check_sample --max-age-days 180` prints "intact and current".
- `ian workspace use sample --yes --json` then `ian workspace use mine --yes --json`, with `IAN_*` folders under `.tmp/`,
  show `active` `sample` then `user`, with no network.
- `git --no-pager diff --stat origin/main...HEAD` lists only allowed files.

## Report

The commit hash, the diff stat, the last slice-check result, each acceptance check and every escalation.

## Handoff

The desktop unit closes IAD #77, removes its build screens (D464 to D472) and pins `0.2.0a4` with real checksums after
the release exists. The engine issue for XOM's SEC mapping stays separate and unfiled.

## PR text

Title: `feat(sample): ship a prebuilt sample in the engine and release 0.2.0a4 (API.28)`

```markdown
## Summary

The sample workspace is no longer built on a user's computer from live data providers. A maintainer prepares it once with `python -m scripts.build_sample`, it is committed as `investment_analysis_engine/sample_data/sample.sqlite3`, and it ships unchanged inside the engine, so opening it needs no network, no SEC identity and no build. Decisions PS1 to PS12 are recorded as A.32 in the API plan; the spec is `specs/api-28.md`.

## User-visible changes

- Removed: `POST`, `GET` and `DELETE /v1/sample`, `ian sample build` and `ian sample remove`, and the failure codes `sample_build_running`, `sample_active` and `sample_build_failed`. `sample_not_built` is now `sample_unavailable`. This is an incompatible change within `/v1`, recorded in `docs/user/API.md` and the release notes.
- `GET /v1/workspace` and `ian workspace show --json` are at `schema_version` 2: `sample` is `{available, definition_version, built_on}`.
- The sample has four entries (Microsoft FCF Growth as of 2025-06-30, Coca-Cola Graham Number, Johnson & Johnson Graham Growth, Chevron Piotroski) and one saved Microsoft Piotroski analysis, and no Momentum entry. The sample definition is at version 3.
- The identity source is `settings_file` when only the settings folder's `.env` supplied `SEC_USER_AGENT` (engine issue 344).
- Pre-release `0.2.0a4` with `docs/releases/0.2.0a4.md`. No stored document version or migration changes.

## Keeping the sample honest

- CI (offline): the committed file must match its description, be prepared from the current definition version, stay under its size limit, migrate to the current schema and hold exactly the definition's entries, all completed, with every run readable.
- The release workflow fails when the sample is more than 180 days old, and `sample-age.yaml` fails monthly at 120 days. `install-check` opens and leaves the sample with the installed engine on Windows, macOS and Linux.

## Verification

The slice check and CI. The sample file was prepared with the script on the project owner's computer, whose audit of the stored data sources was reviewed before the file was committed.

Closes #344
```
