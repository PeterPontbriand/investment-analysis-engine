# SVC — The Engine as a Shared Service: Contract and Slice Plan

Makes the engine a long-lived service that several applications use at once, on the same computer first and from other
computers later, and that runs scheduled refreshes while no application is open.

Placement among other work packages: [milestone plan](../IMPLEMENTATION_PLAN.md#sequence-and-status). Related issues:
[#268](https://github.com/PeterPontbriand/investment-analysis-engine/issues/268) (a second refresh),
[#339](https://github.com/PeterPontbriand/investment-analysis-engine/issues/339) (a registry of databases) and
[#379](https://github.com/PeterPontbriand/investment-analysis-engine/issues/379) (serving a database that is not ready).

## 1. At a glance

- **What this work package does:** one long-lived engine for each computer user, which every application on that
  computer connects to. Each application gets its own token with scopes. Refreshes are recorded and queued, and the
  engine runs schedules itself. The model holds several users from the start, limited to one user while a data
  provider whose terms allow personal use only is configured.
- **What it is not:** a hosted engine for the open internet, a change to any calculation, a paid service, or an
  installer for several applications. The desktop application's own changes are planned in its repository.
- **Rules every slice follows:** the applications reach the engine only through the versioned local HTTP API; every API
  function is also a command-line function, except the service process itself; until `v1.0.0` an incompatible change
  to a document is allowed when it is recorded and the document's `schema_version` is raised; the engine sends nothing
  from the computer except its requests to data providers.
- **Where the history lives:** why this work package exists is in [Background](#6-background); the approved decisions
  are in [Appendix A](#appendix-a-shared-service-decisions) (SS1 to SS31),
  [Appendix B](#appendix-b-refresh-record-decisions) (RR1 to RR8),
  [Appendix C](#appendix-c-saved-run-durability-decisions) (RD1 to RD10) and
  [Appendix D](#appendix-d-service-process-decisions) (SV1 to SV13),
  [Appendix E](#appendix-e-users-and-client-token-decisions) (SC1 to SC16) and
  [Appendix F](#appendix-f-version-rules-and-workspace-decisions) (VW1 to VW9),
  [Appendix G](#appendix-g-logs-status-and-diagnostic-report-decisions) (OB1 to OB8) and
  [Appendix H](#appendix-h-request-limiter-decisions) (RL1 to RL8) and
  [Appendix I](#appendix-i-schedule-decisions) (SD1 to SD8).

## 2. Sequence and status

| Slice | Scope | Status | Completed |
| :--- | :--- | :--- | :--- |
| SVC.1 | [Refresh records and a refresh queue](#svc1--refresh-records-and-a-refresh-queue) | Complete | 2026-12-09 |
| SVC.2 | [The service process](#svc2--the-service-process) | Complete | 2026-12-10 |
| SVC.3 | [Users, databases and client tokens](#svc3--users-databases-and-client-tokens) | Complete | 2026-12-10 |
| SVC.3a | [Durable saved runs and stable references](#svc3a--durable-saved-runs-and-stable-references) | Complete | 2026-12-10 |
| SVC.4 | [Version rules and workspaces](#svc4--version-rules-and-workspaces) | Complete | 2026-12-10 |
| SVC.5 | [Logs, status and the diagnostic report](#svc5--logs-status-and-the-diagnostic-report) | Complete | 2026-12-10 |
| SVC.6 | [One request limiter for each provider](#svc6--one-request-limiter-for-each-provider) | Complete | 2026-12-10 |
| SVC.7 | [Schedules](#svc7--schedules) | Complete | 2026-12-10 |
| SVC.8 | [Engine pre-release](#svc8--engine-pre-release) | Complete | 2026-12-11 |
| SVC.9 | [Remote access](#svc9--remote-access) | Deferred | |
| SVC.10 | [Several workspaces for one user](#svc10--several-workspaces-for-one-user) | Deferred | |
| SVC.10a | [Start a new period](#svc10a--start-a-new-period) | Deferred | |
| SVC.11 | [Several users](#svc11--several-users) | Deferred | |

Stages SVC.1 to SVC.8 match stages 1 to 3 of [SS2](#ss2-stages). After SVC.8, the desktop application connects to the
service (stage 4) in its own unit, and then builds its Overview screen
([SS27](#ss27-the-paused-overview)). The MCP adapter (stage 5) is its own work package in the
[milestone plan](../IMPLEMENTATION_PLAN.md#sequence-and-status), before release 1.0.0; it lives in the engine
repository, which amends SS23 ([Appendix J](#appendix-j-release-100-and-the-mcp-adapter)). Remote access (stage 6)
waits for decisions SS20 to SS22, which are not yet made, and is not part of release 1.0.0. SVC.10 and SVC.11 are
stages 7 and 8. SVC.3a and SVC.10a come from
[Appendix C](#appendix-c-saved-run-durability-decisions): SVC.3a follows the slice that adds the registry and lands
before SVC.8, and SVC.10a follows SVC.10.

Each slice is one pull request, branched from `main`, and ends with the slice check. A slice that changes a stored
shape or a document lists the change for the release notes of SVC.8.

## 3. The slices

### SVC.1 — Refresh records and a refresh queue

- **Problem:** the engine keeps no record of a refresh, so an entry that saved no run leaves no trace. A server runs
  one refresh at a time and refuses a second one with `refresh_job_running` (#268).
- **Decision:** a stored record of each refresh, with its origin and its end state
  ([SS17](#ss17-refresh-records-paused-api31), [RR1 to RR8](#appendix-b-refresh-record-decisions)). A refresh started
  while one runs is queued (state `queued`) and runs after it, one at a time for each user database
  ([SS15](#ss15-refresh-queue-closes-ian-268)). Any recorded refresh is read by its ID.
- **Scope:** a migration that adds the refresh records; the refresh job and the refresh documents with new schema
  versions; `GET /v1/watchlists` with `latest_refresh`; the command line's `runs refreshes` and `watchlist list`; the
  end states as a code set with help terms. Closes #268.
- **Branch:** `feat/svc-1-refresh-records`.
- **Detail:** ⚠ no slice plan yet. The approved decisions are enough for a spec.

### SVC.2 — The service process

- **Problem:** the engine runs only as a child of the desktop application and stops when it closes. Schedules and a
  second application need an engine that outlives every application.
- **Decision:** `ian service run` runs the engine as a long-lived service, one for each computer user
  ([SS1](#ss1-one-engine-per-computer-user), [SS4](#ss4-how-the-engine-runs)). `ian service enable` and `disable`
  set the start at login through the operating system's own per-user mechanism ([SS5](#ss5-start-at-login)). A
  service file lets a client find the service ([SS6](#ss6-discovery-on-the-same-computer)). The service starts in
  every database state (#379, [SS19](#ss19-unreadable-database-at-start-ian-379)). `ian serve` stays as it is.
- **Scope:** the service commands and `POST /v1/service/stop`; the service file and `service_already_running`; the
  login start on Windows, macOS and Linux; serving a database that is not ready. Closes #379. Adds a check for the
  login start on unsigned macOS builds to the desktop's pending Mac checks.
- **Branch:** `feat/svc-2-service-process`.
- **Detail:** the decisions the plan left open are [SV1 to SV13](#appendix-d-service-process-decisions). The behavior
  is described in [The engine service](../../../../user/API.md#the-engine-service).
- **For the SVC.8 release notes:** the `ian service` commands (`run`, `start`, `stop`, `status`, `enable`, `disable`
  and `origins`); `POST /v1/service/stop` and its document; the documents `service-status`, `service-file` and
  `service-origins`; the codes `service_already_running`, `service_start_failed` and `login_start_unavailable`; every
  `database_*` code except `database_backup_failed` now answers 503, not 500; `ian serve` and the service start in every
  database state, so `ian serve` no longer fails its launch with a `database_*` code (#379); `GET /v1/info` answers in
  every database state; the engine now writes the service's own files in the settings folder.

### SVC.3 — Users, databases and client tokens

- **Problem:** the per-launch token serves one client. Several clients need their own tokens, with scopes, and a model
  that can hold several users later without a change to any stored shape.
- **Decision:** a service store in the settings folder holds the users, the database registry (#339, one entry for
  now) and the client registrations ([SS10](#ss10-how-a-local-client-gets-its-token),
  [SS11](#ss11-where-secrets-live), [SS29](#ss29-users-designed-for-several-from-the-start-revised-2026-12-09)). Each
  token belongs to one user and has scopes `read`, `analyze`, `edit`, `admin` and `engine_admin`
  ([SS9](#ss9-scopes)). The SEC identity is the name and email of the user who owns the database. The engine holds
  one user while a provider whose terms allow personal use only is configured, and marks each database that has
  stored such data. A request names its database with `IAN-Database` ([SS12](#ss12-which-user-database-a-request-uses)).
- **Scope:** `POST`, `GET`, `PATCH` and `DELETE` on `/v1/clients` and `ian client`; `/v1/users/me` and `ian user`,
  which replace `/v1/sec-identity` and `ian sec-identity`; a migration that drops the `sec_identity` table after the
  upgrade copies a stored SEC identity to the first user; `scope_not_granted`; the personal-use mark and the one-user
  check. Closes #339.
- **Branch:** `feat/svc-3-users-and-clients`.
- **Detail:** the decisions the plan left open are [SC1 to SC16](#appendix-e-users-and-client-token-decisions). The
  behavior is described in [Users, clients and scopes](../../../../user/API.md#users-clients-and-scopes).
- **For the SVC.8 release notes:** `/v1/sec-identity`, its document and `ian sec-identity` are removed, an incompatible
  change; `GET` and `PUT /v1/users/me`, `ian user show` and `ian user set`, and the `user` document; `POST`, `GET`,
  `PATCH` and `DELETE /v1/clients`, `ian client add`, `list`, `scopes` and `remove`, and the documents `client`,
  `client-list` and `client-registered`; the service's credential opens only client registration, `GET /v1/info` and
  the stop, so every other request to the service needs a client token; each route needs a scope, and every route can
  answer 403 `scope_not_granted` and 404 `database_not_found`; the codes `scope_not_granted`, `client_not_found`,
  `database_not_found` and `user_limit_reached`; the `IAN-Database` request and response header; the info document is
  version 6 without `sec_identity_source`; the database status document is version 2 with `personal_use_data_stored`;
  servers never read `SEC_USER_AGENT`; migration `0014_users` drops the stored SEC identity, which `ian db upgrade` and
  `POST /v1/database/upgrade` first copy to the user, and adds the personal-use mark; the settings folder gains
  `service-store.json`, `service-store.lock` and `service-origins.lock`; a refresh started through the service records
  the client's name as its origin; the glossary terms `user`, `client` and `scope` are new, and `sec-identity-source`
  is removed.

### SVC.3a — Durable saved runs and stable references

- **Problem:** the engine refuses a saved run unless every stored version equals the current one, and nothing names a
  run in a way that survives an erase, a restore or a second database. The assistant's Answer Records and the future
  evaluator need a run that stays readable and keeps its ID. Scheduled refreshes will create the only honest history
  of data the providers do not keep point in time.
- **Decision:** [RD1 to RD10](#appendix-c-saved-run-durability-decisions). From `v1.0.0` the engine keeps reading every
  shape of a saved run released since then (RD1, RD10). Run IDs never change and the engine never deletes a run on its
  own (RD3, RD5). A reference to a run is the database ID with the run ID (RD4).
- **Scope:** `GET /v1/runs/{id}/record`, which returns the stored record of any run, and the versions in the
  `unsupported_run_version` failure (RD2, RD8); a `database_id`, which is the registry entry's ID and is also stored in
  the database file, shown by `GET /v1/database` and `GET /v1/info` (RD4; a migration adds one row); the number of saved
  runs and the database size in `GET /v1/database` (RD6); one change of the stored run shape, from `run_schema_version` 4
  to 5, that drops `telemetry_run_id` (#382) and the three envelope fields no code writes, and compresses the stored
  record only if a measurement on a real database shows a saving of at least half (RD9); a reader that still reads
  version 4 runs; a test that upgrades a database that holds runs and checks every ID is unchanged (RD3). Closes #382.
- **Branch:** `feat/svc-3a-durable-runs`.
- **Detail:** built as described in [Saved runs: what a client may rely on](../../../../user/API.md#saved-runs-what-a-client-may-rely-on). The build made these choices inside the approved decisions:
  - The compressed envelope sits in the existing `envelope_json` column, as a small JSON object that holds the zlib bytes in base64 text. The column keeps its type and its check, so no table is rebuilt. A measurement on the five runs of the shipped sample showed a saving of 80 to 95 percent, so RD9's condition holds.
  - The database ID is written into the file by migration `0015_database_identity`. The file is the one source: the registry entry takes the file's value when the status, the description, an upgrade, a restore or an erase reads it. An erase deletes the file, so the status shows no ID until a new database exists, and that one gets a new ID.
  - The refusal by version names the versions in its message, not in a new field of the failure document, so the failure document keeps its version. `GET /v1/runs/{id}/record` gives the same numbers as data.
  - The runs of the sample workspace have no lasting references, because that workspace is discarded when the user switches back.
  - The next pre-release notes cover: run shape 5 (the four fields dropped, the envelope compressed, shape 4 still read), migration `0015_database_identity`, `GET /v1/runs/{analysis_run_id}/record`, `database_id`, `saved_runs` and `size_bytes` in the database status (document version 3), `database_id` in the description (document version 7), and the versions in the `unsupported_run_version` message.

### SVC.4 — Version rules and workspaces

- **Problem:** applications released on their own schedules will meet engines of other versions. The sample is a
  switch inside the user's database, so opening it in one application switches every client.
- **Decision:** the compatibility rules of [SS14](#ss14-version-rules-for-apps-released-on-their-own-schedules-survey-item-1)
  and a **workspace** that the user names and sees, with databases that the engine keeps
  ([VW1 to VW4](#appendix-f-version-rules-and-workspace-decisions), which amend SS12, SS13 and the wording of RD6). A
  request names its workspace with `IAN-Workspace`; the engine keeps no current workspace. Sample workspaces are
  workspaces of kind `sample`: a user may have several, and no workspace is "the" sample.
- **Scope:** the workspaces in the service store (version 2 of the store); `GET` and `POST /v1/workspaces` and
  `DELETE /v1/workspaces/{name}`; `IAN-Workspace` as a request header and `IAN-Workspace` with `IAN-Workspace-Kind`
  as response headers, which replace `IAN-Database`; `ian --workspace` and `ian workspace list`, `create` and
  `delete`; `features` on `GET /v1/info`; `GET /v1/openapi.json`; the `IAN-Client` header; a `deprecated` mark in the
  route table; the rules in the API and usage documents.
- **Branch:** `feat/svc-4`.
- **Detail:** [VW1 to VW9](#appendix-f-version-rules-and-workspace-decisions). The behavior is described in
  [Workspaces](../../../../user/API.md#workspaces) and [Version rules](../../../../user/API.md#version-rules).
- **For the SVC.8 release notes:** `GET` and `POST /v1/workspace` are removed, with `ian workspace show` and
  `ian workspace use` and the `workspace` and `sample` fields of the old documents, an incompatible change; the new
  endpoints and the documents `workspaces` and `workspace` (version 1); the `IAN-Database` request and response header
  is removed; `IAN-Workspace` now names the workspace and `IAN-Workspace-Kind` states its kind; the code
  `database_not_found` is now `workspace_not_found`, and `workspace_name_conflict` is new; the info document is
  version 8 with `features` and without `workspace`; `GET /v1/openapi.json`; the `IAN-Client` header; the
  `--workspace` option and the `IAN_WORKSPACE` variable; the service store has version 2; the `workspace_state` table
  stays in the database file and nothing reads it; the working copies of sample workspaces are named by workspace
  ID; the glossary entries for the sample workspace and the own workspace are reworded.

### SVC.5 — Logs, status and the diagnostic report

- **Problem:** a long-lived engine without a console cannot be diagnosed today.
- **Decision:** a log line for each request with a request ID, `IAN-Request-Id` on every response and `request_id`
  on each failure document ([SS24](#ss24-logs-and-request-identifiers)); `GET /v1/service`
  ([SS25](#ss25-health-and-status)); a diagnostic report made on request and never sent
  ([SS26](#ss26-diagnostic-report)).
- **Scope:** the log format, the status document, `ian service diagnostics` and `GET /v1/service/diagnostics`.
- **Branch:** `feat/svc-5`.
- **Detail:** [OB1 to OB8](#appendix-g-logs-status-and-diagnostic-report-decisions), which settle the points that
  SS24 to SS26 left open. The behavior is described in
  [Status, logs and the diagnostic report](../../../../user/API.md#status-logs-and-the-diagnostic-report).
- **For the SVC.8 release notes:** the failure document is version 17 and gains `request_id`; every response gains
  `IAN-Request-Id`, which a browser page may read; `GET /v1/service` and `GET /v1/service/diagnostics` and the documents
  `engine-status` and `diagnostic-report` (version 1) are new, with the features `diagnostics`, `request_ids` and
  `service_status`; the service status document is version 2 with `engine`; `ian service diagnostics` is new and
  `ian service status` shows the engine's report; the administrator credential now also opens `GET /v1/service`; the
  engine logs one INFO line for each request.

### SVC.6 — One request limiter for each provider

- **Problem:** the SEC counts all requests of one person together. Several engine processes on one computer would each
  keep their own limit.
- **Decision:** each provider's limiter keeps its state in the engine's data folder and is shared by every engine
  process on the computer. Each engine uses at most 5 SEC requests a second ([SS30](#ss30-one-request-limiter-for-each-provider-pt9)).
- **Scope:** the shared limiter state and the SEC share. The provider-terms documentation unit records the limits of
  each provider; this slice does not change them.
- **Branch:** `feat/svc-6-shared-limiter`.
- **Detail:** [RL1 to RL8](#appendix-h-request-limiter-decisions).
- **For the SVC.8 release notes:** the engine now spaces its SEC requests at 5 a second for the whole computer, and
  the first requests of a run may wait for a slot. The state is in the `limiters` folder of the data folder. Nothing
  is added to the API, the documents or the settings.

### SVC.7 — Schedules

- **Problem:** a refresh runs only when a person starts it, so nothing is refreshed while the desktop application is
  closed.
- **Decision:** the engine's own scheduler runs inside the service. A schedule belongs to a watchlist and is stored in
  its user database. A missed run runs once at the next start when it is less than 24 hours late. A scheduled refresh
  goes into the queue with origin `schedule` ([SS18](#ss18-schedules)).
- **Scope:** the schedule table and its migration; the schedule endpoints and commands (scope `edit`); at most one run a
  day for each watchlist.
- **Branch:** `feat/svc-7-schedules`.
- **Detail:** the decisions the plan left open are [SD1 to SD8](#appendix-i-schedule-decisions). The behavior is
  described in [Schedules](../../../../user/API.md#schedules).
- **For the SVC.8 release notes:** migration `0016_schedules` adds the `schedules` table (no existing row changes; the
  downgrade drops it). New endpoints: `GET /v1/schedules` and `GET`, `PUT` and `DELETE`
  `/v1/watchlists/{watchlist_id}/schedule`, with the documents `schedule` and `schedule-list` (version 1) and the code
  `schedule_not_found` (404). The feature `schedules` joins `GET /v1/info`. `ian schedule list`, `show`, `set` and
  `remove` are new. `next_scheduled_run` of `GET /v1/service` now holds the next scheduled run, and a scheduled
  refresh's record has the origin `schedule`. The engine service looks at the schedules every 30 seconds.

### SVC.8 — Engine pre-release

- **Problem:** the desktop application pins a released engine.
- **Decision:** one pre-release after SVC.7, as the engine's other pre-releases are made.
- **Scope:** the version, `schemas/openapi.json` and release notes that list every migration and every incompatible
  change of SVC.1 to SVC.7, and the stored run shape change of SVC.3a.
- **Branch:** `chore/svc-8-release`.
- **Detail:** ⚠ no slice plan yet.

### SVC.9 — Remote access

- **Problem:** an application on another computer of the same user cannot reach the engine.
- **Decision:** replaced by the [Engine host plan](../../engine-host/ENGINE_HOST_CONTRACT_AND_SLICE_PLAN.md), approved
  2026-12-29. Its decisions PI17 and PI42 settle SS20 to SS22 (listening address, encryption without a paid certificate
  and pairing) for the local network. This slice stays deferred and is not built separately. The MCP adapter (SS23) no longer waits for them
  ([Appendix J](#appendix-j-release-100-and-the-mcp-adapter)).
- **Scope:** none here. The Engine host plan owns the work.
- **Branch:** none.
- **Detail:** the [Engine host plan](../../engine-host/ENGINE_HOST_CONTRACT_AND_SLICE_PLAN.md#2-sequence-and-status).

### SVC.10 — Several workspaces for one user

- **Problem:** a user may want more than one workspace of their own (the 2026-12-01 direction).
- **Decision:** workspaces, their kinds and the `IAN-Workspace` header of SVC.4 already allow it. This slice adds
  creating, naming and removing workspaces of kind `user`.
- **Must decide here:** which database a care operation (backup, restore, erase, upgrade) acts on. SVC.4 keeps the
  old rule: the user's own database, whichever workspace the request names. With several workspaces and period
  chains, the project owner requires that a client can name exactly which database is the target of any care
  operation. This slice decides how it names it, for every database the user has, archived ones included.
- **Scope:** to be set when it is needed.
- **Branch:** to be set.
- **Detail:** ⚠ no slice plan yet.

### SVC.10a — Start a new period

- **Problem:** with scheduled refreshes the saved runs grow by gigabytes a year, and every backup copies them.
- **Decision:** the user, never the engine on its own, starts a new period, for example each year
  ([RD6](#appendix-c-saved-run-durability-decisions)). The old database is archived and read-only. Each database stores
  the ID of the archive that came before it, so a client combines runs from sequential periods by following the links.
- **Scope:** the action and its command (scope `admin`); the new database as the current database of the workspace,
  with the watchlists and the settings of the old one and no runs; `previous_database_id` and the period dates in `GET /v1/database`;
  `GET /v1/databases`, which lists the user's chain in order; an archived database that refuses a refresh, a new run
  and an edit; one backup for an archived database; an archive that the user erased is reported as erased. The desktop
  application says that a new period starts with no runs.
  The user documents gain a glossary term for a database period, in investor-facing words, a section about periods in
  "Your data and backups" and a sentence about archived runs in "Watchlists, runs and refreshes" (300 words or fewer
  per section). The unit updates the heading list in `tests/help/test_concept_guides.py`, regenerates the help bundle
  and tells the desktop plan, whose Learn more links point at those sections.
- **Branch:** `feat/svc-10a-new-period`.
- **Detail:** ⚠ no slice plan yet.

### SVC.11 — Several users

- **Problem:** a version for several people needs a way to add and manage users.
- **Decision:** it waits for a price source whose terms allow more than personal use. The rules for removing the last
  personal-use-only provider are in [SS29](#ss29-users-designed-for-several-from-the-start-revised-2026-12-09).
- **Scope:** to be set when it is needed.
- **Branch:** to be set.
- **Detail:** ⚠ no slice plan yet.

## 4. Scope limits

- No change to any calculation, strategy or financial formula.
- No paid service, no paid certificate and no new dependency without the project owner's approval.
- No hosting on the open internet. Remote access is for a home network or a private network the owner runs.
- No password, sign-in or role beyond the five scopes.
- No tray icon. The engine has no window.
- No installer for several applications. That is a later unit.
- Nothing is sent from the computer by the engine except its requests to data providers.

## 5. Acceptance criteria

- With the service running, the desktop application and a second client use the engine at the same time, each with its
  own token, and a request outside a token's scopes is refused.
- A second refresh started while one runs is queued, and every refresh leaves a record with its end state.
- A scheduled refresh runs while no application is open, and a run missed while the computer was off runs once.
- The service starts at login on Windows, macOS and Linux, and starts whatever the state of its database.
- An application reads the engine's features and description from the API and works with any engine that has them.
- A request's ID appears in its response and in the log, and the diagnostic report contains no token, name or email.
- A saved run keeps its ID through an upgrade, and `GET /v1/runs/{id}/record` returns the stored record of a run the
  engine can no longer present.

## 6. Background

The desktop application starts `ian serve` as its own child process, and the engine stops when the application closes.
On 2026-12-08 the project owner made "the engine as a shared service" the next foundational work: a standalone
engine, local and remote connections for the desktop application and the future assistant, authentication, several
clients, MCP access and scheduled refreshes. The desktop's Overview screen and the refresh records were paused for it,
because the Overview has little value until refreshes run while the desktop application is closed. A survey of
foundational work for the application suite put the API compatibility rules, the ownership of the engine install and
its data, client scopes and secrets, and observability in this work package. The project owner approved decisions SS1
to SS31 on 2026-12-08, as amended, with the user limit set to one user who may own several databases. Decisions SS20
to SS23 stay open. The data-provider terms that bind this work package (a single owner for personal-use-only data,
the SEC request limit, and data sent to language models) were approved the same day in their own decision list.

## Appendix A. Shared-service decisions

Approved by the project owner on 2026-12-08, as amended: the user limit of SS29 is one user, who may own several
databases. The text below is the approved list as it stood then, from its section A on. Only two things changed: the
headings moved down two levels, and the links to other planning files now point to Appendix B or say that the second
list is not yet decided. "PT" items are the data-provider terms decisions, approved the same day. "D" items are the
desktop application's decisions. "SS2" stage numbers are the stages that [section 2](#2-sequence-and-status) maps to
slices.

### A. Shape and stages

#### SS1. One engine per computer user

- **Recommended:** at most one long-lived engine runs for each user account on a computer. It is started for that user, not as a system-wide service, so it needs no administrator rights and sees only that user's data. Every app on the computer connects to it. A second engine on the same data is refused (SS6).

#### SS2. Stages

- **Recommended:** build in this order. The connection model is designed in full now and built in stage 2.
  1. **Refresh records and a refresh queue** (engine). The paused API.31, widened (SS17).
  2. **Service mode** (engine): long-lived process, discovery, client tokens and scopes, version handshake, logs and health (SS3 to SS16).
  3. **Schedules** (engine) (SS18), then an engine pre-release.
  4. **Desktop on the shared engine**: connect to the service, an Engine section in Settings, schedule controls, then the Overview screen (SS27).
  5. **MCP adapter** for the assistant (SS23).
  6. **Remote access**, engine and desktop (SS20 to SS22). It waits for the provider-terms list (SS28).
  7. **Several databases for one user**, when needed. The registry exists from stage 2 (SS29).
  8. **Several users**: a screen to manage users. It waits for a price source whose terms allow it (SS29).

#### SS3. Where the plans live

- **Recommended:** the engine gets a new work package **SVC "Shared service"** with its own slice plan under `docs/project/milestones/v0.2/service/`. API.31 moves into it as SVC.1. The desktop gets a new unit **GUI.7 "Shared engine"** in its v0.1 plan when stage 4 starts. The suite-wide rulings (SS1, SS7, SS9, SS13, SS23) go into the suite's `DIRECTION.md`. On approval, this thread writes the engine slice plan and the suite ruling: two pull requests. The desktop and assistant plans change in their own first unit of the stage that needs them, and link to the suite ruling.

### B. Lifecycle

#### SS4. How the engine runs

- **Recommended:** a new command `ian service run` runs the engine as a long-lived service. `ian serve` stays as it is (a child process with a token printed on each launch) for developers, tests and `IAD_IAN_PATH`. The service does not stop when a client disconnects. It stops on `ian service stop`, on `POST /v1/service/stop` (scope `admin`), or at logout.

#### SS5. Start at login

- **Recommended:** the engine starts at login through the operating system's own per-user mechanism, set up by `ian service enable` and removed by `ian service disable`: a Task Scheduler logon task on Windows, a LaunchAgent in the user's Library on macOS, and a systemd user unit on Linux. On by default when the desktop sets up the engine. The desktop shows the setting and can turn it off.
- If the service is not running when a client starts, the client starts it with `ian service start`, as the desktop starts `ian serve` today.
- **Risk:** on unsigned macOS builds, the system lists the engine as an unnamed background item and may warn the person. The thread adds a check to the pending Mac checks (IAD #85). If the warning is not acceptable, macOS starts the engine only when an app starts (no login start).

#### SS6. Discovery on the same computer

- **Recommended:** when the service listens, it writes a service file in the engine's settings folder, readable only by the user: port, process ID, engine version, API versions and start time. It holds no secret. A client reads the file, then confirms with `GET /v1/info`. A file whose engine does not answer is stale, and the next start replaces it. A second `ian service run` that finds a live service exits with a new code `service_already_running`.

#### SS7. Who installs and updates the engine

- **Recommended:** the engine runtime moves out of the desktop's folder into an engine folder of its own, under the user's local application data, with one subfolder per version. Any app can install it with the same pinned, hash-checked procedure the desktop uses today. An app installs or updates the engine only when the installed one is older than the app's minimum (SS14). It never installs an older one.
- An update waits until no refresh runs or is queued. Otherwise it is refused with `operation_in_progress`, and the app asks the person to try later. The app stops the service, installs the new version beside the old one, starts it, and removes the old one after a successful start. The one-time database upgrade with a backup first (API.25) is unchanged.

#### SS8. Uninstall and "Remove all my data"

- **Recommended:** a data ownership table goes into the suite ruling:

  | What | Owner | Where |
  | :--- | :--- | :--- |
  | User databases, backups, sample copies, schedules | Engine | Engine data folder |
  | Users, database registry, client registrations, service file, encryption certificate | Engine | Engine settings folder |
  | Engine log | Engine | Engine log folder |
  | Each app's preferences and own store (for example the assistant's Answer Records) | That app | That app's folder |

- Uninstalling an app never removes the engine or the engine's data. `ian service uninstall` removes the login start, the runtime and the client registrations, and keeps the data. "Remove all my data" in an app erases the engine's current user database (as today, backups kept by default) and that app's own store. It never deletes another app's store. The screen text says this in investor words.

### C. Clients, scopes and secrets (survey item 6)

#### SS9. Scopes

- **Recommended:** five scopes. Each client token has a set of them.
  - `read`: every `GET`.
  - `analyze`: analyses and refreshes, which use data providers and save runs.
  - `edit`: watchlists, schedules and the user's own name and email (SS29).
  - `admin`: care of the user's own databases (backup, restore, erase) and the user's own client registrations.
  - `engine_admin`: users, remote access, service stop and updates, and the diagnostic report. Only the administrator's clients can hold it.
- The desktop on the engine's computer gets all five for the administrator. The MCP adapter gets `read` by default. The person can add `analyze` and `edit` to it in the desktop's client list. It can never get `admin` or `engine_admin`. A request outside the token's scopes gets 403 with a new code `scope_not_granted`.

#### SS10. How a local client gets its token

- **Recommended:** the service keeps an administrator credential in a file in its settings folder, readable only by the user. A local app uses it once, to register itself with `POST /v1/clients` (its name and the scopes it asks for). The engine answers with the client's own token, once. It keeps only a hash of it. The app stores its token in the operating system's secret store (Windows Credential Manager, macOS Keychain, Linux Secret Service). Each registration belongs to the administrator, the only local user (SS29). The person sees and removes clients in the desktop's Settings and with `ian client list` and `ian client remove`.

#### SS11. Where secrets live

- **Recommended:** client tokens are kept only as hashes, in a small engine-owned service store in the settings folder (SS8). The users, with their names and emails, and the database registry live in the service store too (SS29). They are a declaration, not a secret. No provider needs a key today, so no secret store for keys is built now. A future key goes in the operating system's secret store, decided when the first keyed provider comes. No new dependency in stage 2: the secret store is the app's, not the engine's.

#### SS29. Users, designed for several from the start (revised 2026-12-09)

This is the one design home for users and owners. Provider-terms items PT7 and PT12 set the policy: data with personal-use-only terms is served only to the person who fetched it, on any of that person's devices. The project owner asked on 2026-12-09 for a design for several users from the start, limited to one while a personal-use-only provider is configured.

- **Recommended: the model.**
  - The engine keeps a **user** table in its service store (SS11): an ID, a name and an email address. The desktop's first-run screen creates the first user in place of today's SEC identity question. The first user is the engine's administrator.
  - Each user database belongs to exactly one user, recorded in the engine's database registry (IAN #339), which moves into stage 2 with one entry. A user's data is divided from another user's by database, so the tables inside a database get no user column. The cached market data is inside each database, so nothing leaks between users.
  - Every client token belongs to one user (SS10, SS22). A request reaches only that user's databases (SS12).
  - **The SEC identity is the user's name and email.** A request to SEC for a database uses the name and email of the user who owns it. So the SEC identity is still a property of each database, as the 2026-12-01 direction says, but it is set once for each person. `/v1/sec-identity` and `ian sec-identity` are replaced by `/v1/users/me` and `ian user` (scope `edit`), an incompatible change recorded before `v0.2.0`. A migration copies a stored identity into the first user, then drops the `sec_identity` table. The `SEC_USER_AGENT` environment variable stays as an override for the command line only, for developers' scripts and tests.
  - No password and no sign-in. A token is the credential; pairing gives one to a named user (SS22).
- **Recommended: the limit.** While any configured provider is marked personal use only, the engine holds at most **one user**. That user may own several databases, because the terms test is who receives the data, and one person receives nothing new from a second database. The default price source is personal use only, so every new engine starts with the limit on.
  - Alternative (your wording read literally): at most one user and one database. This also blocks one person from keeping several databases, which the terms do not require.
- **Recommended: when the last personal-use-only provider is removed.** The limit on new users lifts. The data does not change hands:
  - A database that ever stored personal-use-only data gets a permanent mark, set when such data is first stored and never cleared. A marked database and its backups stay reachable only by their owner. A future feature that shares a database between users refuses a marked one.
  - Configuring a personal-use-only provider again is refused while the engine has more than one user.
  - Nothing of this is built before a price source other than the default exists. Stage 2 builds the mark and the one-user check, because both are cheap and fix the rule in code.
- **Why this shape:** the user ID is on every token, database and request from the first release. A version for several users later adds a screen to manage users and lifts the limit. It changes no stored shape.

#### SS12. Which user database a request uses

- **Recommended:** a request may name its database with a header `IAN-Database`. Without it, the request uses the default database of the token's user. A token never reaches another user's database. Every response echoes the database it used, as it does `IAN-Workspace` today. Until several databases exist (stage 7), any value other than `default` is refused. A token can later be limited to some databases. The assistant stores the database name with each Answer Record.

#### SS13. The sample workspace for each client

- **Recommended:** the active workspace (own data or sample) becomes a setting of each client, not of the database. When the desktop opens the sample, the assistant and the schedules still use the person's own data. Schedules never run on the sample. The command line keeps its own setting. This is an incompatible change to `GET /v1/workspace`, recorded and allowed before `v0.2.0`.

### D. Several clients at once

#### SS14. Version rules for apps released on their own schedules (survey item 1)

- **Recommended:**
  - `api_versions` lists major versions only (`["v1"]`). From `v0.2.0`, `/v1` takes only additive changes. A change that is not additive goes into a new endpoint or `/v2`, and the engine serves `/v1` beside it for at least two feature releases and six months, whichever is longer. A field that is to go away is marked deprecated in `openapi.json` for the same period.
  - `GET /v1/info` gains `features`, a list of named capabilities (for example `refresh_records`, `schedules`, `service`). An app checks features, not exact versions.
  - Each app states its minimum engine version in its own plan. The desktop's exact-version check for its managed engine (D388) becomes a minimum-version check.
  - The engine serves its own description at `GET /v1/openapi.json` (scope `read`).
  - Each client sends `IAN-Client: <name>/<version>`. The engine logs it and refuses nothing on it.
- Until `v0.2.0`, the current rule stands: an incompatible change is allowed when recorded with a `schema_version` bump. Stages 1 to 3 make several such changes, so the release notes list them.

#### SS15. Refresh queue (closes IAN #268)

- **Recommended:** a refresh started while one runs is queued, not refused. The 202 answer has the new state `queued`. Refreshes run one at a time, in order of arrival, for each user database, because the data providers limit the request rate. Any recorded refresh can be read by its ID, not only the latest. The job document gets a new `schema_version`. A stop request on a queued refresh removes it from the queue.

#### SS16. Edits from two clients at once

- **Recommended:** keep last-write-wins for watchlists in stage 2. One person uses the clients, and SQLite already serializes the writes (API.30). Add a revision check (`If-Match`) only when a second person can edit the same data.
- Progress stays polling. A pushed event stream is additive and waits until a client needs it (survey: "can wait").

### E. Refresh records and schedules

#### SS17. Refresh records (paused API.31)

- **Recommended:** approve RR1 to RR8 of the [refresh-record list](#appendix-b-refresh-record-decisions), with three changes:
  - RR1: the unit is SVC.1, not API.31, and the pre-release follows stage 3, not stage 1.
  - RR2: each record also holds its origin: the client name that started it, or the schedule.
  - RR2: the end states gain `queued` (before a start) and `interrupted` (the engine stopped during the refresh, found at the next start). RR3's "no end recorded" becomes `interrupted`.

#### SS18. Schedules

- **Recommended:**
  - The engine's own scheduler runs inside the service. It works the same on all three systems and shows through the API. The operating system's scheduler is not used.
  - A schedule belongs to a watchlist and is stored in its user database: days of the week, a local time and a named time zone. At most one run a day for each watchlist (SS28).
  - The API and the command line create, change and remove schedules (scope `edit`).
  - A run missed because the computer was off or asleep runs once at the next start, when it is less than 24 hours late. It never runs twice.
  - A scheduled refresh goes into the same queue (SS15) and gets a refresh record with origin `schedule`.
  - Schedules run only while the service runs. This is why SS5 starts it at login.

#### SS19. Unreadable database at start (IAN #379)

- **Recommended:** bring #379 into stage 2. A service that starts at login must not fail because of its database. It starts in every database state. Requests other than `GET /v1/info` and the database operations answer 503 with the database's code. The scheduler skips a database that is not ready and logs it.

#### SS30. One request limiter for each provider (PT9)

- **Recommended:** the limiter of each data provider is shared by every engine process on the computer: the service, `ian serve` and the command line. Its state lives in the engine's data folder, so a command-line refresh beside the service does not double the rate. The service's queue (SS15) already keeps scheduled and manual refreshes from running side by side.
- The SEC counts all of one person's computers together (10 requests a second). An engine cannot see another computer's engine. So each engine uses at most half of the SEC limit (5 a second), and two engines of one person stay within it. The documents say: run one engine and connect your other devices to it (SS22). Provider-terms unit 2 checks the limits the code applies today; this item only sets the shared state and the SEC share.

#### SS31. Personal-use data and language models (engine side of PT6)

- **Recommended:** the engine does not withhold personal-use-only data from any of a user's own clients. It serves the license class of each input (PT4), and the program that passes data to a model enforces PT6: the assistant, and the MCP adapter (SS23). The adapter starts in "local models only" mode, because any MCP host can start it, including a host that sends data to a cloud model.
- **Why not in the engine:** withholding would change every analysis document, because each value would need a "withheld" form. It would also rest only on what a client declares about itself, which the engine cannot check. The adapter and the assistant know where their data goes; the engine does not.
- Alternative: a fifth scope, `personal_use_data`, that the adapter's token lacks by default, with the engine replacing such values by a reason code. Stronger at the engine, but large, and still a declaration.

### F and G. Remote access and the MCP adapter

SS20 to SS23 are in a second list, which is not yet decided. Approve them before stage 5. They are designed now so that stage 2 builds nothing that remote access or the adapter must undo.

### H. Observability (survey item 7)

#### SS24. Logs and request identifiers

- **Recommended:** the existing rotating log stays. In service mode the engine writes one line for each request: a request ID, the client name, the method, the path pattern (not the values), the status and the time taken. Each response carries `IAN-Request-Id`, which becomes a contract header, and each failure document gains `request_id`. Tokens, users' names and emails and the administrator credential are never logged. Each line names the user ID.

#### SS25. Health and status

- **Recommended:** `GET /v1/service` (scope `read`) answers: start time, engine version, the refresh running and the queue, the next scheduled run, and the latest error with its time and request ID. The desktop's Settings shows it.

#### SS26. Diagnostic report

- **Recommended:** `ian service diagnostics` and `GET /v1/service/diagnostics` (scope `admin`) make one file: versions, database states, the service status and the last 1,000 log lines, with tokens and users' names and emails removed. The person attaches it to a report by hand. Nothing is ever sent from the computer by the engine.

### I. Order with other work

#### SS27. The paused Overview

- **Recommended:** the Overview (GUI.5j, OV1 to OV13 with the RR changes) comes last in stage 4, after the desktop shows schedules. It then shows scheduled refreshes that ran while the desktop was closed, which is its purpose.

#### SS28. Dependencies on the three parallel lists

- **Data-provider terms:** approved 2026-12-09 (PT1 to PT12). Its rules are folded in: PT7 and PT12 in SS29 and SS22, the shared limiter of PT9 in SS30, and the engine side of PT6 in SS31. Remote access no longer waits for it. The once-a-day schedule limit in SS18 stays.
- **Saved-run durability:** scheduled refreshes create the run history that the evaluator will rely on. The scheduler and the queue never delete runs. Retention and stable run references follow that list. No dependency blocks stages 1 to 3.
- **Licensing:** no stage depends on it.
- **IAN #291 (PostgreSQL):** not needed. Remote clients go through the API, and one engine process owns the SQLite file.

### Scope limits

- No code until this list is approved. No paid service. No change to any calculation. The installer for several apps is a later unit.
- No tray icon: the engine has no window. Its status shows in the desktop and in the system's list of background items.
- Several users are designed in, but limited to one until a price source allows more (SS29). No hosting on the open internet.

## Appendix B. Refresh-record decisions

Drafted on 2026-12-08 as engine unit API.31 and approved by the project owner on 2026-12-08 through
[SS17](#ss17-refresh-records-paused-api31), with SS17's three changes. The text below is RR1 to RR8 as drafted. Read
"API.31" as SVC.1 and "v0.2.0a10" as the pre-release of SVC.8; v0.2.0a10 was used by another release first.

#### RR1. Unit, issue and order

- **Recommended:** engine unit **API.31 "A stored record of each refresh"** in the engine's API plan, branch `feat/api-31-refresh-records`, one pull request. It comes first. Then an engine pre-release (v0.2.0a10). Then the desktop Overview unit (GUI.5j) pins that release and uses the new fields.
- The thread gives you a prefilled link for a new engine issue, so the pull request can say "Closes #N". The desktop pull request still closes IAD #45.
- This thread does both units, one after the other, because the desktop unit depends on every detail of this one.

#### RR2. What a refresh record holds

- **Recommended:** one row per refresh in a new table, with:
  - the refresh id, and the watchlist id and name when it started (both empty for a refresh of entries that belong to no watchlist);
  - `started_at` and `ended_at` (empty until it ends);
  - how it ended: `completed`, `stopped` or `failed`, the end states that the refresh job already reports;
  - the number of entries in the refresh;
  - the number of entries that stopped because of an unexpected problem, and the number that a stop left not started.
- The run outcomes stay where they are, in the saved runs.
- Alternative: also one row per entry that saved no run, with its ticker, strategy and failure code. The comparison screen could then name those entries. It is more to store and to show, and no screen asks for it yet.

#### RR3. When the engine writes it

- **Recommended:** the engine writes the record when a refresh starts and completes it when the refresh ends. The command line and the API both use the same refresh operation, so both write it. A refresh that does not save its runs (`save` false) writes no record, as it saves nothing today.
- If the engine process ends during a refresh, the record keeps no end. The API serves that as "no end recorded". It does not guess.

#### RR4. Refreshes from before the record existed

- **Recommended:** no backfill. The database migration adds the empty table. A refresh from before it is still listed from its runs, and its record fields are empty (`null`). The engine cannot know afterwards how many entries an old refresh had.
- The shipped sample gets the table when its working copy is brought to the current schema, as for every migration. Its refreshes have empty record fields. The sample file is not rebuilt.

#### RR5. Changes to the API documents

- **Recommended:**
  - Each item of `GET /v1/refreshes` gains `started_at`, `ended_at`, `end_state`, `entry_count`, `unexpected_problem_count` and `not_started_count`. Each is `null` when the refresh has no record. `end_state` is also `null` while the refresh runs.
  - A refresh with a record and no saved run is listed. So `run_count` can be 0, and `first_completed_at` and `last_completed_at` can be `null`. The list stays ordered by the latest activity: the end, else the latest run, else the start.
  - The refresh comparison (`GET /v1/refreshes/{refresh_id}/compare`) gains the same fields. It serves a refresh with no saved run, with no rows.
  - `GET /v1/watchlists` gains `latest_refresh` on each watchlist: the same item as in the refreshes list, or `null`. The Overview then needs two requests in all, whatever the number of watchlists.
  - Each changed document bumps its `schema_version`, because a client of version 1 could misread `run_count` 0 or a `null` date.
- The command line's `runs refreshes` and `watchlist list` show the same new facts (one front door rule).

#### RR6. Help and glossary

- **Recommended:** the end states are a code set with a help term per value, served by `GET /v1/help/references`. The engine reuses a glossary entry where one already says the same thing, and adds an investor entry where none does, for example "Refresh Stopped" and "Entry Not Started". Each count field names the term that explains it. The thread checks the glossary for each term before it adds one, and the pull request lists the new entries. No acronym.

#### RR7. Tests

- **Recommended:** repository tests (write at start, complete at end, stop, an unexpected problem, a refresh with no saved run), a migration test from revision 0012 with existing runs, API document and contract tests, command-line output tests, and the regenerated `schemas/openapi.json`.

#### RR8. Release notes

- **Recommended:** the v0.2.0a10 notes say: migration 0013 adds the refresh records; the refreshes list, the comparison and the watchlist list have new schema versions and fields; older refreshes show no record. They also carry the items already owed to the next pre-release (the telemetry removal and the help wording changes).

## Appendix C. Saved-run durability decisions

Approved by the project owner on 2026-12-09 (RD1 to RD10, with RD6 as amended in that discussion). Two changes were made
later the same day: RD7 was corrected, because the first draft said that `source_retrieval_at` gives the age of the
data and the code never writes it; and RD9 drops the three envelope fields that no code writes. The text below is
the approved list with those two changes. SVC.3a is the unit that builds RD1 to RD5, RD8 and RD9 and the size display of
RD6. SVC.10a builds the new-period action of RD6.

### What the engine did on 2026-12-09

The planning thread read the engine on `main` (commit a88618a). Each point is checked in the code.

- **Format.** A saved run is one row in `analysis_runs`. The row holds a JSON envelope and a column `run_schema_version`, now 4. The run ID is a random UUID (`uuid4`) and the primary key.
- **Reading.** A reader accepts only an exact match. The envelope version, the replay projection version, and each strategy's four versions (configuration, method, result, evidence codec) must all equal the current code's values. Any other run is refused with `unsupported_run_version`. The engine never converts or recomputes it.
- **What stays readable.** An unreadable run keeps its row. It shows in the runs list. Its overview is built from the stored row columns, with `strategy_not_declared` or `no_result_stored` as the reason. The strategy document (`GET /v1/runs/{id}`) is not available for it.
- **No deletion.** The run repository has no update and no delete. Deleting a watchlist keeps its runs. Nothing prunes runs.
- **The only ways to lose runs.** `ian db erase` deletes all data but keeps backups by default (API.29). `ian db restore` replaces the database with a backup, after making a backup of the data it replaces. Automatic backups are pruned to the newest five. A backup you make by hand is kept until you delete it.
- **Backups and upgrades.** The database upgrade (`ian db upgrade`) makes a backup first. Migrations 0002, 0005 and 0006 touched `analysis_runs`; none rewrote a run's envelope.
- **Open follow-up.** `telemetry_run_id` in the envelope is always empty. It goes at the next format change (IAN #382, ARCHITECTURE section on the run record).
- **Size.** The five runs in the shipped sample database average about 40 KB each (largest 87 KB). Assume a refresh of 20 tickers with 5 strategies, once a day: about 100 runs and 4 MB a day, or 1.5 GB a year. Every backup copies all of it. This estimate rests on five sample runs; real runs may differ.

### Decisions

#### RD1. How long the engine promises to read an old run

- **Problem.** An engine upgrade can make older runs unreadable. One desktop user can accept that. A record in another app that points at the run cannot.
- **Option A. Recommended.** Before v0.2.0 stable, no promise: alpha runs may be refused, as today. From v0.2.0 stable, a change to the stored run shape must keep reading every shape released since v0.2.0. The reader accepts the older shape and maps it to the current one when it reads. No stored row is rewritten.
- **Option B.** Rewrite every old run to the new shape during the database upgrade. This changes stored data and makes old shapes impossible to audit.
- **Option C.** Keep today's rule (refuse old runs) and rely on RD2 only. Cheapest, but an Answer Record can then point at a run nobody can open.
- **Reason for A.** Runs stay exactly as written, and the cost lands on the one change that causes it.

#### RD2. An unreadable run stays inspectable

- **Problem.** For a refused run, a client learns almost nothing: the error says only "Unsupported Analysis Run method or version".
- **Option A. Recommended.** Add `GET /v1/runs/{id}/record`. It returns the stored envelope unchanged with its version numbers, for any run, readable or not. The `unsupported_run_version` error also names the run's stored versions and the versions this engine reads. Nothing is recomputed.
- **Option B.** Only add the versions to the error. A client still cannot see the stored numbers.
- **Reason for A.** An app can then always show what a run said, even when the engine can no longer present it.

#### RD3. The run ID promise

- **Decision.** A saved run's `analysis_run_id` never changes and is never reused. An upgrade, a backup or a restore keeps it. A `refresh_id` follows the same rule.
- **Option A. Recommended.** Write the promise in API.md and test it: a test upgrades a database that holds runs and checks every ID is unchanged. The code already behaves this way.
- **Option B.** Leave it unwritten. A client then guesses.

#### RD4. The format of an outside reference to a run

- **Problem.** A UUID alone is ambiguous when an app may use more than one database (D460) or an engine on another computer. After "erase", a reference to a lost run looks the same as a typing error.
- **Option A. Recommended.** The engine creates a random `database_id` when it creates a database. `GET /v1/database` and `GET /v1/info` show it. A reference is the pair (`database_id`, `analysis_run_id`). A restore keeps the `database_id`, because the backup is of the same database. An erase makes a new database with a new `database_id`. A client can then tell "this run was erased" from "this run never existed". This needs one small migration (a one-row table) and no change to the run shape. The `database_id` is the ID of the database registry entry (IAN #339, stage 2 in the shared-service list, SS29). It is also stored inside the database file, so a moved or restored file keeps it, and the registry can find the entry again. A reference carries no user: each database belongs to exactly one user, so the database implies the user. A token reaches only its own user's databases. A request for a database of another user therefore answers the same as one for an unknown database (`404`). That keeps a client from learning that another user's database exists. After an erase, the registry entry keeps its place and gets the new `database_id`.
- **Option B.** The reference is the bare UUID. Smallest, but it fails in the cases above.
- **Option C.** A reference also holds a hash of the run. Runs are immutable, so the hash adds little. Not recommended.

#### RD5. Retention

- **Option A. Recommended.** State the rule: the engine never deletes a saved run on its own, and it has no endpoint to delete one run. Only `erase` removes runs (and `restore`, which replaces them with the backup's runs after a safety backup). A client treats `404 analysis_run_not_found` as "the run is gone" and keeps its own copy of what it needs (see RD8).
- **Option B.** Add a per-run delete now. No user has asked. It would also create runs that Answer Records point at but cannot find.
- **Reason for A.** It matches today's behavior. It keeps the archive honest.

#### RD6. Growth of the run archive

- **Problem.** With scheduled refreshes, the archive grows by gigabytes a year (see "Size"), and each backup copies it.
- **Option A. Recommended.** Do not prune. Let the user start a fresh database for a new period, for example each year, and keep the old one. The project owner proposed this on 2026-12-09. It fits the design for several databases per user (SS29, IAN #339).
  - **Start a new period.** One action, always chosen by the user and never automatic, makes a new database in the same registry entry group of that user. It copies the watchlists (names and tickers) and the user's settings. It copies no runs and no cached market data. Scheduled refreshes and new analyses go to the new, active database.
  - **The old database becomes archived.** It stays registered under the same user and keeps its `database_id` (RD4), so every outside reference still works. The engine opens it read-only: no refresh, no new run, no edit. A reader can still list and open its runs and use `/record` (RD2). The engine still upgrades it when the engine upgrades, and RD1 applies to it.
  - **Backups shrink.** An archived database needs one backup, not a rotating set of five, because it no longer changes.
  - **Link to the previous database.** Each database stores the `database_id` of the archive that came just before it, as `previous_database_id` (empty for the first). It is written once when the new period starts and never changed. It is stored inside the database file, so a moved or restored file keeps it. `GET /v1/database` shows it, with the period start and end dates. A client reads the newest database and follows the links back, one database at a time, to combine runs from sequential periods. `GET /v1/databases` (the registry list for the token's user) shows the whole chain in order. If the user erased an archive, the link still names its ID, and the engine reports that archive as erased, so a client skips it and knows why. No link points forward: an archive does not change when a new period starts.
  - **Cost.** A question that spans periods (for example, one ticker across three years) needs one read for each database. The evaluator and the assistant must do that. The links above tell a client which ones to read. A later engine feature could merge reads across a user's databases. The list does not recommend it now.
  - **Erase.** Erase works on one database. The user may erase an archived database without touching the others.
  - **Order.** This needs the registry to hold several databases for one user, which SS29 plans after stage 2. Until then, the engine only shows the run count and database size in `GET /v1/database`, and compresses the envelope in the combined bump (RD9) if the saving is at least half.
- **Option B.** Add opt-in thinning (for example, keep one run a week for data older than a year). It deletes records that cannot be rebuilt. Not recommended.
- **Option C.** Do nothing. Size is then a surprise for the first user of scheduled refresh.
- **Decision for you.** Whether to approve A. A new period starts a database with no runs, so a user's "latest run" views start empty until the first refresh. The desktop needs to say so.

#### RD7. Live observation or reconstruction

- **Problem.** The evaluator must tell a run made on its day from a run made later "as of" a past date. The second kind uses provider data that was not point-in-time.
- **Option A. Recommended.** Add no field. Document the rule on `requested_as_of`: a run with none is a live observation, made at its `completed_at`. A run with a `requested_as_of` is a reconstruction, even when that date is recent. The age of each input is in the run's own evidence, not in the envelope. **Correction of 2026-12-09:** the first draft wrote that `source_retrieval_at` gives the age of the data. The code never writes `source_retrieval_at`, `source_observation_dates` or `effective_boundary`; every stored run has them empty. The project owner decided on 2026-12-09 that the format bump (RD9) drops the three fields.
- **Option B.** Add an explicit `observation_kind` field. It is clearer, but it duplicates what the fields say and needs a format change.

#### RD8. Export of one run

- **Option A. Recommended.** The `/record` endpoint of RD2 is the export. It returns a self-contained JSON document: the stored envelope, the version numbers, the `database_id` and the engine version. An app may keep that document beside its own record. The engine offers no import: an imported run would claim a history the engine did not make.
- **Option B.** No export. An app that wants a lasting copy must scrape the strategy document.

#### RD9. One combined format bump

- **Decision.** Change the stored run shape once, not several times. The bump moves `run_schema_version` from 4 to 5.
- **Option A. Recommended.** The bump has these parts. It drops `telemetry_run_id` (IAN #382) and the three envelope fields that no code writes (`source_retrieval_at`, `source_observation_dates`, `effective_boundary`; decided 2026-12-09). It adds no provider or license tag: the approved provider-terms list keeps the run shape unchanged, because each resolved input already stores `provider_id` and the license class is derived on read. It compresses the envelope, only if RD6 confirms the saving. It lands before v0.2.0 stable, so that RD1's promise starts from the final shape. The reader keeps reading version 4 runs and ignores their empty `telemetry_run_id`. This is the first use of RD1 and protects alpha testers' runs.
- **Option B.** Bump once for each part as each unit finishes. Every bump leaves more old shapes to read.
- **Provider terms.** The project owner approved the provider-terms list on 2026-12-09. It adds no run-shape change, so nothing in this item waits on it.

#### RD10. Version changes inside one strategy

- **Problem.** A strategy's own versions (configuration, method, result, evidence codec) are also compared exactly. A strategy change can therefore orphan that strategy's old runs, even when the envelope is unchanged.
- **Option A. Recommended.** From v0.2.0 stable, a change to a strategy's stored evidence shape keeps a reader for the old shape (as in RD1). A change to its method (the calculation itself) keeps old runs as they were computed, shown with the method version that made them. If keeping the old reader costs too much, the change must say so in its decision list, and the old runs stay readable through RD2.
- **Option B.** Leave strategy versions out of the promise. Simpler, but one strategy fix can orphan a year of history.

### Work after approval

- One engine unit (SVC.3a), planned after the shared-service list settles `database_id`. It covers RD2, RD3, RD4, RD5 (documentation), the size display and compression of RD6, RD8 and the RD9 bump. The new-period action of RD6 is SVC.10a, which follows the registry's support for several databases.
- RD1, RD7 and RD10 are rules. They go into `API.md`, `ARCHITECTURE.md` section 2 and `STRATEGY_DEVELOPMENT.md`.
- The assistant and suite repositories gain one line each: a reference is (`database_id`, `analysis_run_id`), and an app keeps its own copy of what it quotes.

## Appendix D. Service process decisions

Approved by the project owner on 2026-12-10, SV8 as revised the same evening. The text below summarizes the approved
list; it states what SVC.2 built where the plan above did not decide it.

- **SV1. Commands.** `ian service run`, `start`, `stop`, `status`, `enable`, `disable` and `origins add`, `remove` and
  `list`. `start` and `stop` with nothing to do are not failures. `ian service uninstall` (SS8) waits until SS7 moves the
  runtime.
- **SV2. Port.** The system chooses a free port at each start; the service file records it. `--port` sets a fixed one.
- **SV3. Token before client tokens.** The administrator credential of SS10 exists from SVC.2: a random token in
  `service-credential` in the settings folder, readable only by the user, kept across restarts. Until SVC.3 every
  request presents it.
- **SV4. Service file.** `service.json` in the settings folder: `schema_version` 1, `port`, `pid`, `engine_version`,
  `api_versions` and `started_at`. Written in one replace once the service listens, deleted at a normal stop, with a
  published schema.
- **SV5. Second service.** The service holds an exclusive lock on `service.lock` for its life (standard library only).
  A second `ian service run` exits 1 with `service_already_running`.
- **SV6. Start at login (changes SS5 on Windows).** Windows uses a value in the user's `Run` registry key, not a Task
  Scheduler logon task, because a logon task made with `schtasks /SC ONLOGON` needs administrator rights. macOS uses a
  LaunchAgent, Linux a systemd user unit. `enable` replaces an existing start.
- **SV7. What the start runs.** The engine's own interpreter (`pythonw.exe` on Windows) with the module
  `investment_analysis_engine.cli_service_entry`, which sets `IAN_CONFIG_DIR`, `IAN_DATA_DIR` and `IAN_LOG_DIR` when they
  were set for `enable`, then runs `service run`.
- **SV8. Browser origins (revised).** The allowed origins are in `service-origins.json` in the settings folder, read for
  each request that names an origin, and changed with `ian service origins`. In SVC.3 a client's registration can carry
  its origin into the same list. `ian serve` keeps `--allow-origin`.
- **SV9. Stop.** `POST /v1/service/stop` answers 202 `{"schema_version": 1, "state": "stopping"}` and stops the process
  with the five-second grace of `ian serve`; it serves under both commands. From SVC.3 it needs scope `engine_admin`, as
  [SS9](#ss9-scopes) says ([SC6](#appendix-e-users-and-client-token-decisions)).
- **SV10. Every database state (SS19, #379).** `ian serve` and the service start in every state. `GET /v1/info` and the
  database operations answer; every `database_*` code except `database_backup_failed` answers 503. Unfinished
  refreshes are marked `interrupted` only when the database is ready.
- **SV11. Codes.** `service_already_running`, `service_start_failed` and `login_start_unavailable`, each with a help term.
- **SV12. Tests and checks.** Unit tests use a fake registry, LaunchAgents folder and `systemctl`, so no test changes
  the login items of the computer that runs it. Integration tests run the service in a subprocess with temporary
  folders. A check on the project owner's Windows PC confirms the start at login; the macOS check joins the desktop's
  pending Mac checks.
- **SV13. Documents.** `docs/user/API.md` and `docs/user/INSTALLATION.md` describe the service; the release-note items
  are listed in the SVC.2 section.

## Appendix E. Users and client token decisions

Approved by the project owner on 2026-12-10. The text below summarizes the approved list; it states what SVC.3 built
where the plan above did not decide it.

- **SC1. Service store.** One JSON file, `service-store.json`, in the settings folder: `schema_version` 1, the users,
  the database registry and the clients. It is written whole in one replace, readable only by the user. A lock file,
  `service-store.lock`, serializes writers. The service reads the file again only when it changes. It has no published
  schema, because clients use the API.
- **SC2. Users.** A user has `user_id`, `name`, `email`, `administrator` and `created_at`. The engine creates the first
  user, the administrator, with the store, with no name and no email. A second user is refused with
  `user_limit_reached` while a configured provider allows personal use only. No API or command adds a user yet.
- **SC3. Database registry (#339).** One entry: `database_id`, `name` `default`, `owner_user_id` and `created_at`, with
  no path. `IAN-Database` may name `default`; any other value gets 404 `database_not_found`. Every response carries
  `IAN-Database: default`, and the preflight allows and exposes the header.
- **SC4. Client tokens.** `ian_` followed by 43 URL-safe characters (32 random bytes), returned once at registration.
  The store holds only its SHA-256 hash, compared in constant time.
- **SC5. Credential and launch token.** The service's credential opens only `POST /v1/clients`, `GET /v1/info` and
  `POST /v1/service/stop`. The launch token of `ian serve` holds all five scopes for the first user. The command line
  needs no token.
- **SC6. Scope of each route.** `read` for every `GET`; `analyze` for analyses, lookups, refreshes and the refresh job
  stop; `edit` for watchlist changes, `PUT /v1/users/me` and `POST /v1/workspace`; `admin` for the database care actions
  and the client changes; `engine_admin` for the service stop, as SS9 says (SV9 is corrected). A missing scope gets 403
  `scope_not_granted`, and the message names the scope.
- **SC7. Client API and commands.** `POST /v1/clients` answers 201 with the client and its token. `GET`, `PATCH` and
  `DELETE /v1/clients` list, change and remove clients; an unknown ID gets 404 `client_not_found`. A caller grants only
  scopes it holds, and only a client of the administrator holds `engine_admin`. Names need not be unique. A client's
  `origin` joins `service-origins.json` and leaves it with the last client that has it. Commands: `ian client add`,
  `list`, `scopes` and `remove`.
- **SC8. The adapter.** The engine has no rule that names an application. The adapter asks for `read` only, and the
  desktop does not offer it more; both rules go into those applications' plans.
- **SC9. The user endpoints.** `GET /v1/users/me` and `PUT /v1/users/me` (`name` and `email`, both required), with
  `ian user show` and `ian user set`. A name has 1 to 100 characters and no control character. An email has one `@`, a
  dot in the domain, no space or control character, and at most 100 characters. `/v1/sec-identity` and
  `ian sec-identity` are removed.
- **SC10. What the engine sends to SEC.** `NAME EMAIL` of the user who owns the database. Servers use only that. The
  command line puts `SEC_USER_AGENT` first. `GET /v1/info` drops `sec_identity_source`.
- **SC11. The identity migration.** `0014_users` drops `sec_identity`. The upgrade operation first copies the stored
  identity to the user, after its backup, when the user has no name and no email; the last word that holds `@` is the
  email and the words before it the name. The value is never logged. An upgrade fails without change when the store
  cannot be written.
- **SC12. Refresh origin.** A refresh started through the service records the client's name; `ian serve` keeps `api`,
  and the command line keeps `command_line`.
- **SC13. Personal-use mark.** A table in the data layer maps each `provider_id` to its license class. The mark is a
  one-row table, `personal_use_data`, in the database file, set in the same transaction as a write of data from a
  personal-use provider: the input cache, the market data cache, instrument profiles, company details and saved runs.
  `0014_users` sets it for data already stored. Nothing clears it. `GET /v1/database` shows it as
  `personal_use_data_stored`.
- **SC14. Codes and terms.** New codes `scope_not_granted` (403), `client_not_found` (404), `database_not_found` (404)
  and `user_limit_reached` (409), each with a help term. New glossary terms `user`, `client` and `scope`; the SEC
  identity entry is reworded, and `sec-identity-source` is removed.
- **SC15. Documents.** New schemas `user`, `client`, `client-list` and `client-registered`; `sec-identity` is removed;
  the info and database status documents get new versions.
- **SC16. Desktop and tests.** One desktop issue moves the desktop to `/v1/users/me` before it pins the next engine
  pre-release. Tests cover each scope rule and route scope, token hashing and once-only display, the store's lock and
  reload, the migration's split rule, the mark on each write path and in the migration, and a service that serves two
  clients with different scopes and refuses one.

## Appendix F. Version rules and workspace decisions

The decisions that SVC.4 settled on 2026-12-10, after the project owner's design. They amend three earlier records,
which stay as written above: SS12 (a request names a **workspace** and not a database), SS13 (the active sample is no
longer a setting of each client or of the database: no workspace is current, and each request names its own) and
the wording of RD6 (the user starts a new period of a workspace, whose databases form the chain; the user sees one
workspace).

- **VW1. The workspace.** A workspace is the user-facing container, owned by one user. It has a name, a kind (`user` or
  `sample`) and one or more databases, one of them current. Only the workspace is named by a client or shown to a
  user. A database is internal and keeps its predecessor link (RD6). The service store (version 2) holds the
  workspaces. A version 1 store reads with one workspace, `default`, whose ID is the ID of the `default` registry
  entry. SVC.4 builds one database for each workspace; the chain, new periods and several workspaces of kind `user`
  stay in SVC.10 and SVC.10a.
- **VW2. Sample workspaces.** No workspace is "the" sample. Any workspace of kind `sample` is one, and a user may have
  several, each with a name the client gives. Creating one makes a fresh copy of the sample the engine ships, named by
  the workspace's ID beside the user's database. Deleting one discards its copy and every change made in it. An
  erase deletes every sample workspace. Each client decides whether to create, use or offer sample workspaces, and
  how many.
- **VW3. Naming a workspace.** `IAN-Workspace: <name>` on a request picks the workspace. A request without it uses
  `default`, which the engine finds without reading the store. A name the user does not have is refused with 404
  `workspace_not_found`. The engine keeps no current workspace, so a client that shows a sample workspace remembers its
  name, and an unattended client (the assistant, the MCP adapter, a schedule) never follows another client's choice.
  Scheduled refreshes use `default`. Every response states the workspace it used with `IAN-Workspace` and its kind with
  `IAN-Workspace-Kind`. `IAN-Database` no longer selects or states anything.
- **VW4. Endpoints and commands.** `GET /v1/workspaces`, `POST /v1/workspaces` (`name` and `kind`; only `sample` can be
  created in this version) and `DELETE /v1/workspaces/{name}` (not `default`); a name has 1 to 64 letters, digits, dots,
  hyphens or underscores and starts with a letter or a digit. `POST` and `DELETE` need scope `edit`. A deletion is
  refused with `workspace_switch_refused` while any refresh runs; this is broader than "a refresh of that workspace",
  because a refresh job does not yet name its workspace. `GET` and `POST /v1/workspace` are removed without an alias:
  with no engine-side switch, a header-less request of the old desktop could not follow it. The command line acts for
  the administrator, works in `--workspace NAME` or `IAN_WORKSPACE` and otherwise in `default`, and has
  `ian workspace list`, `create NAME` and `delete NAME`. The `db` commands and the database care endpoints work on the
  user's own database, as they did before.
- **VW5. Features.** `GET /v1/info` has `features`, a sorted list of names in a closed tuple in code, pinned by a
  test: `client_tokens`, `durable_runs`, `openapi`, `refresh_queue`, `refresh_records`, `run_record`, `service`, `users`
  and `workspaces`. A later slice adds its name (`schedules`, `diagnostics`). The info document is version 8; it no
  longer has `workspace`.
- **VW6. The description.** `GET /v1/openapi.json` has scope `read` and serves the description that
  `schemas/openapi.json` holds, built by the engine from the route table. The builder moved into the package for this.
  A test checks that the served description equals the committed file.
- **VW7. `IAN-Client`.** Optional, `<name>/<version>`. A missing or malformed value is ignored and nothing is
  refused. A valid value is written to the debug log. SVC.5 logs it with each request. The header joins the request
  headers a browser page may send.
- **VW8. Deprecation and the additive rule.** The route table has an optional `deprecated` mark, which the description
  shows. No route is deprecated now. The API and usage documents state the rules of SS14. An automatic check for
  additive changes needs the `v0.2.0` description as its baseline, so the `v0.2.0` release adds it.
- **VW9. Desktop.** No desktop change in this slice. The desktop moves to `IAN-Workspace`, the workspace endpoints and
  `/v1/users/me` before it pins the next pre-release, and its exact-version check for its managed engine becomes a
  minimum-version check (SS14). The new code `workspace_not_found` replaces `database_not_found`; the plan's SVC.3
  notes above name the old one as they were written.

## Appendix G. Logs, status and diagnostic report decisions

The points that SVC.5 settled on 2026-12-10 where [SS24](#ss24-logs-and-request-identifiers),
[SS25](#ss25-health-and-status) and [SS26](#ss26-diagnostic-report) left a choice. Where this appendix and those
records differ, this appendix wins: it amends SS26 (the report needs `engine_admin`, as [SS9](#ss9-scopes) names it, and
not `admin`).

- **OB1. The request ID.** 16 random lowercase hexadecimal characters, made by the engine for each request. The engine
  ignores an ID that a client sends, so a client cannot choose what appears in the log. The ID is on every response
  as `IAN-Request-Id` (a rejected request, a preflight answer and an unexpected failure included), and a browser page
  may read the header.
- **OB2. The failure document.** `request_id` joins the failure document, which becomes version 17. It is set on every
  failure an API response carries. It is `null` in a document a command writes and in the failure of one entry inside
  a refresh job's event, because those are not answers to one request.
- **OB3. The log line.** One INFO line when a request ends, in `ian serve` and in the service alike: the request ID, the
  name the token was registered under, the application named by `IAN-Client`, the user's ID, the method, the route's
  path template, the status and the milliseconds. A path value, a query, a body, a token, a name and an email never
  reach the line, and a control character in a value a client chose is replaced, so a client cannot start a new line.
- **OB4. The status.** `GET /v1/service` has scope `read`. `running_refresh_id` and `queued_refresh_ids` come from the
  refresh queue, and `next_scheduled_run` is always `null` until SVC.7 fills it. The latest error is the latest
  request that answered with status 500 or more, kept in memory with its code, its time and its request ID. It resets
  at a restart. A refresh that failed inside a job is not a request and is not here: the refresh record holds it.
- **OB5. The credential and the command line.** The administrator credential also opens `GET /v1/service`, so that
  `ian service status` can show a running service's report without a registered client. It still opens no data.
- **OB6. The report.** The report holds the versions, the folders (a folder under the home folder written with `~`),
  the user's workspaces, the state of the user's own database, the running service's status and the last 1,000 lines of
  the log file that is open now. It does not read the older log files. The scrubbing replaces every bearer token, the
  credential, every email address and every user's name matched whole, without regard to case. It does not remove
  a part of a name that stands alone. A test pins that no token, name or email is in a report made from a log that
  holds them.
- **OB7. The command.** `ian service diagnostics` makes the report with no running service, so it helps when the
  service does not start; it asks a running service for its status through the credential. It writes a new file in the
  log folder and prints its path, unless `--output` names a file or `--json` writes the report to standard output.
  `ian service status` shows the status of a running service, and its document is version 2 with `engine`.
- **OB8. Scope of other work.** The report lists the workspaces and the state of the user's own database only. The
  state of a sample workspace's copy and of older periods of a workspace comes with SVC.10. The desktop shows the
  status and offers the report in its own unit.

## Appendix H. Request limiter decisions

The points that SVC.6 settled on 2026-12-10 where [SS30](#ss30-one-request-limiter-for-each-provider-pt9) left a
choice. Before this slice the engine had no request limiter, so this slice adds the first one.

- **RL1. The mechanism.** One limiter class, `RequestLimiter` in `data/request_limiter.py`, works for any provider. A
  caller reserves the next start time and then waits for it. A request is never refused: the caller waits.
- **RL2. The shared state.** One file for each provider, `limiters/<provider>.state` in the data folder, holds the
  earliest time at which the next request may start, in seconds since the epoch. A second file, `<provider>.state.lock`,
  holds the operating-system lock that guards the read and the write. The lock is held only while the time is read and
  written, never while a caller waits. The service, `ian serve` and the command line of one computer user share the
  files, because they share the data folder.
- **RL3. Even spacing.** Requests start at equal intervals (0.2 seconds at 5 a second), not in bursts. Idle time does
  not build up a credit, so a run never starts with a burst.
- **RL4. A bad state.** A file that is missing, empty or not a number starts again. A reserved time more than 60
  seconds ahead is a clock that moved back, so it starts again.
- **RL5. A state that cannot be used.** If the folder cannot be written or the lock is busy for 5 seconds, the limiter
  logs one warning and spaces only the requests of its own process. An analysis never fails because of the limiter.
- **RL6. The SEC share.** 5 requests a second, a constant named `SEC_EDGAR_REQUESTS_PER_SECOND` in
  `data/sec_edgar/request_rate.py`. It is not a setting: a value above 10 would break SEC's terms, and one value
  is all that is allowed ([AGENTS.md §9](../../../../../AGENTS.md)).
- **RL7. Where it applies.** The SEC adapter takes an optional limiter and makes every one of its five fetchers
  (JSON, filing, filing header, cover page and instance document) wait for it, so a fetcher that a test injects is
  limited the same way. The provider check's SEC transport waits for the same limiter. The composition root builds the
  limiter from the data folder. The adapter has no limiter when none is given, so a test does not wait.
- **RL8. Other providers.** OpenFIGI, the Bank of Canada and Yahoo Finance get no limiter in this slice. The limit of
  OpenFIGI (25 mapping requests a minute without a key) is a gap that the provider-terms unit that checks the code
  against each provider's limits closes. It needs only a new constant and a call to the same class.

## Appendix I. Schedule decisions

The points that SVC.7 settled on 2026-12-10 where [SS18](#ss18-schedules) left a choice. SS18 stands for everything this
appendix does not change.

- **SD1. What a schedule is.** One schedule for each watchlist, so a watchlist is refreshed at most once a day. It holds
  the days of the week (`mon` to `sun`, each once), a local time written `HH:MM`, and the name of an IANA time zone. It
  is stored in the table `schedules` of the workspace's database (migration `0016_schedules`), and the row is deleted
  with its watchlist. A watchlist that has no entries may have a schedule; the refresh then cannot start, and the
  scheduler logs that (SD3). The engine adds no switch to pause a schedule: a client removes it and sets it again.
- **SD2. Daylight saving time.** The time is a wall-clock time in the named zone, so it keeps its local value through a
  change. A local time that a change skips is read with the offset in force before the change, so the refresh starts an
  hour later by the wall clock. A local time that happens twice is read at its first occurrence. The engine needs the
  zone database to read a zone; the `tzdata` package that `pandas` already requires supplies it on Windows.
- **SD3. Due instants and progress.** A due instant is an instant at which a schedule says a refresh starts. Each schedule
  stores `last_handled_at`, the latest due instant that the scheduler dealt with, or the instant the schedule was set.
  Only a due instant after it can start a run, so setting or replacing a schedule never runs a time already past. At each
  look the scheduler takes the latest due instant that has passed, within eight days. If it is less than 24 hours late,
  the scheduler starts the refresh. Otherwise it skips the instant and logs it. Either way it stores the instant, so an
  instant is dealt with once and several missed days run once. A full queue ([MAX_QUEUED_REFRESHES](
  ../../../../../investment_analysis_engine/application/refresh_jobs.py)) is the one case where the scheduler stores
  nothing: it logs a warning and tries again at the next look, until the refresh is 24 hours late. Any other failure to
  start (an empty watchlist, a watchlist that cannot be read) is logged with its traceback and the instant is stored,
  because the same failure would repeat at every look. If the scheduler cannot store its progress after a refresh
  started, the next look starts one more refresh for the same instant; this needs a database write to fail between two
  steps and is accepted.
- **SD4. The scheduler.** `Scheduler` in `application/scheduler.py` runs on its own daemon thread inside the engine
  service and nowhere else: the application factory builds it when the registered clients are accepted (`clients`), and
  `run_server` starts it just before the server runs and stops it first when the server stops. It looks at the schedules
  every 30 seconds, and once at once when it starts. It starts a refresh through the same function path as a client's
  request: it takes the one gate that guards refresh starts and database care, prepares the refresh and starts the job,
  with the origin `schedule`, the default number of workers, `save` true and the provider-check choice of the service's
  launch. A scheduled refresh therefore queues behind a running one, shows in the status and gets a refresh record.
  `ian serve` has no scheduler, as SS18 says.
- **SD5. Which workspace.** The scheduler works on the context of the service, which is the user's own database: the
  workspace `default` ([VW3](#appendix-f-version-rules-and-workspace-decisions)). The schedule endpoints and commands
  work in the workspace a request or command names, as the watchlist endpoints do. A schedule set in a sample workspace
  is therefore stored and never runs; the documentation says so. The engine does not refuse it, because a sample
  workspace is a copy that a client may use to try the feature. When several users exist (SVC.11), the scheduler will
  need one context for each user's default workspace; this slice serves the one administrator.
- **SD6. The status.** `next_scheduled_run` of `GET /v1/service` is the earliest next due instant of the schedules of the
  user's own database, read from the database at each request. It is `null` when no schedule exists, when the database
  is not ready and in `ian serve`. The status document keeps its version 1, because the field was already there.
- **SD7. The API and the command line.** `GET /v1/schedules` and `GET /v1/watchlists/{watchlist_id}/schedule` have scope
  `read`. `PUT` and `DELETE` on the schedule of a watchlist have scope `edit`, as SS9 names. `PUT` sets or replaces and
  answers 200. A rejected value is `invalid_parameter` with the rules `schedule.days_empty`, `schedule.day_unknown`,
  `schedule.local_time_format` and `schedule.time_zone_unknown`. A watchlist with no schedule is 404 `schedule_not_found`.
  The documents `schedule` and `schedule-list` have version 1 and hold `days` as text values, so no code set needs a
  help term. `ian schedule list`, `show`, `set` and `remove` work on the database directly and take `--json`. The
  feature `schedules` joins `GET /v1/info`.
- **SD8. What this slice leaves out.** Several times a day, a schedule for a list of entries that belongs to no watchlist,
  a per-schedule worker count or provider choice, a pause switch, a push message when a scheduled refresh ends and a
  record of skipped runs. A client reads the outcome of a scheduled refresh from the refresh record, as for any refresh.

## Appendix J. Release 1.0.0 and the MCP adapter

The project owner approved the path to engine release 1.0.0 on 2026-12-12 (decisions N1 to N24; the
[milestone plan](../IMPLEMENTATION_PLAN.md#appendix-a-path-to-release-100-decisions) records them). For this plan:

- The first release that is not a pre-release is `1.0.0`, not `v0.2.0`. Every rule here that starts "from `v0.2.0`"
  or "until `v0.2.0`" now starts at `v1.0.0`; the appendices keep their original wording.
- The OpenAPI baseline and the check for additive changes that VW decisions planned for "the `v0.2.0` release" come
  with release `1.0.0`.
- SS23 is amended: the MCP adapter lives in the engine repository as a separate package and a separate wheel, built
  and released by the engine's tag. It imports nothing from `investment_analysis_engine`, and it reaches the engine only
  through the HTTP API, as an ordinary client with its own token. It is a work package of the milestone plan before
  release 1.0.0. Its first transport is standard input and output.
- SS20 to SS22 (remote access, SVC.9) stay undecided and are not part of release 1.0.0. SVC.10, SVC.10a and SVC.11 stay
  Deferred.

## Appendix K. The suite installer

The project owner approved the suite installer decisions on 2026-12-13 (EI1 to EI18; the
[milestone plan](../IMPLEMENTATION_PLAN.md#appendix-d-suite-installer-decisions) records them). For this plan:

- SS7 is amended: only the suite installer installs, updates or removes the engine. The desktop, the assistant and
  any later application find the installed engine through `current.json` in the runtime folder and check its version
  (SS14). They never download, install or update it. The suite installer lives in the suite repository and runs the
  engine's own `install_engine.py`.
- SS8 is unchanged in what it keeps. `ian service uninstall` comes with work package 18A (INS.1), and the suite
  installer runs it when the person removes the engine.
