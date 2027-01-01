# Usage Guide

This guide covers the common ways to use Investment Analysis Engine after installation. Strategy-specific formulas, assumptions, and limitations live in the individual [Analysis Strategy Guides](strategies/README.md).

## The basic command shape

Run commands in a terminal, from any folder:

```text
ian ANALYSIS [arguments] [options]
```

An [analysis strategy](GLOSSARY.md#analysis-strategy) is a deterministic analytical capability with its own inputs, methods, and result semantics. A [method](GLOSSARY.md#method) is a particular calculation within a strategy when that strategy offers more than one approach.

See all available commands:

```bash
ian --help
```

See help for a strategy:

<!-- BEGIN GENERATED strategy-help-commands: written by uv run python -m scripts.generate_strategy_docs; generated, do not edit by hand. -->
```bash
ian momentum --help
ian graham-number --help
ian graham-growth --help
ian fcf-growth --help
ian piotroski --help
ian altman --help
ian beta --help
```
<!-- END GENERATED strategy-help-commands -->

Technical operators can also run the versioned Golden Suite with `ian evaluate --help`. See [Golden Suite evaluation](#golden-suite-evaluation).

Commands work in your own [workspace](GLOSSARY.md#own-workspace) unless you name another one with `--workspace NAME` before the command name, or with the `IAN_WORKSPACE` environment variable. `ian workspace list` shows your workspaces. See [sample workspaces](WORKSPACE.md#sample-workspaces).

### What may change between versions

The documents and endpoints that other applications read follow the [version rules](API.md#version-rules) of the local API. From `v1.0.0`, a document or endpoint of `v1` takes only additive changes: a new field, a new optional parameter, a new value. A change that is not additive goes into a new endpoint or a new version, and the old one stays for at least two feature releases and six months. A document that is to go away is marked deprecated for that period. An application reads `features` in `GET /v1/info` to find out what an engine can do, and does not compare version numbers. A key you do not know, or a higher `schema_version`, is not an error: ignore what you do not know.

From `v1.0.0`, the names of commands and options and the documents that `--json` prints stay stable across every `1.x` release. The terminal text of a command may change in any release, so a script reads `--json`. `ian serve` and `ian evaluate` are not part of that promise. [What stays stable from `v1.0.0`](API.md#what-stays-stable-from-v100) lists the whole promise.

## Available analysis strategies

Browse the [Analysis Strategy Guides](strategies/README.md) for available strategies, methods, data sources, and limitations. Use `ian --help` for the commands installed in your version. The examples below illustrate common invocation patterns; they are not an exhaustive strategy inventory.

## Graham analysis

Run the Graham Number earnings-and-book-value screen:

```bash
ian graham-number KO
```

Select the separate Graham Growth Value method explicitly:

```bash
ian graham-growth KO \
    --expected-growth 5 \
    --aaa-yield 4.5
```

The two strategies use different values and have different interpretations. See the [Graham Number](strategies/GRAHAM_NUMBER.md) and [Graham Growth Value](strategies/GRAHAM_GROWTH.md) guides.

### Migrating existing Graham commands

The combined `graham` command and its `--method` / `-m` selector have been removed.
Use the method-specific command; removed invocations return a usage error.

| Previous invocation | Replacement |
| :--- | :--- |
| `ian graham KO` | `ian graham-number KO` |
| `ian graham KO --method number --bvps 20` | `ian graham-number KO --bvps 20` |
| `ian graham KO --method growth --expected-growth 5 --aaa-yield 4.5` | `ian graham-growth KO --expected-growth 5 --aaa-yield 4.5` |

Both commands accept positional `TICKER` or `--ticker` / `-t`, `--as-of`,
`--no-cache`, `--eps` / `-e`,
`--current-price` / `-p`, and one of `--details`, `--diagnostics`, or `--json`.
Only `graham-number` accepts `--bvps`. Only `graham-growth` accepts `--eps-basis`
and requires both
`--expected-growth` (aliases `--expected-growth-rate` / `-g`) and
`--aaa-yield` (aliases `--current-aaa-yield` / `-y`). Other applicable flags
and their financial meanings are unchanged.

## Momentum analysis

```bash
ian momentum AAPL
```

With custom moving-average windows:

```bash
ian momentum AAPL \
    --short-window 10 \
    --long-window 30
```

With a point-in-time boundary, bypassing the historical price cache:

```bash
ian momentum AAPL --as-of 2025-12-31 --no-cache
```

See the [Momentum Strategy Guide](strategies/MOMENTUM.md).

## Free Cash Flow & Earnings Growth analysis

```bash
ian fcf-growth MSFT
```

The default command selects the longest usable contiguous span—5, 4, then 3 elapsed years—and classifies growth using total-company FCF and diluted EPS. Both total-company and per-diluted-share FCF growth remain visible.

Request an exact historical span or select the per-share classification basis:

```bash
ian fcf-growth MSFT --growth-years 5
ian fcf-growth MSFT --classification-basis fcf-per-share
```

Control how optional forward EPS evidence is treated:

```bash
ian fcf-growth MSFT --forward-policy display-only
ian fcf-growth MSFT --forward-policy confirmation
ian fcf-growth MSFT --forward-policy hard-gate
```

The current production SEC provider may not supply forward analyst-consensus evidence. A hard gate therefore returns `INDETERMINATE` when that required evidence is unavailable. See the [Free Cash Flow & Earnings Growth Strategy Guide](strategies/FCF_GROWTH.md).

## Presentation modes

The strategies use a common progressive-disclosure convention.

### Default — concise investor view

Omit presentation switches:

```bash
ian graham-number KO
```

The default view emphasizes the result, its meaning, key source/freshness information, warnings, and limitations.

### `--details` — inspect the financial evidence

```bash
ian graham-number KO --details
```

Use this for an investor-readable explanation of inputs, measurement bases, calculations and material assumptions. Graham reports show compact input evidence and formulas; Momentum explains its observation windows and signals; FCF shows an annual calculation table. Displayed values are rounded while calculations retain full precision. Inferred values remain identified as assumptions, not reported facts.

### `--diagnostics` — inspect software resolution behavior

```bash
ian graham-number KO --diagnostics
```

Diagnostics retain complete technical provenance as well as resolution behavior: original provider fields, recursive component lineage, notes, retrieval/cache timing, identity metadata and share-context identifiers. Use this view or JSON to audit the evidence behind the shorter details report.

### `--json` — machine-readable output

```bash
ian graham-number KO --json
```

Output is always written as UTF-8, on standard output and standard error, whether it goes to a terminal, a file or another program (Python 3.15 makes this its own default). A character outside ASCII, such as a company name, is written as it is, never as a `\uXXXX` escape. If you redirect output on Windows (`> result.json`) and a program then reads the file as cp1252, the Windows ANSI code page, it shows each non-ASCII character as garbled text. Read the file as UTF-8 instead.

Every strategy document has the same header and the same tail. Keys are written in this order, not sorted:

| Part | Keys, in order | Meaning |
| :--- | :--- | :--- |
| Header | `schema_version` | The document's own version |
| | `analysis`, `method` | Which strategy and method wrote it |
| | `ticker` | The instrument |
| | `status` | Whether the calculation ran, as a calculation status (`ok`, `not_applicable`, `invalid_input`, `input_unavailable` or `provider_error`). Never a verdict |
| | `provider_failure` | Why a provider stopped the run, when the adapter classified the failure: `reason_code` and `inputs`, each failed input with its `provider_id` and `kind`. A `provider_error` status carries `provider_unreachable`, `provider_rate_limited` or `provider_unexpected_response`; an `input_unavailable` status carries it only when the provider answered and had nothing (`provider_no_data`), because a provider with nothing for a required input makes the input unavailable, not an error. `null` for every other status, and for a provider failure the adapter could not classify. It is the element the failure document carries |
| | `provider_check` | What one test request found for each provider `provider_failure` names, as a list of `provider_id` and `verdict` entries; see [After a provider failure](#after-a-provider-failure-the-first-line). `null` on success, for a failure that names no provider, and for every document `runs show --json` writes |
| | `requested_as_of` | The point in time you asked for with `--as-of`, as you gave it: a date stays `YYYY-MM-DD`; `null` means now |
| | `effective_as_of` | The boundary the analysis was evaluated at: `requested_as_of` when given, else the execution time |
| | `security_identity`, `instrument_kind` | The identity and instrument-kind evidence the run retained |
| Body | The strategy's own keys | Listed in its schema. A run that has no result holds an `explanation` beside its `reason`: `needs`, `found`, `why_no_number`, `you_can` and `term` (`unavailable-by-design`); it is `null` when the run has a result |
| Tail | `warnings`, `limitations`, `diagnostics` | Lists of strings, strings and entries |

A run that has no result explains itself under its reason, in four labeled lines, and leaves out a part that is null:

```text
Reason: Book value per share is unavailable: The preferred share count could not be resolved: SEC EDGAR gave no preferred shares outstanding for this company. Missing preferred-share data is not assumed to be zero.
What the analysis needs: The Graham Number needs book value per share: stockholders' equity, less any preferred stock, goodwill and other intangible assets, divided by the common share count.
What was found: SEC EDGAR gave no preferred share count for Example Corporation that this analysis can use.
Why there is no result: A company with no preferred stock often does not report the count at all, but a missing count can also hide preferred stock that should be subtracted. Assuming zero could overstate book value, so the Graham Number is not calculated.
What you can do: If you know the figure, enter book value per share as an override and run the analysis again.
```

A date `--as-of` is stored as the end of that day in UTC and printed back as the date (`2025-12-31`) in `requested_as_of`, `effective_as_of`,
a resolved input's `as_of` and a stored selection's `as_of` (`watchlist show --json`). A timestamp keeps its instant and offset, except that
one at exactly `23:59:59.999999` UTC cannot be told from a date and is also printed as the date.

A verdict lives in the body: Momentum's trend is `result.trend` (`BULLISH`, `BEARISH` or `UNKNOWN`), and FCF Growth's screen is `classification`.

Momentum's `status` is one of these:

- `ok` for a bullish or bearish trend.
- `input_unavailable` for an `UNKNOWN` trend, for no price at or before `--as-of`, for a failed data-quality check, and for a data source that answered with no price history (`reason_code` `provider_no_data`, as for an unknown ticker).
- `provider_error` for any other data source failure.

The `result` of the body is `null` when no calculation ran, and `reason` and `reason_code` say why. The latest data date Momentum used is `source.data_as_of`.

A Graham document's `quote` part carries `provider_failure` (`input` `current_price`, `provider_id`, `kind`) when the optional quote failed with a classified provider failure, otherwise `null`; it does not change `status`. A Graham document's body begins with `price_comparison` (`status`, `reason`, `percent`, `security_unit_evidence`, `provenance`, `quote_freshness`); its `percent` matches `result.margin_of_safety_percent`, and a comparison that was not made is `null`. A Graham document's `reason_code` sits immediately before `reason`: it is `null` exactly when `status` is `ok`, and otherwise names the cause, as each Graham guide's reason codes list.

Each strategy's document is described by a published schema in `schemas/`, named after its command (for example `schemas/momentum.schema.json`). The schema states the document's current `schema_version`. `runs show --json` writes the saved run's own strategy document, described by the same schema as the direct command's. Every key is always present: a value that is absent is `null`, not an omitted key. The document's `schema_version` is independent of the method version and of the stored result's schema version, which FCF Growth also writes (`method_version`, `result_schema_version`, directly after the header).

Quote timing distinguishes original retrieval from market observation. Filing venue evidence is separate from current identity. Momentum retains cache/provider resolution evidence and a typed crossover result. Missing numeric values remain `null`, never zero or non-standard `NaN`.

Post-parse execution failures also produce one JSON failure document with a null result, a stable `reason_code`, a `reason` message and sanitized diagnostics; the process exits with code 1. The same document is written by the workspace commands that offer `--json` (`watchlist list`, `watchlist show`, `watchlist create`, `watchlist add-selection`, `watchlist remove-entry`, `watchlist remove-ticker`, `watchlist remove-method`, `watchlist rename`, `watchlist delete`, `runs list`, `runs refreshes`, `runs show`, `runs compare`, `instrument show` and `refresh`), with `analysis`, `method` and `ticker` null. A `reason_code` value is never renamed or removed, so branch on it and not on `reason`; treat a value you do not recognise as a generic failure and read `status`. Exit code 2 means one thing: the application rejected the command line before it ran any command code. Examples are an unknown option or command, a missing argument or required option, and a value of the wrong type or outside a declared choice. The application prints usage text on standard error and no JSON. Every check a command makes on what you typed after that (the ticker, `--as-of`, the exclusive `--details`, `--diagnostics` and `--json`, a window or a policy, a watchlist name, a run ID, `--limit`, `--workers`, `--provider`, `--database-url`, `--report` and the rest) is an `invalid_parameter` failure: a one-sentence message that names the offending options or arguments, exit 1, and with `--json` the failure document, whose `parameters` lists them (an option by its long spelling, an argument by its upper-case name such as `TICKER`). A command with no `--json` writes the message to standard error. `parameters` is `null` for every other failure. When a rule rejected the argument (a window order, a blank name, a field of a selection), the document also carries `errors`: one item for each rejected value, in field order, each with the `rule` that rejected it, the `parameters` it names, the `arguments` (the values its message shows, as JSON; a number JSON cannot carry is its text, such as `inf` or `nan`, and a date is ISO 8601 text) its `message` and its `template`: the message with each parameter written as a placeholder spelled as in `parameters` (`{--short-window}`) and each value as a placeholder named as in `arguments`, so that replacing every placeholder with its text gives `message`, and a program that has its own label for a parameter fills that label in. Parameters and arguments share one placeholder namespace. `reason` and `parameters` are those of the first item, so a program that reads them is unaffected. `errors` is `null` for every other failure. A `stored_selection_unreadable` failure that names the entry it concerns also carries `unreadable`: that entry's `entry_id` (its stable ID), `entry_number`, `ticker`, `method_id` and `reason`; `unreadable` is `null` for every other failure. `watchlist add-selection` refuses an entry that repeats another, the same ticker, strategy, [as-of date](GLOSSARY.md#as-of-date) and options, whether it repeats another ticker of the same command or an entry the watchlist already holds, and writes nothing: the message is `TICKER must not duplicate an entry: AAPL is listed twice for Momentum with the same as-of date and options.` (or `TICKER must not duplicate an entry: AAPL is already in the watchlist for Momentum with the same as-of date and options.`), naming the strategy by its label, the rule is `entries.duplicate`, its `arguments` are `ticker` and `strategy` and `parameters` is `["TICKER"]`. The same ticker and method under a different as-of date or different options is accepted. The failure document's `schema_version` is 18; after a provider failure it carries `provider_check` beside `provider_failure`, as the strategy documents do. The schema is published as `schemas/failure.schema.json`. A successfully calculated FCF screen `FAIL` is not an execution failure.

The failure's code chooses its `reason` message, and the same code gives the same message on every command, including the `error` of a failed `refresh` job. A provider failure names the provider and the ticker (`Unable to analyze KO: sec_edgar is limiting requests.`). `historical_quality`, `no_eligible_observations`, every `database_*` code, `invalid_parameter` and `configuration_error` show the application's own text. `invalid_input` is `Unable to analyze <ticker>: invalid analysis inputs or provider data.`, and `execution_error` is `Unable to analyze <ticker>: the analysis failed unexpectedly.` A failure after the analysis finished, while its result was being saved (`--save-run`, or a `refresh` that saves), is `<ticker> was analyzed, but the result could not be saved.` under the code it classifies to (`invalid_stored_run`, `execution_error` or `invalid_input`). No message names the strategy; the command you typed, and the `analysis` and `method` fields of the failure document, say which one it was. The exception's own text goes to the log with its traceback.

Financial cache bypass is available through `--no-cache` on both Graham commands and `fcf-growth`. Quote responses expire independently after 300 seconds by default, even when annual-fact cache reuse is unlimited. Set the `IAN_QUOTE_CACHE_TTL_SECONDS` environment setting to a finite nonnegative value; zero disables quote reuse. An expired quote is refreshed once without substituting a stale value on failure. Old quotes with an unspecified cache basis are refreshed under the descriptive quote basis; annual caches and database schema are unchanged.

[Machine-readable output](GLOSSARY.md#machine-readable-output) is structured for another program to consume reliably rather than primarily for a person to read. Investment Analysis Engine currently uses [JSON](GLOSSARY.md#json) for this mode.

JSON intentionally retains stable machine identifiers such as snake_case field names where those identifiers are part of the programmatic contract.

#### What may change in the JSON output

The same rule covers every published JSON document, whether a command writes it with `--json` or a later interface serves it. `runs list --json`, `runs refreshes --json` and `watchlist list --json` each print one versioned object, with the items under `items`.

- **Additions, which keep a document's version path:**
  - a new endpoint or optional request parameter;
  - a new document field;
  - a new value of an open vocabulary: a `status`, a run outcome, a calculation status, a `reason_code`, a warning code, a listing-venue code or a `method_id`;
  - a new strategy;
  - a `schema_version` increase made only for an addition;
  - a changed calculation for new runs, recorded under its `method_version`.
- **Breaking changes, which need a new version path (`/v2` for the API):**
  - removing, renaming or retyping a field;
  - a nullable field becoming non-null, or the reverse;
  - changing what an existing value means;
  - a new required request parameter, or a changed default;
  - a different HTTP status for an existing condition.

This rule applies from engine release `v1.0.0`.

A program that reads this output must tolerate unknown fields, unknown values and a higher `schema_version`. The published files in `schemas/` are exact (each `schema_version` is a constant and no unknown key is allowed). They describe this engine version. Validate against them in tests, not against the output of a newer engine in production.

Response headers of the local API are not part of this contract, except `Content-Type` and `WWW-Authenticate`: a header may be added, changed or removed within `/v1`. The [API reference](API.md) describes the interface and links back to this rule.

## Historical / point-in-time analysis

Where supported:

```bash
ian graham-number KO --as-of 2025-12-31
ian fcf-growth MSFT --as-of 2025-12-31
```

`--as-of` creates an information boundary. Financial facts that had not yet been published by that date cannot be used merely because their reporting period ended earlier. See [`as_of`](GLOSSARY.md#as-of-date), [publication date](GLOSSARY.md#availability-date), and [look-ahead bias](GLOSSARY.md#look-ahead-bias).

A provider that only supplies today's quote does not manufacture a historical quote. A historical calculation may therefore succeed without a market-price comparison.

## Overrides

An [override](GLOSSARY.md#override) explicitly supplies a value instead of accepting the normal resolved value.

Examples:

```bash
ian graham-number KO --eps 3.25 --bvps 8.10
ian graham-number KO --current-price 75
```

Overrides are recorded as overrides rather than being presented as provider-verified evidence. See the strategy guide before overriding a value whose measurement basis matters.

## Data sources

Company facts come from SEC EDGAR, and share prices and price histories come from Yahoo Finance. Each [strategy guide](strategies/README.md) describes the inputs its command reads. No option selects another source, so a result never silently substitutes a different source or financial basis.

Yahoo Finance can list the newest day of a price history before it has that day's prices. When the last day has no open, high, low or close, and it is at most five days old, the application leaves that day out and uses the days before it. The result shows the date of the last price it used, and the log has one warning with the ticker and the day. A day that has only some of its prices, a second missing day or an older missing day fails the data-quality check.

## When a command cannot produce a result

Common reasons include:

- the ticker is invalid or unsupported;
- a required financial fact is unavailable;
- the selected method does not apply to the supplied facts;
- a requested historical boundary excludes later-published information;
- a selected data source does not support that field/date; or
- a configured external service could not be reached.

Start with the ordinary error message. Use `--details` or `--diagnostics` when you need more evidence.

A watchlist refresh stops asking Yahoo Finance when three requests in a row fail, for a reason other than "no data", and a test request fails too. The analyses that still need Yahoo Finance in that refresh get the same reason without a new request. Analyses that need only SEC data complete. Earlier saved results stay, each with its own date; the application does not use older prices in place of new ones. With the provider check turned off, the refresh does not stop early.

If the message says that Yahoo Finance has changed how it answers, check for an Engine update.

## After a provider failure: the first line

When a direct command fails because a data provider failed or answered with nothing for a required input, or `refresh`
has a job that ended that way, the application sends one small test request to that provider and prints what it
found as the first line, before the usual failure text, and in `--json` as the `provider_check` element of the
document. The provider is the one the failure names. The test request tests the provider, not your request, so a
line states only what the test request found. It offers no remedy.

| First line (Yahoo Finance shown) | What it means |
| :--- | :--- |
| `Yahoo Finance is not answering: a test request also failed.` | The test request did not get a response. |
| `Yahoo Finance is limiting requests: a test request was also refused.` | The provider refused the test request because it is limiting requests. |
| `Yahoo Finance answered a test request in a form this application does not read.` | The provider answered, but not in the shape the application reads. |
| `Yahoo Finance returned no data for a known test ticker. It may be limiting requests.` | The provider answered with nothing for a ticker that always has data. |
| `Yahoo Finance answered a test request normally. The failure may be specific to this request.` | The test request worked, so the failure may lie with your ticker, date or other inputs. |
| `Yahoo Finance was not checked (the provider check is turned off).` | You turned the check off, with `--no-provider-check` or the `IAN_PROVIDER_CHECK` setting. No request was made. |
| `Yahoo Finance could not be checked.` | The check could not run (for example SEC access is not set up), the provider has no check, or the check itself failed. No verdict was reached. |

The line goes to the same stream as the failure text it precedes: standard error in the concise and details views,
and where `--diagnostics` writes the report to standard output, there. For `refresh` the line precedes the summary
on standard output. A command that failed on two providers prints one line for each. A failure that names no
provider (`provider_error` with no `provider_failure`) gets no line, and neither does a failed optional input, such
as a current quote, on an analysis that otherwise succeeded.

A ticker the provider has nothing for gets the line too. An unknown ticker is an `input_unavailable` run, not a
failure, whose `reason` says what the provider returned (for example `Yahoo Finance returned no price history for
ZZZZQ.`, or `SEC EDGAR's ticker list does not include ZZZZQ, so the company's financial statements could not be read from SEC filings. SEC EDGAR lists companies under their US ticker symbols only.` for the commands that read SEC EDGAR), and its first
line says whether the provider is answering, so you can tell a mistyped ticker from a provider that is down.

A command sends the test request at most once per provider per run, and `refresh` sends it once after the whole
batch, however many tickers failed. It does not retry the failed call, repair anything, or change the exit code or
the failure text; if the test request itself goes wrong, the failure is still reported as before.

With `--json` the test request is sent in the same way, nothing extra is printed to either stream, and the finding is
the document's `provider_check` element. It sits directly after `provider_failure` in the failure document and in
each strategy document, and is the last key of the `refresh` summary. Its value is:

- `null` when there is nothing to report: on success, for a failure that names no provider (`provider_error` with no
  `provider_failure`),
  for a failed optional input on an analysis that otherwise succeeded, and in every document `runs show --json`
  writes, because replaying a saved run makes no live request and the verdict is never stored;
- otherwise a list with one entry per provider the failure names, in the order of their most severe failed kind
  (`unreachable`, `rate_limited`, `unexpected_response`, `no_data`), each with `provider_id` and `verdict`. The
  `refresh` summary lists each provider once, whichever jobs failed on it.

`verdict` is one of six values, matching the lines above in order: `unreachable`, `rate_limited`,
`unexpected_response`, `no_data`, `healthy` and `not_checked`. When the check is turned off the entries are still
present, with `not_checked`. Branch on `verdict`; the lines are messages for people.

In `--json` mode a failed call can therefore take up to 12 seconds longer for each provider it names (the time limit
plus a short grace period, 24 seconds when a `refresh` implicates both providers), because the test request runs before
the document is written. Use `--no-provider-check`, or set `IAN_PROVIDER_CHECK=false`, to avoid the wait. Every direct
instrument analysis command and `refresh` have the option. Two engine settings, read as environment variables in the
same way as the others, control the check everywhere:

| Setting | Default | Meaning |
| :--- | :--- | :--- |
| `IAN_PROVIDER_CHECK` | `true` | Set to `false` to turn the check off for every command. |
| `IAN_PROVIDER_CHECK_TIMEOUT_SECONDS` | `10` | The time limit for the whole test request, above 0 and at most 60 seconds. |

## Checking that Yahoo and SEC EDGAR still answer

```bash
ian health
ian health --provider yfinance
ian health --json
```

`ian health` makes a few small requests to each online data provider and prints one line per provider: the
verdict (`ok`, `unreachable`, `rate limited`, `unexpected response`, `no data`, `not configured` or `failed`), what it
requested and how long it took, and the reason when it did not pass. `not configured` means SEC EDGAR access is
not set up (see [Installation](INSTALLATION.md)); `failed` means an unexpected error inside the check. The exit
code is 0 when every check passed and 1 otherwise; an unknown `--provider` is an `invalid_parameter` failure (exit 1, the message on standard error, or with `--json` the failure document rather than the health document).

With `--json` the command writes one document to standard output and nothing else, whether or not every check
passed; it is not the failure document described above. The document is published as
`schemas/provider-health.schema.json`. Branch on each provider's `verdict`, which is `ok`, `unreachable`,
`rate_limited`, `unexpected_response`, `no_data`, `not_configured` or `failed`; `probe` and `detail` are messages for people.
Each provider also has a `library` object, `{"name": "yfinance", "version": "..."}`, with the installed version of the
library the application reaches the provider through, or `null` where there is none (SEC EDGAR). The library is
pinned, so an unchanged version means a new failure came from the provider's side. The document's `schema_version`
is 3. The text output is unchanged.
`rate limited` means the provider is limiting requests (HTTP 429, or Yahoo's own rate-limit error), and it exits `1`
like every outcome but `ok`. One case is deliberately not `rate limited`. An SEC HTTP 403 is still `unreachable`: SEC answers it for a
blocked client and for a rejected identity alike, so it cannot be told apart from a rejected identity. The
maintainer's runbook is [Provider Debugging](../project/PROVIDER_DEBUGGING.md).

## Checking which installation runs

```bash
ian about
ian about --json
```

`ian about` prints three lines: the engine's version, the installation folder the `ian` command runs, and that
folder's Git commit, with `(with uncommitted changes)` after it when you have changed or added files there that Git does
not ignore. Where a fact cannot be established the line says so: the commit is `none (not a Git checkout)` when the
folder is not itself a Git checkout (a folder inside some other repository is not one), `none (Git is not installed)`
when Git cannot be started, and `none` when the engine was installed as a package, in which case the installation
folder line reads `none (installed as a package)`. The command exits 0 in all these cases.

With `--json` the command writes one document to standard output instead: `engine_version`, `installation_folder`
(the folder as your system writes a path), `commit` (the full 40-character hash) and `uncommitted_changes` (`true` or
`false`). `installation_folder` is `null` for a package installation; `commit` is `null` when there is no installation
folder, the folder is not a Git checkout or Git is not installed; `uncommitted_changes` is `null` whenever `commit` is
`null` or Git could not report the status. The document is published as `schemas/about.schema.json`; its
`schema_version` is 1. Like every command, `ian about` stops with exit status 2 and one message when an engine
environment variable or a settings file is invalid, and `--json` then writes no document. An `IAN_` variable that
matches no setting gets one warning on the error stream and does not stop it.

## Showing the details of a company

```bash
ian instrument about KO
ian instrument about KO --lookup
ian instrument about KO --json
```

`ian instrument about` prints the company details stored for a ticker: what it does, its website, country, employees,
chief executive and industry, then when they were checked and from which data source. A detail the data source did not
give has no line. The details are current, not evidence, and no analysis reads them. The command contacts no data
source and shows stored details however old they are; a ticker whose details were never looked up has none, and the
command says so and exits 1 (`company_about_not_found`). With `--lookup` the stored details are shown while they are
younger than the freshness window (`instrument_profile_ttl_seconds`) and otherwise looked up and stored; a lookup in which
the data source gives none of the details fails with `provider_no_data` and stores nothing. `--json` prints the document
published as `schemas/company-about.schema.json`.

## Showing prices

```bash
ian prices KO MSFT
ian prices KO MSFT --as-of 2026-06-30
ian prices KO --max-age-seconds 60
ian prices KO MSFT --json
```

`ian prices` prints one line for each ticker, without running an analysis and without saving a run. Without `--as-of`
the line holds the current price: the data source's current quote, reused from the cache while the quote freshness
limit (`quote_cache_ttl_seconds`) allows and otherwise asked of the data source. `--max-age-seconds` can only shorten
that limit. A current price has no date, because the data source does not say when the market observed it; the line
says when the data source gave it. With `--as-of` the line holds the close of the last finished session on or before
that date, adjusted for later splits; a line says so when the close is from an earlier session, such as on a weekend or
for today, whose session may not have ended. A price is in the listing's own currency, written as the data source
writes it (`GBp` is pence, a hundredth of `GBP`), and is never converted. A ticker whose price cannot be found gets a line with the reason, and the command still
prints the others. The command takes at most 50 tickers, each given once. `--json` prints the document published as
`schemas/prices.schema.json`, which the [API guide](API.md#prices) describes.

## Comparing two tickers

```text
ian listing-match DLR.TO DLR-U.TO
ian listing-match NTR.TO NTR --json
```

`ian listing-match` says whether two tickers are listings of one instrument: the same, different or unknown. The
answer comes from share-class identifiers, never from names, and an unknown answer says why. The two tickers and their
exchange codes are sent to OpenFIGI, and nothing is saved. The [API guide](API.md#listing-match) gives the rules and
the JSON document.

## Showing exchange rates

```bash
ian exchange-rates
ian exchange-rates --start 2026-12-01 --end 2026-12-15
ian exchange-rates --start 2026-12-01 --end 2026-12-15 --json
```

`ian exchange-rates` prints the Bank of Canada daily average rate of Canadian dollars for one US dollar. Without
options it prints the newest published rate. With `--start` and `--end` (both, written `YYYY-MM-DD`) it prints every
published rate in that range, one line for each day. A day with no published rate, such as a weekend, has no line. The
command reads from the Bank of Canada only the days the engine has not read before, keeps them in the workspace's
database, and saves no run. If the Bank of Canada cannot be read, the command prints the stored rates with the reason.
Name the Bank of Canada as the source when you share a rate, and say if you changed it. `--json` prints the document
published as `schemas/exchange-rates.schema.json`, which the [API guide](API.md#exchange-rates) describes.

## Showing what an instrument is

```bash
ian instrument show KO
ian instrument show KO --lookup
ian instrument show KO --json
```

`ian instrument show` prints the details the engine has stored for a ticker: its name, kind (equity, ETF or
cryptocurrency), listing venue, quote currency, issuer and instrument identifiers, the data provider that gave the identity
and when the details were last checked. A detail no provider gave reads `unknown`.

The listing venue is written as the name of the market the engine recognizes, followed by the provider's own wording in
parentheses when the wording is not already that name; a venue the engine does not recognize is written in the provider's
words alone. The same rule writes every venue the commands print, in an analysis's identity lines and in the filing's
listing line of a price comparison:

```text
Listing venue: Nasdaq Stock Market (NasdaqGS)
Listing venue: New York Stock Exchange (NYSE)
Listing venue: Toronto
Filing lists New York Stock Exchange (NYSE); current venue not independently verified.
```

For a ticker listed in Canada and matched through its linked listing, the filing's listing line says instead that the
filing lists the venue of the company's US listing and that the quote comes from a linked listing of the same share class
on another exchange.

Each name is a glossary term, and `Listing Venue` explains the field and what a provider's wording means. It contacts no data provider, and it shows
the stored details however old they are. A ticker the engine has never analyzed or looked up has none, and the command says
so and exits 1.

`--lookup` looks the instrument up as an analysis does: the stored details are used while they are fresh, and otherwise the
data providers are asked and the result is stored. Without an SEC identity set up, a lookup asks Yahoo alone; its answer has no issuer identifier and is shown but not stored, and an already stored profile is shown as before. `--json` prints the
instrument profile document, `schemas/instrument-profile.schema.json`, whose `schema_version` is 3; a failure is the usual
failure document. Details stored by an earlier version of the engine are looked up again the next time the ticker is
analyzed or looked up.

## Golden Suite evaluation

The Golden Suite is a technical benchmark rather than an investor analysis strategy. It uses only tracked deterministic fixtures and does not contact live financial-data providers:

```bash
ian evaluate --report artifacts/evaluations/deterministic.json
```

Use `--case GRN-01` to run one stable case. The report path is required; add `--overwrite` only when you intentionally want to replace an existing report.

The command returns a non-zero status when a requested benchmark case fails or is skipped. For report fields, failure interpretation, empirical repetitions, and fixture maintenance, see [Evaluations & Golden Suite](../EVALUATIONS.md).
