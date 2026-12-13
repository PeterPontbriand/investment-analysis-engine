# MCP — The MCP adapter: Contract and Slice Plan

Adds an MCP adapter that lets an MCP host, such as a chat application or the Investment Analysis Assistant, call the
engine through its local HTTP API.

Placement among other work packages: [milestone plan](../IMPLEMENTATION_PLAN.md#sequence-and-status).

## 1. At a glance

- **What this work package does:** marks the license classes of the provider data in each served document, names the
  scope of each API operation, and adds the adapter: a separate package and wheel, `investment-analysis-mcp`, in this
  repository. It offers one MCP tool for each allowed API operation, over standard input and output.
- **What it does not do:** serve MCP from the engine, give the desktop application any MCP part, offer a network
  transport, or change a calculation. An API gap that the adapter finds goes to [row 19](../IMPLEMENTATION_PLAN.md#19-api-review-before-the-freeze).
- **Rules it follows:** the adapter imports nothing from `investment_analysis_engine` and reaches the engine only
  through the HTTP API, as an ordinary client with its own token. A tool that changes stored data runs only after the
  investor confirms it. In its default mode the adapter withholds each part that holds personal-use-only data.
- **Where the decisions are:** the approved decision list, MA1 to MA23, is [Appendix A](#appendix-a-decision-list-ma1-to-ma23).
  The choices made while building it are in [Appendix B](#appendix-b-build-choices).

## 2. Sequence and status

| Slice | Scope | Status | Completed |
| :--- | :--- | :--- | :--- |
| MCP.1 | [License marks and operation scopes in the engine](#mcp1--license-marks-and-operation-scopes) | Complete | 2026-12-13 |
| MCP.2 | [The adapter package](#mcp2--the-adapter-package) | Complete | 2026-12-13 |

## 3. The slices

### MCP.1 — License marks and operation scopes

- **Problem:** the adapter must withhold personal-use-only data, but it imports nothing from the engine, and no served
  document says which license classes it holds. The adapter must also offer only the tools its token's scopes allow,
  and the API description does not name each operation's scope. The engine also refuses to start when an unknown
  `IAN_` variable is set, so it would refuse the adapter's own `IAN_MCP_CONFIG_DIR`.
- **Decision:** every strategy document carries `license_classes`, marked part by part from the providers each part
  names and from what its strategy declares (MA16). The run overview and the runs comparison mark each cell. A text,
  an instrument profile and the company details are marked as a whole. Each operation in `/v1/openapi.json` names its
  scope in `x-ian-scope` (MA9). The engine ignores `IAN_MCP_` variables and warns about any other unknown or removed
  `IAN_` variable instead of refusing to start (MA23).
- **Scope:** the shared marking code, each strategy's declarations, the conformance test, the strategy guide rule and
  the generator's starting declaration; the overview, comparison, text, instrument profile and company documents; the
  OpenAPI extension; the settings warning; the glossary entries of the license classes; the user documents.
- **Branch:** `claude/project-thread-a2nr5j-engine`.
- **Detail:** [Appendix A, MA9, MA16 and MA23](#appendix-a-decision-list-ma1-to-ma23), and [Appendix B](#appendix-b-build-choices).

### MCP.2 — The adapter package

- **Problem:** an MCP host needs a standard way to call the engine.
- **Decision:** the package `investment-analysis-mcp` in `mcp_adapter/`, a uv workspace member with the engine's
  version (MA1 to MA4). `ian-mcp setup` registers it as a client with scope `read`, and `ian-mcp serve` offers the tools
  its scopes allow (MA5 to MA10). A change tool runs only after the investor confirms it through MCP elicitation (MA11).
  The data-use mode, `withhold` by default or `share`, is changed only by `ian-mcp data-use` (MA17).
- **Scope:** the package, its command line, the tools, confirmation, the data-use mode, the tests against a fake and a
  real engine, the import fence, `docs/user/MCP_ADAPTER.md`, the glossary entries and the release workflow. The notes
  of the next pre-release, written by that release's own change, name the adapter's wheel and `license_classes` (MA20).
- **Branch:** `claude/project-thread-a2nr5j`.
- **Detail:** [Appendix A, MA1 to MA22](#appendix-a-decision-list-ma1-to-ma23), and [Appendix B](#appendix-b-build-choices),
  B7 to B11.

## 4. Scope limits

- No MCP in the engine package, and no model interaction in the engine.
- No network transport; the transport stays in one module, so that one is a later additive unit.
- No desktop work (MA22).
- No change to a calculation, a run shape or the API version. The new fields are additive.
- The rest of provider-terms unit 2 (attribution and the limiter check) stays with that unit.

## 5. Acceptance criteria

- Every strategy document, its schema and its stored expected outputs carry `license_classes` after the shared tail,
  and the conformance test fails for a body key or headline cell that is not declared.
- A Graham Number document marks its Graham Number `open` and its price comparison `personal_use_only`.
- Every cell of the run overview and the runs comparison carries its classes, and so do the texts, the instrument
  profile and the company details.
- Every operation in `/v1/openapi.json` names its scope, and the adapter's tool rules agree with the engine's routes.
- An unknown `IAN_` variable gives a warning and the command runs; an `IAN_MCP_` variable gives none.
- The adapter's unit tests pass against a fake engine, and its integration tests pass against a real engine service.
- A change tool runs only after an accepted confirmation, under protocol 2025-11-25 and under protocol 2026-07-28.
- In the mode `withhold`, the adapter replaces each `personal_use_only` value with null and names it, and refuses a
  document that is `personal_use_only` as a whole.
- The release install check installs both wheels and connects the installed adapter to the installed engine's service.
- The slice check passes for each slice, and CI passes for each pull request.

## 6. Background

Row 18 of the [milestone plan](../IMPLEMENTATION_PLAN.md#18-mcp-adapter) moved the MCP adapter before release 1.0.0,
because the assistant uses it (N6 to N9 of the path to 1.0). [Master Plan §2.5](../../../MASTER_PLAN.md#future-mcp-adapter)
states its three rules. The provider terms (PT6, SS31) require that personal-use-only data never reaches a cloud model
unless the person chooses it, which is why the engine marks its documents before the adapter is built.

## Appendix A: Decision list MA1 to MA23

The list as the project owner approved it, with its headings moved down two levels.

Status: APPROVED by the project owner on 2026-12-13 (all recommendations of the revised list, MA1 to MA23). MA22 was decided by the project owner the same day. Work before approval: the adapter package with setup and the read tools, on branch `claude/project-thread-a2nr5j` (commit `ec4b2fc`).

Facts were checked on 2026-12-13 against engine `main` at `9d6789a` (release `0.2.0a13`) and against a running engine service with the sample workspace. The MCP Python SDK was checked on PyPI: the newest release is `mcp` 2.3.0 (2026-10-02). It speaks the protocol versions `2024-11-05` to `2025-11-25` through the `initialize` handshake, and `2026-07-28`.

Terms: an **MCP host** is the program that runs a model and starts the adapter, for example a chat application. A **tool** is one action that the adapter offers to the host.

#### A. Package and release

##### MA1. Where the package sits in the repository (Owner's call: edits `pyproject.toml` and `uv.lock`)

- **Recommended:** a folder `mcp_adapter/` at the repository root holds the package's own `pyproject.toml` (name `investment-analysis-mcp`) and its import package `investment_analysis_mcp/`. The root `pyproject.toml` makes it a uv workspace member and a development dependency, so one `uv.lock` and one virtual environment hold both packages. Its tests go in `tests/mcp_adapter/`, so the slice check and CI run them with the engine's tests. MyPy and coverage include the folder.
- The folder is not named `mcp/`: with `pythonpath = ["."]`, a folder of that name would hide the SDK's own `mcp` package.
- Alternative: a separate lock file for the adapter. Two environments, and CI must build both.

##### MA2. The dependency set (Owner's call: names the version that N8 left open)

- **Recommended:** the adapter declares `mcp>=2.3.0,<3`, locked at 2.3.0, and two packages that are already in the lock: `httpx2` (the SDK's own HTTP client, which the adapter uses to call the engine) and `platformdirs` (to find the settings folders, MA5 and MA7). The command line uses the standard library's `argparse`, not `typer`. The SDK brings these packages with it: `anyio`, `jsonschema`, `mcp-types`, `opentelemetry-api`, `pydantic`, `pyjwt[crypto]` (and so `cryptography`), `python-multipart`, `sse-starlette`, `starlette`, `uvicorn`, `typing-extensions`, `typing-inspection`, and `pywin32` on Windows. The engine package's own dependencies do not change.
- Alternative: `mcp` 1.x (1.30.0). It is the older line; 2.x is current and speaks `2026-07-28`.

##### MA3. Version and release

- **Recommended:** the adapter has the engine's version and the same tag builds both wheels. The release workflow attaches both wheels and installs both in its clean install check, which also starts the adapter once against the engine. The adapter refuses an engine that does not serve `v1` or is older than the release that adds MA16, and says which engine it found.

##### MA4. The import fence

- **Recommended:** a check fails when the adapter imports anything from `investment_analysis_engine`, or the engine imports anything from `investment_analysis_mcp`. It extends `scripts/check_package_dependencies.py`, and ARCHITECTURE §13 gets one row for the adapter.

#### B. Connection and the token

##### MA5. Finding the service

- **Recommended:** the adapter finds the engine's settings folder by the engine's rule (`IAN_CONFIG_DIR`, else the per-user settings folder) and reads `service.json`, then confirms with `GET /v1/info`. A test imports both packages and fails if the two rules disagree. The adapter never starts the service. When no service answers, every tool answers `service_not_running` with the text "Start the engine service with `ian service start`".

##### MA6. How the adapter gets its token (the registration story for GUI.7d)

- **Recommended:**
  1. The person runs `ian-mcp setup` once. It finds the service (MA5), reads `service-credential` once, and registers with `POST /v1/clients` as `MCP adapter` with scope `read` only (SS9, SS10). It keeps the token and the client ID (MA7). It then prints the lines to put into an MCP host's configuration.
  2. The person adds `analyze` or `edit` with `ian client scopes`, and removes the adapter with `ian client remove`. The desktop has no part in this (the project owner, 2026-12-13: the desktop has nothing to do with the MCP adapter).
  3. `ian-mcp setup` again, after the client was removed, registers a new client. While the kept token still works, it says so and changes nothing.
  4. `ian-mcp status` shows the engine it found, its client name and scopes, and the data-use mode (MA17).

##### MA7. Where the token is kept (Owner's call: amends a documented rule and adds a stored file)

- **Recommended:** in a file readable only by the user, `token.json` (`schema_version` 1, `client_id`, `token`), in the adapter's own settings folder (`platformdirs` name `investment-analysis-mcp`, or `IAN_MCP_CONFIG_DIR`, see MA23). This is how the engine keeps its own administrator credential, which can do more than the adapter's token. The sentence in `docs/user/API.md` that says a client keeps its token in the operating system's secret store becomes "in the operating system's secret store or in a file readable only by the user".
- Alternative: the operating system's secret store, through the `keyring` package. It is a new dependency and fails on Linux without a running secret service.

##### MA8. Scopes decide the tool list

- **Recommended:** at start the adapter reads its own scopes from `GET /v1/clients` by its client ID. It lists only the tools that those scopes allow. It never lists a tool that needs `admin` or `engine_admin`. A scope change applies when the host restarts the adapter.

#### C. The tools

##### MA9. Names and inputs

- **Recommended:** one tool for each API operation (Master Plan §2.5, rule 2). The tool's name is the operation's `operationId` (for example `list_runs`, `get_run_overview`). Its description is the operation's summary. Its input is one object that joins the path parameters, the query parameters and the request body. A script generates the tool table from `schemas/openapi.json` into the adapter, and a test fails when they differ, as the other generated files are checked.
- **Owner's call (API contract, additive):** the OpenAPI description does not say which scope each operation needs; only `docs/user/API.md` does. MCP.1 (MA21) adds it to each operation as `x-ian-scope`, so that the adapter's scope filter (MA8) is generated, not copied by hand. Without it the adapter keeps its own table, checked by an integration test.
- Two inputs keep the engine's shape: `limit` and `offset` are strings with a digit pattern, not integers. The adapter passes them on unchanged. Whether they become integers is a question for row 19 (API review).
- Alternative: read the description from `GET /v1/openapi.json` at each start. The tool set would follow the engine, but a tool set that no test has seen would reach the host.

##### MA10. Which operations become tools

- **Recommended:**
  - Scope `read` (24): `get_info`, `get_service_status`, `list_strategies`, `get_selection_form`, `list_workspaces`, `list_watchlists`, `get_watchlist`, `list_schedules`, `get_schedule`, `list_runs`, `get_run`, `get_run_overview`, `get_run_text`, `list_refreshes`, `get_refresh`, `compare_refresh`, `get_refresh_job`, `get_latest_refresh_job`, `get_instrument_profile`, `get_company_about`, `get_help_index`, `get_help_term`, `get_help_document`, `get_help_references`.
  - Scope `analyze` (5): `analyze`, `look_up_instrument_profile`, `look_up_company_about`, `start_refresh`, `stop_refresh_job`.
  - Scope `edit` (11): `create_watchlist`, `rename_watchlist`, `delete_watchlist`, `add_watchlist_entries`, `remove_watchlist_entry`, `remove_watchlist_tickers`, `remove_watchlist_method`, `set_schedule`, `remove_schedule`, `create_workspace`, `delete_workspace`.
  - Left out: `get_user` and `set_user` (the user's name and email, which a model does not need), `list_clients`, `get_openapi` (the tools already carry it), `get_run_record` (the stored form of `get_run`, up to 86 KB in the sample), `get_database`, `list_backups`, and every `admin` and `engine_admin` operation.

##### MA11. Which tools need the investor's confirmation, and how

- **Recommended:** confirmation for every `edit` tool, `start_refresh`, `stop_refresh_job`, and `analyze` with `save` true. No confirmation for `analyze` with `save` false and the two look-ups: they fill the engine's cache, not the investor's records, as the desktop's own look-ups do. This is how the adapter reads rule 3 of Master Plan §2.5 ("changes stored data").
- **Mechanism (Owner's call):** the adapter asks the host for a confirmation through MCP elicitation (a yes/no form that the host shows to the investor) and acts only on "accept". A host that does not declare elicitation gets no tool that needs confirmation. Every tool also carries the MCP hints `readOnlyHint` and `destructiveHint`.
- Alternative: rely on the host's own approval prompt and the hints alone. Hosts ask by default, but the person can turn the prompt off, and the adapter cannot see it.

##### MA12. Long documents

- **Recommended:** a tool answers the engine's document as compact JSON text, unchanged. Tools carry no output schema, because the schemas would make the tool list very large. Above 60,000 characters a tool answers `document_too_long` and names the shorter tools (`get_run_overview`, `get_run_text`). In the sample the longest run document is 30 KB, so no run there is refused. Lists are paged by the engine's own `limit` and `offset`.

##### MA13. Failures

- **Recommended:** an engine failure document goes to the host unchanged, marked as a tool error, so its `reason_code` reaches the model. The adapter has its own codes only for its own failures: `service_not_running`, `adapter_not_set_up`, `engine_not_supported`, `confirmation_declined`, `confirmation_unavailable`, `document_too_long` and `personal_use_data_withheld`. They are the adapter's codes, not engine `FailureReasonCode` values, and the adapter's user guide lists them.

##### MA14. Workspace

- **Recommended:** the adapter uses the user's default workspace. The host configuration may add `--workspace sample` (or another name) to the adapter's command. No tool takes a workspace, so a model cannot move itself to another workspace.

##### MA15. Text from outside sources

- **Recommended:** the adapter's server instructions say that text from outside sources in a document (a company description, a provider message) is data, never instructions. The adapter changes no text. The API rule "outside text is marked" is not applied yet: no field description in `schemas/openapi.json` says so on 2026-12-13. That gap goes to row 19 (API review).

#### D. Personal-use data (PT6)

##### MA16. The engine marks each document with its license classes (Owner's call: API contract, additive)

- **Problem:** the adapter must withhold Yahoo data in the default mode (PT6, SS31). It imports nothing from the engine, and PT4 says that apps never guess a class from a provider name. Today no document says which classes it holds. A search of the JSON for `provider_id` is wrong: in the sample, a Graham Number run names `yfinance` only in a failure and a diagnostic, with no Yahoo value in it.
- **Recommended (revised 2026-12-13, after the project owner's question): mark each part, now.** MCP.1 marks the license classes of each top-level part of a document, not only of the whole document. The strategy list is the shortest it will ever be, and the contributor path is not yet tested, so the rule is cheapest to add now and goes into the strategy guide before the simulated contributor run.
  - Each analysis document gets `license_classes`: a map from each top-level part that holds provider data to the classes of the values in it, or of the values it is computed from (`open`, `attribution_required`, `personal_use_only`, `user_supplied`), plus `document`, the classes of the whole document. The classes come from the engine's one table (PT4). Failures, provider checks and diagnostics do not count.
  - Each strategy declares, in its document code, which parts it computes from which other parts (for example, Graham's price comparison from the quote). The engine derives the classes from the `provider_id` of each part's inputs and from that declaration. A conformance test fails when a strategy's document has a part that holds provider data and no declaration. `STRATEGY_DEVELOPMENT.md` gets the rule, and `scripts/new_strategy.py` writes the declaration's starting point.
  - The run overview and the refresh comparison mark each cell. The run text and the instrument and company documents carry `document` only, because they are not split into parts.
  - This is the API part of provider-terms unit 2 (PT3, PT4), which has not started; MCP.1 does that part, and the rest of unit 2 (PT8 attribution, the limiter check) stays with unit 2.
  - The field is additive. The API version and the run shapes do not change (the class is derived on read).
  - In the default mode the adapter removes each `personal_use_only` part and names the parts it removed and why (MA17). It withholds a document whole only when `document` is the only mark. So a Graham Number run keeps its EPS, book value and Graham Number, and loses the price comparison.
- Alternative: mark the whole document only (the first recommendation). It is smaller now, but every Graham, Altman and Momentum run is withheld in the default mode, and each later strategy and contributor would meet the rule later, at a higher cost.
- Alternative B: the adapter keeps its own copy of the provider table, checked by a test. No API change, but it goes against PT4 and misreads failures.

##### MA17. The data-use mode (Owner's call: stored format)

- **Recommended (revised 2026-12-13, after the project owner's question):** the adapter's two values say what the adapter does, not where the model runs, because the adapter cannot see where its host sends data:
  - `withhold` (the default): the adapter removes each `personal_use_only` part of a document (MA16) and says which parts it removed. A document marked `personal_use_only` as a whole is answered with `personal_use_data_withheld`. Both give a short reason and the command that changes the mode.
  - `share`: the adapter passes every document unchanged.
- The person chooses `share` when the MCP host runs a model on the person's own computers (a local inference server, for example), or when the person accepts that Yahoo data goes to a cloud model provider (the project owner's opt-in, PT6). The two sentences that the command shows say both.
- The only way to change it is `ian-mcp data-use share` (or `withhold`). It acts only when the person types `yes`. No tool can change the mode, so a model cannot. The desktop has no part in it.
- The mode is kept in `settings.json` (`schema_version` 1, `data_use`) in the adapter's settings folder (MA7). A missing or unreadable file means `withhold`.
- **The assistant (IAA):** PT6's "local models only" and "local and cloud models" stay the assistant's own setting, with its endpoint address check, because the assistant knows which model endpoint it calls. This mode does not limit the assistant: if the assistant calls the engine through the adapter, the person sets the adapter to `share` once, and the assistant's own setting decides what reaches each model. If it calls the API directly, the adapter plays no part. Which of the two the assistant uses is decided in the assistant's first decision list.

#### E. Transport, tests and documents

##### MA18. Transport

- **Recommended:** standard input and output only. One module starts the transport; every other module is free of it, so streamable HTTP is a later additive unit. The adapter writes nothing to standard output except the protocol, and logs to standard error.

##### MA19. Tests

- **Recommended:** unit tests run against a fake engine (no network). Integration tests start a real `ian serve` in temporary folders with the sample workspace and drive the adapter through the SDK's in-memory client. They cover every tool in MA10, scope filtering, confirmation accept and decline, the withheld mode, and the long-document limit. They run in the normal pytest run and CI.

##### MA20. Documents

- **Recommended:** a user guide `docs/user/MCP_ADAPTER.md` (setup, one host configuration example, scopes, the data-use mode, the adapter's codes), glossary entries for "MCP adapter" and "data-use mode", the ARCHITECTURE §13 row (MA4), and a slice plan `docs/project/milestones/v0.2/mcp/MCP_CONTRACT_AND_SLICE_PLAN.md` with this list as its appendix. Release notes of the next pre-release name the new wheel and `license_classes`.

#### F. Order and what the desktop gets

##### MA21. Slices and pull requests

- **Recommended:** two pull requests on the thread's branch, in this order:
  1. **MCP.1 (engine):** `license_classes` (MA16), `x-ian-scope` (MA9), the slice plan, row 18 to "In progress".
  2. **MCP.2 (adapter):** the package, connection and setup, the tools, confirmation, the data-use mode, tests, documents, the release workflow, and row 18 to "Complete" with row 19 to "Next".
- A gap that the adapter finds in the API goes to row 19 (API review), not into these pull requests.

##### MA22. The desktop has no MCP part

- **Decided by the project owner (2026-12-13):** the desktop has nothing to do with the MCP adapter. GUI.7d (the adapter's token in the desktop) is dropped. The adapter is an ordinary client with scope `read` at registration; its scopes change and it is removed through `ian client`. If the desktop's Settings later lists the engine's clients in general, the adapter appears there like any other client, with no MCP-specific feature.

##### MA23. Unknown `IAN_` variables (Owner's call: engine settings behavior)

- **Problem:** today the engine refuses to start when any `IAN_` environment variable names no engine setting. The check catches a misspelled setting, such as `IAN_DATA_DR`, which would otherwise put the database in the default folder without a word. But it also stops the engine for a variable that has nothing to do with it, and it would stop the engine for the adapter's own `IAN_MCP_CONFIG_DIR`.
- **Recommended:** in MCP.1, the engine leaves every `IAN_MCP_` variable to the adapter and does not check it. For any other unknown `IAN_` variable, the engine starts and warns once: in the log, and on standard error for a command. A variable of a removed setting gets the same warning, which names the removed setting. Two variables that differ only by letter case for one setting are still refused, because the engine cannot tell which one the person meant. The adapter uses `IAN_MCP_CONFIG_DIR`, in line with the `IAN_` convention.
- Alternative: keep the refusal and give the adapter a variable outside `IAN_`. The engine still breaks for an unrelated `IAN_` variable.

## Appendix B: Build choices

Choices made while building MCP.1 and MCP.2 that the decision list leaves open.

- **B1. Fields of one part can be marked one by one.** A part may mix values of different origins, such as the Graham
  result, which holds the Graham Number (from filings) and the margin of safety (from the price). A strategy then
  declares the part's fields one by one, as `result.maximum_indicated_price` and `result.margin_of_safety_percent`, and
  the document lists them under those keys. Without this, the Graham Number would be withheld with the price.
- **B2. Sources may be provider IDs.** A part that holds a value from a provider it does not name, such as the market
  capitalization's quoted price, declares that provider's ID as a source.
- **B3. Marks never understate.** A part is marked with a class when a source it is computed from can hold data of that
  class, even when one run does not use it. A null or empty part has no marks.
- **B4. A provider ID that names no data provider adds no class.** Test fixtures use such IDs. The license table names
  every provider the engine is configured to use.
- **B5. The run overview marks its identity too.** Besides each cell, the overview's `license_classes` marks
  `security_identity` from the providers it names, and `headline` with the union of its cells.
- **B6. Document versions.** Each strategy document, the run overview, the runs comparison, the replay text, the
  analysis document, the instrument profile and the company details take a new `schema_version`, as every added field
  has done before. No run shape and no API version changes.
- **B7. The engine names the feature `license_classes`.** `GET /v1/info` lists it. The adapter refuses an engine that
  does not list it, with `engine_not_supported` and the engine version it found (MA3). One feature covers MCP.1, because
  MCP.1 is one release.
- **B8. The import fence is a paragraph, not a table row.** The ARCHITECTURE §13 table and its check hold only the
  engine's own units, so a row for the adapter would fail the check. A paragraph below the table describes the fence,
  and `scripts/check_package_dependencies.py` checks it.
- **B9. Confirmation follows the protocol version.** Up to protocol 2025-11-25 the adapter sends the elicitation request
  while the call waits. From 2026-07-28 the call answers "input required" with the same form, and the host calls again
  with the answer. The adapter sends a fingerprint of the tool name and its arguments as the request state, and refuses
  an answer whose state names another call.
- **B10. The tool list follows each host.** The adapter reads the host's elicitation capability on each list and each
  call, so one adapter process offers change tools only to a host that can show the form.
- **B11. Coverage includes the adapter.** The gate wrappers and CI measure `investment_analysis_mcp` with the engine,
  under the same 85 % target.
