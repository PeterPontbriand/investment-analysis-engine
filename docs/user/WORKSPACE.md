# Local Research Workspace

This page holds the commands. [Watchlists, runs and refreshes](WATCHLISTS_RUNS_AND_REFRESHES.md) explains the ideas without commands.

The commands on this page let you save an analysis result durably, group tickers into a named [watchlist](GLOSSARY.md#watchlist) with their own analysis choices, and [refresh](GLOSSARY.md#refresh) a whole watchlist in one command. Everything here builds on the [ordinary analysis commands](USAGE.md); nothing here changes how those commands calculate a result.

All workspace commands read and write your local database (see [Local Database Operations](DATABASE.md)). No workspace command makes a network call on its own beyond what the underlying analysis method already needs.

## Saving a single result

Every direct analysis command accepts `--save-run` to persist that one attempt as a durable [Analysis Run](GLOSSARY.md#analysis-run), in addition to printing its normal output:

```bash
ian graham-number AAPL --save-run
```

The saved run's ID is printed on a separate line so it never disturbs `--json` output:

```bash
ian graham-number AAPL --save-run --json > result.json
```

The file is UTF-8, as all output is; see [`--json`](USAGE.md#--json--machine-readable-output).

`--save-run` saves exactly what you asked for, including a result that the method could not calculate (missing data, a known ETF, and so on). A "could not calculate" outcome is still a real, saved attempt, not a skipped one. Every direct command, `momentum` included, requires a ticker; there is no default ticker.

Once a result is saved this way — or automatically by [refreshing a watchlist](#refreshing-a-watchlist) (see below) — it becomes available for later listing, filtering, and replaying. See [Browsing saved runs](#browsing-saved-runs) for how to do this. If you're wondering whether re-running the same request costs you anything, see [Saving vs. caching](#saving-vs-caching-theyre-not-the-same-thing) once you've read about watchlists and refreshing them below.

## Watchlists

A watchlist is a named, ordered list of [entries](GLOSSARY.md#entry) that you want to run and revisit as a group. Each entry is a ticker paired with a [selection](GLOSSARY.md#selection) (an analysis method and its own configuration). There is no separate "list of tickers" and "list of methods". Each entry stands on its own. The same method can therefore appear more than once, for different tickers or for the *same* ticker with different configuration (comparing Graham Number under two different overrides, for example).

```bash
ian watchlist create "Core Holdings"
```

An empty watchlist like this one has nothing to refresh yet. Add entries with `add-selection`, one method at a time across one or more tickers. The method is a subcommand of `add-selection`. It has the same alias as its direct command, and it takes that command's own selection options:

```bash
ian watchlist add-selection momentum "Core Holdings" AAPL MSFT KO
```

`create` prints the new watchlist's name, ID and entry count. Add `--json` to `create` to print only the watchlist document, described by `schemas/watchlist.schema.json`; a failure writes the failure document described in [USAGE](USAGE.md#--json--machine-readable-output) to standard output, and nothing is written to standard error.

Each strategy's options are in the Watchlist options section of its guide, linked from the table below. A method that needs your own assumptions still needs them here: Graham Growth Value requires `--expected-growth`/`--aaa-yield` whether you run it directly or add it to a watchlist, and omitting either is a usage error from the command line (exit `2`), not a silently-unselected method:

```bash
ian watchlist add-selection graham-growth "Value Watch" AAPL --expected-growth 6.0 --aaa-yield 4.4
```

### Showing a watchlist

```bash
ian watchlist show "Core Holdings"
```

```text
Watchlist: Core Holdings
ID: 5f1c9e2a-...
Entries (4):
  AAPL:
    [1] momentum: long_window=200, rsi_period=14, short_window=50
    [2] graham-number: as_of=None, bvps_override=None, eps_override=None, ...
    [3] graham-number: as_of=None, bvps_override=12.5, eps_override=None, ...
  MSFT:
    [4] momentum: long_window=200, rsi_period=14, short_window=50
```

Entries are grouped by ticker by default; `--group-by method` groups them by method instead — useful once a watchlist has several tickers sharing the same handful of methods. Either way, the number in front of each entry is the same 1-based index `remove-entry` expects, so what you see is exactly what you'd type back in.

`watchlist show` shows at most 100 entries at a time. `--limit` sets how many (1 to 500), and `--offset` sets how many entries to skip first. When the page does not hold the whole watchlist, the heading says which entries it holds, for example `Entries 1 to 100 of 250:`, and the last line tells you the `--offset` that shows the next ones.

Add `--json` to `watchlist show` for the machine-readable document: one page of entries, each carrying that same 1-based `index`:

```bash
ian watchlist show "Core Holdings" --json
```

The document is described by `schemas/watchlist-entries.schema.json`. Its keys are `schema_version` (currently `1`), `watchlist`, `items` and `has_more`. `watchlist` is the watchlist document, described by `schemas/watchlist.schema.json`: `schema_version` (currently `3`), `watchlist_id`, `display_name`, `entry_count`, `created_at`, `updated_at` (`null` until the watchlist is first changed) and `latest_refresh`. It holds no entries. `watchlist create --json` prints the same watchlist document, and every document of a change nests it. Each item of `items` holds `entry_id`, `index`, `ticker` and `selection`. `entry_id` is the entry's stable ID. The entry keeps it when an entry before it is removed, while its `index` changes. `has_more` is `true` when more entries follow the page. Each timestamp is written with its UTC offset, as `+00:00`. Each entry's `selection` is the stored selection of that entry's method, told apart by its `method_id`; its `as_of`, when set, is written the same way (`+00:00`; it was `Z` before the workspace documents were typed, so a reader that matched the literal `Z` must accept the offset form).

If the page holds an entry saved by an earlier version that this version can no longer read, `watchlist show` fails. The message names the entry and the `remove-entry` command that removes it, and the exit code is `1`. With `--json`, the failure document names the entry in `unreadable`, with its `entry_id`. Other pages of the same watchlist are still shown.

List every watchlist you have:

```bash
ian watchlist list
ian watchlist list --json
```

`watchlist list` shows the watchlists in the order you created them, at most 100 at a time. `--limit` (1 to 500) and `--offset` page through them, as they do for `watchlist show`. `watchlist list --json` prints one JSON object, described by `schemas/watchlist-list.schema.json`. Its keys are `schema_version` (currently `3`), `items`, one entry per watchlist of the page, and `has_more`, which is `true` when more watchlists follow the page. Each entry ends with `latest_refresh`: the most recent refresh of that watchlist, as `runs refreshes --json` states it, or `null` when the watchlist has none. The text list shows the same refresh as one more line. Each `created_at` and `updated_at` is written with its UTC offset, as `+00:00` (`updated_at` is `null` until the watchlist is first changed).

```json
{"schema_version": 3, "items": [{"watchlist_id": "5d0c...", "display_name": "Core Holdings", "entry_count": 4, "created_at": "2026-09-19T14:00:02+00:00", "updated_at": null, "latest_refresh": null}], "has_more": false}
```

An empty store prints `{"schema_version": 3, "items": [], "has_more": false}`.

### Adding, removing, and comparing entries

Add one method across one or more tickers to an existing watchlist with `add-selection`:

```bash
ian watchlist add-selection graham-number "Core Holdings" AAPL MSFT
```

After the entries are added, `add-selection` checks each new ticker once with the data sources, using the stored profile with no request when it is recent. A ticker that could not be confirmed is still added, and the command prints the watchlist's name, ID and entry count and then a `Warnings:` section with one line for it, and exits 0:

```text
Warnings:
  No data provider recognizes KOO. Check the ticker, and remove the entry if it is wrong.
```

A ticker that no data source recognizes (`ticker_not_recognized`) and a ticker that could not be checked (`ticker_not_checked`: the data sources could not be reached, asked the engine to wait, answered unexpectedly, or the engine's database was not available) are two warnings. A third warning, `ticker_not_in_sec_list`, applies when three conditions hold. The ticker is recognized but is not in SEC EDGAR's ticker list. A strategy of a new entry for it reads company financial statements from SEC filings. An SEC identity is set up. The warning names those strategies, and the application still adds the entry. After the first failure to reach the data sources, or to ask them again soon, or of the database, the remaining tickers are not asked and each gets the same warning. Only an add checks tickers; a refresh does not.

Sometimes you add the same method again for a ticker that already has it, with a different [as-of date](GLOSSARY.md#as-of-date) or different options. This does not replace anything. It appends a second entry, so you can compare configurations side by side. An entry that repeats another, the same ticker, method, as-of date and options, is refused with `TICKER must not duplicate an entry: AAPL is already in the watchlist for Graham Number with the same as-of date and options.` and nothing is written; the same rule refuses a ticker that appears twice in one `add-selection` command and an entry that the API's watchlist entries endpoint would repeat:

```bash
ian watchlist add-selection graham-number "Core Holdings" AAPL --bvps 12.5
```

Remove one entry by the number `watchlist show` gives it. Removing an entry renumbers the entries after it, so the displayed numbers never skip:

```bash
ian watchlist remove-entry "Core Holdings" 3
```

Remove every entry for a ticker (across every method) or every entry for a method (across every ticker):

```bash
ian watchlist remove-ticker "Core Holdings" KO
ian watchlist remove-method "Core Holdings" --analysis graham-number
```

Each of these commands prints its confirmation and then the watchlist's name, ID and entry count. `watchlist show` lists the entries. Add `--json` to `add-selection` to print the entries-added document, described by `schemas/entries-added.schema.json`, on standard output: `schema_version` (currently `2`), `watchlist` (the watchlist document after the add) and `warnings` (empty when every ticker was confirmed; see above). Add `--json` to `remove-entry`, `remove-ticker` or `remove-method` to print the removal document, described by `schemas/watchlist-removal.schema.json`: `schema_version` (currently `3`), `removed` (the number of entries removed, 0 when nothing matched) and `watchlist` (the watchlist document after the removal). After a removal the confirmation (`Removed 1 entry for KO from watchlist 'Core Holdings'.`, or `No entries for ZZZ in watchlist 'Core Holdings'.` when there was nothing to remove) goes to standard error, so standard output holds only the document. A removal reads no entry, so an entry saved by an earlier version that this version can no longer read never stops it, and the exit code is `0`. `add-selection` writes nothing to a watchlist that holds such an entry, and reports the failure that names the entry. A rejected argument or a missing watchlist writes the failure document in every case.

Every command that removes entries starts with `remove-`, and text output names methods by the same hyphenated names you type (the `--analysis` values in the [strategy table](#strategies-and-their-watchlist-options)). `--json` output keeps the stored method identifiers, listed in the same table, which never change.

### Renaming a watchlist

```bash
ian watchlist rename "Core Holdings" "Long-Term Holdings"
```

Renaming is not destructive, so it never asks for confirmation. It prints `Renamed watchlist 'Core Holdings' to 'Long-Term Holdings'.` and then the renamed watchlist's name, ID and entry count. With `--json` it prints only the rename document, described by `schemas/watchlist-rename.schema.json`, whose keys are `schema_version` (currently `3`) and `watchlist` (the watchlist document); on a failure it prints the failure document described in [USAGE](USAGE.md#--json--machine-readable-output). The watchlist keeps its ID and its entries. Changing only the capitalization (`core holdings` to `Core Holdings`) is allowed; renaming to another watchlist's name is exit `1`, and a blank new name is an `invalid_parameter` failure (exit `1`).

Saved Analysis Runs keep the name the watchlist had when they ran, by design: each run stores its own snapshot of the watchlist's name and ID, and a rename changes neither the snapshot nor anything else about a saved run. Today `runs list` and `runs show` do not print that snapshot.

A rename reads no entry, so an entry saved by an earlier version that this version can no longer read never stops it, and the exit code is `0`. `watchlist show` names such an entry.

### Deleting a watchlist

```bash
ian watchlist delete "Scratch"
```

On an interactive terminal this shows the watchlist's name, ID and entry count and asks for confirmation; answering no deletes nothing and exits `1`. Anywhere else (a script, an agent, a pipe) there is no one to ask, so `--yes` is required. Without it, the command fails with an `invalid_parameter` failure (exit `1`, the failure document with `--json`) before it opens the database:

```bash
ian watchlist delete "Scratch" --yes
```

Deleting removes the watchlist and its entries. **Saved Analysis Runs are kept**: each run carries its own snapshot of the watchlist's name and ID, so `runs list` and `runs show` still work afterward. Creating a new watchlist with the same name gives it a new ID; the old runs stay tied to the old one.

An unknown name is exit `1`, like every other watchlist command. For idempotent cleanup, `--missing-ok` turns that into exit `0` with nothing deleted:

```bash
ian watchlist delete "Scratch" --yes --missing-ok
```

`--json` prints one document, with `watchlist` holding the watchlist document for the watchlist as it was just before deletion (or `null` when nothing was deleted). `deleted` is false only for `--missing-ok` on a name that does not exist; then `watchlist` is `null`:

```text
{"schema_version": 3, "deleted": true, "watchlist": {...}}
{"schema_version": 3, "deleted": false, "watchlist": null}
```

The document is described by `schemas/watchlist-delete.schema.json`. It no longer has `requested_name`: you passed the name.

A watchlist holding an entry saved by an earlier version, which this version can no longer read, is still deleted, and the exit code is `0`.

### Strategies and their watchlist options

These are the options `watchlist add-selection METHOD` accepts, one method at a time. They mirror that method's direct command's selection options exactly — same names, same defaults, same required fields.

Each strategy's flags and notes are in the Watchlist options section of its guide, linked from this table:

<!-- BEGIN GENERATED strategy-table: written by uv run python -m scripts.generate_strategy_docs; generated, do not edit by hand. -->
| `--analysis` value | Strategy | Stored method id | Method-specific flags |
| :--- | :--- | :--- | :--- |
| `momentum` | Momentum | `sma_crossover` | [Watchlist options](strategies/MOMENTUM.md#watchlist-options) |
| `graham-number` | Graham Number | `graham_number` | [Watchlist options](strategies/GRAHAM_NUMBER.md#watchlist-options) |
| `graham-growth` | Graham Growth | `graham_growth_value` | [Watchlist options](strategies/GRAHAM_GROWTH.md#watchlist-options) |
| `fcf-growth` | FCF Growth | `reported_fcf_eps_cagr` | [Watchlist options](strategies/FCF_GROWTH.md#watchlist-options) |
| `piotroski` | Piotroski F-Score | `piotroski` | [Watchlist options](strategies/PIOTROSKI.md#watchlist-options) |
| `altman` | Altman Z-Score | `altman` | [Watchlist options](strategies/ALTMAN.md#watchlist-options) |
| `beta` | Market beta | `monthly_ols_beta` | [Watchlist options](strategies/BETA.md#watchlist-options) |
<!-- END GENERATED strategy-table -->

## Refreshing a watchlist

`refresh` runs every entry in one watchlist and, by default, saves each result as its own Analysis Run. It does this automatically, every time. The direct commands in [Saving a single result](#saving-a-single-result) need an explicit `--save-run`. A watchlist is something you built on purpose, so refresh treats persisting its results as the point, not an extra step:

```bash
ian refresh "Core Holdings"
```

```text
Refresh 7c1a... for 'Core Holdings':
  3f9b...  AAPL       momentum                 completed
  3f9c...  AAPL       graham-number            completed
  3f9d...  MSFT       momentum                 completed
  3f9e...  MSFT       graham-number            unavailable
Counts: completed=3, unavailable=1
```

A Momentum entry whose price data source fails, whose data fails a quality check, or whose history is too short is recorded the same way: as a run with the outcome `failed` or `unavailable`, not as an error without a run, so you can list it and replay it with `runs show`. Such a refresh exits 1.

Add `--no-save` to preview current numbers across the watchlist without adding anything to its saved history. Every entry still runs, but the application writes nothing to storage, so there is no Analysis Run ID to browse or replay afterward:

```bash
ian refresh "Core Holdings" --no-save
```

```text
Refresh 7c1a... for 'Core Holdings':
  (not saved)                           AAPL       momentum                 completed
  (not saved)                           AAPL       graham-number            completed
Counts: completed=2
```

Nothing is printed until the whole refresh finishes (or is interrupted) — there is no per-ticker progress chatter to parse. `--json` emits one final document instead, with the refresh ID, every result in the same order, and the same counts:

```bash
ian refresh "Core Holdings" --json
```

The summary is described by `schemas/refresh-summary.schema.json`. Its first key is `schema_version` (currently `5`); it was unversioned before the `provider_rate_limited` code was added. Version 3 lets `watchlist_id` and `watchlist_name` be `null`, both together, for a refresh over a list of entries that belongs to no watchlist. Only the [API](API.md#refresh-jobs) starts such a refresh. `ian refresh` always names a watchlist, so its output differs from version 2 only in `schema_version`. Version 4 calls a result's run outcome `outcome`; version 3 called it `status`, and `counts` keeps its name. Version 5 makes a job `unavailable` with no `reason_code` when its data source answered with nothing for a required input (an unknown ticker, for example). Version 4 made such a job `failed` with `provider_no_data`. Version 5 also widens the cases in which `provider_check` is filled. Its last key is `provider_check`: when a job failed on a data source, or ended `unavailable` because a data source answered with nothing for a required input, one test request per implicated data source runs after the batch ends (never inside it, and once per data source however many jobs were implicated), and the summary lists what it found as `provider_id` and `verdict` entries, one per data source; `null` when no job ended that way. See [After a data source failure](USAGE.md#after-a-provider-failure-the-first-line) for the six verdicts. `--no-provider-check` or `IAN_PROVIDER_CHECK=false` turns the request off, and the entries are then present with `not_checked`. Because the request is sent before the summary is written, a failed refresh can take up to 12 seconds longer for each implicated data source, which `--no-provider-check` avoids. Each result carries `outcome` (how the job's run ended, whether or not it was saved; `null` for a job that stopped because of an unexpected problem, before it produced an outcome), `error` (the one message the application wrote for the failure, or `null`; it is the message and the code a direct command gives the same failure, and the detail is in the log) and `reason_code`: the stable code of the failure when the job stopped because of an unexpected problem (`error` is set) or when its outcome is `failed`, otherwise `null`. A failed run's code is the one stored on the run (`failure_reason_code`): a data source code (`provider_unreachable`, `provider_rate_limited`, `provider_unexpected_response`, or `provider_error` when the adapter could not classify the failure), `invalid_input` or `execution_error`. A job whose outcome is `unavailable` or `not_applicable` (a Graham Number for a company with negative earnings, or any strategy for a ticker its data source has nothing for, for example) is an analysis outcome, not a failure, and carries no code. Branch on `reason_code`; `error` is for people. The codes are the ones in the [failure document](USAGE.md#--json--machine-readable-output). A refresh that cannot start at all (an unknown watchlist, a watchlist with no entries, an unreadable stored entry, storage that needs attention) writes that failure document instead of this summary and exits `1`. Without `--json` it prints the message on standard error.

A failure for one ticker does not stop the rest of the watchlist. If a method cannot calculate, or storage fails for one attempt, the application records an error for that ticker only. Every other ticker in the watchlist still runs. The exit code reflects the whole batch:

| Exit code | Meaning |
|---|---|
| `0` | Every attempt completed, or did not apply (a known ETF, and similar). |
| `1` | At least one attempt was unavailable, failed, or could not be saved; or the refresh could not start: the watchlist does not exist, or it has no entries (`watchlist_empty`). |
| `2` | The parser rejected the command line (an unknown option, a missing argument, a value of the wrong type); no command code ran. A value the command rejects itself, such as an invalid `--workers`, is an `invalid_parameter` failure with exit `1`. |
| `130` | You interrupted the refresh (Ctrl+C). |

### After a provider failure

When a job failed because a data source failed, the text summary is preceded by one line per implicated data source
saying what one test request to it found, for example `Yahoo Finance is not answering: a test request also
failed.` The request is sent once per data source after the whole batch ends, however many tickers failed, and never
changes the results or the exit code. `--no-provider-check` or `IAN_PROVIDER_CHECK=false` turns it off. With
`--json` no line is printed, and the summary's `provider_check` holds the finding. The seven wordings are explained in
[Usage](USAGE.md#after-a-provider-failure-the-first-line).

### Concurrency and interruption

`--workers N` (1–4, default 2) controls how many tickers refresh concurrently. A higher number can finish a large watchlist faster, at the cost of a proportionally higher burst of calls to your configured data source(s) at once.

```bash
ian refresh "Core Holdings" --workers 4
```

Pressing Ctrl+C during a refresh stops starting new work; any ticker already in progress is left to finish and is still saved normally. A ticker that never started does not appear anywhere in the output — there is no placeholder "cancelled" row for work that never ran. The command then exits `130`.

A refresh's saved results are visible to `runs list`/`runs show` (see below) as soon as each one is saved — including from a second terminal, while a large refresh is still running.

## Sample workspaces

A new workspace is empty, so there is nothing to look at until you have added and refreshed something. A [sample workspace](GLOSSARY.md#sample-workspace) is a ready-made workspace of well-known US companies that you can explore and change freely. It has a watchlist of four entries across several of the analysis methods, one completed refresh of it, and one saved analysis. Your [own workspace](GLOSSARY.md#own-workspace), named `default`, is never touched while you use a sample workspace.

The sample comes with the engine, so creating a sample workspace needs no network connection and nothing to build. It is a snapshot prepared on the date `workspace list` reports, so its figures are those of that day and are not today's. You may create several sample workspaces. Each has a name you choose.

```bash
ian workspace create demo
```

Each sample workspace starts from a fresh copy of the sample. Anything you add or change in it is discarded when you delete it. A command works in your own workspace unless you name another one with `--workspace`, before the command name:

```bash
ian --workspace demo watchlist list
```

You can set the `IAN_WORKSPACE` environment variable instead of the option. While a command works in a sample workspace, it prints one line on standard error saying so, and `--json` output on standard output is unchanged.

```bash
ian workspace delete demo
```

`workspace delete` asks for confirmation on a terminal; without one (in a script, for example) it needs `--yes`. You cannot delete `default`. A refresh running at the time blocks a deletion.

```bash
ian workspace list
```

`workspace list` shows your workspaces and whether the sample is available, with the date it was prepared. The sample is unavailable only when your installation lacks it; reinstall the engine. Add `--json` to `workspace list`, `workspace create` and `workspace delete` for the documents the [local API](API.md#workspaces) uses.

The sample has no Momentum entry, so you can add one yourself and refresh the watchlist to see a result appear. Adding an entry or refreshing it in a sample workspace asks the data sources for real data, so it needs a network connection and your [SEC identity](GLOSSARY.md#sec-identity); the sample itself does not.

## Saving vs. caching (they're not the same thing)

Two different things happen every time you run an analysis, and it's easy to mix them up:

- **Caching** happens automatically every time, whether or not you save anything. It's about the *raw data* a calculation needs — a company's earnings per share, its book value, a stretch of daily prices. The first time you ask for a ticker, that data is fetched from your configured data source (SEC EDGAR, Yahoo Finance) and kept locally. The next time that you ask for the *same* data, the application reuses it instead of fetching it again. You do not have to do anything for this, and there is no separate "cached result" to find later.
- **Saving** is about the *finished result* — permanently keeping the full record of one specific analysis attempt, calculation and all, so you can find that exact result again later by browsing or by its ID (see [Browsing saved runs](#browsing-saved-runs)). A watchlist refresh always saves, automatically; a direct command only saves when you add `--save-run`, and does so the same way a refresh always does. This makes direct commands well suited to quick, temporary experimentation by default — nothing is kept unless you ask for it. A watchlist doesn't need more than one entry, either: if you find yourself repeatedly retyping the same direct command with `--save-run`, a single-entry watchlist you can `refresh` instead may be more convenient.

```text
Run a command
  |
  v
Step 1 - Get the raw data (earnings, prices, and so on)
         CACHING happens here, automatically, every time:
         reuse it if it's already stored and still fresh;
         otherwise fetch it once and store it for next time.
  |
  v
Step 2 - Calculate the result and show it on screen
         This always happens, whether or not anything is saved.
  |
  v
Step 3 - Save it? (optional)
         SAVING happens here automatically when this is a
         watchlist refresh; for other commands, saving only
         happens if you asked for it with --save-run.
         A saved result becomes a permanent Analysis Run
         you can find again later.
```

This matters most when a data source charges you or limits your requests. If you run the *same* request again, the application does not fetch the data again, so the data source does not charge you again. Caching already covers this automatically. For Graham and FCF/Earnings Growth data, the local copy does not expire on its own by default. See [Local Database Operations](DATABASE.md#cache-behavior) for the exact per-method rules. The momentum and quote caches are shorter-lived and refresh sooner on purpose, because you want current numbers there. You don't need to save a result just to avoid paying for it twice. Save a result when you want a permanent, addressable copy of it to come back to on purpose — a watchlist refresh does this for you automatically, because that's what a watchlist is for.

## Browsing saved runs

```bash
ian runs list
```

```text
3f9b...  AAPL       momentum                 completed      2026-09-19T14:02:11+00:00
3f9c...  AAPL       graham-number            completed      2026-09-19T14:02:12+00:00
```

Filter by ticker, analysis, outcome, or the refresh batch that produced a run. `--analysis` (or `-a`) takes the same names as the watchlist commands:

```bash
ian runs list --ticker AAPL --analysis graham-number
ian runs list --outcome unavailable
ian runs list --refresh-id 7c1a...
ian runs list --json
```

`runs list --json` prints one JSON object, described by `schemas/runs-list.schema.json`. Its keys are `schema_version` (currently `2`), `has_more` and `items`, one entry per run on the page. Each item calls the run's outcome `outcome`; version 1 called it `status`. `has_more` is `true` when at least one more run follows the page for the same filters, so a program pages with `--limit` and `--offset` until it is `false`. Each `completed_at` is written with its UTC offset, as `+00:00` (it was written as `Z` before the workspace documents were typed, so a reader that matched the literal `Z` must accept the offset form).

```json
{"schema_version": 2, "has_more": false, "items": [{"analysis_run_id": "3f9b...", "ticker": "AAPL", "method_id": "sma_crossover", "outcome": "completed", "completed_at": "2026-09-19T14:02:11+00:00", "refresh_id": null}]}
```

A listing with no matching runs prints `{"schema_version": 2, "has_more": false, "items": []}`. Before this object existed the command printed the bare array of items, so a program that read the array reads `items` instead.

Show one saved run in full, exactly as the application first captured it. Replaying a saved run never fetches data again and never calculates anything again, so it always shows the result that it showed when you saved it, even if your configuration or a data source has changed since then:

```bash
ian runs show 3f9b...
ian runs show 3f9b... --details
ian runs show 3f9b... --diagnostics
ian runs show 3f9b... --json
```

`runs show --json` prints the saved run's own strategy document, described by that strategy's schema in `schemas/` (for example `schemas/momentum.schema.json`, or `schemas/graham-number.schema.json`); a failure is the [failure document](USAGE.md#--json--machine-readable-output). The document's `provider_check` element is always `null` here: replaying a saved run sends no test request, and the verdict is never stored. A direct command that failed on a data source and the replay of its saved run differ in that one key.

### Listing past refreshes

`runs refreshes` lists the refreshes your saved runs came from, latest activity first (the end of the refresh, else its latest run, else its start, else the time it was queued). Each line gives the refresh ID, when its last run completed, the watchlist it ran (or `list of entries`), the number of runs and how many ended in each outcome:

```bash
ian runs refreshes
ian runs refreshes --watchlist "Core Holdings" --limit 10
ian runs refreshes --json
```

```text
7c1a...  2026-09-19T14:02:12+00:00  Core Holdings: 4 runs (3 completed, 1 unavailable)
```

`--watchlist` takes a watchlist's current name or its full ID, as `watchlist list` shows them, and keeps only the refreshes of that watchlist. A value that is a full ID is used as the ID, which also finds the refreshes of a deleted watchlist; any other value is read as a current name. A name or ID that matches nothing prints `No matching refreshes.` The name shown is the one the watchlist had when the refresh ran. Run counts come from the saved runs only: a refresh that was stopped shows fewer runs, and a refresh run with `--no-save` leaves no record and does not appear. A refresh that saves its runs leaves a record, which states its origin, its start and end, its `end_state` (`queued`, `completed`, `stopped`, `failed` or `interrupted`, `null` while it runs), its entry count and its counts of unexpected problems and of entries not started. A refresh from before records has `null` for each of these. A refresh with a record and no saved run is listed with no runs. `--limit` (1 to 100, default 20) and `--offset` page the list. `--json` prints one object described by `schemas/refreshes-list.schema.json`, with `schema_version` (currently `3`), `has_more` and `items`, the same document the [local API](API.md#refreshes-list) serves. Pass a refresh ID from here to `runs list --refresh-id` or `runs compare`.

### Comparing a refresh side by side

Every refresh records one refresh ID on the runs it saves, and `runs compare` shows those runs as one table: one row per ticker, in the order of the watchlist when it ran, and one column group per strategy, in the order of the strategy table above. Each group shows that strategy's headline numbers and the run's outcome, so you can read a watchlist across strategies without opening each run:

```bash
ian runs compare 7c1a...
ian runs compare 7c1a... --json
```

```text
Refresh 7c1a... · watchlist "Core" · completed 2026-09-19T14:02:12+00:00 · 3 tickers · 4 strategies

         Momentum                      Graham Number                       Graham Growth
Ticker   Trend     RSI    Outcome      Max price      Margin  Outcome      Value          Margin  Outcome
ACME     Bullish   100.0  completed    36.69 USD      —       completed    66.28 USD      —       completed
BOLT     —         100.0  unavailable  —              —       unavailable  no stored run  —       —
CRUX     —         —      failed       —              —       failed       —              —       failed

         FCF Growth
Ticker   FCF CAGR / FCF/share CAGR  EPS CAGR  Class          Outcome
ACME     10.2%                      17.6%     PASS           completed
BOLT     —                          —         INDETERMINATE  unavailable
CRUX     10.2%†                     17.6%     PASS           completed

† marks a value labelled FCF/share CAGR, not the first label of its column header

Period ends
  ACME     Graham Number: earnings input period end 2024-06-30 · Graham Growth: earnings input period end 2024-06-30
           FCF Growth: selected span end 2025-01-01
  BOLT     Graham Number: earnings input period end not recorded · FCF Growth: selected span end not recorded
  CRUX     Graham Number: earnings input period end not recorded · Graham Growth: earnings input period end not recorded
           FCF Growth: selected span end 2025-01-01

Could not be read (stored under an older version, or for a strategy no longer declared):
  9d1e...

Runs (open one with: ian runs show <run-id>)
  ACME     momentum       cbbd...
  ACME     graham-number  7a65...
  ACME     graham-growth  db73...
  ACME     fcf-growth     6b82...
  BOLT     momentum       2f07...
  BOLT     graham-number  b265...
  BOLT     fcf-growth     01fc...
  CRUX     momentum       9d1e...
  CRUX     graham-number  99e3...
  CRUX     graham-growth  27de...
  CRUX     fcf-growth     4136...
```

- The table is split into bands so that no line is wider than 120 characters. Strategies fill a band in the order of the strategy table, and a new band starts when the next strategy would not fit. Each band repeats the `Ticker` column, the strategy names, the column headings and every ticker, in the same order. A strategy that is wider than 120 characters alone has a band to itself. The marker line comes once, after the last band.
- A ticker's period ends, and the list of runs that could not be read, are wrapped at 120 characters as well: the period ends continue on the next line, under the first entry, and the run IDs of unreadable runs start on a line of their own under their heading, two spaces in, and break after a comma. `--json` is not wrapped or split.
- The header of each column is its cell's name. A text value is the word the strategy's own output uses: Momentum's trend (`Bullish`, `Bearish`) and the FCF Growth screen (`PASS`, `FAIL`, `INDETERMINATE`). FCF Growth's first column is `FCF CAGR` for the total basis and `FCF/share CAGR` for the per-share basis, as each run was made. When the runs of one column give it different names, the header lists them all (`FCF CAGR / FCF/share CAGR`). Every value whose name is not the first one carries a marker (`10.2%†`). A line under the table says which name the marker stands for. The line appears only then.
- A per-share amount is written as a number followed by its currency (`36.69 USD`). When no currency was recorded, for example because you gave the earnings per share with `--eps`, it reads `142.10 (currency unspecified)`, and nothing guesses one.
- `—` means a value is absent: the run did not calculate it, or the strategy has none to show. A ticker with no run for a strategy that others have reads `no stored run`. Momentum's `Trend` is `—` when the history is too short to tell.
- Under the table, each ticker's fiscal period end is listed in the strategy's own words. The Graham strategies show the period end of the earnings input; their book value can come from another period, and no code compares them. Differing period ends are shown, not adjusted. A run that recorded no period end (earnings per share given with `--eps`, an FCF Growth run with no span, a failed run) reads `not recorded`. Momentum has no fiscal period and is not listed.
- The last block lists each run's full ID, so that you can open it with `runs show`.

The command rebuilds the table from what is stored. It calls no data source, reads no cache and recalculates nothing, so the same refresh always gives the same table. It exits `0` whenever a table is shown, even if every run in it failed: a failed run is a row, not a failure of the command.

A refresh ID the command cannot find is reported as `analysis_run_not_found` (exit `1`). A refresh run with `--no-save` stores nothing, and storage cannot tell it from an unknown ID, so one message covers both. A refresh that holds two runs of the same ticker and strategy (a watchlist can hold two Momentum entries for one ticker) is refused as `invalid_input`, naming each. The table shows one run in each cell and never picks one for you.

A run saved by an older version of the application, or for a strategy this version no longer declares, still has its row. Its outcome is read from the stored record, its cells read `—`, and a line under the table lists its ID; `--json` states why its headline is missing. `runs show` refuses such a run with `unsupported_run_version`. Runs are never converted: a new version of a stored shape leaves older runs in the database, and they are refused by version rather than misread. A run whose stored evidence is invalid refuses the whole table, as it refuses `runs show`, with `invalid_stored_run` and the run's ID.

`runs compare --json` prints one document, described by `schemas/runs-compare.schema.json`, whose first key is `schema_version` (10). Besides the table it states which refresh it is, as `ian runs refreshes --json` does for one refresh: `watchlist_id`, `watchlist_name`, `first_completed_at`, `last_completed_at`, `run_count`, `outcome_counts` and the facts of its record (`origin`, `started_at`, `ended_at`, `end_state` and the counts). A refresh with a record and no saved run gives a table with no row, and null completion times; the text heading shows the watchlist, when there is one, and the last completion. A number cell states its `unit` (`percent`, `points`, `multiple` or `per_share`) and, for a per-share amount, its `currency`, which is null when none was recorded. Version 4 wrote the unit as text such as `USD per share`.

`runs show` exits `0` even for a saved run whose own financial outcome was unavailable or failed. You asked to *see* a record, and it exists. The outcome in the record tells you what happened when it ran.
