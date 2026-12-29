# Local Database Operations

This page holds the commands. [Your data and backups](YOUR_DATA_AND_BACKUPS.md) explains the ideas without commands.

The CLI stores historical market-data snapshots and resolved financial inputs
in SQLite through shared persistence interfaces. When required persistence is first used, the application initializes
a missing or verified empty database through the Alembic migrations that ship inside the package. Ready
storage is reused without migration. Existing schemas are never upgraded
automatically; incompatible or incomplete storage is preserved and rejected.

## First use and explicit upgrades

No database preparation command is required for a fresh installation. Configure
the location before the first analysis. Freshness is checked from schema objects,
not file size: an empty revision table, partial schema or unrelated tables/views
are not fresh. A revision stamp alone does not prove readiness.

Maintenance commands are hidden from top-level help but available explicitly:

```powershell
ian db --help
ian db status
ian db status --json
```

`db status` inspects without initializing, upgrading, enabling WAL or creating
the target, parent directory or readiness lock. It reports `missing`, `fresh`,
`ready`, `upgrade_required` or `incompatible`. Inspection is a consistent snapshot,
not a reservation; SQLite may still need normal journal/shared-memory access.

To initialize in advance or explicitly upgrade supported existing storage, let
other application processes finish, then run the command below. When the storage
needs its upgrade, the command first makes a verified backup of your data (see
[Back up and restore](#back-up-and-restore)); `--no-backup` skips it, for scripts.

```powershell
ian db upgrade
```

The command initializes fresh storage, upgrades a structurally valid recognized
ancestor, or succeeds without changes when already ready. It does not prompt for
confirmation. Unknown/newer revisions, unversioned nonempty storage and schema
drift require inspection with matching application code, not a blind upgrade.
The bundle holds twenty revisions, `0001_persistence` to `0020_portfolio_analysis_runs`,
and a database at any earlier one upgrades in place. The fifth rebuilds the
run table without the `cancelled` outcome that no run ever had; it stops and changes
nothing if a stored run somehow holds that outcome. The sixth adds the watchlist's ID
and name to the run table, copied from each stored run's record, so that refreshes can
be listed; a run that names no watchlist keeps them empty. The last adds a table of
company details, one row per ticker, which a lookup replaces whole; it holds no data
an earlier revision needs, so a downgrade drops it. The eighth adds the record of the active workspace, and the
ninth the SEC identity that earlier versions stored, each at most one row in your own database and
never in a sample workspace's files; a downgrade drops them. The tenth adds the record of each ticker's link to a US listing, with the earlier answers kept and marked superseded; a downgrade drops it. The eleventh adds the daily exchange rates a currency conversion has read, one row for each date, which are never changed once stored; a downgrade drops it. The twelfth drops the table of run telemetry, with the events it holds, because the engine no longer records any. The backup that `ian db upgrade` makes first keeps the events. A downgrade creates the table again, empty. The thirteenth adds the record of each refresh: where it is, how it ended and how many entries it held. A refresh from before it has no record, and nothing is filled in for it; a downgrade drops the table. The fourteenth drops the stored SEC identity, because your name and email now hold it: `ian db upgrade` first gives a stored identity to you as your name and email when you have not set them, and its backup keeps the row. It also adds the personal-use mark: one row, set when the database stores data whose terms allow personal use only, such as Yahoo Finance prices, and never cleared. The upgrade sets it when the database already holds such data. A downgrade drops the mark and creates the identity table again, empty. The fifteenth gives the database its identity: one row with a random ID that names this database. A backup, a restore and a moved file keep it, and a database created again after an erase gets a new one. A downgrade drops it. The sixteenth adds the table of schedules, one row for each watchlist that refreshes on its own; no existing row changes, and a downgrade drops the table. The seventeenth gives each watchlist entry its own stable ID, a random one for each entry already stored; a downgrade drops the IDs. The eighteenth adds to each schedule the result of its latest due time: the due time, what the scheduler did with it (it started a refresh, skipped a run that was 24 hours or more late, or could not start the refresh) and the refresh it started. Every stored schedule keeps its settings and starts with these empty; a downgrade drops them. The nineteenth adds the record of which days of exchange rates the engine has read, so that a day with no published rate (a weekend or a holiday) can be told from a day never read. It starts empty, no stored rate changes, and a downgrade drops it. The twentieth adds the table of saved portfolio analyses, one row for each analysis you chose to keep, with the portfolio you sent, the choices you made and the evidence. It starts empty, no existing row changes, and a downgrade drops it. Upgrade behavior is tested with
synthetic migration history.

Both maintenance commands accept `--database-url` and `--json`. An override is
for that invocation only; it does not redirect later analyses:

```powershell
ian db status --database-url "sqlite:///E:/FinancialData/trial.sqlite3" --json
ian db upgrade --database-url "sqlite:///E:/FinancialData/trial.sqlite3"
```

A relative path in `--database-url` is resolved against the folder the command runs in. A Windows path that is only
partly anchored is rejected, as described under [Choose the database location](#choose-the-database-location).

Exit 0 means ready or successfully initialized/upgraded; exit 1 means not ready
or an operational failure, including a rejected `--database-url`; exit 2 means the parser rejected the command line. A completed
inspection of non-ready storage has report `status=success` but exit 1. JSON
reports have `schema_version=3`, `command`, `status`, `database_path`, `state`,
`current_revision`, `expected_revision`, `reason_code` (the stable code) and `reason`
(a message for people); unavailable fields are null. Version 1 named the code
`reason` and the message `message`, so a reader written for version 1 must check
`schema_version` first: `reason` now holds the message. The report shares the failure
envelope's names and its code vocabulary; the published schema is
`schemas/database-maintenance-report.schema.json`. Upgrade success states are `initialized`, `upgraded` and `ready`.
Untrusted revision strings are not exposed. JSON operational reports use stdout
only, without migration chatter. Text reports use stdout, operational failures
stderr; parser-level usage errors retain normal CLI behavior (exit 2). A `--database-url` the command rejects, or a private-memory target, is not a maintenance report: it is the failure document (`reason_code` `invalid_parameter` with `parameters` `["--database-url"]`; a private-memory target that came from the settings is `configuration_error`), so `--json` can write a maintenance report or a failure document, told apart by the `command` key, which only the report has.

Current financial quotes use `IAN_QUOTE_CACHE_TTL_SECONDS` (default 300 seconds), measured from the original data source response retrieval. Zero disables quote reuse. Unknown, future or expired response timing triggers refresh without stale fallback. This policy is separate from annual financial-input and historical-snapshot cache settings. Legacy quote keys refresh automatically without a schema migration; retrieval time does not establish an exchange trade timestamp.

## Choose the database location

The default file is `investment-analysis-engine.sqlite3` in your per-user data folder:

| System | Data folder |
| :--- | :--- |
| Windows | `%LOCALAPPDATA%\investment-analysis-engine` |
| macOS | `~/Library/Application Support/investment-analysis-engine` |
| Linux | `$XDG_DATA_HOME/investment-analysis-engine` (usually `~/.local/share/investment-analysis-engine`) |

The folder is created when the database is first needed. Three settings change the location, highest first:

1. `--database-url` on an `ian db` command, for that command only;
2. `IAN_DATABASE_URL`, the full SQLite URL;
3. `IAN_DATA_DIR`, a folder that holds the default file name.

`IAN_DATA_DIR` and the file path in `IAN_DATABASE_URL` must be absolute paths; a relative path stops the application at
startup with a message that names the variable. Set the same URL for `ian db upgrade` and for every analysis command.

PowerShell example:

```powershell
$env:IAN_DATABASE_URL = "sqlite:///E:/FinancialData/investment-analysis-engine.sqlite3"
ian db upgrade
ian db status
```

Linux or macOS example:

```bash
export IAN_DATABASE_URL="sqlite:////srv/financial-data/investment-analysis-engine.sqlite3"
ian db upgrade
```

Git Bash on Windows example:

```bash
export IAN_DATABASE_URL="sqlite:///E:/FinancialData/investment-analysis-engine.sqlite3"
ian db upgrade
```

On Windows, a path that has a root but no drive letter (such as `/e/FinancialData/...`,
which is how Git Bash writes paths) is rejected, because Windows would place it under
the root of the current drive. The message suggests the full path; `cygpath -m <path>`
converts a Git Bash path to the form to use. A path with a drive letter but no root
(`E:data`) is rejected for the same reason.

The environment setting lasts for the terminal session. Add `IAN_DATABASE_URL` to the
`.env` file in your settings folder to retain it (see [Installation](INSTALLATION.md#where-the-application-keeps-its-files)).
The folder must be writable. Synchronous local SQLite URLs are supported; remote database URLs and SQLite
URI query parameters are not.

## Cache behavior

- Historical reuse requires the same ticker, data source, request dates, and daily
  adjusted-price configuration. Other ranges refetch in full. The default
  `IAN_HISTORICAL_CACHE_TTL_SECONDS` is 3600; zero permits no positive cache age.
  Programmatic `ProjectSettings(..., historical_cache_ttl_seconds=None)` disables
  expiry. Failed fetches never substitute a stale snapshot. Empty or invalid
  observations are not persisted; valid unsupported frame shapes bypass caching.
- Financial caches retain the existing no-TTL policy and resolver temporal
  eligibility checks. Commands that support `--no-cache` bypass resolved-input
  cache reads and writes without opening that cache's SQLite database. Check
  the command's `--help` for availability; use this option when refreshed
  financial facts are required. Cache reuse preserves data source provenance and reports cache resolution.
- Historical prices do not become live quotes. Quote requests and optional
  instrument-profile enrichment retain their data source boundaries.
- The durable instrument profile of a ticker is stored once, under a payload version. A profile stored under an older
  version counts as absent: it is never decoded, `ian instrument show` and the instrument profile endpoint report it as
  not stored, and the next analysis or lookup of the ticker that confirms an issuer identifier overwrites it. Nothing is
  migrated. The quote currency is stored with the profile, and a saved Analysis Run does not retain it.
- The company details of a ticker (`ian instrument about`, `/v1/company-about/{ticker}`) are one row in their own table, under
  a payload version, apart from the instrument profile. A row under another version counts as absent and the next lookup
  replaces it. No analysis, run or refresh reads or writes it.
- A price lookup (`ian prices`, `/v1/prices`) stores no table of its own. It reads and writes the quote cache and the
  historical cache that analyses use. A split-adjusted history read after the requested date had ended is reused for a
  price lookup however old it is; an analysis keeps the cache's own reuse age.

`IAN_DATABASE_BUSY_TIMEOUT_MS` defaults to 5000. Connections enable foreign keys and
WAL journaling. Transactions keep related rows atomic; caches do not import
benchmark fixtures as production data. A write transaction takes the write lock
when it starts and waits up to the busy timeout for it, so writers running at
the same time take turns; reads never wait for writes.

Help, imports and storage-free operations do not initialize the database.
Financial `--no-cache` bypasses that cache only, not unrelated persistence.
Concurrent initialization and maintenance coordinate through the persistent
`<database>.readiness.lock` sidecar, recheck storage after ownership, and verify
revision and structure before committing. A process verifies the structure of a
database file in full once; later checks compare the file's identity and schema
version with what it verified, and run the full check again on any difference,
such as a restore, an upgrade or a replaced file. Closing the handle or terminating the
owner releases its operating-system lock. **Do not delete the sidecar as stale**;
its stable pathname is part of coordination. Keep it out of Git.

## Sample workspaces

Besides your own database, each [sample workspace](GLOSSARY.md#sample-workspace) keeps one more database file beside it, in the same folder: a working copy that creating the workspace makes fresh from the sample the engine ships inside its package, which is never worked on. Deleting the workspace deletes its working copy. The engine records which workspaces you have in its service store, in the settings folder, not in your database. [Back up](#back-up-and-restore) your own database as usual; a working copy holds nothing of yours and is made again when you create the workspace. See [sample workspaces](WORKSPACE.md#sample-workspaces) for the commands. The database commands on this page work on your own database. After an engine update, the first command that opens a sample workspace brings its working copy up to date, with no backup first, because the copy holds nothing of yours that the sample does not. If that fails, the command says to delete the workspace and create it again.

## Readiness errors and recovery

Analysis readiness failures exit 1 with an actionable sanitized target and reason,
including in ordinary output; `--diagnostics` remains analysis-focused. JSON
analysis failures retain their [versioned failure envelope](USAGE.md#--json--machine-readable-output) with
`status=error`, `result=null` and a stable `reason_code`, without initialization
chatter. A `database_*` code also carries `database`, holding `database_path` and
`expected_revision` as separate fields, so a caller need not read them from the
message. The envelope reports the condition and never upgrades the database; the
published schema is `schemas/failure.schema.json`.

| Reason | Next action |
| :--- | :--- |
| `database_upgrade_required` | Let other processes finish and explicitly upgrade the same configured target; a backup is made first. |
| `database_incompatible_schema` | Preserve contents and inspect with matching application code; do not stamp or blindly upgrade. |
| `database_busy` | Close competing database operations and retry after the bounded wait. Do not delete lock or WAL sidecars. |
| `database_permission_denied` | Check file and parent-directory permissions. |
| `database_invalid_file` | Preserve the unreadable/corrupt file; inspect or restore a consistent backup. |
| `database_io_error` | Check the path, free space and filesystem health. |
| `database_resources_unavailable` | Reinstall the application; the migrations ship inside the package. |
| `database_initialization_failed` | Preserve the file and inspect diagnostics; no partial schema was accepted. |
| `database_migration_failed` | Preserve the database and inspect diagnostics; the migration transaction was rolled back. |

The same codes are reported when a storage problem arises after the readiness check has
passed, for example another process holds a lock on the database for longer than the
bounded wait, or the disk fails while a command is writing. The command or request fails
with that code and the same `database` element, and a refresh reports it for the entry
it affects while the other entries finish. An error that is not a storage condition, such
as a defect, is still an `execution_error`.

There is no fallback database, automatic repair, downgrade, deletion or existing-data
upgrade. Retry interrupted initialization only after resolving the cause; the next
inspection must prove fresh or ready storage before analysis can proceed.

Maintenance requires file-backed storage and rejects private in-memory URLs.
Programmatic readiness supports memory only on the same `SQLiteDatabase` instance.
The migrations ship inside the installed package, so an installed wheel and a source checkout
both migrate. Local verification covers Windows locking, not POSIX execution,
network filesystems, hard-link aliases or external file replacement.

## Back up and restore

The engine makes consistent backups of your own database itself, while it runs, and keeps them in a `backups` folder
beside the database file. A backup holds your watchlists, saved runs, refreshed data and stored SEC
identity; a sample workspace is not backed up, because creating a sample workspace makes it again. Each backup is named by an
identifier made from the time it was taken (`bk-20261201T120000Z`) and checked when it is made. These commands work with
the engine stopped or running:

| Command | Does |
| :--- | :--- |
| `ian db backup` | makes a backup, kept until you delete it |
| `ian db backups` | lists the backups, newest first, with their kind, schema revision and size |
| `ian db restore <id>` | replaces your database with that backup, after making a backup of the data it replaces. Asks first; `--yes` skips the question and is required without a terminal |
| `ian db backup-delete <id>` | deletes one backup. Asks first, as above |
| `ian db erase` | deletes all your data and every sample workspace, and keeps your backups so you can restore one afterwards. It cannot be undone. Asks first, as above. Your settings folder is not touched |
| `ian db erase --delete-backups` | also deletes every backup, after a second question that names how many backups will be lost. Needs `--yes` without a terminal. A backup holds everything your data held, including the stored SEC identity, so delete the backups too when you want nothing kept |

`ian db upgrade` makes a backup first when the database needs its upgrade; `--no-backup` skips it, for scripts. If the
backup cannot be made, the upgrade is not attempted and nothing changes. The application's own backups, before an
upgrade or a restore, are pruned to the newest five of them; one you make with `ian db backup` stays until you delete
it. The same operations are available through the [local HTTP API](API.md#database-care), which is how the desktop
application offers them. Restoring a backup made before an upgrade leaves the database needing that upgrade, which
`ian db upgrade` then does again. A backup made by a newer version than the one running is refused.

The engine service also checks its own backups by itself, in the background, so that a damaged backup is found before you need it.
A pass starts a minute after the service starts, and then every hour while it runs. It checks the newest backups that are due: a backup
is due when it has never been checked, or when its last check is older than `IAN_BACKUP_CHECK_INTERVAL_DAYS` (7 by default). One pass
checks at most `IAN_BACKUP_CHECKS_PER_RUN` backups (3 by default). A check copies the backup to a temporary file, runs the same inspection
that `ian db status` runs and SQLite's integrity check on the copy, and deletes the copy. It never changes the backup. A backup made
before an upgrade passes, because the usual upgrade brings it up to date. `IAN_BACKUP_CHECK_ENABLED=false` turns the checks off. The
check never interrupts a command or a request. The latest results are in the `check-results.json` file in the backups folder, and the
[engine status](API.md#the-engine-service) shows a failed check.

Backups are on the same disk as the database, so they guard against a bad upgrade or a mistake, not against losing the
disk. To keep a copy elsewhere, stop everything that uses the database and copy the data folder, the `backups` folder
included.

To copy the database file by hand instead, stop all processes using the database first.
SQLite WAL files can contain committed changes that have not reached the main
file. Do not copy just the main file while writers are active, and do not delete
`-wal` or `-shm` files to fix a lock error. After every connection has closed, copy the database and any remaining matching
`-wal` and `-shm` sidecars together into a new backup directory, keep their names, and record the revision with them. To
restore such a copy, preserve the current file set first, put the matching set into a clean destination and point
`IAN_DATABASE_URL` there; do not mix sidecars from different backups. Check `ian db status`, and upgrade with compatible
application code before resuming analysis. Database files and operational logs are local artifacts and must not be
committed to Git.

## Failed migrations

A failed migration is rolled back through the shared SQLite transaction scope.
Stop competing processes, preserve the error and database file set, and check
permissions, free space, the selected URL, and `ian db status`. Correct the
cause and rerun `ian db upgrade`. Never edit the revision table by hand or mark a
failed database as current. If the database's integrity is in
doubt, retain it for diagnosis and restore a consistent backup into a separate
location before retrying. Use `ian db status` to inspect readiness after an update.

## For developers: Alembic from a checkout

The migration scripts are in `investment_analysis_engine/data/repositories/migration_scripts/`, and the `alembic.ini` at the
repository root points at them. Run these commands from a repository checkout, in the synchronized project
environment, after stopping application processes and backing up an existing database:

```powershell
uv sync --locked
uv run --no-sync alembic upgrade head
uv run --no-sync alembic current
uv run --no-sync alembic history
```

They use the same database as the application: `IAN_DATABASE_URL`, else the default file in `IAN_DATA_DIR`. A one-command
override affects only Alembic and does not redirect later analysis commands. The path in it must be absolute:

```powershell
uv run --no-sync alembic -x "database_url=sqlite:///E:/FinancialData/trial.sqlite3" upgrade head
```

Migration URL precedence is `-x database_url`, an explicit Alembic `sqlalchemy.url`, then application settings.

Downgrading to `base` removes the persistence tables and their data. Use the following only for an explicitly
disposable database or after approving data loss and retaining a verified backup:

```powershell
uv run --no-sync alembic -x "database_url=sqlite:///E:/FinancialData/disposable.sqlite3" downgrade base
uv run --no-sync alembic -x "database_url=sqlite:///E:/FinancialData/disposable.sqlite3" upgrade head
```

Do not use `alembic stamp head` to conceal a failure.
