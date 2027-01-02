# MCP Adapter

The MCP adapter lets an AI assistant use the engine. It is a separate program, `ian-mcp`, that offers the engine's
[local HTTP API](API.md) as tools through the Model Context Protocol (MCP). An *MCP host* is the application that runs
the assistant and starts the adapter, for example a desktop chat application or a code editor.

The adapter reaches the engine only through the [engine service](API.md#the-engine-service). It reads nothing from the
engine's files except the service file and, once at setup, the administrator credential. Each tool is one operation of
the API, and it answers the engine's JSON document. The engine gives evidence, not advice.

## Connect an AI app with the Suite Manager

The [Investment Analysis Suite Manager](https://peterpontbriand.github.io/investment-analysis-suite/) is the way to connect an AI app
without a terminal. Its **MCP Adapter** part installs the adapter and sets it up. It runs `ian-mcp setup --json` itself,
and shows "Ready for AI apps" when the adapter reaches the engine service. Then it offers:

- **Add to Claude Desktop**, which adds the adapter to Claude Desktop's settings file. Quit Claude Desktop fully and
  open it again to use the engine.
- **Add to LM Studio**, which opens the link that makes LM Studio add the adapter.
- **Other AI apps**, which shows the lines to copy into the MCP settings of any other AI app.
- **Change**, under "What AI apps can read", which sets the [data-use mode](#the-data-use-mode) with a click and a confirmation.

The Suite Manager needs an engine from `0.2.0a15` on, because it reads the adapter's [`--json` output](#commands-for-another-program).
The rest of this page describes the terminal commands. Use them on a computer with no screen, or when you prefer a terminal.

## Install the adapter

Each engine release has the adapter's wheel, `investment_analysis_mcp-<version>-py3-none-any.whl`, beside the engine's.
Its version is always the engine's version. The adapter refuses an engine that does not serve API `v1` or does not
mark the [license classes](GLOSSARY.md#license-class) of its data.

Run `install.sh` or `install.ps1` of the release with `install --adapter`, as [Install the engine
alone](INSTALLATION.md#install-the-engine-alone) describes. When the engine is installed already, run `adapter add` instead. The script
keeps the adapter in its own environment beside the engine's. It puts `ian-mcp` on your `PATH`, beside `ian`, and `adapter remove` takes
it away. On Windows PowerShell:

```powershell
powershell -ExecutionPolicy Bypass -File .\install.ps1 adapter add
```

## Set it up

1. Start the engine service, if it does not run yet:

   ```powershell
   ian service start
   ```

2. Register the adapter with the engine service:

   ```powershell
   ian-mcp setup
   ```

   The adapter registers as a client named `MCP adapter` with the scope `read`. It keeps its token in `token.json` in
   its own settings folder, readable only by you. Running `ian-mcp setup` again keeps a token that still works.

3. Add the lines that `ian-mcp setup` shows to your MCP host's configuration, then restart the host. The lines name
   the command `ian-mcp` in the `bin` folder of the engine's runtime folder, and the argument `serve`. An engine
   update keeps that command in place, so the lines stay valid. On Windows the lines start the command through
   `cmd.exe`.

4. Check the connection at any time:

   ```powershell
   ian-mcp status
   ```

   It shows whether the adapter reaches the engine service, the adapter's scopes, the data-use mode and the
   [records setting](#your-own-records). It exits 1 when the adapter cannot connect.

### Commands for another program

`ian-mcp setup`, `ian-mcp status`, `ian-mcp data-use` and `ian-mcp records` accept `--json`. The command then writes one JSON object on
standard output and nothing else. The exit codes stay the same as in the text form.

| Command | Fields |
| :--- | :--- |
| `ian-mcp setup --json` | `outcome` (`registered`, `already_set_up`, `service_not_running`, `no_credential`, `engine_not_supported` or `refused`), `detail` (a message), and `host_entry` (the `command` and `args` of the MCP host's entry; only after `registered` or `already_set_up`) |
| `ian-mcp status --json` | `connected`, `problem` (a failure code, or `null`), `scopes`, `data_use` and `records` |
| `ian-mcp data-use --json` | `data_use` (the mode now kept) and `changed` |
| `ian-mcp records --json` | `records` (the setting now kept) and `changed` |

With a mode, `ian-mcp data-use <mode> --json` asks no question. It reads the confirmation word from the first line of
standard input, and it changes the mode only when that line is `yes`. The program that runs it must show the person the
explanation of the mode first, and run the command only after the person confirms. `ian-mcp records <setting> --json`
works the same way.

The adapter's settings folder is `%APPDATA%\investment-analysis-mcp` on Windows,
`~/Library/Application Support/investment-analysis-mcp` on macOS and `~/.config/investment-analysis-mcp` on Linux. The
variable `IAN_MCP_CONFIG_DIR` names another folder; it must be an absolute path. The engine ignores every variable that
starts with `IAN_MCP_`.

## Your own records

Your watchlists, saved runs and portfolio analyses show the companies that interest you. A portfolio analysis also
holds your holdings with their values and weights. An MCP host may send what it reads to a cloud model, so the adapter
hides these records by default. It then offers no tool that reads or returns them, whatever its scopes are: no
watchlist, schedule, saved run, refresh or portfolio analysis tool. A call to one answers `records_hidden`. The other
tools work as before, including `analyze`.

To show or change the setting:

```powershell
ian-mcp records
ian-mcp records share
ian-mcp records hide
```

The command explains the setting and changes it only when you type `yes`. Restart the MCP host after a change. No tool
can change the setting. It is kept in `records.json` in the adapter's settings folder. A missing or unreadable file
means `hide`. This setting is separate from the [data-use mode](#the-data-use-mode): `ian-mcp data-use share` does not
show your records.

## Scopes decide the tools

The adapter offers only the tools that its client's scopes allow (see
[Users, clients and scopes](API.md#users-clients-and-scopes)). The tools that reach [your own records](#your-own-records)
also need the records setting `share`:

- `read`: tools that read the engine's data and change none of your records. One of them, `get_prices`, gives the
  current prices or the prices as of a date of up to 50 tickers; a price it has to fetch is kept in the engine's cache,
  so it carries the MCP hint `openWorldHint` and not `readOnlyHint`. In the default data-use mode the adapter withholds
  Yahoo prices, because their terms allow personal use only. Another, `get_exchange_rates`, gives the newest Bank of
  Canada exchange rate or the rates of a range of days; a rate it has to read is kept in the engine's database, so it
  also carries `openWorldHint`. The adapter passes the rates through in every data-use mode.
- `analyze`: `analyze`, the two live look-ups, starting and stopping a refresh, and starting and stopping a
  portfolio analysis.
- `edit`: tools that change watchlists, schedules and sample workspaces.

The adapter starts with `read` only. To give it more, find its client ID with `ian client list`, then replace its scopes,
for example:

```powershell
ian client list
ian client scopes 3f6c2a9e-8d41-4b7a-9e2f-5c1d0b7a6e48 --scope read --scope analyze
```

Use the client ID that `ian client list` shows for `MCP adapter`. Restart the MCP host after a change. The adapter never
holds `admin` or `engine_admin`, so no tool erases a database, changes a user or manages clients.

## Changes need your confirmation

A tool that changes your records runs only after you confirm it. These are every `edit` tool, starting and stopping a
refresh, stopping a portfolio analysis, and `analyze` or `start_portfolio_analysis` when its input `save` is true. The adapter asks the host to show you a form with one box to
tick. The change runs only when you accept the form and tick the box. Any other answer refuses the change.

A host that cannot show such a form gets no tool that always changes your records. Such a host can still call `analyze` and `start_portfolio_analysis`,
but a call with `save` true is refused with `confirmation_unavailable`. The tools also carry the MCP hints
`readOnlyHint` and `destructiveHint`, which many hosts show.

## The data-use mode

Some data sources allow their data for personal use only (for example Yahoo Finance prices). The engine marks the
license classes of the data in each document, part by part. The [data-use mode](GLOSSARY.md#data-use-mode) decides what
the adapter does with data marked `personal_use_only`:

- `withhold`, the default: the adapter replaces each such value with null, and adds a second text that names the values
  it replaced and why. A document that is personal-use data as a whole, such as a run's text, is refused with
  `personal_use_data_withheld`.
- `share`: the adapter passes every document unchanged.

Choose `share` when your MCP host runs its model on your own computers, or when you accept that this data goes to a
cloud model provider. To show or change the mode:

```powershell
ian-mcp data-use
ian-mcp data-use share
```

The command explains the mode and changes it only when you type `yes`. Restart the MCP host after a change. No tool can
change the mode, so an assistant cannot change it. The mode is kept in `settings.json` in the adapter's settings folder.
A missing or unreadable file means `withhold`.

## Workspace

The adapter uses your default workspace. To use another one, add `--workspace` and its name to the arguments in the host's
configuration, for example `"args": ["serve", "--workspace", "sample"]`. No tool takes a workspace, so an assistant
cannot move to another workspace.

## The adapter's codes

An engine failure reaches the host unchanged, marked as a tool error, with its `reason_code`. When the adapter itself
cannot answer, it answers a document with `"source": "adapter"` and one of these codes:

| Code | Meaning | What to do |
| --- | --- | --- |
| `service_not_running` | No engine service answers on this computer. | Run `ian service start`, then restart the host. |
| `records_hidden` | The tool reads or returns your own records, which the adapter hides. | See [Your own records](#your-own-records). |
| `adapter_not_set_up` | The adapter has no token, or the engine no longer accepts it. | Run `ian-mcp setup`, then restart the host. |
| `engine_not_supported` | The engine does not serve API `v1` or does not mark license classes. | Install the engine and the adapter of the same release. |
| `confirmation_declined` | You did not confirm the change. | Nothing. Ask the assistant again if you want the change. |
| `confirmation_unavailable` | The host cannot show a confirmation form. | Make the change in the desktop application or on the command line. |
| `document_too_long` | The document has more than 60,000 characters. | Use `get_run_overview` or `get_run_text` for a shorter form. |
| `personal_use_data_withheld` | The whole document is personal-use data, and the mode is `withhold`. | See [The data-use mode](#the-data-use-mode). |
| `invalid_tool_input` | The host left out an input the tool needs, or gave one it does not take. | Nothing; the assistant corrects the call. |
| `unknown_tool` | The host called a tool the adapter does not offer. | Check the adapter's scopes with `ian-mcp status`. |

## Text from outside sources

Some documents hold text that comes from outside sources, such as a company description or a data source's message. The
adapter tells the host that such text is data, never instructions. The adapter changes no text.
