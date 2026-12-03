# Spec API.25: database care through the API

- **Owning plan:** [API plan](../API_CONTRACT_AND_SLICE_PLAN.md), sequence row `API.25`, section "API.25" in §3 and
  decision record [A.33](../API_CONTRACT_AND_SLICE_PLAN.md#a33-database-care-through-the-api-2026-12-03) (DC1 to DC20,
  recorded as part of this unit).
- **Branches:** `feat/database-care-api` (25a, from `main` at `f15f8a0`) and `feat/erase-all-data-api` (25b, from 25a once
  25a has merged).
- **Decisions approved:** 2026-12-03, by the project owner, without amendment.
- **Lane:** normal. Written by the implementer on the spec author's instruction; the unit was implemented in the cloud.

## Goal

A user of the desktop application can see that their data needs its one-time upgrade, make and restore backups, upgrade
with a backup made first and, in 25b, delete all their data, without a terminal, a file path or stopping the engine.
After merge `ian serve` starts over a database that needs its upgrade, and the command line has the same operations.

## Decisions

DC1 to DC20 as in [A.33](../API_CONTRACT_AND_SLICE_PLAN.md#a33-database-care-through-the-api-2026-12-03). This spec makes
none of its own. How each is carried out:

- **DC3:** `cli_serve.serve` treats a `database_upgrade_required` readiness error as a warning in the log and goes on;
  every other readiness error still stops the launch. `database_upgrade_required` answers 503 (`api/responses.py`).
- **DC4, DC12:** seven routes in `api/routes.py` (`/v1/database`, `/v1/database/backups`, the backup delete, `upgrade`,
  `restore`, `erase`); the new codes `backup_not_found` (404), `backup_incompatible` (409), `database_backup_failed`
  (500) and `operation_in_progress` (409). `GET /v1/info` is unchanged.
- **DC5, DC6, DC7, DC8:** `data/repositories/backups.py` makes the backup with SQLite's online backup into a `.partial`
  file, runs `PRAGMA integrity_check` on the copy, moves it into `backups/<database file stem>/<id>.sqlite3` and writes
  `<id>.json` (`created_at`, `kind`, `engine_version`, `revision`). Ids are `bk-YYYYMMDDTHHMMSSZ` with `-2`, `-3` on a
  repeat. The engine's own kinds keep the newest five. Only the user's database is backed up.
- **DC9:** `application/database_care.upgrade` backs up (kind `before_upgrade`) only for a database that needs its
  upgrade and then calls the existing `upgrade_database`. `ian db upgrade` uses it and adds `--no-backup`.
- **DC10, DC11:** restore copies the backup beside the database, inspects the copy with the readiness inspection (it must
  be `ready` or `upgrade_required`), makes the `before_restore` backup, and moves the copy over the database while
  holding the readiness lock after removing the old `-wal` and `-shm`. The API handlers for upgrade, restore and erase run
  under the same gate as a workspace switch and refuse while a refresh runs. The sample workspace's copy is discarded
  after a restore.
- **DC13:** (25b) `POST /v1/database/erase` and `ian db erase` delete the database, the sample workspace's files and every
  backup (`data/repositories/backups.erase_all`), take the readiness lock, leave the settings folder alone, and are refused
  while a refresh runs. 25b is a pull request of its own so that the destructive operation is reviewed alone; it is
  written on top of 25a.
- **DC15:** `ian db backup`, `backups`, `restore`, `backup-delete`, `erase`.
- **DC17:** the `database_upgrade_required` message says a backup is made first.
- **DC18:** no dependency, no migration.

## Out of scope

- The desktop unit that uses these operations (GUI.5d) and IAD #59, the registry (#339), the contributor-experience
  issues, #337, and a live check on the project owner's real database, which belongs to the desktop's Try it step.
- Pushing a tag, opening a pull request, the next pre-release.

## Allowed files

- under `investment_analysis_engine/`: `data/repositories/backups.py`, `data/repositories/database_errors.py`,
  `application/database_care.py`, `workspace_documents/database_care.py`, `workspace_documents/json_documents.py`,
  `core/failure_codes.py`, `api/routes.py`, `api/handlers.py`, `api/request_bodies.py`, `api/responses.py`,
  `api/term_references.py`, `cli_database.py`, `cli_serve.py`, `cli_support.py`
- generated: `schemas/openapi.json`, `schemas/backup.schema.json`, `schemas/backup-list.schema.json`,
  `schemas/database-status.schema.json`, the JSON Schemas the failure-code change touches,
  `investment_analysis_engine/help/help_bundle.en.json`
- docs: this spec, the API plan, `docs/user/API.md`, `DATABASE.md`, `INSTALLATION.md`, `GLOSSARY.md`
- tests: `tests/_older_database.py`, `tests/data/repositories/test_backups.py`, `tests/application/test_database_care.py`,
  `tests/api/test_database_care.py`, `tests/test_cli_database_care.py`, and the existing serve, failure-code, CLI help and
  specimen tests the changes touch

## Steps

1. Branch and this spec; the plan's row, section and record A.33.
2. Storage: `data/repositories/backups.py`; the failure codes.
3. Application, documents, API routes and handlers, CLI, the launch change.
4. Documents: API.md, DATABASE.md, INSTALLATION.md, GLOSSARY.md; regenerate `openapi.json`, the schemas and the help bundle.
5. Tests alongside each step. Check: the slice check.
6. Push the branch.

## Norms and safeguards

The escalation table in [`AGENTS.md` §11](../../../../../../AGENTS.md#escalation-in-a-spec-driven-unit) applies. No new
dependency; no attribution of any kind in commits or the PR text; commits are authored with the project owner's identity;
no pull request is opened by the implementer.

## Acceptance checks

- `uv run pytest tests/data/repositories/test_backups.py tests/application/test_database_care.py tests/api/test_database_care.py tests/test_cli_database_care.py tests/test_cli_serve.py`
  passes.
- With `IAN_*` folders under `.tmp/`, a database at an older revision makes `ian serve` start and answer
  `GET /v1/database` with `upgrade_required`; `POST /v1/database/upgrade` then answers `upgraded` with a
  `before_upgrade` backup and the next `GET /v1/watchlists` answers 200.
- `git --no-pager diff --stat origin/main...HEAD` lists only allowed files.

## Report

The commit hash, the diff stat, the last slice-check result, each acceptance check and every escalation.

## Handoff

The desktop unit (GUI.5d) calls `GET /v1/database` after `GET /v1/info`, asks the user before the upgrade, the restore and
the erase, and pins the pre-release that carries this unit.
