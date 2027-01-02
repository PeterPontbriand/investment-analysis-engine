# Local HTTP API

`ian serve` and `ian service run` run a local HTTP interface that returns the documents the command line writes with `--json`, so another
program on the same computer can read and change watchlists, analyze a ticker, refresh a watchlist, and read saved runs and run comparisons without parsing terminal output. This
page is for the authors of such a program, called a client here. It is not reachable from another computer.

For the rules that say what may change inside `/v1`, see
[What may change in the JSON output](USAGE.md#what-may-change-in-the-json-output). Those rules apply from
engine release `v1.0.0`. The machine-readable description of
every endpoint and response is [`schemas/openapi.json`](../../schemas/openapi.json); the server does not serve it.

## Starting the server

There are two ways to run the server. `ian serve`, described here, runs a server for one client: the client starts it,
reads its port and token, and stops it. `ian service run` runs one long-lived service for each computer user, which every
application on the computer uses; see [The engine service](#the-engine-service). Both serve the same endpoints.

```bash
ian serve
```

| Option | Meaning |
| :--- | :--- |
| `--port` | The port on `127.0.0.1` to listen on, 0 to 65535. The default, 0, lets the operating system choose. |
| `--allow-origin` | An origin whose pages may call the API, given as `scheme://host` or `scheme://host:port`. Repeatable. None by default. |
| `--database-url` | A SQLite target to use instead of the configured one, validated exactly as `ian db status` validates it. |

Once the server is listening, `ian serve` writes one line of JSON to standard output and nothing else:

```json
{"port": 52714, "token": "Zq3m...u7A"}
```

The line appears only after the server has started, so a client may read it as the signal to connect. The token is new
on every launch, is never written to a file or a log, and must be sent with every request. Everything else the server
reports goes to the log file.

The server runs as one process and exits with code 0 when its standard input reaches end of file or on Ctrl+C. A request
in flight gets up to five seconds to finish. A client that starts the server should hold its standard input open and
close it to stop the server.

A [refresh job](#refresh-jobs) that is running is stopped the moment the server begins to stop, so its five seconds run
beside those of the requests and not after them. A job still running when they end is abandoned: the server writes one
line to the log saying that the refresh did not finish and that its unfinished jobs were not saved, and the process ends
at once, still with exit code 0. Jobs the refresh had already saved stay saved; a job that was running is not saved. The
job is cut short this way because a provider request has no time limit of its own, so waiting for it could keep the
process alive indefinitely.

A launch that fails writes one [failure document](#errors) to standard output and exits with code 1:

| Cause | `reason_code` | `parameters` |
| :--- | :--- | :--- |
| `--port` outside 0 to 65535 | `invalid_parameter` | `["--port"]` |
| `--allow-origin` that is not `scheme://host[:port]` | `invalid_parameter` | `["--allow-origin"]` |
| `--database-url` rejected, or naming private memory | `invalid_parameter` | `["--database-url"]` |
| The port is in use, or not permitted | `port_unavailable` | `null` |

## The engine service

`ian service run` runs the engine as one long-lived service for the computer user. Every application on the computer
uses it, and it keeps running when they close. It needs no administrator rights and sees only that user's data. It
starts in every database state, as `ian serve` does.

| Command | Does |
| :--- | :--- |
| `ian service run` | runs the service in the foreground until it is asked to stop. `--port` sets a fixed port; by default the system chooses one at each start |
| `ian service start` | starts `ian service run` in the background when no service runs, and waits up to 30 seconds until it answers |
| `ian service stop` | asks the running service to stop through `POST /v1/service/stop`, and waits until its process has ended. With `--when-idle`, it stops the service only when no refresh runs or waits, and otherwise fails with `operation_in_progress` |
| `ian service status` | says whether the service runs, where it listens, whether it starts at login, and what the service reports about itself (see [Status, logs and the diagnostic report](#status-logs-and-the-diagnostic-report)) |
| `ian service diagnostics` | makes the diagnostic report, a file to attach to a problem report; it works when no service runs |
| `ian service uninstall` | removes the engine program from the computer and keeps the data: it stops the service, removes the start at login, the entry on the `PATH` and every registered client, and deletes the [runtime folder](INSTALLATION.md#the-runtime-folder). It keeps every database, backup, setting and log. It is refused with `operation_in_progress` while a refresh runs or waits, unless `--force` is given. A second run succeeds and changes nothing |
| `ian service enable` and `disable` | set or remove the start at login (see below). They do not start or stop the service |
| `ian service origins list`, `add` and `remove` | show or change the origins whose pages may call the service |
| `ian client list`, `add`, `scopes` and `remove` | show, register, change or remove the applications that may use the service (see [Users, clients and scopes](#users-clients-and-scopes)) |
| `ian user show` and `set` | show or set your name and email (see [Users, clients and scopes](#users-clients-and-scopes)) |
| `ian schedule list`, `show`, `set` and `remove` | show, set or remove the schedule on which the service refreshes a watchlist (see [Schedules](#schedules)) |

Each `service` command except `run` takes `--json` and then writes one document: the
[service status](../../schemas/service-status.schema.json) (`running`, `service`, `login_start` and `engine`), the [diagnostic report](../../schemas/diagnostic-report.schema.json) for `diagnostics`, or for `origins`
the [service origins](../../schemas/service-origins.schema.json). `ian service stop` and `ian service status` with no
service running are not failures.

**Finding the service.** The service uses these files in the engine's settings folder, each readable only by the user:

| File | Holds |
| :--- | :--- |
| `service.json` | the [service file](../../schemas/service-file.schema.json): `schema_version` (1), `port`, `pid`, `engine_version`, `api_versions` and `started_at` (UTC). It holds no secret. The service writes it once it listens, and deletes it when it stops normally |
| `service-credential` | the administrator credential, a token presented as `Authorization: Bearer <token>`. It opens only `POST /v1/clients`, `GET /v1/info`, `GET /v1/service` and `POST /v1/service/stop`. It is created at the first start and kept across restarts. Deleting it makes the next start create a new one |
| `service-store.json` | the engine's users, its databases and the registered clients, each client with a SHA-256 hash of its token and never the token. The service reads it again when it changes, so a client registered, changed or removed by a command applies to the next request |
| `service-origins.json` | the origins whose pages may call the service: `schema_version` (1) and `origins`. The service reads it for each request that carries an `Origin` header, so a change applies with no restart |

A client reads `service.json`, then confirms with `GET /v1/info`. On its first use it reads the credential once and
registers itself with `POST /v1/clients`, which answers its own token; it keeps that token in the operating system's
secret store and uses it for every later request (see [Users, clients and scopes](#users-clients-and-scopes)). A file whose service does not
answer is left over from a process that ended without cleanup: the client starts the service with `ian service start`,
which replaces it. The service holds a lock on `service.lock` in the same folder for its whole life, and the system
releases the lock when the process ends. A second `ian service run` for the same user exits with code 1 and
`service_already_running`. `ian service start` that gets no answer in time fails with `service_start_failed`.

A page in a browser or a webview needs its origin in `service-origins.json`. A client that registers with an `origin`
adds it, and removing the last client with that origin removes it; `ian service origins add` adds one by hand. A
program that calls the service from outside a browser needs no origin.

**Stopping.** The service stops on `ian service stop`, on `POST /v1/service/stop`, on Ctrl+C or a termination signal,
and when the user logs out. The stop request answers 202 with `{"schema_version": 1, "state": "stopping"}` before the
process ends. Requests in flight and a running refresh get five seconds to finish, as for `ian serve`. A refresh that
has not ended then, and every queued refresh, is recorded as `interrupted` at the next start. `ian serve` accepts the
same request and stops in the same way.

The request takes an optional body, `{"when_idle": true}`. With it, the engine checks for a refresh that runs or waits
and stops, in one step under the gate that guards the start of a refresh, so that no refresh starts in between. When a
refresh runs or waits, the answer is 409 `operation_in_progress` and the service keeps running. Without the body, or
with `false`, the service stops at once as described. The `features` value `idle_stop` says that the engine accepts the
body. An application that updates the engine uses it, so that an update never interrupts a refresh.

**Start at login.** `ian service enable` makes the operating system start the service when the user logs in, through
its own per-user mechanism: a value named `Investment Analysis Engine` in the user's `Run` registry key on Windows
(listed in Task Manager under "Startup apps"), a LaunchAgent `io.github.peterpontbriand.investment-analysis-engine` in
the user's `Library/LaunchAgents` on macOS, and a systemd user unit `investment-analysis-engine.service` on Linux. The
start runs the Python interpreter of the engine that ran `enable` (on Windows `pythonw.exe`, so no console window
opens), and carries `IAN_CONFIG_DIR`, `IAN_DATA_DIR` and `IAN_LOG_DIR` when they were set. After the engine moves or is
updated, run `enable` again; it replaces the earlier start. A system whose mechanism is missing or refuses the change
gives `login_start_unavailable`. On macOS, a build without a signature may show the start as an unnamed background
item.

## Authentication

Every request carries a token in the `Authorization` header:

```text
Authorization: Bearer <token>
```

The token is never accepted in a path, a query string or a body. A request without a valid token gets status 401 and
`WWW-Authenticate: Bearer`, whatever its path: an unknown path is 401 too, and only a caller that presents a token
learns that a path does not exist.

The token of `ian serve` acts for the engine's user with every scope. The engine service accepts a registered client's
token, which holds the scopes it was given, and its administrator credential, which opens three endpoints only. A valid
token that lacks the scope an endpoint needs gets status 403 and `scope_not_granted`. See
[Users, clients and scopes](#users-clients-and-scopes).

Two calls of the engine service need no token: a computer that asks to connect has none (see
[Engine host](#engine-host)).

## Host and Origin

The checks run in this order, before the request is routed:

1. **Host.** The `Host` header must be exactly `127.0.0.1:<port>` or `localhost:<port>`. Anything else is `host_not_allowed`.
2. **Origin.** A request with no `Origin` header passes. A request with one must name an origin given to
   `--allow-origin`, or for the service an origin in `service-origins.json`; otherwise it is `origin_not_allowed`. Comparison is exact after lower-casing the scheme and the host.
   `*` and `null` are never accepted, so a page must be loaded from an origin other than `null`, for example a custom
   scheme or `localhost`.
3. **Preflight.** An `OPTIONS` request from an allowed origin that carries `Access-Control-Request-Method` is a
   preflight and is answered without the token: status 204, exactly the methods the endpoints declare (`GET`, `POST`,
   `PATCH`, `DELETE` and `PUT`), the headers `Authorization`, `Content-Type`, `Accept-Language`, `IAN-Workspace` and `IAN-Client` only,
   `Access-Control-Max-Age: 600`. Any other `OPTIONS` request goes through the token check and then routing like any
   other request: 405 on a known path, 404 on an unknown one.
4. **Token.** As above.

For an allowed origin every response carries `Access-Control-Allow-Origin` with that origin, `Vary: Origin` and
`Access-Control-Expose-Headers: WWW-Authenticate, IAN-Workspace, IAN-Workspace-Kind`, so a page served from another origin can read the `IAN-Workspace` and `IAN-Workspace-Kind` headers. The API never sets `Access-Control-Allow-Credentials`.

## Responses

Every body is JSON in UTF-8, written compact and in field order, with `Content-Type: application/json` and
`Cache-Control: no-store`; every response carries `no-store`, so a client never reuses one from a cache. A document has the shape the command line gives it; its whitespace and key order are not
guaranteed. Compare parsed values, not text.

Every response, a refusal and the answer to a preflight included, also carries `Content-Language`, the tag of the locale
the engine's text is in, and `Vary` naming `Accept-Language` (see [Locales](#locales)). Response headers are not part of
the contract, except `Content-Type`, `Cache-Control`, `WWW-Authenticate`, `Content-Language`, `Vary`, `IAN-Workspace`,
`IAN-Workspace-Kind` and `IAN-Request-Id`: other headers may be added, changed or removed within `/v1`.

`IAN-Workspace` and `IAN-Workspace-Kind` are on every response too, a failure and a rejected request included. They
state the workspace the request used: its name, and its kind (`user` or `sample`). See
[Workspaces](#workspaces). A request that is rejected before the engine knows its workspace states `default` and `user`.

A request names its workspace with an `IAN-Workspace` request header. A request without the header uses the workspace
`default`, which is the user's own. A name the user does not have gets status 404 and `workspace_not_found`. The engine
keeps no current workspace between requests.

`IAN-Request-Id` is on every response too, a failure and a rejected request included. It is the ID the engine gave the
request: 16 lowercase hexadecimal characters, new for each request. The engine's log line for the request names it, and
so does the `request_id` of the failure document, so a person who reports a problem can name the line. A client does not
send the header; the engine ignores one that it sends.

A client may send an `IAN-Client` request header, `<name>/<version>`, such as `desktop/1.2.0`. A name and a version
have 1 to 64 letters, digits, dots, hyphens or underscores, and a version may also have a plus sign. The engine writes a
valid value to its debug log. It never refuses a request for the header: a value that does not follow the form is ignored.

### License marks

A document that holds provider data carries `license_classes`: the [license classes](GLOSSARY.md#license-class) of
that data. A client that passes a document on, for example to a model, reads them to decide which parts it may pass.

- **A strategy document** marks each part. `license_classes.document` lists every class in the document, and
  `license_classes.parts` lists the classes of each top-level key that holds provider data. A key whose fields have
  different origins is marked field by field, as `key.field`, so that a client can keep a value computed from filings
  and remove a margin computed from a price. A key that holds no provider data is not listed.
- **A cell** of the run overview and of the runs comparison has its own `license_classes`: the classes of the data its
  value is computed from.
- **A price item** of the price document has its own `license_classes`: `document` lists every class in the item, and
  `parts` lists the classes of each field that holds a value from a data source (`price`, `quote_currency`,
  `price_date`, `observed_at` and `listing_venue`).
- **A text, an instrument profile and the company details** are marked as a whole: `parts` is empty and `document`
  covers all of the text or the document. The text of an analysis has the classes of its strategy document.

A class is `open`, `attribution_required`, `personal_use_only` or `user_supplied`. A `personal_use_only` value is for
the person who fetched it, on that person's own devices. A mark never understates: a part is marked with a class when a
source it is computed from can hold data of that class. A failure, a provider check and a diagnostic name a provider
without holding its data, so they are not marked.

## Version rules

Applications are released on their own schedules, so an application meets engines of other versions. These rules tell it
what to rely on.

- `api_versions` in `GET /v1/info` lists major versions only, such as `["v1"]`.
- From `v1.0.0`, `/v1` takes only additive changes: a new endpoint, a new optional parameter, a new field, a new
  value of an existing code set. A change that is not additive goes into a new endpoint or into `/v2`. The engine then
  serves `/v1` beside it for at least two feature releases and six months, whichever is longer.
- A field or an endpoint that is to go away is marked `deprecated` in `GET /v1/openapi.json` for the same period.
- `features` in `GET /v1/info` lists the named capabilities of the engine, sorted. An application checks for the feature
  it needs, not for an exact engine version. A later version only adds names. The names today are `client_tokens`,
  `diagnostics`, `durable_runs`, `exchange_rates`, `idle_stop`, `license_classes`, `listing_match`, `openapi`, `portfolio_analyses`, `prices`,
  `refresh_queue`, `refresh_records`, `request_ids`, `run_record`, `schedules`, `service`, `service_status`, `users` and `workspaces`. `license_classes` means that each
  document carries its [license marks](#license-marks), that each operation names its scope, and that an unknown `IAN_`
  variable gives a warning instead of stopping the engine.
- `GET /v1/openapi.json` (scope `read`) is the description of the API of this engine version, in OpenAPI 3.1. It is the
  file `schemas/openapi.json` of this version.
- A client must tolerate unknown fields, unknown values of a code set and a higher `schema_version`.

### What stays stable from `v1.0.0`

From `v1.0.0`, the engine's numbers are `1.y.z`. A release that changes only `z` holds fixes only. A release that
changes `y` adds something: an endpoint, an optional parameter, a field, a code value or a strategy. A change that is
not additive needs `2.0.0`. These stay stable across every `1.x` release, by the rules above:

1. Every `/v1` endpoint, its parameters, its documents and their `schema_version`, its failure codes, and the headers
   `IAN-Workspace`, `IAN-Request-Id` and `IAN-Client`, as `GET /v1/openapi.json` of `1.0.0` describes them.
2. The JSON Schemas in the `schemas` folder.
3. The database. Every `1.x` engine upgrades a database of an earlier `1.x` release and of a `0.2.0` pre-release, and
   makes a backup first. A sample workspace's copy is brought up to date when it is opened.
4. Saved runs. A run of shape 4, shape 5 or a later shape stays readable, and a run keeps its ID (see
   [Saved runs: what a client may rely on](#saved-runs-what-a-client-may-rely-on)).
5. The command line: the names of commands and options, and the documents that `--json` prints.
6. Settings: the keys of `settings.toml` and of `strategies/<alias>.toml`, and the `IAN_*` environment variables.
7. The service: the `ian service` and `ian client` commands, the discovery file, and client tokens with their five
   scopes.

These may change in any release, and a program must not depend on them:

- Python imports from `investment_analysis_engine`.
- The terminal text of a command. Its `--json` document is stable.
- `ian serve`, which is a tool for development and tests, and `ian evaluate`, which runs the Golden Suite.
- The content of the diagnostic report and of the log lines.
- The Golden Suite report.
- The wording of the help bundle.

`1.0.0` marks no endpoint as experimental. An endpoint that is not ready is left out.

## Errors

Every response that is not 2xx has a [failure document](../../schemas/failure.schema.json) as its body. A client branches
on `reason_code`; the HTTP status is coarse and `reason` is a message for people. `parameters` names the offending query
or path parameter, or the body field by its path (see [Request bodies](#request-bodies)). The codes only the API and `ian serve` use are `not_authenticated`, `host_not_allowed`,
`origin_not_allowed`, `endpoint_not_found`, `refresh_job_not_found`, `refresh_job_running`, `portfolio_job_not_found`, `portfolio_job_running`, `portfolio_analysis_not_found`, `help_term_not_found`,
`help_document_not_found`, `host_unreachable`, `port_unavailable`, `service_already_running`, `service_start_failed`, `login_start_unavailable`, `sample_unavailable`, `workspace_switch_refused`, `backup_not_found`, `backup_incompatible`, `database_backup_failed`, `operation_in_progress`, `scope_not_granted`, `client_not_found`, `workspace_not_found`, `workspace_name_conflict`, `user_limit_reached` and `schedule_not_found`.

| HTTP status | `reason_code` |
| :--- | :--- |
| 400 | `invalid_parameter`, `host_not_allowed`, `origin_not_allowed` |
| 401 | `not_authenticated` |
| 403 | `scope_not_granted` |
| 404 | `analysis_run_not_found`, `watchlist_not_found`, `watchlist_entry_not_found`, `refresh_job_not_found`, `portfolio_job_not_found`, `portfolio_analysis_not_found`, `help_term_not_found`, `help_document_not_found`, `instrument_profile_not_found`, `company_about_not_found`, `provider_no_data`, `backup_not_found`, `client_not_found`, `workspace_not_found`, `schedule_not_found`, `endpoint_not_found` |
| 409 | `watchlist_name_conflict`, `stored_selection_unreadable` (an add or a refresh that an unreadable entry of the watchlist refuses), `watchlist_empty` (a watchlist to refresh has no entries), `refresh_job_running`, `portfolio_job_running`, `sample_unavailable`, `workspace_name_conflict`, `workspace_switch_refused`, `backup_incompatible`, `operation_in_progress`, `user_limit_reached`, `configuration_error` |
| 429 | `provider_rate_limited` |
| 405 | `endpoint_not_found` (a method the endpoint does not declare, `HEAD` included), with an `Allow` header naming the declared method |
| 502 | `provider_unreachable`, `provider_unexpected_response`, `provider_error`, `host_unreachable` (see [Engine host](#engine-host)) |
| 503 | every `database_*` code other than `database_backup_failed`: the database is busy or not ready |
| 500 | every other code, including `database_backup_failed` and `execution_error` |

The provider codes and `configuration_error` have statuses of their own, so a client can tell a data provider's problem from a fault of the engine: `provider_no_data` is 404, `provider_rate_limited` 429 and `provider_unreachable`, `provider_unexpected_response` and `provider_error` 502. Only `POST /v1/instrument-profiles/{ticker}/lookup` answers them today, since an analysis or a refresh reports a provider failure inside its own document. A client still branches on `reason_code`.

A storage error while an endpoint reads or writes the database, after the engine has checked that the database is ready, is
reported under its own `database_*` code, with the `database` element, as a readiness failure is: a lock held past the busy
wait is `database_busy`, and every storage code answers 503. In a refresh, the failed entry carries the code.

Every failure document of an API response carries `request_id`, the same ID as the response's `IAN-Request-Id` header. It
is `null` in a failure document that a command writes and in the failure of one entry inside a refresh job's event.

An unexpected failure, whether in an endpoint or in the checks before it, is `execution_error` with a fixed message and
status 500; its detail goes to the log, next to the request ID. `port_unavailable` and `service_already_running` occur only
at launch.

When a rule rejected a value (a field of a selection, a blank name), `invalid_parameter` also carries `errors`, one
item for every rejected value in field order, each with its `rule`, `parameters`, `arguments`, `message` and `template`; `reason`
and `parameters` are the first item's. A client can place each message on its form field and translate by `rule`. The
`template` is the `message` with each parameter as a placeholder spelled as in `parameters` (`{--short-window}`) and each
value as a placeholder named as in `arguments`; parameters and arguments share one placeholder namespace, and every
placeholder is filled from the item's own `parameters` and `arguments`, so a client that fills them with its own labels
for the parameters writes the message in its own words.

A `stored_selection_unreadable` failure that names its entry also carries `unreadable`: that entry's `entry_id`,
`entry_number`, `ticker`, `method_id` and `reason`. The `reason` names no command. It is `null` for every other code. A
rejection that comes from the shape of the request (an unknown field, a wrong type, a bad ID) has `errors` `null`.

A parameter is rejected with `invalid_parameter`, naming it, when it is unknown, when it is given more than once, when it
is malformed (including an ID that is not a UUID in a path, which is never a 404), or when its value is out of range.

## Endpoints

All endpoints sit under `/v1`. A method an endpoint does not declare, `HEAD` included, is answered 405 `endpoint_not_found`.
The endpoints that read use `GET`; the actions are below.

| Path | Query parameters | Response |
| :--- | :--- | :--- |
| `/v1/info` | none | `schema_version` (8), `api_versions`, `engine_version`, `features` (see [Version rules](#version-rules)), `sec_identity_configured` (whether the user's name and email are both set), `database_id` (the identity of the user's database, null while there is no database file; see [Saved runs](#saved-runs-what-a-client-may-rely-on)), `locales` and `providers` (each data provider's `id` and `name`, the providers a provider check can name); never the name or the email. It answers in every database state |
| `/v1/strategies` | none | `schema_version` and `items`, each with `analysis`, `method` and `label` |
| `/v1/watchlists` | `limit`, `offset` | the watchlist list document: one page of watchlists, each with its entry count and latest refresh |
| `/v1/watchlists/{watchlist_id}` | none | the watchlist document: the watchlist's summary, without its entries |
| `/v1/watchlists/{watchlist_id}/entries` | `limit`, `offset` | the watchlist entries document: one page of the watchlist's entries |
| `/v1/schedules` | `limit`, `offset` | the schedule list document (see [Schedules](#schedules)) |
| `/v1/watchlists/{watchlist_id}/schedule` | none | the watchlist's schedule document (see [Schedules](#schedules)) |
| `/v1/runs` | `ticker`, `method_id`, `outcome`, `refresh_id`, `limit`, `offset` | the runs list document |
| `/v1/runs/{analysis_run_id}` | none | the saved run's own strategy document |
| `/v1/runs/{analysis_run_id}/overview` | none | the run overview document (see [Run overview](#run-overview)) |
| `/v1/runs/{analysis_run_id}/record` | none | the run record document: the stored record of the run, readable or not (see [Saved runs](#saved-runs-what-a-client-may-rely-on)) |
| `/v1/runs/{analysis_run_id}/text` | `mode` (required): `concise`, `details` or `diagnostics` | `schema_version`, `mode` and `text` |
| `/v1/refreshes` | `watchlist_id`, `limit`, `offset` | the refreshes list document (see [Refreshes list](#refreshes-list)) |
| `/v1/refreshes/{refresh_id}` | none | one refresh, as the refreshes list shows it (see [Refreshes list](#refreshes-list)) |
| `/v1/refreshes/{refresh_id}/compare` | none | the runs compare document (see [Runs comparison](#runs-comparison)) |
| `/v1/strategies/{method_id}/selection` | none | `schema_version`, `schema` and `defaults` (see [Selection forms](#selection-forms)) |
| `/v1/portfolio-strategies` | none | the portfolio strategies, in the shape of `/v1/strategies` (see [Portfolio analyses](#portfolio-analyses)) |
| `/v1/portfolio-strategies/{method_id}/selection` | none | the selection form of a portfolio strategy, in the shape of the instrument strategies' (see [Portfolio analyses](#portfolio-analyses)) |
| `/v1/portfolio-analyses` | `limit`, `offset` | the saved portfolio analyses list document (see [Portfolio analyses](#portfolio-analyses)) |
| `/v1/portfolio-analyses/{portfolio_analysis_id}` | none | one saved portfolio analysis: the strategy's document and its text |
| `/v1/portfolio-analyses/{portfolio_analysis_id}/record` | none | the stored record of a saved portfolio analysis, readable or not |
| `/v1/portfolio-analyses/{portfolio_analysis_id}/job` | `after` | the portfolio analysis job document (see [Portfolio analyses](#portfolio-analyses)) |
| `/v1/instrument-profiles/{ticker}` | none | the ticker's stored instrument profile document (see [Instrument profiles](#instrument-profiles)) |
| `/v1/company-about/{ticker}` | none | the ticker's stored company details document (see [Company details](#company-details)) |
| `/v1/prices` | `tickers` (required), `as_of`, `max_age_seconds` | the price document: the current prices, or the prices as of a date, of up to 50 tickers (see [Prices](#prices)) |
| `/v1/exchange-rates` | `start`, `end` (give both or neither) | the exchange-rate document: the newest published Bank of Canada rate, or the published rates of a range of days (see [Exchange rates](#exchange-rates)) |
| `/v1/listing-match` | `first`, `second` (both required) | the listing match document: whether two tickers are listings of one instrument (see [Listing match](#listing-match)) |
| `/v1/help` | none | the help index document (see [Help](#help)) |
| `/v1/help/terms/{term_id}` | none | one glossary term |
| `/v1/help/documents/{document_id}` | none | one help document with its sections |
| `/v1/help/references` | none | the term of every value of every code set (see [References](#references)) |
| `/v1/refreshes/{refresh_id}/job` | `after` | the refresh job document (see [Refresh jobs](#refresh-jobs)) |
| `/v1/refreshes/job` | `after` | the latest refresh job document |
| `/v1/workspaces` | none | the workspaces document (see [Workspaces](#workspaces)) |
| `/v1/openapi.json` | none | the OpenAPI 3.1 description of this API (see [Version rules](#version-rules)) |
| `/v1/users/me` | none | the user document (see [Users, clients and scopes](#users-clients-and-scopes)) |
| `/v1/clients` | none | the client list document |
| `/v1/database` | none | the database status document (see [Database care](#database-care)) |
| `/v1/database/backups` | none | the backup list document (see [Database care](#database-care)) |
| `/v1/host/connections/{request_id}` | none | the outcome of a connection request (see [Engine host](#engine-host)) |
| `/v1/host/backups` | none | the Engine host's backups (see [Engine host](#engine-host)) |
| `/v1/host/backups/{backup_id}` | none | the database file of one of the Engine host's backups |
| `/v1/host/state` | none | what travels with the Engine host's backups (see [Engine host](#engine-host)) |

On `/v1/runs`, `limit` is 1 to 100 and defaults to 20, and `offset` defaults to 0. `method_id` is the `method` value of
an item in `/v1/strategies` (for example `sma_crossover`). The document says whether more rows follow with `has_more`; there is no total.

On `/v1/watchlists`, `/v1/watchlists/{watchlist_id}/entries` and `/v1/schedules`, `limit` is 1 to 500 and defaults to
100, and `offset` defaults to 0. Each document says whether more rows follow with `has_more`. `limit`, `offset` and
`after` are integers in the OpenAPI description. A value that is not a whole number, or that is out of range, is
`invalid_parameter`.

The watchlist list holds the watchlists in the order they were created. The [watchlist document](../../schemas/watchlist.schema.json)
(`schema_version` 3) holds `watchlist_id`, `display_name`, `entry_count`, `created_at`, `updated_at` and
`latest_refresh`. It holds no entries. The [watchlist entries document](../../schemas/watchlist-entries.schema.json)
(`schema_version` 1) holds `watchlist` (the watchlist document), `items` and `has_more`. Each item holds `entry_id`,
`index`, `ticker` and `selection`. `entry_id` is the entry's stable ID: the entry keeps it when an entry before it is
removed. `index` is the entry's 1-based position, which the command line's `remove-entry` uses; it changes when an entry
before it is removed. A page that holds an entry this version cannot read is refused with 409
`stored_selection_unreadable`, and the failure names that entry in `unreadable`. The other pages are still served.

A run's outcome (`completed`, `unavailable`, `not_applicable` or `failed`) is called `outcome` everywhere: the `outcome` query
parameter filters by it and each item of the runs list carries it. The name `status` is not accepted by `/v1/runs`.

### Saved runs: what a client may rely on

These rules are for a program that keeps a reference to a saved run, such as an assistant or an evaluator.

- **The ID does not change.** A saved run's `analysis_run_id` is never changed and never used again. An upgrade, a backup and a restore keep it. A refresh's `refresh_id` follows the same rule.
- **The engine does not delete runs.** It never deletes a saved run on its own, and it has no call that deletes one run. Deleting a watchlist keeps its runs. Only `erase` removes runs, and `restore` replaces them with the runs of the backup, after a backup of the data it replaces. After either, a request for a removed run is `404` `analysis_run_not_found`. Keep your own copy of the figures that you quote.
- **Old runs stay readable from `v1.0.0`.** A change to the stored shape of a run keeps reading every shape released since `v1.0.0`, and a run is never rewritten. A run saved by an earlier pre-release can be refused with `unsupported_run_version`. This engine reads the run shapes 4 and 5; shape 4 is the one the first pre-releases wrote.
- **A refusal names the versions.** The message of `unsupported_run_version` lists each version the run stores and the versions this engine reads for it. It is text for a person. The record call below gives the same numbers as data.
- **Live observation or reconstruction.** A run with no `requested_as_of` is a live observation: the engine ran it at its `completed_at` with the data it then had. A run with a `requested_as_of` is a reconstruction, even when that date is recent, because the providers do not serve data as it was on a past day. The age of each input is in the run's own evidence.
- **A reference is the database ID with the run ID.** `database_id`, in `GET /v1/database` and `GET /v1/info`, names the user's database. The engine writes it into the database file once, so a backup, a restore and a moved file keep it. An erase deletes the file, and the next database gets a new ID. A client that holds a reference compares its `database_id` with the one the engine shows: when they differ, the run is gone with the old database, and that is different from an ID that never existed. A sample workspace has no lasting references: its runs are discarded when the workspace is deleted.
- **The record is the export of a run.** `GET /v1/runs/{analysis_run_id}/record` returns `{schema_version (1), engine_version, database_id, analysis_run_id, versions, readable, envelope}`. `envelope` is the stored record exactly as written, in the shape of its own `versions.run_schema_version`. `versions` holds the six version numbers the run stores. `readable` says whether this engine can show the run through the other run calls. The record answers for every run, including one that is `readable: false` and one of a strategy this engine no longer declares. Keep it beside your own record of the run. The engine has no import call: an imported run would claim a history the engine did not make.
- **Saved runs are smaller since shape 5.** A run saved from the shape 5 on stores its envelope compressed, about a fifth of the size or less. The calls return the same documents, so a client sees no difference. A run of shape 4 stays as written.

### Run overview

`GET /v1/runs/{analysis_run_id}/overview` gives one saved run's headline for a client that lays out its own display. The
document is `{schema_version, analysis_run_id, ticker, security_identity, outcome, completed_at, refresh_id, requested_as_of, effective_as_of, providers, strategy, headline, headline_unavailable, license_classes}`
(`schema_version` 6). `effective_as_of` is the instant the run answers for: the point in time it asked for, or the moment it ran.
`providers` lists the IDs of the data providers whose data the run used. `effective_as_of` is null and `providers` is empty when
the run has no stored result to read them from.
`strategy` and `headline` have the shapes the compare document uses, and the headline is built the same way, so a run reads the
same in both. Exactly one of `headline` and `headline_unavailable` is set. A run of a strategy this version no longer declares
is shown by what its stored row records: `strategy.declared` is false, `strategy.label` is its stored method identifier,
`strategy.term` is null, `requested_as_of` is null and `headline_unavailable` is `strategy_not_declared`. A run whose stored record
holds no result has `headline_unavailable` `no_result_stored`. The endpoint fails as `GET /v1/runs/{analysis_run_id}` does: a
run that does not exist is 404 `analysis_run_not_found`, one stored under a version this one cannot read is refused by
version, and one whose stored record is invalid is `invalid_stored_run`. The command line has no counterpart; `ian runs show`
prints the same run as text.

`security_identity` is the identity snapshot the run retained when it ran: `ticker`, `instrument_name`, `listing_venue`,
`issuer_identifier`, `instrument_identifier`, `provider_id` and `resolved_at`, each null when no provider gave one, as a strategy
document carries it. `listing_venue` is a [listing venue](#listing-venues). Show a ticker that belongs to a run with this identity and never with the ticker's current profile, which
can describe a different company after a ticker reuse. Use `/v1/instrument-profiles/{ticker}` for the ticker's current profile.

### Instrument profiles

An instrument profile says which instrument a ticker names. Two endpoints serve it, and both answer the same document, so a
client reads it once and can offer a lookup when there is nothing to show.

- `GET /v1/instrument-profiles/{ticker}` gives the ticker's current stored profile. It never contacts a data provider, so a
  popup that opens on hover can call it. It serves a stored profile even when the profile is older than the engine's
  freshness window; `refreshed_at` says when it was last checked. A ticker with no current stored profile is 404
  `instrument_profile_not_found`. A profile stored by an earlier version of the engine counts as absent and is stored again by
  the next analysis or lookup of the ticker. A profile retired by a ticker reuse is not served.
- `POST /v1/instrument-profiles/{ticker}/lookup` looks the profile up as an analysis does: the stored profile while it is
  within the freshness window, otherwise the data providers. A profile with an identity anchor is stored; one without is
  answered and not stored, so the next `GET` is still 404. It sends no body and can run while a refresh job runs. When no
  provider identifies the ticker it fails with `provider_no_data`, and a provider that failed gives its own `provider_*` code
  (`provider_unreachable`, `provider_rate_limited` or `provider_unexpected_response`); the statuses are 404, 502, 429 and
  502 ([Errors](#errors)), and a client still branches on `reason_code`. A server started without an SEC identity still looks the
  profile up, with Yahoo as the only provider; the result has no issuer identifier, so it is answered and not stored, and a
  stored profile is answered as before. A lookup is called a lookup, never a refresh, because a refresh runs a watchlist.

The ticker in the path is trimmed and upper-cased; a blank one is `invalid_parameter`. There is one ticker per request.

The document is `{schema_version, ticker, refreshed_at, instrument_name, listing_venue, issuer_identifier,
instrument_identifier, kind, quote_currency, provider_id, license_classes}` (`schema_version` 3):

```json
{
  "schema_version": 3,
  "ticker": "KO",
  "refreshed_at": "2026-11-20T14:02:12+00:00",
  "instrument_name": "Coca-Cola Co",
  "listing_venue": {"code": "nyse_group", "provider_value": "NYSE"},
  "issuer_identifier": "0000021344",
  "instrument_identifier": null,
  "kind": "equity",
  "quote_currency": "USD",
  "provider_id": "sec_edgar",
  "license_classes": {"document": ["open"], "parts": {}}
}
```

`instrument_name`, `listing_venue`, `issuer_identifier`, `instrument_identifier`, `kind` and `quote_currency` are each null
when no provider gave one. `kind` is `equity`, `etf` or `cryptocurrency`, and `GET /v1/help/references` names the glossary term
of each. `quote_currency` is the currency the listing's price is quoted in, as the provider writes it; a provider may report a
smaller unit, such as pence (`GBp`). `provider_id` is the provider of the identity; `/v1/info` lists each provider's name.
The document has no status field: it always describes a profile, and anything else is a failure. The command line writes the
same document with `ian instrument show TICKER --json`, and with `--lookup` for the lookup.

### Company details

The current description, website, country, employees, chief executive and industry of a company, as Yahoo gives them.
They are not evidence: no analysis, run, strategy or filter reads them, and a saved run never keeps them. Two endpoints
serve them, and both answer the same document.

- `GET /v1/company-about/{ticker}` gives the stored details. It never contacts a data provider, however old the details
  are; `refreshed_at` says when they were last checked. A ticker with none stored is 404 `company_about_not_found`.
- `POST /v1/company-about/{ticker}/lookup` gives the stored details while they are younger than the instrument-profile
  freshness window (`instrument_profile_ttl_seconds`; always when that is unset), and otherwise reads Yahoo and replaces
  the stored details whole, so no earlier version is kept. It sends no body, needs no SEC identity and can run while a
  refresh job runs. When Yahoo gives none of the six details it fails with `provider_no_data` and stores nothing; a
  provider that failed gives its own `provider_*` code, and a stored record is left as it was.

The ticker in the path is trimmed and upper-cased; a blank one is `invalid_parameter`.

The document is `{schema_version, ticker, refreshed_at, provider_id, description, website, country, employees,
chief_executive, industry, license_classes}` (`schema_version` 2), published as `schemas/company-about.schema.json`:

```json
{
  "schema_version": 2,
  "ticker": "KO",
  "refreshed_at": "2026-11-29T14:02:12+00:00",
  "provider_id": "yfinance",
  "description": "The Coca-Cola Company, a beverage company, manufactures, markets and sells beverages.",
  "website": "https://www.coca-colacompany.com",
  "country": "United States",
  "employees": 79100,
  "chief_executive": {"name": "James Quincey", "title": "Chairman & CEO"},
  "industry": "Beverages - Non-Alcoholic",
  "license_classes": {"document": ["personal_use_only"], "parts": {}}
}
```

Each of the six details is null when Yahoo gave none. `description` keeps its line breaks. `website` is an `http` or
`https` address. `chief_executive` is the first listed officer with a name whose title holds "chief executive" or the
word "CEO" and not the word "vice president", "VP", "deputy" or "assistant". `industry` is Yahoo's own wording; no
classification scheme is applied. `provider_id` names the data source; `/v1/info` lists each provider's name. The command
line writes the same document with `ian instrument about TICKER --json`, and with `--lookup` for the lookup.

### Prices

`GET /v1/prices` (scope `read`) gives the price of each ticker in `tickers` without running an analysis. It saves no
run and changes no record. One request holds one kind of price:

- Without `as_of`, each item holds the **current price**: the data source's current quote, never a one-day history
  download. It is reused from the engine's quote cache while the quote freshness limit allows
  (`quote_cache_ttl_seconds`, five minutes by default), the same cache and limit the analyses use. `max_age_seconds`
  can only shorten that limit: a cached price older than it is asked of the data source again. When the market is
  shut, the current price is the last close. The data source does not say when the market observed the price, so
  `price_date` and `observed_at` are `null`; `retrieved_at` says when the data source gave it. The day of retrieval is
  not the day the price belongs to: a price retrieved on a Saturday is Friday's close.
- With `as_of` (a date, `YYYY-MM-DD`, no later than today in UTC), each item holds the **price as of that date**: the
  split-adjusted close of the last finished session on or before it: adjusted for later splits, not for dividends.
  Only sessions dated before the UTC day on which the data source gave its history count as finished, because the
  row of that day can hold the latest trade of a session that has not ended. So a request for today gives the close of
  the last earlier session. When the market had no finished session on the date, `price_date` is the earlier session
  and `reason_code` is `earlier_session`. A
  ticker with no session in the 14 days up to the date is `unavailable` with `not_available_as_of`. The data source
  serves its history as it is now, so the price is not promised to be what it showed on that date. A history read
  after the date had ended is reused from the cache for as long as it is stored; `max_age_seconds` is not allowed with
  `as_of`.

`tickers` is a comma-separated list of at most 50 tickers, each trimmed and upper-cased and given once; the items keep
its order. An empty, repeated or extra ticker, a malformed date, a date in the future and `max_age_seconds` with
`as_of` are `invalid_parameter`.

A price is in the listing's own `quote_currency`, written exactly as the data source writes it, and is never
converted. The case of the code matters: a code can name a smaller unit, such as `GBp` for pence (a hundredth of
`GBP`, the pound). A client that wants both kinds of price sends two requests. A price that cannot be found is an item with
`outcome` `unavailable`, a `reason_code` and a `reason`; it is never zero, and it never fails the request or the other
items. The reason codes are `provider_no_data` (the data source has no price for the ticker, such as an unknown
ticker), the provider failure codes (`provider_unreachable`, `provider_rate_limited`, `provider_unexpected_response`,
`provider_error`), `quote_timing_unusable` and `not_available_as_of`.

Each item says where its price came from: `provider_id`, `retrieved_at` (when the data source gave the response, however
long ago), `retrieval_age_seconds`, `source` (`cache` or `provider`), `quote_freshness` (the words the analyses use,
`historical` for an as-of price) and its own `license_classes`. `listing_venue` comes from the ticker's stored
instrument profile, when one is stored; the lookup asks no data source for it.

Requests for the same price that arrive together share one call to the data source. The tickers of one request are
looked up at most four at once, and every request to Yahoo Finance waits for the engine's shared request limiter
(`yahoo_finance_requests_per_second`, see the [installation guide](INSTALLATION.md)), so a large request is slower but
never fails because of the limit. A price as of a date takes the currency from the ticker's stored instrument profile
or a cached current price when the engine holds one, and otherwise asks the data source for it. A price the engine
fetches is kept in its cache, so a later request, an analysis or a refresh can reuse it. `GET /v1/service` counts the
provider calls, the requests sent to the data source and the cache hits under `price_lookups`.

Through the [MCP adapter](MCP_ADAPTER.md) in the data-use mode `withhold`, the default, each price from a data source
whose terms allow personal use only is withheld: the item keeps its ticker, outcome, reason and data source, and its
price is null. The engine's own API never withholds a price.

The document is published as `schemas/prices.schema.json`. In this example the price is made up:

```json
{
  "schema_version": 2,
  "price_kind": "current",
  "as_of": null,
  "evaluated_at": "2026-12-20T15:00:03.120000+00:00",
  "max_retrieval_age_seconds": 300.0,
  "items": [
    {
      "ticker": "EXMPL",
      "outcome": "ok",
      "price": 123.45,
      "quote_currency": "USD",
      "price_date": null,
      "observed_at": null,
      "retrieved_at": "2026-12-20T14:58:41.000000+00:00",
      "retrieval_age_seconds": 82.12,
      "source": "cache",
      "quote_freshness": "recent_retrieval",
      "provider_id": "yfinance",
      "listing_venue": null,
      "reason_code": null,
      "reason": null,
      "license_classes": {
        "document": ["personal_use_only"],
        "parts": {
          "price": ["personal_use_only"],
          "quote_currency": ["personal_use_only"]
        }
      }
    }
  ]
}
```

`ian prices TICKER... [--as-of DATE] [--max-age-seconds N] [--json]` gives the same document on the command line.

### Listing match

`GET /v1/listing-match?first=DLR.TO&second=DLR-U.TO` (scope `read`) says whether two tickers are listings of one
instrument. The `answer` is `same`, `different` or `unknown`. An `unknown` answer has a `reason_code`, so ask the user.
The answer comes from OpenFIGI's share-class identifiers, never from names:

- `same`: both tickers have one identifier.
- `different`: both are company shares, common stock or depositary receipts, and their identifiers differ.
- `unknown`: every other case. Two differing identifiers of a fund give `unknown` with `fund_identifiers_differ`,
  because some funds give their two currency listings different identifiers. The other codes are
  `ticker_form_not_supported`, `ticker_not_found`, `share_class_ambiguous`, `source_unavailable` and `source_busy`.

US tickers (no suffix) and tickers ending in `.TO`, `.V`, `.NE` or `.CN` are looked up. The answer is about today's
listings, and it does not say that one ticker replaced another. The engine sends OpenFIGI only the two tickers and
their exchange codes, at most 20 requests a minute, and stores nothing. The same ticker twice is
`invalid_parameter`. The document is published as `schemas/listing-match.schema.json`, and
`ian listing-match FIRST SECOND [--json]` gives it on the command line.

### Exchange rates

`GET /v1/exchange-rates` (scope `read`) gives the published daily rates of one series: `FXUSDCAD`, the Bank of Canada
[daily average rate](GLOSSARY.md#bank-of-canada-daily-rate) in Canadian dollars for one US dollar. It saves no run. The
engine reads only the days it has not read before and keeps them in the workspace's database, so a repeated request
needs no new read. The request has two forms:

- Without parameters, the document holds the newest rate dated before today in UTC.
- With `start` and `end` (dates written `YYYY-MM-DD`), the document holds every published rate dated from `start` to
  `end`, oldest first. `end` is no later than today in UTC, and the range spans at most 3653 days, both days counted.
  Give both parameters or neither. The series begins on 2017-01-03, so one request can return all of it. A range that
  starts earlier is not an error: its first item is the first published rate.

A day with no published rate, such as a weekend or a holiday, has no item. Each item has `rate_date`, `rate`,
`usable_from` (the day after `rate_date`, because the Bank of Canada publishes a day's rate after 16:30 Eastern Time)
and `fetched_at` (when the engine read the rate).

**Which rate applies to a date.** The endpoint lists published rates and chooses none. The rule is: the rate for a value
dated on a day is the rate dated that day, or the newest earlier one that is at most 7 days older than the day, and only
one the engine had read by then. When no such rate exists, the value cannot be converted. A client that converts values
applies this rule and cites it. The `description` of the endpoint in `GET /v1/openapi.json` states it too.

**When rates are missing or old.** The request fails only when a parameter is invalid (`invalid_parameter`). If the Bank
of Canada cannot be read for some days, the document still lists the stored rates of the request, and `reason_code` is
`exchange_rate_unavailable`. The newest rate has `reason_code` `exchange_rate_stale` when it is dated more than 7 days
before today, and no rate at all gives an empty `items` and `exchange_rate_unavailable`. Both codes have a
[glossary term](GLOSSARY.md#currency-conversion), listed by [References](#references).

The rates are Bank of Canada data. Its terms ask you to name the Bank of Canada as the source and to say when you
changed a rate. `source` is `bank_of_canada`, and `license_classes` marks `items` with `attribution_required`. Through
the [MCP adapter](MCP_ADAPTER.md), the tool `get_exchange_rates` passes the rates through in every data-use mode,
because that class does not limit use to one person.

The document is published as `schemas/exchange-rates.schema.json`. In this example the rates are made up:

```json
{
  "schema_version": 1,
  "series": "FXUSDCAD",
  "base_currency": "USD",
  "quote_currency": "CAD",
  "source": "bank_of_canada",
  "rate_label": "indicative daily average",
  "range_start": "2026-12-07",
  "range_end": "2026-12-08",
  "evaluated_at": "2026-12-20T15:00:03.120000+00:00",
  "items": [
    {
      "rate_date": "2026-12-07",
      "rate": 1.4,
      "usable_from": "2026-12-08",
      "fetched_at": "2026-12-20T15:00:02.900000+00:00"
    },
    {
      "rate_date": "2026-12-08",
      "rate": 1.41,
      "usable_from": "2026-12-09",
      "fetched_at": "2026-12-20T15:00:02.900000+00:00"
    }
  ],
  "reason_code": null,
  "reason": null,
  "license_classes": {
    "document": ["attribution_required"],
    "parts": {
      "items": ["attribution_required"]
    }
  }
}
```

`ian exchange-rates [--start DATE --end DATE] [--json]` gives the same document on the command line.

### Listing venues

Every listing venue the API serves, in an instrument profile, a run overview, a strategy document's `security_identity` and
a replayed run, and the filing's venue in a price comparison's share-unit provenance, is a part with two fields:
`{"code": ..., "provider_value": ...}`. `provider_value` is the provider's own wording, as the provider reports it, which
is not necessarily the primary listing. `code` is the reviewed code the engine maps that wording to, or null when the
engine does not recognize it. The part itself is null when the source gave no venue; a filing cover that states no exchange
counts as giving none.

A code means what its source says. A source that names one exchange gets that exchange's code (`nasdaq`, `nyse`,
`nyse_arca`, `nyse_american`, `cboe_bzx`, `txse`, and the Canadian `tsx`, `tsxv`, `cboe_canada`, `cse`), and a source that names only a group of exchanges gets the group's code
(`nyse_group` for SEC's `NYSE`, `cboe` for `CBOE` or Yahoo's `Cboe US`); `otc` is the over-the-counter market. The code is
worked out each time a document is built, from the stored wording and the identity's provider, so a run or a profile saved
before a value was recognized gains its code, and a code can appear on a replay of a run that showed none before.
`GET /v1/help/references` names the glossary term of each code, and the `Listing Venue` term explains the field.

The codes are an open vocabulary: a new code is an addition within `/v1`. A client treats a code it does not know like a
null one and shows `provider_value`.

### Cell units

A headline cell that holds a number has a `unit`, one of `percent`, `points`, `multiple` or `per_share`, and a client formats
the `value` by it. A `percent` value is the percentage itself: 18.4 means 18.4 %, not 1840 %. A `per_share` amount has a
`currency`, an ISO 4217 code such as `USD`; when the run recorded no currency (an earnings per share given as an override, for
example) `currency` is null and no currency is to be assumed. Every other number has a null `currency`, and a text cell has a
null `unit` and a null `currency`.

### Refreshes list

`GET /v1/refreshes` lists past refreshes, newest activity first (ties by refresh ID, descending). A refresh's latest
activity is its end, else its latest saved run, else its start, else the time it was queued. A refresh is listed when it has
saved runs, a stored record, or both. A refresh that saves its runs leaves a record, whatever happens to it; a refresh run
with saving off leaves none and does not appear. The document is `{schema_version (3), has_more, items}`, paged like
`/v1/runs` (`limit` 1 to 100, default 20, `offset` default 0, no total). Each item has `refresh_id`, `watchlist_id`,
`watchlist_name`, `first_completed_at`, `last_completed_at`, `run_count` and `outcome_counts`, which holds one integer for
each run outcome (`completed`, `unavailable`, `not_applicable` and `failed`). These are counted from saved runs only: a
refresh that was stopped shows fewer runs, and a refresh with a record and no saved run has `run_count` 0 and null
completion times.

An item also carries the facts of the refresh's record: `origin` (`command_line`, `api`, `schedule` or the name of the client that started it),
`origin_kind` (`schedule`, `client`, `api` or `command_line`; read it to tell a scheduled refresh from one a client started),
`started_at`, `ended_at`, `end_state`, `entry_count`, `unexpected_problem_count` and `not_started_count`. `end_state` is
`queued`, `completed`, `stopped`, `failed` or `interrupted`, and `null` while the refresh runs; the vocabulary is open, so
treat a value you do not know as unfinished. `queued` is not an end: the refresh waits for the one before it. `interrupted`
means the engine stopped while the refresh was queued or running, which the next start of the engine found; its two counts
are `null`, because the engine cannot know them. `unexpected_problem_count` is how many entries stopped because of an
unexpected problem, before they produced an outcome; `not_started_count` is how many entries a stop left not started.
Every one of these fields is `null` for a refresh without a record: a refresh from before the engine stored records, which
is listed from its saved runs as before. `GET /v1/refreshes/{refresh_id}` returns one refresh as `{schema_version (2),
refresh}`, where `refresh` is the same item; an ID with no saved run and no record is 404 `analysis_run_not_found`. The
`end_state` values name glossary terms, which `GET /v1/help/references` lists.

`watchlist_name` is the name the watchlist had when the refresh ran, not its current name; read `/v1/watchlists/{watchlist_id}`
for the current one. A refresh of a list of entries, and a refresh whose stored runs name no watchlist, have a null
`watchlist_id` and `watchlist_name`; they appear only when `watchlist_id` is not given. A `watchlist_id` that matches nothing,
including a deleted watchlist's, returns an empty list rather than 404, and a malformed one is `invalid_parameter`. A deleted
watchlist's refreshes keep appearing, with their recorded name. The command line writes the same document with
`ian runs refreshes --json`.

### Runs comparison

`GET /v1/refreshes/{refresh_id}/compare` gives one refresh's saved runs as a table, and the document says which refresh it is.
Besides `schema_version` (10), `refresh_id`, `strategies` and `rows`, it carries the refresh's summary exactly as the
refreshes list gives it: `watchlist_id`, `watchlist_name`, `first_completed_at`, `last_completed_at`, `run_count`,
`outcome_counts` and the facts of the refresh's record, with the same meaning (see [Refreshes list](#refreshes-list)). The summary and the rows are read together,
so the counts always agree with the rows, and the watchlist is the one recorded when the refresh ran, whether or not any
run's record can be read. A refresh with a record and no saved run gives a table with no strategy and no row. An unknown
ID, and a refresh from before records that ran with saving off, are 404 `analysis_run_not_found`. `ian runs compare --json` writes the same document.

### Actions

| Request | Body | Success |
| :--- | :--- | :--- |
| `POST /v1/watchlists` | `name` | 201, the watchlist document |
| `PATCH /v1/watchlists/{watchlist_id}` | `name` | 200, the rename document |
| `DELETE /v1/watchlists/{watchlist_id}` | none | 200, the delete document |
| `POST /v1/watchlists/{watchlist_id}/entries` | `method_id`, `tickers`, `selection` | 200, the entries-added document |
| `DELETE /v1/watchlists/{watchlist_id}/entries/{entry_id}` | none | 200, the removal document |
| `POST /v1/watchlists/{watchlist_id}/remove-tickers` | `tickers` | 200, the removal document |
| `POST /v1/watchlists/{watchlist_id}/remove-method` | `method_id` | 200, the removal document |
| `PUT /v1/watchlists/{watchlist_id}/schedule` | `days`, `local_time`, `time_zone` | 200, the schedule document (see [Schedules](#schedules)) |
| `DELETE /v1/watchlists/{watchlist_id}/schedule` | none | 200, the removed schedule's document |
| `PUT /v1/users/me` | `name`, `email` | 200, the user document (see [Users, clients and scopes](#users-clients-and-scopes)) |
| `POST /v1/clients` | `name`, `scopes`, `origin` (optional) | 201, the client registration document, which holds the token once |
| `PATCH /v1/clients/{client_id}` | `scopes` | 200, the client document |
| `DELETE /v1/clients/{client_id}` | none | 200, the removed client's document |
| `POST /v1/database/backups` | none | 201, the backup document (see [Database care](#database-care)) |
| `DELETE /v1/database/backups/{backup_id}` | none | 200, the backup list document |
| `POST /v1/database/upgrade` | none | 200, the database upgrade document |
| `POST /v1/database/restore` | `backup_id` | 200, the database status document |
| `POST /v1/database/erase` | `delete_backups` (optional) | 200, the database status document |
| `POST /v1/analyses` | `ticker`, `method_id`, `selection`, `save`, `provider_check` | 200, the analysis document |
| `POST /v1/instrument-profiles/{ticker}/lookup` | none | 200, the instrument profile document (see [Instrument profiles](#instrument-profiles)) |
| `POST /v1/company-about/{ticker}/lookup` | none | 200, the company details document (see [Company details](#company-details)) |
| `POST /v1/refreshes` | `watchlist_id` or `entries`, `workers`, `save`, `provider_check` | 202, the refresh job document (state `queued` when a refresh runs), with a `Location` header |
| `POST /v1/refreshes/{refresh_id}/job/stop` | none (query: `after`) | 200, the refresh job document |
| `POST /v1/portfolio-analyses` | `method_id`, `selection`, `portfolio`, `save` | 202, the portfolio analysis job document (see [Portfolio analyses](#portfolio-analyses)) |
| `POST /v1/portfolio-analyses/{portfolio_analysis_id}/job/stop` | none (query: `after`) | 200, the portfolio analysis job document |
| `POST /v1/workspaces` | `name`, `kind` | 201, the workspace document (see [Workspaces](#workspaces)) |
| `DELETE /v1/workspaces/{name}` | none | 200, the workspace document |
| `POST /v1/service/stop` | none | 202, the state `stopping` (see [The engine service](#the-engine-service)) |

`entry_id` is the `entry_id` of an item of the watchlist entries document. An ID that is not a UUID is
`invalid_parameter`, and an ID that the watchlist does not hold is 404 `watchlist_entry_not_found`. Every write answers
the watchlist document of the watchlist after the write: the rename document (`schema_version` 3) holds `watchlist`, the
removal document (`schema_version` 3) holds `removed` (the number of entries removed) and `watchlist`, and the delete
document (`schema_version` 3) holds `deleted` and `watchlist`, the watchlist as it was just before the delete. A rename,
a removal and a delete read no entry, so an entry this version cannot read never stops them. Adding to a watchlist that
holds such an entry is refused with 409 `stored_selection_unreadable` and writes nothing. A delete answers `deleted`
true; the command line's `--missing-ok` has no counterpart, because a missing watchlist is 404.

`POST /v1/watchlists/{watchlist_id}/entries` adds one entry per ticker and then checks each distinct ticker once, in
order of first appearance, with the same lookup as `POST /v1/instrument-profiles/{ticker}/lookup`: a stored profile
within the freshness window answers with no request to a data provider. The entries-added document (`schema_version` 2)
holds `watchlist`, the watchlist document, and `warnings`, empty when every ticker was confirmed. A ticker is never
refused for it, and a check never makes the add fail; a duplicate, a blank ticker, an unreadable stored entry or a missing
watchlist is refused before any provider is asked. A warning holds `ticker`, `code`, `reason_code`, `arguments`,
`message` and `template`, with the `message` and `template` rules of a rule error (filling the template gives the
message). `code` is `ticker_not_recognized` (the providers answered and none identified the ticker; `reason_code` is
`null`), `ticker_not_checked` (`reason_code` is the failure that kept the ticker from being checked: a `provider_*`
code or a `database_*` code) or `ticker_not_in_sec_list` (the ticker was recognized but SEC EDGAR's ticker list does not
include it, and a strategy of a new entry for it reads SEC filings; `reason_code` is `null`, `arguments` holds `ticker`
and `strategies`, and a ticker gets at most one such warning). The warning codes are an open vocabulary, so a
new code is an addition within `/v1`. After the first `provider_unreachable`, `provider_rate_limited` or `database_*` failure the
remaining tickers are not asked, and each gets the same warning. `GET /v1/help/references` gives each warning code its
term. A refresh of entries and `POST /v1/analyses` do not check tickers; their own results report an unknown ticker.

`POST /v1/analyses` analyzes one ticker under one selection. The ticker is trimmed and upper-cased. `save` is optional
and defaults to `false`; `provider_check` is optional and defaults to the `IAN_PROVIDER_CHECK` choice the server was
launched with, as on the command line. The analysis document holds `schema_version`, `analysis_run_id` (`null` when the
run was not saved), `document` (the strategy's own document, as its command's `--json` writes it) and `text`, with the
same run as `concise`, `details` and `diagnostics` text. A run that is unavailable or failed is still 200, because
`document` reports it.

A strategy document whose run has no result (its `status` is `input_unavailable`, `not_applicable` or `provider_error`)
holds an `explanation` beside its `reason`: `needs`, `found`, `why_no_number` and `you_can`, each a text or `null`,
and `term`, always `unavailable-by-design`, the help term that explains the four parts. `explanation` is `null` when the
run has a result or its `status` is `invalid_input`. It is built from the stored run, so a run saved before it existed
has one too. A part of a run that has a result can carry the same `explanation` when the part is unavailable, and `null`
otherwise. Each of the nine tests of a Piotroski document does so. So do the three growth rates and the yield of an FCF
Growth document, and the correlation, R-squared and the standard error of a Market beta document. The documents'
`schema_version` is 16 for Momentum, 17 for Graham Number and Graham Growth, 19 for FCF Growth, 9 for Piotroski, 3 for
Altman Z-Score and 1 for Market beta. Each one also carries `license_classes` ([License marks](#license-marks)).

### Schedules

A schedule makes the engine service refresh a watchlist by itself, on chosen days at a chosen local time, so a refresh
runs while no application is open. A watchlist has at most one schedule, and a schedule names each day once, so a
watchlist is refreshed at most once a day. The schedule is stored with the watchlist in its workspace, and it goes with
the watchlist when the watchlist is deleted.

`PUT /v1/watchlists/{watchlist_id}/schedule` (scope `edit`) sets the schedule, or replaces the one the watchlist has.
The body has `days` (one or more of `mon`, `tue`, `wed`, `thu`, `fri`, `sat` and `sun`; a day named twice counts once),
`local_time` (`HH:MM` on a 24-hour clock) and `time_zone` (the name of an IANA time zone, such as `America/Toronto`).
The time is read as a wall-clock time in that zone, so it keeps its local value through a change to or from daylight
saving time. A local time that a change skips runs with the offset in force before the change, an hour later by the
wall clock; a local time that happens twice runs at its first occurrence. A value the engine refuses is
`invalid_parameter`, naming `days`, `local_time` or `time_zone`, and nothing is stored. `DELETE` (scope `edit`) removes
the schedule; refreshes already started are not affected. `GET /v1/watchlists/{watchlist_id}/schedule` and
`GET /v1/schedules` (scope `read`) read them, the list ordered by watchlist name and served one page at a time. A watchlist with no schedule is 404
`schedule_not_found`.

The [schedule document](../../schemas/schedule.schema.json) (`schema_version` 2) holds `watchlist_id`,
`watchlist_name`, `days` (in week order, Monday first), `local_time`, `time_zone`, `next_run_at`, the next instant
in UTC at which the service starts the refresh, and the three facts about the latest due time that follow. The
[list document](../../schemas/schedule-list.schema.json) (`schema_version` 3) holds `items` and `has_more`.

Only the engine service runs schedules, and only while it runs; `ian serve` runs none. It looks at the schedules every
30 seconds, so a refresh starts at most about that long after its time. A scheduled refresh goes into the same queue as
every other refresh and its record has the origin `schedule`. It refreshes the watchlist with the default number of
workers, saves its runs and uses the `IAN_PROVIDER_CHECK` choice the service was launched with. Schedules run only for
the workspace `default`: a schedule set in a sample workspace is stored with it and never runs.

A refresh that the service missed because it was off, or the computer slept, runs once when the service next starts if
it is less than 24 hours late. A later one is skipped, logged and recorded as `skipped_late`. Several missed days run once, for the latest one. A
schedule that is set or replaced never runs a time that has already passed. If the refresh queue is full, the service
tries again at its next look, until the refresh is 24 hours late. If a scheduled refresh cannot start (the watchlist
has no entries, say), the service logs it, records it as `not_started` and waits for the next scheduled time.

The schedule documents state what happened at the latest due time that the service dealt with: `last_due_at` (the due
time, in UTC), `last_due_result` (`started`, `skipped_late` or `not_started`, each with a help term) and
`last_refresh_id` (the refresh that a `started` due time began). All three are null before the first due time, and
after the schedule is set again. A client that sees `skipped_late` or `not_started` can tell the person that a
scheduled refresh did not run. A full queue is not such a case, because the service tries again. A client treats a
`last_due_result` that it does not know as `not_started`. `ian schedule list` and `show` print the same facts.

`ian schedule list`, `show WATCHLIST`, `set WATCHLIST --days mon,wed --local-time 09:30 --time-zone America/Toronto`
and `remove WATCHLIST` do the same on the command line, with `--json` for the documents. They work on the database
directly, so they need no running service; a running service reads the schedules at its next look.

### Refresh jobs

A refresh runs for minutes, so it is a job: `POST /v1/refreshes` starts one and answers 202 at once, and the client
follows it by polling. The job's ID is the refresh ID that every run it saves carries, so a client can list the saved
runs with `/v1/runs?refresh_id=` and compare them with `/v1/refreshes/{refresh_id}/compare`.

The body names exactly one of `watchlist_id` (a watchlist's ID) and `entries` (a list of `{ticker, method_id, selection}`
for a refresh that belongs to no watchlist; `selection` is read as it is for `POST /v1/analyses`). `workers` is optional
and defaults to 2 (1 to 4), `save` is optional and defaults to `true`, and `provider_check` is optional and defaults to
the choice the server was launched with: the same defaults as `ian refresh`. A watchlist is read once, when the job is
accepted; changes made to it afterwards apply to the next refresh. Every check that can be made before a job runs is made
before the 202, and its failure is the response:

| Status | `reason_code` | Cause |
| :--- | :--- | :--- |
| 400 | `invalid_parameter` | neither or both of `watchlist_id` and `entries`; a bad ID; `workers` outside 1 to 4; an empty list (rule `refresh.entries_empty`); an entry that is rejected, named by its 0-based index and field such as `entries[2].selection.short_window`, every rejected entry being listed in `errors`; an entry that repeats an earlier one, the same ticker, strategy, as-of date and options (rule `entries.duplicate`, whose `arguments` are `ticker` and `strategy`, the strategy's label) |
| 404 | `watchlist_not_found` | no watchlist has that ID |
| 409 | `watchlist_empty` | the watchlist has no entries |
| 409 | `stored_selection_unreadable` | the watchlist holds an entry this version cannot read |
| 409 | `refresh_job_running` | a job is running and 10 refreshes already wait behind it; wait for one to end, or stop one |
| 503 | `database_busy` | the database is busy |

The same ticker with the same method under a different as-of date or different options is not a duplicate. The 202 carries the job document, as a
poll at `after` 0 would give it (the events recorded so far, normally none), and a `Location` header naming the job's URL. `GET /v1/refreshes/{refresh_id}/job` returns the job (404
`refresh_job_not_found` for an ID the server does not keep), and `GET /v1/refreshes/job` returns the server's latest job,
or 404 `refresh_job_not_found` when it has started none. The server keeps the job that runs, the jobs that wait, and the
latest job that ended: when a newer job ends, the ID of the one before it is 404. The latest job is the one started or
queued last. `GET /v1/refreshes/{refresh_id}` still reads any refresh that left a record.

The job document is `{schema_version (5), refresh_id, watchlist_id, origin, origin_kind, state, totals, events, next_after, has_more,
summary, failure}`:

- `origin` is what started the refresh: `command_line`, `api`, `schedule` or the name of the client that started it. A refresh started through this
  endpoint has `api`. `origin_kind` is the kind of starter: `schedule`, `client`, `api` or `command_line`.
- `state` is one of `queued`, `running`, `stopping`, `completed`, `stopped` and `failed`; the vocabulary is open, so treat
  a value you do not know as unfinished. `queued` is the state of a job that waits for the job before it: it has no events,
  and `totals` shows every entry as `remaining`. `stopping` lasts from a stop request until the job ends. `completed` means every entry
  was started, including a job stopped after its last entry had started. `stopped` means a stop was requested and at
  least one entry was never started. `failed` means a failure after the 202, such as a database that is busy or needs
  attention when the job opens it, an unexpected exception, or an event that could not be built: the job then starts no
  more entries, the ones running finish and are saved, and the events recorded before the failure are kept. A job stopped
  while it was queued is `stopped` with a summary that has no result.
- `watchlist_id` is `null` for a refresh over `entries`.
- `totals` is `{total, admitted, finished, remaining}`: the entries in the refresh (always `admitted` plus `remaining`),
  the jobs started, the jobs finished and the jobs not yet started; `remaining` stays above zero after a stop.
- `summary` is the [refresh summary](WORKSPACE.md#refreshing-a-watchlist), provider check included, for `completed` and `stopped`, and
  `null` otherwise. `failure` is a [failure document](#errors) for `failed` and `null` otherwise; the events already
  recorded are kept either way.
- An entry whose analysis failed, or that stopped because of an unexpected problem, is still a finished entry: the event reports it in `result`, and the job is
  `completed`.

#### Events and polling

Each entry records two events, when it starts and when it finishes. An event has `sequence`, `kind` (`started` or
`finished`), `position`, `ticker`, `method_id`, `result` and `analysis`. `sequence` counts the job's events from 1 in the
order they were recorded. `position` is the entry's 0-based place in the refresh: the same as a saved run's
`batch_position` and as the index in an `entries[i]` error, and not the 1-based `entry_number` of a watchlist. Two entries
for one ticker are told apart by their position. A started event has `result` and `analysis` `null`. A finished event's
`result` is the entry as the refresh summary lists it, and its `analysis` is the document `POST /v1/analyses` returns for
the run, so a client can show a result as soon as it is in; `analysis` is `null` for an entry that stopped because of an unexpected problem. The
`provider_check` element inside a finished event's analysis is always `null`, as it is for a stored run read back,
because the refresh sends one provider check after the batch and reports it in `summary`.

`after` is the last `sequence` the client has seen; it is optional and defaults to 0, which returns every event. A
negative or non-integer value is `invalid_parameter`, and a value beyond the last sequence returns no events. The
response holds the events after `after` until adding the next one would take the events past 1,048,576 bytes, and always
holds one when one is waiting, however large. `next_after` is the last sequence returned, or `after` when none is, and
`has_more` says whether recorded events remain: a client polls again with `after` set to `next_after`, at once when
`has_more` is `true` and after a short wait otherwise, until `state` is `completed`, `stopped` or `failed`.

`POST /v1/refreshes/{refresh_id}/job/stop` asks the job to stop starting entries: the entries already running finish and
are saved as usual. A job that waits in the queue is removed from it and ends `stopped`, with every entry not started.
It is idempotent, takes the same optional `after` as a poll (a rejected `after` stops nothing), and
answers as a poll does: the job document with the events after `after`, so a client that passes on each answer's
`next_after`, the stop answer's included, sees every event exactly once. Its `state` is `stopping`, or the final state
when the job had already ended. It is 404 `refresh_job_not_found` for an ID the server does not keep. A stop never
fabricates a result for an entry that never started.

#### One job at a time, and one database

A server runs one job at a time. A refresh started while one runs waits in a queue, in order of arrival, and starts by
itself when the one before it ends; up to 10 refreshes wait, and a start past that is 409 `refresh_job_running`. A job is
running until its `state` is `completed`, `stopped` or `failed`. A workspace switch and the database care actions that
change the database are refused while a refresh or a portfolio analysis runs or waits. When the server stops, the refresh that runs is stopped
and every queued refresh ends `stopped` without starting. Requests answered at the same time, the entries of a running refresh, a second server and
the command line may all use one database: every write takes the database's write lock when it starts and waits up to
the busy timeout for it, reads never wait for writes, and a write that waits too long is `database_busy`. Requests
answered at the same time get the same answers they would get one after another. A running refresh works from the
entries it read when it was accepted, so the server's other actions proceed normally while it runs.

### Portfolio analyses

A portfolio analysis measures a whole portfolio, not one ticker. The portfolio strategies are a family of their own:
`GET /v1/portfolio-strategies` lists them and `GET /v1/portfolio-strategies/{method_id}/selection` returns the form of a
strategy's selection, in the same shapes as `/v1/strategies` and the [selection forms](#selection-forms). A `method_id`
that no portfolio strategy declares is `invalid_parameter` naming `method_id`. The only portfolio strategy today is
[Portfolio beta](strategies/PORTFOLIO_BETA.md).

An analysis reads the price history of every holding, so it is a job, as a refresh is. `POST /v1/portfolio-analyses`
starts one and answers 202 at once; the client follows it by polling. The body holds `method_id`, `selection` (optional,
read as for `POST /v1/analyses`, with its errors named `selection.<field>`), `portfolio` and `save` (optional, `false`
when absent). `portfolio` holds `return_currency` (`USD` or `CAD`), `lines` and `cash`:

- A line holds `reference` (the client's own key, unique in the portfolio and echoed in the result), `ticker` (`null` for a
  holding with no ticker, such as a bond), `currency`, `value` and, optionally, `label` and `left_out` (`true` to leave the
  line out of the calculation; it is still reported). The ticker is normalized as everywhere else.
- Every amount is **decimal text**, such as `"1250.50"`, never a JSON number, so that no digit is lost. A number is
  `invalid_parameter` naming the amount, such as `portfolio.lines[0].value`.
- A line carries its own currency, `USD` or `CAD`, and the engine converts each amount to `return_currency` with the Bank of
  Canada rate of the analysis's date. `cash` is a list with at most one amount for each currency.

Every check that can be made before a job runs is made before the 202, and its failure is the response, with no job
started: 400 `invalid_parameter` for a body, a selection or a portfolio that is rejected, 409 `portfolio_job_running` when a
job runs and 10 jobs already wait behind it, and, when `save` is `true`, 503 `database_busy` or another `database_*` code
for a database that is not ready. The 202 carries the job document as a poll at `after` 0 would give it, and a `Location`
header naming the job's URL.

The job's ID is `portfolio_analysis_id`, and it is also the ID of the saved analysis. `GET
/v1/portfolio-analyses/{portfolio_analysis_id}/job` returns the job, and `POST
/v1/portfolio-analyses/{portfolio_analysis_id}/job/stop` stops it; both take the optional `after` that a
[refresh job](#refresh-jobs) takes, and a stop is idempotent. An ID the server does not keep is 404
`portfolio_job_not_found`. A job lives in the server's memory only, so a restart forgets it; the server keeps the job that
runs, the jobs that wait and the 10 latest jobs that ended. A saved analysis is read from its own endpoint, whatever
happened to its job.

The job document is `{schema_version (1), portfolio_analysis_id, method_id, origin, state, save, saved, totals, events,
next_after, has_more, analysis, failure}`:

- `state` is one of `queued`, `running`, `stopping`, `completed`, `stopped` and `failed`; the vocabulary is open. A job
  stopped while it runs, or in the queue, is `stopped`: it has no result and saves nothing.
- `totals` is `{total, finished, remaining}`, counted in holdings: the lines with a ticker that the request did not leave
  out, the holdings read and the holdings not yet read. `total` is that count from the request until the first holding
  finishes, and the analysis's own count from then on. A refresh counts `admitted` too; a portfolio analysis reads its
  holdings in one pass and reports them as they finish, so it has none.
- An event has `sequence`, `position`, `ticker`, `finished` and `total`, and is recorded when a holding has been read.
  `after`, `next_after` and `has_more` work as for a refresh job.
- `analysis` is set when the job is `completed`: `{schema_version, portfolio_analysis_id, document, text}`, where `document`
  is the strategy's own document (its `analysis` key says which strategy) and `text` is the same analysis as text in
  every presentation mode. `saved` is `true` when the job completed and `save` was `true`. `failure` is a [failure
  document](#errors) for `failed`.

`GET /v1/portfolio-analyses` lists the saved analyses, most recently completed first, with `limit` (1 to 500, default 100)
and `offset`; each item holds `portfolio_analysis_id`, `analysis_id`, `method_id`, `outcome`, `completed_at` and
`return_currency`. `GET /v1/portfolio-analyses/{portfolio_analysis_id}` returns one analysis in the shape of the job's
`analysis`, read from its stored evidence without calculation, and `GET /v1/portfolio-analyses/{portfolio_analysis_id}/record`
returns its stored record as written, with its versions, its `readable` flag and the identity of its database, as
`/v1/runs/{analysis_run_id}/record` does for a run. An ID that no analysis has is 404 `portfolio_analysis_not_found`. An
analysis stored under a version this engine cannot read is refused by version and still has its record.

A saved analysis keeps the portfolio exactly as it was sent: every line, its currency and value, and the cash. The saved
analysis belongs to the workspace that was active when it ran. Every document of an analysis marks the license class of the
provider data in it as a whole, so a client that must not pass on personal-use data withholds the whole document.

A portfolio analysis runs on the same lane as a refresh: one job at a time, whatever its kind, and a queue of 10.

### Workspaces

A **workspace** is what a client names and a user sees: a set of watchlists, saved runs and settings. Each workspace has
one database, which the engine keeps; no document names a database or where anything is stored. The user's first
workspace is `default`, of kind `user`: the user's own data. A user may also have **sample workspaces**, of kind
`sample`. The engine ships one sample, a snapshot prepared once from a definition the engine owns, and never works on it
directly. Creating a sample workspace makes a fresh copy of it, under a name the client gives. Deleting the workspace
discards the copy and everything added to it. A user may have several sample workspaces. No workspace is "the" sample.
The user's own workspace is never touched.

A client decides whether to offer sample workspaces and how many. The engine keeps no current workspace: each request
names its workspace with the `IAN-Workspace` header, and a request without it uses `default`. A client that shows a
sample workspace remembers its name and sends it with each request. An unattended client sends no header, so it always
works on the user's own data.

| Method and path | Does |
| :--- | :--- |
| `GET /v1/workspaces` | `schema_version` (1), `items` (each with `name` and `kind`, `default` first and the rest by name) and `sample`: `available`, `definition_version` and `built_on` (the date the snapshot was prepared, `YYYY-MM-DD`) |
| `POST /v1/workspaces` | with `{"name": "demo", "kind": "sample"}`, makes a fresh copy of the shipped sample under that name. Answers 201 with the workspace document, `name` and `kind`. Only `sample` can be created in this version |
| `DELETE /v1/workspaces/{name}` | deletes a sample workspace, and discards its copy. Answers the workspace document. `default` cannot be deleted |

A name has 1 to 64 letters, digits, dots, hyphens or underscores, and starts with a letter or a digit. A user cannot have
two workspaces of one name.

`available` is `false` only when this installation lacks its sample or the file is damaged; `definition_version` and
`built_on` are then `null`. A client that shows the sample's age reads `built_on`: the sample's figures are those of that
day, not today's. A sample workspace needs no network connection and no SEC identity; adding an entry to it and
refreshing it work as in the user's own workspace, and need both. A refresh runs in the workspace its request names.

`GET /v1/workspace` and `POST /v1/workspace`, which switched the one workspace of the engine, are removed. This is an
incompatible change within `/v1`, allowed before the first release that is not a pre-release (`v1.0.0`) because it is
recorded: in this section and in the release notes of the next pre-release. A client that needs a sample creates a
sample workspace and sends its name.

The engine no longer builds the sample. `POST /v1/sample`, `GET /v1/sample`, `DELETE /v1/sample`, `ian sample build` and `ian sample remove`
are removed, with the failure codes `sample_build_running`, `sample_active` and `sample_build_failed`, and
`sample_not_built` is now `sample_unavailable`. See the [`0.2.0a4` release notes](../releases/0.2.0a4.md).

A workspace's record is in the engine's service store, so a change made by the command line shows in the next request a
running server answers, and the reverse. A client confirms a deletion before it sends it; the API asks for no
confirmation.

| Status | `reason_code` | Cause |
| :--- | :--- | :--- |
| 404 | `workspace_not_found` | a name the user does not have, in the header or in a path |
| 409 | `sample_unavailable` | creating a sample workspace when this installation lacks the sample or it is damaged; reinstall the engine |
| 409 | `workspace_name_conflict` | a name the user already has |
| 409 | `workspace_switch_refused` | deleting a workspace while a refresh runs |

### Users, clients and scopes

**The user.** The engine has one user, created when the engine first needs it, who is its administrator. The user owns
the user database, which the API names `default`. The user's name and email are the SEC identity: SEC asks every
program that downloads its filings to say who is asking, and the engine sends the user's name and email with each
request. They live in `service-store.json` in the settings folder, so a change applies to the next request with no
restart; a refresh already running finishes with the identity it started with.

| Method and path | Does |
| :--- | :--- |
| `GET /v1/users/me` | the [user document](../../schemas/user.schema.json): `schema_version` (1), `user_id`, `name`, `email`, `administrator` and `sec_identity_configured` |
| `PUT /v1/users/me` | with `{"name": "Your Name", "email": "your-email@example.com"}`, sets both and answers the user document |

The server trims the name and the email. It refuses a name that is empty, has more than 100 characters, or holds a
line break or another control character, and an email that is not shaped like `name@example.com` (one `@`, a domain
with a dot, no space), or has more than 100 characters. The refusal is `invalid_parameter` naming `name` or `email`, and it never contains the value. A request that
needs the identity while the name or the email is not set fails with `configuration_error`. A server never reads the
`SEC_USER_AGENT` environment variable or the settings folder's `.env` file; on the command line they still come before
the user's name and email.

An older database that stores an SEC identity gives it to the user at its upgrade (`POST /v1/database/upgrade` or
`ian db upgrade`), when the user has no name and no email yet: the last word that holds `@` becomes the email and the
words before it the name. The upgrade then drops the stored identity; the backup made before the upgrade keeps it.

The engine holds one user while one of its data providers allows personal use only: a second user is refused with
`user_limit_reached`. This version has no endpoint that adds a user.

**Clients.** A client is an application registered to use the engine service. It registers once and gets its own
token, which the engine shows that one time and keeps only as a hash. Each request it makes records its name, for
example as the origin of a refresh.

| Method and path | Does |
| :--- | :--- |
| `POST /v1/clients` | with `{"name": "Desktop", "scopes": ["read", "analyze", "edit", "admin"]}`, registers a client and answers 201 with the [registration document](../../schemas/client-registered.schema.json): `schema_version` (1), `client` and `token`. An optional `origin` (`scheme://host[:port]`) also lets the client's pages call the service |
| `GET /v1/clients` | the [client list](../../schemas/client-list.schema.json) of the caller's user, oldest first; never a token |
| `PATCH /v1/clients/{client_id}` | with `{"scopes": [...]}`, replaces the client's scopes and answers the [client document](../../schemas/client.schema.json) |
| `DELETE /v1/clients/{client_id}` | removes the client, so its token stops working at the next request, and answers its document |

The engine has no rule that names an application: any program that can read the credential file can register under
any name, so a name proves nothing. An application asks only for the scopes it needs; an adapter that lets a language
model read the engine asks for `read` only.

A client is given only scopes its registrar holds, and only a client of the administrator holds `engine_admin`; a
request that asks for more is refused with `scope_not_granted`. An unknown client is `client_not_found`. On the command
line, `ian client add NAME --scope read --scope analyze` registers a client and prints its token once, and `ian client
list`, `ian client scopes` and `ian client remove` do the rest.

**Scopes.** Each endpoint needs one scope. `GET /v1/openapi.json` names it in each operation's `x-ian-scope` field:

| Scope | Endpoints |
| :--- | :--- |
| `read` | every `GET` except the diagnostic report |
| `analyze` | `POST /v1/analyses`, the two lookups, `POST /v1/refreshes` and the stop of a refresh job |
| `edit` | the watchlist changes, `PUT /v1/users/me`, `POST /v1/workspaces` and `DELETE /v1/workspaces/{name}` |
| `admin` | the database care actions and the client changes |
| `engine_admin` | `GET /v1/service/diagnostics` and `POST /v1/service/stop` |

The token of `ian serve` holds every scope. The service's administrator credential holds every scope too, but opens
only `POST /v1/clients`, `GET /v1/info`, `GET /v1/service` and `POST /v1/service/stop`; any other endpoint answers it with
`scope_not_granted`.

### Status, logs and the diagnostic report

**The log.** The engine writes one INFO line to its log for each request, when the request ends:

```text
request 3f9a1c07b2d84e55 client=Notebook app=desktop/1.2.0 user=<user ID> GET /v1/runs/{analysis_run_id} -> 404 in 12 ms
```

The line holds the request ID, the name the caller's token was registered under (`-` when the token was not accepted),
the application and version the request's `IAN-Client` header names (`-` when it names none or is malformed), the ID of
the user it acts for (`-` likewise), the method, the route's path template, the status and the time taken in
milliseconds. The path is the template, so no value from the path, no query, no body, no token, no user name and no
email address reaches the log. The engine's own failures are logged in full, with their traceback, near the line.

**The status.** `GET /v1/service` (scope `read`) answers the [engine status](../../schemas/engine-status.schema.json):
`schema_version` (3), `engine_version`, `started_at` (UTC), `running_refresh_id` (the refresh that runs or is stopping,
else `null`), `queued_refresh_ids` (in running order), `next_scheduled_run` (the next instant at which the service
starts a scheduled refresh, else `null`; `ian serve` runs no scheduler, so it always answers `null`) and `latest_error`. `latest_error` is `null` or holds the `reason_code`, `occurred_at` and `request_id` of the
latest request that answered with a status of 500 or more: a fault of the engine, a database that is not ready, or a
data provider that failed. A request that the caller got wrong (a status below 500) is never an error here.
`price_lookups` counts how the engine process served [prices](#prices): `provider_calls` (prices asked of a data source,
failed requests included), `provider_requests` (requests sent to a data source for prices; a price as of a date can
need two), `cache_hits` (prices reused from the cache) and `shared_requests` (requests that shared a lookup already
running). `backup_checks` reports the engine's [automatic checks of its own backups](DATABASE.md#back-up-and-restore): `enabled` (false for
`ian serve` and when `IAN_BACKUP_CHECK_ENABLED` is false), `newest_backup_at` (when the newest backup was made, else `null`),
`last_success_at` (when the latest check that passed ended, else `null`) and `failed`, a list, newest check first, of the backups that
still exist and whose latest check failed. Each entry holds `backup_id`, `checked_at` and `reason`: `integrity_failed` (SQLite's
integrity check did not pass), `unreadable` (the file could not be read) or `schema_incompatible` (the file is not a database this
engine understands: a newer engine made it, or its structure is damaged). The status resets when the engine process restarts. `ian service status` shows it for a running service.

**The diagnostic report.** `GET /v1/service/diagnostics` (scope `engine_admin`) and `ian service diagnostics` make the
[diagnostic report](../../schemas/diagnostic-report.schema.json), which a person attaches to a problem report by hand.
It holds the engine and Python versions, the operating system, the settings, data and log folders, the user's
workspaces, the state of the user's own database (or the code of the failure that stopped it being read), what the
running service reports about itself, and the last 1,000 lines of the engine's log. The engine sends it nowhere.

The report holds no token, no user name and no email address. Every bearer token, the service's credential, every email
address and every user's name (matched whole, without regard to case) is replaced in the log lines, and a folder under
the user's home folder is written with `~`. The command writes the report to a new file in the log folder and prints
its path; `--output FILE` names the file and `--json` writes the report to standard output instead. It makes the report
without a running service, in which case `service` is `null`, so it also helps when the service does not start.

### Database care

The server keeps the user's data in one database. After the engine is updated, that database may come from an older
version and need a one-time upgrade, or it may not be ready in another way (a corrupt file, one a newer version made,
one that is busy). The server starts in every database state and serves the endpoints below. An endpoint that needs
the stored data answers the database's own `database_*` code with status 503, such as `database_upgrade_required` or
`database_incompatible_schema`; one that never reads the database, such as `GET /v1/info`, the strategies and the
help, answers as usual. `GET /v1/database` answers too, except for a file that is not a readable database at all,
where it answers `database_invalid_file`. After an upgrade or a restore makes the database ready the next request
works, with no restart. The endpoints act on the user's own database whichever workspace is active, and a client never needs
a path: a backup is named by an identifier and a time.

| Method and path | Does |
| :--- | :--- |
| `GET /v1/database` | the database status document: `schema_version` (3), `state` (`ready`, `missing`, `fresh`, `upgrade_required` or `incompatible`), `current_revision`, `expected_revision`, `upgrade_needed`, `backups` (how many), `personal_use_data_stored` (whether the database has ever stored data whose terms allow personal use only; nothing clears it), `database_id` (the database's identity), `saved_runs` (how many) and `size_bytes` (the bytes the database holds on disk). The last three are null while there is no database file, and `database_id` is also null for a database from a version that wrote none. Creates and changes nothing |
| `GET /v1/database/backups` | the backup list document: `schema_version` (1) and `backups`, newest first |
| `POST /v1/database/backups` | makes a verified backup while the server runs, kept until it is deleted; 201 with the backup document: `schema_version` (1), `id`, `created_at` (UTC), `kind`, `engine_version`, `revision` and `size_bytes` |
| `DELETE /v1/database/backups/{backup_id}` | deletes one backup and answers the list of those that remain |
| `POST /v1/database/upgrade` | makes a verified backup (kind `before_upgrade`) and then upgrades; answers `schema_version` (1), `outcome` (`upgraded`, `initialized` or `ready`), `backup` (null when there was nothing to back up, as for a new database), `from_revision` and `to_revision`. If the backup fails (`database_backup_failed`) nothing is changed |
| `POST /v1/database/restore` | with `{"backup_id": "bk-20261201T120000Z"}`, makes a backup (kind `before_restore`) of the data being replaced and then replaces the database with the chosen backup; answers the status document. The sample workspace's copy is discarded, so the user's own workspace is active. A backup made before an upgrade leaves the database needing that upgrade again |
| `POST /v1/database/erase` | deletes all the user's data and every sample workspace, and cannot be undone; answers the status document, whose `state` is `missing` and whose `backups` counts those that remain. The body is optional: `{"delete_backups": true}` also deletes every backup, and a missing body or `false` keeps them, so the data can be restored from one afterwards (a backup holds everything the data held). The settings folder, with the user's name and email, is left alone. The next use creates an empty database |

The server never asks for confirmation: a client asks the user first, as for a workspace switch. Upgrade, restore and
erase are refused with `operation_in_progress` while a refresh is running. The engine keeps the newest five of the
backups it makes itself (kinds `before_upgrade` and `before_restore`) and deletes older ones; a `manual` backup stays until
it is deleted. Backups are kept beside the database, so they protect against a bad upgrade or a mistake, not against
losing the disk. Treat an unknown `state` as not ready and an unknown `kind` as a backup like any other.

| Status | `reason_code` | Cause |
| :--- | :--- | :--- |
| 404 | `backup_not_found` | no backup has that identifier |
| 409 | `backup_incompatible` | the backup was made by a newer version, or is damaged |
| 409 | `operation_in_progress` | a refresh is running |
| 500 | `database_backup_failed` | a backup could not be made or verified; nothing was changed |
| 503 | `database_busy` | another process uses the database file |
| 503 | `database_upgrade_required` | any other endpoint while the database needs its upgrade |
| 503 | `database_incompatible_schema` and the other `database_*` codes | any other endpoint while the database is not ready for that reason |

### Engine host

One of the user's computers can be the **Engine host**. Another computer connects to it through Investment Analysis
Link, which pairs the computers, encrypts what they send and gives each a local address for the other. The engine opens
no network port. The link has no release yet.

On the Engine host, `ian host promote` offers the engine to the other computers. On another computer, `ian host use NAME`
asks to connect, where `NAME` is the host's name on the link. Both show the same six digits, and `ian host allow` on the
host answers. The other computer then uses the host's data and copies the host's backups, checking each one.
`ian host use --this-computer` switches it back to its own data. `ian host status`, `computers`, `remove`, `pull` and
`stop` show and change this.

#### Moving the Engine host

To move the host on purpose, run `ian host stop` on the old host and then `ian host promote` on the new one, which must
be connected to it. Keep the old host on until the new one has taken over. `stop` makes a last backup and waits if a
refresh or an analysis runs. `promote` restores that backup, and the other computers, the old host included, then turn
to the new host by themselves. A computer that is switched off does so when it next starts.

If the host is gone, run `ian host promote` on a connected computer. It asks the other computers for the newest backup
of the host's data, names those that did not answer and asks whether to continue. Then it backs up its own data,
restores that backup and serves it. `--backup ID` chooses an older backup and `--yes` continues without the question.
After such a failure no other computer switches by itself: run `ian host use NAME` on each one. A computer that was
connected needs no new number.

The new host takes over the old host's user, name and email, workspaces and connected computers. It keeps its own
registered applications, so no application registers again. Settings files, strategy settings included, do not travel.
`promote` refuses while another computer is the host, and it never starts from an older or empty database by itself.

A host that another computer replaced holds still. This happens when the role moved without it, for example while it
was switched off. It learns this when it starts, every 10 minutes, and when a connected computer calls it. It then serves
no other computer, its schedules wait, and `ian host status` names the computer that replaced it. It changes no data.
`ian host use NAME` turns its applications to the host's data, and `ian host use --this-computer` keeps its own, which may
be older. Either one backs up its data first. The engine never merges the two.

`ian host leave` on a connected computer deletes its credential and backup key, stops offering its copies and returns to
its own data. The copied backups stay. Run `ian host remove` on the host too.

The engine service answers these calls. `POST /v1/host/connections` takes `{"computer_name": "..."}` and answers 202 with
`request_id`, `number` and `expires_in_seconds`. `GET /v1/host/connections/{request_id}` answers `status`: `waiting`,
`allowed`, `denied` or `expired`, and on `allowed`, once, the computer's `credential` and the `backup_key`. Neither call
takes a token, and both are refused with an `Origin` header. One request waits at a time, for two minutes; a second one
is 409 `operation_in_progress`. A computer that does not offer its engine answers 404 `endpoint_not_found`.

`GET /v1/host/backups`, `/v1/host/backups/{backup_id}` and `/v1/host/state` open only for a connected computer's
credential or the backup key. An application's token gets 403 `scope_not_granted`. A connected computer answers them,
with its copies of the host's backups, to the backup key only.

A connected computer sends the failover counter it knows, and the host's name on the link, in the `IAN-Failover-Counter`
and `IAN-Failover-Host` request headers. A host that reads a higher counter than its own answers 401 from then on.

`GET /v1/host/role` takes no token and answers only `host` (whether the computer is the Engine host) and `counter`,
which rises by one at each promotion. `GET /v1/host/work` answers `busy`, whether a refresh or a portfolio analysis runs
or waits, to the service's own credential.

#### While a computer uses the Engine host

The apps keep talking to their own computer's engine service, which forwards their requests to the host. Nothing changes
in an app's requests or its token. A request can do what both the app's own token allows and the host allows: reading,
analyzing, editing, and the database's status, backups and upgrade.

- The host answers watchlists, schedules, analyses, runs, refreshes, portfolio analyses, lookups, the user's name and
  email, and the database's status, backups and upgrade.
- The computer itself answers its description, the help, application registration and the service's status and stop.
- Sample workspaces stay on their computer. A request whose `IAN-Workspace` names one is answered there, and
  `GET /v1/workspaces` lists them beside the host's own workspace.
- Restoring a backup, erasing the data and deleting a backup are refused with 403 `scope_not_granted`. They are done on
  the host.
- The computer's own schedules wait until it uses its own data again.
- If the host does not answer, or no longer accepts the computer, the request fails with 502 `host_unreachable`. The
  engine never answers it with the computer's own data.

`GET /v1/info` and `GET /v1/service` carry `connection` when the computer is connected to a host: `state`
(`configured_host`, `local` or `host_unreachable`), `engine_name`, `host_engine_version` and `host_engine_older`. While
the state is `configured_host`, `database_id` and `sec_identity_configured` of `GET /v1/info` are the host's.

Commands in a terminal would work on the computer's own data, so while its apps use a host only `ian host`,
`ian service`, `ian client`, `ian about` and help run there.

### Request bodies

A body is one JSON object with `Content-Type: application/json`; a field is optional only where the table says so. A
missing or different content type, or a body that is not one JSON object, is `invalid_parameter` with the parameter
`body`. A body is at most 1,048,576 bytes; a larger one, whatever its `Content-Length`, is `invalid_parameter` with the
parameter `body`, as is one holding `NaN`, `Infinity`, `-Infinity` or a number too large to store. An unknown field, a missing field or a field of the wrong type is `invalid_parameter` naming the field by its
path: `name`, `tickers`, `tickers[1]`, `selection.short_window`, `selection.policy.historical_horizon`. In `selection`,
`as_of` is text: `YYYY-MM-DD` (the end of that day, UTC) or an ISO 8601 timestamp with a timezone offset.

A date `as_of` is stored as the last instant of that day in UTC and served back as the date, so what you sent is what you
read: `2025-12-31` stays `2025-12-31`. A timestamp is served as given, with its offset. This holds for every as-of boundary a
document carries: a selection's `as_of`, a run's `requested_as_of` and `effective_as_of`, and a resolved input's `as_of`.
A timestamp of exactly `23:59:59.999999` in UTC cannot be told from a date and is served as the date. Times of events,
such as `completed_at` or `created_at`, are always instants.

### Selection forms

`GET /v1/strategies/{method_id}/selection` returns what a form needs. `schema` is the JSON Schema of the `selection`
fields, the same file as `schemas/selections/<alias>.schema.json`. The schemas state no default for a field the
strategy's settings fill; `defaults` gives the configured value of each, by field name, as it is now, and is an empty
object for a strategy with none. A request that leaves such a field out gets that value. A `method_id` this engine does
not declare is `invalid_parameter` naming `method_id`, as it is anywhere else.

Each field's `title` in `schema` is its label for a form, in the default locale, and a field has the same title in every
strategy that has it. The nested `policy` group and its fields carry titles too. The field's `description` states its unit.

### Help

The engine serves the explanations a client shows beside what it displays, as Markdown. A client renders it with a
sanitizing renderer; the engine never returns HTML.

- `GET /v1/help` returns `schema_version`, `groups` and `documents`. Each group has an `id`, a `title` and its `terms`,
  each with an `id`, a `name` and a short `definition`; each document has an `id` and a `title`. Both lists keep the order
  of the help content.
- `GET /v1/help/terms/{term_id}` returns `schema_version`, `id`, `name`, `definition`, `body` and `group`, which has an
  `id` and a `title`. `body` is empty when an entry is only a definition, so a client renders an empty `body` as nothing.
- `GET /v1/help/documents/{document_id}` returns `schema_version`, `id`, `title`, `introduction` and `sections`, each with
  an `id`, a `heading`, a `level` and its `markdown`, in file order.

Markdown is served as written. A link of the form `help:terms/<term id>` names a term and `help:documents/<document id>`
(with an optional `#<section id>`) names a document or one of its sections; the client turns them into links of its own.
Only a term ID and a document ID are stable references. A group ID and a section ID are valid only within the help
content that carries them, so a client follows them but never stores them. A term ID or document ID the engine does not
have is 404 `help_term_not_found` or `help_document_not_found`; the IDs are plain text in the path and are never
rejected as malformed.

### References

`GET /v1/help/references` returns `schema_version` and `code_sets`: for each code set the API returns, named by its
component in [`schemas/openapi.json`](../../schemas/openapi.json), a map from each value to the ID of the term that
explains it. Keys are sorted by component name, and the values of a set keep the order of the engine's table. Values that
differ only in detail share one term. A label does not appear here: a headline cell, a strategy and a selection field
carry their own `term`. A few fields name no term: `schema_version`, a headline cell's `kind`, the replay text `mode` and
the `method_id` in a path. A client must tolerate a code set or a value it does not know.

### Locales

`locales` in `/v1/info` lists the locales the engine's text is available in, each with a `tag` and a `name` in its own
language, so a client can build a language picker from it. A client states the locale it wants with `Accept-Language`;
the engine honours q-values, matches a tag case-insensitively and falls back from a longer tag to a shorter (`en-CA` to
`en`), and chooses its default locale for `*`, for a header that is absent or malformed, and for a header that names
nothing it has. It never answers 406. Every response states the locale it used in `Content-Language`, and varies on
`Accept-Language`. No document carries a locale field. A preflight may ask for the `Accept-Language` header. Only the
help content follows the locale today; the other text of the API stays in the default locale.

The documents are described by the files in [`schemas/`](../../schemas/) and by
[`schemas/openapi.json`](../../schemas/openapi.json), which also describes the documents only the API serves.
