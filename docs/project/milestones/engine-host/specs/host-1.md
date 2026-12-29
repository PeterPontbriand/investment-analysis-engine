# Spec HOST.1: A headless host and automatic backup checks

- **Owning plan:** [Engine host plan, HOST.1](../ENGINE_HOST_CONTRACT_AND_SLICE_PLAN.md#host1--a-headless-host-and-automatic-backup-checks).
- **Branch:** `feat/host-1-headless-host`, from the tip of `docs/plan-engine-host` (the plan record) until that branch merges; then rebase the unit's commits onto the new `main`.
- **Decisions approved:** 2026-12-29 (PI1 to PI44, [Appendix A](../ENGINE_HOST_CONTRACT_AND_SLICE_PLAN.md#appendix-a-decisions-pi1-to-pi44)).
- **Lane:** normal.

## Goal

A Linux computer that nobody logs into can run the Engine service, and any Engine service checks its own backups on its
own, without blocking a user, and reports a failed check in its status.

## Decisions

- **PI32.** The Engine host needs a disk that survives frequent writes, a clean shutdown and a supported system. The documentation says so, with a Raspberry Pi 4 in a case with a power button as one example.
- **PI33, points 1, 3, 4 and 5, for the Engine's own backups.** A background thread checks each backup that is due, with the inspection code behind `ian db status` and SQLite's integrity check, with typed settings. A failed check never interrupts a user. The fetch of a remote host's backups is HOST.3.
- **PI34, the Engine's part.** The engine status gains a `backup_checks` field. The sidebar marker is HOST.7.
- **PI35.** A check starts after a fixed delay, handles one backup at a time and never stops the service on its own failure.

## Out of scope

- Fetching, copying or checking backups from another computer (HOST.3), the group, pairing and any listening beyond `127.0.0.1` (HOST.2).
- A check of the live database. `ian db status` already inspects it.
- Any app change, banner or marker (HOST.7).
- Changing how backups are made, named or pruned. A backup file, its description file and the pruning rule stay as they are.
- Running `loginctl enable-linger` without the user asking. Linux lingering is an explicit option.
- A new dependency, or a change to `pyproject.toml` or `uv.lock`.

## Allowed files

- `investment_analysis_engine/data/repositories/backups.py`: one new public function, `backup_folder`, only.
- `investment_analysis_engine/data/repositories/backup_checks.py` (new): the check of one backup file and the stored results. SQLite code stays here (`scripts/check_database_boundary.py`).
- `investment_analysis_engine/application/backup_checks.py` (new): the background checker.
- `investment_analysis_engine/application/login_start.py`: the Linux lingering helper only.
- `investment_analysis_engine/cli_service.py`: the `--start-without-login` option of the command that enables the start at login, and its status line.
- `scripts/install_engine.py`: the same option, passed to `ian service enable`. `scripts/install.sh` already passes its arguments through and does not change.
- `investment_analysis_engine/config/__init__.py`: the three settings below only.
- `investment_analysis_engine/api/app.py`, `investment_analysis_engine/cli_serve.py`: create, start and stop the checker beside the scheduler only.
- `investment_analysis_engine/api/service_documents.py`, `investment_analysis_engine/api/handlers.py` (the status operations and `operations()` only), `investment_analysis_engine/workspace_documents/service.py`: the `backup_checks` field, its document types and how the status operations receive it.
- `schemas/engine-status.schema.json`, `schemas/service-status.schema.json`, `schemas/diagnostic-report.schema.json`, `schemas/openapi.json`, and any other file under `schemas/` that the repository's own generator rewrites for this change (the generator is named in the repository's documentation and tests; use it, never edit generated files by hand). `schemas/openapi.baseline.json` stays unchanged.
- `docs/user/API.md` (the status document and its new field), `docs/user/INSTALLATION.md` (the option, and a new section "A computer that stays on" with the needs of an Engine host), `docs/user/DATABASE.md` (the automatic check, in "Back up and restore"), `docs/user/YOUR_DATA_AND_BACKUPS.md` (one short paragraph), `docs/user/HARDWARE.md` (a short section "An always-on computer", pointing to INSTALLATION.md).
- `investment_analysis_engine/help/help_bundle.en.json`, regenerated with `uv run python -m scripts.generate_help`, never edited by hand.
- `tests/` files that test the files above, and new test files named after the new modules (including `tests/scripts/test_install_engine.py`, `tests/test_cli_service.py`, `tests/test_cli_service_uninstall.py` and `tests/application/test_login_start.py`).
- `docs/project/milestones/engine-host/ENGINE_HOST_CONTRACT_AND_SLICE_PLAN.md`: this unit's row in the sequence table and its section's Detail line only.

A change to any other file is an escalation.

## Steps

1. **Settings.** In `config/__init__.py`, add three typed settings with defaults, each documented where the other settings are: `backup_check_enabled` (default true), `backup_check_interval_days` (default 7, at least 1) and `backup_checks_per_run` (default 3, at least 1). Read as `IAN_BACKUP_CHECK_ENABLED`, `IAN_BACKUP_CHECK_INTERVAL_DAYS` and `IAN_BACKUP_CHECKS_PER_RUN`. Add settings tests. Check: slice check.
2. **The check of one backup.** In `data/repositories/backup_checks.py`, add `check_backup(settings, backup_id) -> BackupCheckResult` and the stored results. The check opens the backup file read-only, runs `PRAGMA integrity_check`, and runs `inspect_database` on it. It passes when the integrity result is `ok` and the state is `ready` or `upgrade_required` (a backup made before an upgrade is older, not damaged). It fails with one closed reason: `integrity_failed`, `unreadable` (the file does not open or is missing) or `schema_incompatible` (state `incompatible`, `fresh` or `missing`; a backup made by a newer engine and a backup with a damaged structure are not told apart, as `restore_backup` does not tell them apart). It changes no byte of the backup and creates no file beside it; a test shows the folder listing and the file hash before and after. Results are stored in `check-results.json` in the backups subfolder of the database, written by an atomic replace, one entry for each backup id with the check time (UTC) and the result. A test shows that `list_backups` ignores this file, and that the result of a deleted backup is no longer read. A damaged or unreadable results file counts as no results and is replaced at the next write. Check: slice check.
3. **The checker.** In `application/backup_checks.py`, add `BackupChecker`, built like `Scheduler`: constructor takes the context, a clock and a delay; `start()` runs a daemon thread; `stop()` ends it. After a fixed start delay of 60 seconds it checks, newest first, at most `backup_checks_per_run` backups of the user's own database that are due: never checked, or last checked more than `backup_check_interval_days` ago. It pauses 1 second between two backups, then looks again after one hour while the service runs. It does nothing when `backup_check_enabled` is false. Any exception inside it is logged without secrets and never ends the thread or the service. It reads no settings itself: composition passes them in. `report()` returns the data for step 5. Test with a fake clock and a temporary data folder: due and not due, the per-run limit, a damaged backup recorded as failed, a disabled setting, and an exception that does not stop the thread. Check: slice check.
4. **Wiring.** In `api/app.py` and `cli_serve.py`, create the checker only where the scheduler is created (the service, not `ian serve`), start it after the scheduler and stop it first. Check: slice check.
5. **The status field.** `EngineStatusDocument` gains `backup_checks`: `newest_backup_at` (UTC, or null), `last_success_at` (the most recent passed check, or null), `failed` (a list, newest first, of `backup_id`, `checked_at` and `reason`, only for backups that still exist and whose latest check failed) and `enabled`. A status without a checker (`ian serve`) shows `enabled` false and no checks. The change is additive. Update the schema files with the repository's generator, `docs/user/API.md` and the API tests. Check: slice check, and `scripts/check_api_additive.py` reports no breaking change.
6. **Start without a login.** In `login_start.py`, add a Linux-only helper that runs `loginctl enable-linger <user>` through the same injectable command runner as `systemctl`, and reports whether lingering is on (`loginctl show-user <user> --property=Linger`). In `cli_service.py`, add `--start-without-login` to the command that enables the start at login: on Linux it enables lingering after the unit is enabled and, when `loginctl` fails or is missing, prints the exact command for the user to run with administrator rights and exits with the usual failure for a login start that is unavailable; on Windows and macOS it is refused with a clear message. The status line on Linux says "It also starts when no one is logged in." when lingering is on. Uninstall keeps the lingering as it finds it, and says so in one sentence. `install.sh` and `install_engine.py` accept the option and pass it on. Test with the fake runner only; no test runs `loginctl`. Check: slice check.
7. **Documentation.** Write the sections named in Allowed files. State plainly: the Engine host needs storage that survives frequent writes (an SSD, not a bare SD card), a way to shut down cleanly, and a supported system; the Engine has not been tested by its automated checks on ARM Linux, and a 64-bit Debian on a Raspberry Pi 4 is the first host in use. Use the writing style in `AGENTS.md` section 2 and the interface-text rule for any text that the Engine prints. Check: documentation checks (`python scripts/check_doc_links.py`, `python scripts/check_sequence_tables.py`, `python scripts/check_package_dependencies.py`, both Ruff checks).
8. **Plan row.** Set this unit's row in the plan's sequence table to `Complete` with the completion date, and set HOST.2 to `Next`. Check: documentation checks.
9. **Finish.** Run the fast check (`bash "$(git rev-parse --show-toplevel)/scripts/run-quality-gates.sh" --fast`). Commit each step as the work goes, with the identity in the norms below. Push the branch and report.

## Norms and safeguards

- Escalation table: [`AGENTS.md` section 11](../../../../../AGENTS.md#escalation-in-a-spec-driven-unit).
- No new dependency, no change to `pyproject.toml` or `uv.lock`.
- No `print()`, no bare `except`, no secrets in logs. The settings defaults are typed and documented, not constants in a body.
- A change to the local HTTP API follows the [local HTTP API rules](../../../ARCHITECTURE.md#local-http-api-rules): additive only. If the generator or `check_api_additive.py` reports a breaking change, stop and escalate.
- Before the first commit run `git config user.name "Peter Pontbriand"` and `git config user.email "105376314+PeterPontbriand@users.noreply.github.com"`. No attribution of any kind in commits or the pull request, and write "project owner", not a person's name. Before pushing, `git log --format='%an <%ae>' origin/main..HEAD` shows only that address.
- Tests make no real network call, close every file and thread, and do not run `loginctl` or `systemctl`.
- Issue #116 evidence: stop and keep the output, as `AGENTS.md` section 10 says.

## Acceptance checks

- `git --no-pager diff --stat origin/main...HEAD` lists only allowed files.
- The fast check passes. `python scripts/check_api_additive.py` passes.
- With `IAN_CONFIG_DIR`, `IAN_DATA_DIR` and `IAN_LOG_DIR` under `.tmp/manual/`, make a backup with `ian db backup`, start `ian service run` with `IAN_BACKUP_CHECK_INTERVAL_DAYS=1`, wait about 90 seconds, and read the status: `backup_checks.failed` is empty and `last_success_at` is set. Damage a copy of the backup file in a throwaway data folder and see it listed in `failed` with `integrity_failed`.
- `ian service enable --start-without-login` on Windows prints the refusal message and changes nothing.

## Report

At least the commit hash, the diff stat against `origin/main`, the last fast-check result, the result of each acceptance check, and every escalation with the table row that triggered it.

## Handoff

HOST.2 (the group, pairing and LAN listening) starts from a `main` that holds this unit. HOST.3 reuses `check_backup` for the backups it fetches, and the `backup_checks` field gains the fetched backups with no shape change. The first trial install on the owner's Raspberry Pi 4 is a manual check outside this unit: `sh install.sh --start-without-login`, then `ian service status`.

## PR text

**Title:** `feat(engine-host): headless start and automatic backup checks (HOST.1)`

**Description:**

The Engine service now starts on a Linux computer that nobody logs into, and it checks its own backups by itself.

User-visible changes:
- `ian service enable --start-without-login`, and the same option for `install.sh` and the installer script, turn on systemd lingering on Linux.
- The service checks each backup that is due, in a background thread that starts 60 seconds after the service. New settings: `IAN_BACKUP_CHECK_ENABLED` (default true), `IAN_BACKUP_CHECK_INTERVAL_DAYS` (default 7) and `IAN_BACKUP_CHECKS_PER_RUN` (default 3).
- `GET /v1/service` gains the field `backup_checks`. The change is additive.
- New documentation: what an always-on computer needs.

Not in this change: fetching backups from another computer, pairing, discovery and any app change. They follow in HOST.2 to HOST.7 of the Engine host plan.

No new dependency. The Engine has not run on ARM Linux in automated checks; the first trial is on the project owner's Raspberry Pi 4.

## Change log

- 2026-12-29: added `backups.py` (`backup_folder`), `handlers.py`, two more generated schemas and the test files that cover the changes to Allowed files, because the checker needs the backups folder and the status operations needed the new report (U1). Dropped the reason `newer_version`: the existing inspection cannot tell a newer engine's backup from a damaged one, so both are `schema_incompatible`. Renamed `snapshot()` to `report()`. Added the generated help bundle (a served guide changed). Removed "restored over" from step 2, because a restore does not delete the backup.
