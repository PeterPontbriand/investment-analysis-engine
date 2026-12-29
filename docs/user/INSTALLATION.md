# Installation & Configuration

This guide covers the installation and configuration of Investment Analysis Engine.

The quickest way to start is the Suite installer. It is one download that installs the Engine and the Desktop app. You then open the sample workspace in the Desktop app and see results at once. This route needs no command line, no Git and no Python. [Install with the Suite installer](#install-with-the-suite-installer) describes it.

If you prefer the command line, or need more control, the guide then describes two manual routes: an install script for the Engine alone, and the source code with Git. After either route you provide the identification that some data sources require.

You do **not** need a GPU or a local AI model to run direct deterministic analysis.

The steps are intended to work the same way on Windows, Linux, and macOS, and efforts have been made to keep them so. Windows and Linux are supported. macOS is a preview: no person has tested each release on a Mac. Unless the guide labels a command for particular terminals, the commands in `bash` blocks run in any of the terminals listed in [Choose an installation folder](#choose-an-installation-folder). Where a step differs by system, the guide says so.

If Git, Python virtual environments, and environment variables are already familiar to you, the [Quick Start](QUICKSTART.md) is much shorter.

---

## 1. Installation

### Install with the Suite installer

The [Suite installer](https://peterpontbriand.github.io/investment-analysis-suite/) is the recommended way to install. It is one program that installs, updates and removes the Engine and the Desktop app, and keeps itself up to date. It needs Windows 10 or later, 64-bit Linux, or (as a preview) macOS 13.5 or later on a Mac with Apple silicon.

1. Open the [download page](https://peterpontbriand.github.io/investment-analysis-suite/) and download the installer for your computer.
2. Open the installer. It is not signed yet, so your system may warn you the first time. The download page says what to select on Windows, macOS and Linux.
3. Under **Investment Analysis Engine**, select **Install**. The Engine does the analysis for the other apps, so install it first.
4. Under **Investment Analysis Desktop**, select **Install**.
5. Open the Desktop app. The first time, it asks for your name and email address. The SEC requires every program that reads its company filings to say who is asking, and [SEC EDGAR identification](#sec-edgar-identification) explains this. Then select **Open sample workspace** on **Getting started**.

The sample workspace holds example watchlists and saved analyses of well-known companies. Opening it needs no internet connection. Its figures are a snapshot, so they are not today's. The Desktop app's guide, [Using the Desktop app](https://github.com/PeterPontbriand/investment-analysis-desktop/blob/main/docs/user/USING_THE_DESKTOP_APP.md), explains each screen.

The Suite installer also updates the Engine and the Desktop app, removes them, and sets up the [MCP adapter](MCP_ADAPTER.md) for an AI app. Removing the Engine keeps your databases, backups, settings and logs.

The rest of this section is for people who prefer the command line or who need more control. The command line uses the same Engine, and the Suite installer and the install script keep it in the same place.

### Install the engine alone

A *release* is a ready-made copy of one version of the application, published on the project's
[releases page](https://github.com/PeterPontbriand/investment-analysis-engine/releases). A version such as
`1.1.0rc1` is a pre-release, which is for testing. Installing one needs no Git, no copy of the project's files and no Python of your own. The [suite installer](https://github.com/PeterPontbriand/investment-analysis-suite) runs the same
install script that this section describes. The [Git route](#install-from-the-source-code-with-git) stays the route for developers and for anyone who wants to read or change the code.

The script puts the engine in the [runtime folder](#the-runtime-folder), starts the engine service, makes it start at login, and puts the
`ian` command on your `PATH`. It never creates, upgrades or erases a database.

1. Download `install.sh` (macOS and Linux) or `install.ps1` (Windows) from the page of the release that you want, into any folder.
2. Run it. On macOS and Linux:

   ```bash
   sh install.sh
   ```

   On Windows PowerShell:

   ```powershell
   powershell -ExecutionPolicy Bypass -File .\install.ps1
   ```

   The launcher uses the `uv` on your computer when it is version 0.12.4 or newer. An older `uv` makes a service that opens a console window at each login. Otherwise the launcher installs one `uv` version, which it names, into the runtime folder. Then it runs
   `install_engine.py` with a Python 3.12 that `uv` manages. The launcher takes `install_engine.py` from its own folder, or downloads the
   newest release's copy. `--version 1.0.0` names a release instead; that version is only an example.
3. Open a new terminal, and check:

   ```bash
   ian about --json
   ```

   It reports the version you installed and no installation folder. Your settings, database and logs are kept where
   [Where the application keeps its files](#where-the-application-keeps-its-files) describes, exactly as for the Git route.

The script checks every file of the release against `SHA256SUMS` before it installs anything. It refuses a file that does not match. It then
builds the engine in a new folder `installs/<version>-<n>` in the runtime folder, with `uv pip install --require-hashes` for the supporting
software, so that `uv` refuses anything that is not the piece the release was tested with. When any step fails, the script deletes the new
folder and changes nothing else.

The launchers pass their arguments to the script. With no argument they run `install`. These are the script's commands:

| Command | What it does |
| :--- | :--- |
| `install` | Installs the engine, as above. `--adapter` adds the [MCP adapter](MCP_ADAPTER.md). `--no-login-start` leaves out the start at login. On Linux, `--start-without-login` also starts the service when the computer starts, with no one logged in (see [A computer that stays on](#a-computer-that-stays-on)). |
| `update` | Installs a newer release beside the live one and switches to it. It refuses an older version. |
| `adapter add` | Adds the adapter to the live install. `adapter remove` takes it away. |
| `remove` | Runs `ian service uninstall`: it removes the engine program and keeps every database, backup, setting and log. `--force` stops the service at once. |
| `check` | Prints the live version, whether the adapter is there, and whether the service runs. |

`--release-dir <folder>` makes `install`, `update` and `adapter add` use release files that you have downloaded already. `--json` prints one
JSON object on each line for each step and for the result. The exit code is 0 for success and 1 for a failure. It is 3 when a refresh runs or
waits and `update` therefore does not stop the service: run the command again later, or add `--wait` to make it check every 5 seconds.

An update keeps the choice about the start at login, and keeps the adapter when it was installed. It stops the old service only when no
refresh runs or waits, starts the new one, and deletes the old install folder after the new service answers.

Each release has these files:

- `investment_analysis_engine-<version>-py3-none-any.whl`, the application, packed as a Python *wheel* (a single installable file);
- `investment_analysis_mcp-<version>-py3-none-any.whl`, the adapter;
- `requirements.txt` and `requirements-mcp.txt`, the exact supporting software of the application and of the adapter. Each piece has a
  *checksum* (a fingerprint of the file);
- `install_engine.py`, `install.sh` and `install.ps1`, the install script and its two launchers;
- `docs-site-<version>.zip`, the pages of the documentation website for this release (the install script does not use it); and
- `SHA256SUMS`, the checksum of each file above.

### A computer that stays on

An engine service that runs all day, for scheduled refreshes or for several computers, belongs on a computer that stays on. The service
starts at login. A computer that nobody logs into, such as a small computer on a shelf, needs one more setting: *lingering*, which tells
Linux to start your services when the computer starts. On Linux, add the option when you install or enable the start at login:

```bash
sh install.sh --start-without-login
ian service enable --start-without-login
```

Linux can refuse the change without administrator rights. The command then prints the one command to run, which is
`sudo loginctl enable-linger` followed by your user name. `ian service status` says "It also starts when no one is logged in." once
lingering is on. `ian service uninstall` leaves lingering as it finds it and prints how to turn it off, because other programs may use it.
The option works only on Linux.

What an always-on computer needs:

- **Storage that survives frequent writes.** The database and its backups are written often. Use a solid-state drive, not a bare memory card.
- **A way to shut down cleanly.** Shut the computer down with the system's own command or a power button that does it. Pulling the power is the main way to lose data.
- **A supported system.** The Engine is supported on Windows and Linux. macOS is a preview: an advisory check runs on a Mac runner, and no person has tested each release on a Mac. The automated checks run on x86-64 Linux, not on ARM Linux.
- **The network.** The computer must be on, and able to reach SEC and Yahoo Finance, at each scheduled refresh.

A Raspberry Pi 4 with 64-bit Debian and a solid-state drive, in a case with a power button that shuts it down cleanly, is the first computer in
use as an Engine host. That is one example, not a requirement, and it is not yet tested by the Engine's automated checks.

### Install from the source code with Git

This route is for people who want to read or change the code, and for anyone who prefers it. It needs more software than the routes above: Git, `uv` and an internet connection. `uv` downloads a suitable Python by itself when your computer has none.

#### Install the required tools

Git is a widely used program for copying software projects from services such as GitHub and, later, getting updates to those projects. You do not need to learn Git's developer features to follow this guide.

You need:

- [Git](https://git-scm.com/downloads/) — used here to download Investment Analysis Engine and later obtain updates.
- [Python 3.12 or newer](https://www.python.org/downloads/) — the programming language Investment Analysis Engine uses. You can skip this when you let `uv` download Python for you, which it does when it finds none.
- [`uv`](https://docs.astral.sh/uv/getting-started/installation/) — sets up the supporting Python software Investment Analysis Engine needs and runs its commands.
- Internet access when you want live market or filing data.

**One more Git term you will see:** a Git *repository* is simply the project's collection of files plus a record of how those files have changed over time. You do not need to understand Git internals to install the application.

#### Choose an installation folder

Open a terminal (PowerShell, Windows Terminal, Git Bash, macOS Terminal, or a Linux shell), change to the folder where you want Investment Analysis Engine to live, and run:

```bash
git clone https://github.com/PeterPontbriand/investment-analysis-engine.git
cd investment-analysis-engine
```

The new `investment-analysis-engine` folder is referred to throughout the user documentation as the **installation folder**.

#### Set up the application

From inside the installation folder, run:

```bash
uv sync
```

This lets `uv` download and set up the supporting Python software that Investment Analysis Engine needs.

The first analysis that needs local storage initializes a missing or verified
empty database automatically. Existing databases require explicit upgrades.

For database location overrides, upgrades, backups, and recovery, see
[Local Database Operations](DATABASE.md). Set any database override before the first analysis.

#### Make the `ian` command available

From the installation folder, run once:

```bash
uv run python -m scripts.install_command
```

It prints where it put the `ian` command and which installation that command runs. Open a new terminal, then check:

```bash
ian --help
```

If you see the Investment Analysis Engine help text, the command is available. Help does not open or verify the
database. `ian about` shows which installation the `ian` command runs: its version, its folder and its Git commit.

From then on, `ian` works in any folder and always runs this installation. Running the same command from another
copy of the application points `ian` at that copy instead. To remove the command, run `uv tool uninstall ian-launcher`.

#### Updating an existing installation

This section is for an installation made with Git. The Suite installer updates the Engine and the Desktop app, and `install.sh update` or `install.ps1 update` updates an installation made with the install script.

If `ian` is not available yet, do [Make the `ian` command available](#make-the-ian-command-available) first. Then, from the installation folder, run these two commands in order:

```bash
git pull
ian db status
```

`git pull` downloads the latest version of the application. The first `ian` command after an update may take a moment while it brings the installation's supporting software up to date. Updating never touches your settings, your database or your logs, which are kept outside the installation folder (see [Where the application keeps its files](#where-the-application-keeps-its-files)).

Read the `State:` line of the status:

- `ready` or `missing`: the update is done. `missing` means this installation has not yet run an analysis, so there is no database yet (the command then exits with status 1, which is expected); it is created on first use.
- `upgrade_required`: the new version needs an upgraded database. Let any application processes finish and upgrade as [First use and explicit upgrades](DATABASE.md#first-use-and-explicit-upgrades) describes.
- Any other state: use [Local Database Operations](DATABASE.md).

---

## 2. Configuration

Configuration tells Investment Analysis Engine how to identify itself to certain data services and, optionally, how to use services for which you have an account.

### SEC EDGAR identification

Analysis strategies that use company filings can obtain public financial facts from the U.S. [SEC](GLOSSARY.md#sec) [EDGAR](GLOSSARY.md#edgar) system.

The SEC asks automated software to identify itself in the HTTP `User-Agent` header. Investment Analysis Engine therefore requires an SEC identity before requesting SEC data: your name and email address, set once with the application, or the `SEC_USER_AGENT` setting.

Use your real name and an email address you can receive mail at. The application sends them to the SEC as one line, such as:

```text
Your Name your-email@example.com
```

This is **not** a financial assumption, brokerage identity, SEC account, or analysis value. It is simply responsible identification for automated access to the SEC's public systems.

See the SEC's [Accessing EDGAR Data](https://www.sec.gov/search-filings/edgar-search-assistance/accessing-edgar-data) and [Developer Resources](https://www.sec.gov/about/developer-resources).

#### Set your name and email with the application

Replace the example name and email address with your own before you run the command:

```bash
ian user set --name "Your Name" --email your-email@example.com
ian user show
```

The name and email are kept in the settings folder (see [Where the application keeps its files](#where-the-application-keeps-its-files)), and the next request to the SEC uses them; a running `ian serve` or engine service needs no restart. The desktop application and the local HTTP API set the same name and email.

On the command line, `SEC_USER_AGENT` comes first when it is set, in the terminal or in the `.env` file below; then your name and email. The local HTTP API and the desktop application never read `SEC_USER_AGENT`: they use only your name and email.

If you stored an SEC identity with an earlier version, `ian db upgrade` gives it to you as your name and email when you have not set them yet. Run `ian db upgrade` first if the application reports that the database needs an upgrade.

#### Alternative: create a `.env` configuration file

In the settings folder (see [Where the application keeps its files](#where-the-application-keeps-its-files)), create a plain-text file named `.env` containing:

```dotenv
SEC_USER_AGENT="Your Name your-email@example.com"
```

Replace `Your Name` and `your-email@example.com` with your actual name and a real email address that you can receive mail at. Do **not** leave the example identity unchanged.

Investment Analysis Engine loads this file automatically, and only from the settings folder: a `.env` file in the folder you run it from, or in the folder you cloned, is not read. A value set in the terminal wins over the same value in the file. The file lives outside any project folder, so it cannot be committed by accident.

#### Temporary alternative: set it only for the current terminal

PowerShell:

```powershell
$env:SEC_USER_AGENT = "Your Name your-email@example.com"
```

Git Bash, macOS, or Linux:

```bash
export SEC_USER_AGENT="Your Name your-email@example.com"
```

The temporary form disappears when that terminal session ends.

The [Analysis Strategy Guides](strategies/README.md) describe supported data sources and any provider-specific limits for each strategy.

### Where the application keeps its files

The application keeps your settings, database and logs in folders of your own user account, not in the folder you installed it from:

| | Settings folder | Data folder (the database) | Log folder |
| :--- | :--- | :--- | :--- |
| Windows | `%APPDATA%\investment-analysis-engine` | `%LOCALAPPDATA%\investment-analysis-engine` | `%LOCALAPPDATA%\investment-analysis-engine\Logs` |
| macOS | `~/Library/Application Support/investment-analysis-engine` | the same folder | `~/Library/Logs/investment-analysis-engine` |
| Linux | `$XDG_CONFIG_HOME/investment-analysis-engine` | `$XDG_DATA_HOME/investment-analysis-engine` | `$XDG_STATE_HOME/investment-analysis-engine/log` |

On Linux the `XDG_*` variables usually are not set, and the folders are then `~/.config`, `~/.local/share` and `~/.local/state` below your home folder. The application never creates a folder just by looking for it: the database folder appears when the database is first needed, and the log folder when a command starts.

Inside them:

- `.env` in the settings folder holds your settings, and may hold `SEC_USER_AGENT` for the command line (see below);
- `service-store.json` in the settings folder holds your name and email, your database and the applications registered to use the engine service, with a hash of each one's key and never the key. It is readable only by you. `service-store.lock` and `service-origins.lock` hold nothing; they keep two changes to the store, or to the origins file, from running at once;
- `strategies/<name>.toml` in the settings folder holds your own values for an analysis method (see [Strategy settings files](#strategy-settings-files));
- `providers/sec_edgar.toml` in the settings folder holds your reviewed ticker-to-registrant overrides for SEC data (see [Provider settings files](#provider-settings-files));
- `investment-analysis-engine.sqlite3` in the data folder is the database (see [Local Database Operations](DATABASE.md));
- `service.json`, `service-credential`, `service-origins.json` and `service.lock` in the settings folder belong to the engine service, which every application on the computer can share (see [The engine service](API.md#the-engine-service)); each is readable only by you;
- `app.log` in the log folder is the application log. A `trajectories` folder there was written by engine versions up to 0.2.0a9, which recorded run telemetry; nothing reads it, and you can delete it.

Three variables move a folder, and each must be a full (absolute) path: `IAN_CONFIG_DIR` for the settings folder, `IAN_DATA_DIR` for the data folder and `IAN_LOG_DIR` for the log folder. The runtime folder has its own variable, `IAN_RUNTIME_DIR`. `IAN_DATABASE_URL` names the database file directly and wins over `IAN_DATA_DIR`. `IAN_CONFIG_DIR` has to be set in the terminal's own environment, because it says where `.env` is; it cannot be set inside `.env`, and the application stops with a message if it is.

A relative path in any of these is refused, with a message that names the variable. On Windows, a path Git Bash writes as `/e/Data` is refused too, because Windows would place it under the root of the current drive; write `E:/Data`.

The application only reads the settings folder and never writes to it, except for the service store and the engine service's own files listed above.

### The runtime folder

The runtime folder holds the installed engine program. Every application on the computer that uses the engine finds it in the same place, installs it in the same way, and removes it in the same way. It is not one of the three folders above, so a test or a sandbox that moves the data does not move the program, and erasing your data never touches it.

| | Runtime folder |
| :--- | :--- |
| Windows | `%LOCALAPPDATA%\investment-analysis-engine-runtime` |
| macOS | `~/Library/Application Support/investment-analysis-engine-runtime` |
| Linux | `~/.local/share/investment-analysis-engine-runtime` |

`IAN_RUNTIME_DIR` moves it, as a full (absolute) path. It is for tests and sandboxes.

Inside it:

- `installs/<version>-<n>/` holds one installed engine. `<version>` is the engine version and `<n>` counts the installs of that version. An install never moves, and its Python environment is in its `venv` folder, so `venv/Scripts/ian.exe` on Windows and `venv/bin/ian` on macOS and Linux is the `ian` command of that install. A new version goes into a new folder beside the old one.
- `current.json` names the install that is live. It is written last, by writing a temporary file and renaming it over the marker, so a half-finished install never becomes the live one. It holds four text fields: `install` (the folder name below `installs/`), `engine_version`, `wheel_sha256` and `requirements_sha256`. An application that needs the engine reads `current.json`, runs the `ian` command of that install, and compares `engine_version` with the version it needs. It never downloads, installs or updates the engine itself.
- `bin/` holds the command shims `ian` and, with the MCP adapter, `ian-mcp`. A shim always runs the live install. The install puts this folder on your `PATH`: on Windows as one entry of your own `Path` value, and on macOS and Linux as a block of lines in a shell profile file, between the two marker lines `# >>> investment-analysis-engine >>>` and `# <<< investment-analysis-engine <<<`. The uninstall removes exactly that entry or block. A profile file with no such block stays as it is.
- `python/`, `cache/` and `tools/` hold the Python downloads and the installer's work files, which the installs share.

`ian service uninstall` removes the engine program and keeps your data. It stops the service, removes the start at login, the `PATH` entry and every registered application, and deletes the runtime folder. It keeps every database, backup, setting and log, and it says where they stay. It is refused with `operation_in_progress` while a refresh runs or waits; `--force` stops the service at once. It deletes a folder only when the folder holds `current.json` or `installs`, so a wrong `IAN_RUNTIME_DIR` never deletes another folder. On Windows the system can keep a file that the running program uses; the command then says that the runtime folder remains, and you delete it after the command has ended. A second run changes nothing, so a run that stopped half way can be repeated. The registered applications are removed from the service store; the users, the database registry and the workspaces stay. After a new install, each application registers again.

### Engine settings

Every engine setting is read from an environment variable named `IAN_<NAME>`, in any letter case. The documented spelling is upper case, for example `IAN_DATA_DIR`, `IAN_DATABASE_URL` or `IAN_LOG_DIR`. Names without the `IAN_` prefix are not read.

The provider credential keeps its own name and is the only exception: `SEC_USER_AGENT`, also in any letter case. Do not add the `IAN_` prefix to it.

A `.env` file therefore contains the provider credential as above plus any settings you override, for example:

```dotenv
SEC_USER_AGENT="Your Name your-email@example.com"
IAN_DATA_DIR="E:/FinancialData"
```

The values `IAN_DATA_DIR`, `IAN_LOG_DIR` and the file path in `IAN_DATABASE_URL` must be absolute paths.

These are all the variables the engine reads, except one that only tests use ([Developer setup](../project/DEVELOPER_SETUP.md) describes it). From release 1.0.0 the engine keeps them; a variable that is not in this
table can change in any release.

| Variable | What it sets | Default |
| :--- | :--- | :--- |
| `SEC_USER_AGENT` | The name and email the command line sends to SEC EDGAR when no user is set (see [SEC EDGAR identification](#sec-edgar-identification)). | none |
| `IAN_CONFIG_DIR` | The settings folder (see [Where the application keeps its files](#where-the-application-keeps-its-files)). | your system's settings folder |
| `IAN_DATA_DIR` | The data folder, which holds the database. | your system's data folder |
| `IAN_LOG_DIR` | The log folder, which holds `app.log`. | your system's log folder |
| `IAN_RUNTIME_DIR` | The runtime folder (see [The runtime folder](#the-runtime-folder)). | your system's runtime folder |
| `IAN_DATABASE_URL` | The database file, as a SQLite URL; it wins over `IAN_DATA_DIR` (see [Local Database Operations](DATABASE.md#choose-the-database-location)). | the database file in the data folder |
| `IAN_DATABASE_BUSY_TIMEOUT_MS` | How long a command waits for a database that another program is writing, in milliseconds. | 5000 |
| `IAN_HISTORICAL_CACHE_TTL_SECONDS` | How long stored price history is used again before it is asked for anew, in seconds (see [Cache behavior](DATABASE.md#cache-behavior)). | 3600 |
| `IAN_FINANCIAL_CACHE_TTL_SECONDS` | How long stored financial statements are used again, in seconds. | no limit |
| `IAN_QUOTE_CACHE_TTL_SECONDS` | How long a stored quote is used again, in seconds; 0 turns the reuse off. | 300 |
| `IAN_INSTRUMENT_PROFILE_TTL_SECONDS` | How long a stored instrument profile is used again before a lookup asks Yahoo Finance anew, in seconds. | 2592000 (30 days) |
| `IAN_YAHOO_FINANCE_REQUESTS_PER_SECOND` | The most requests per second that the engine sends to Yahoo Finance, for every program of the engine on the computer together; from more than 0 to 100. A request waits for its turn and never fails because of this limit. | 4 |
| `IAN_PROVIDER_CHECK` | Whether a failure from a data provider is followed by one test request to that provider (see [An error starts with a line about Yahoo Finance or SEC EDGAR](#an-error-starts-with-a-line-about-yahoo-finance-or-sec-edgar)). | `true` |
| `IAN_PROVIDER_CHECK_TIMEOUT_SECONDS` | The time limit of that test request, in seconds, from more than 0 to 60. | 10 |
| `IAN_BACKUP_CHECK_ENABLED` | Whether the engine service checks its own backups in the background (see [Back up and restore](DATABASE.md#back-up-and-restore)). | `true` |
| `IAN_BACKUP_CHECK_INTERVAL_DAYS` | The days between two checks of one backup, from 1 to 3650. | 7 |
| `IAN_BACKUP_CHECKS_PER_RUN` | The most backups that one pass of the check examines, from 1 to 100; the newest first. | 3 |
| `IAN_LOG_LEVEL` | The lowest level of the records the log keeps: `DEBUG`, `INFO`, `WARNING`, `ERROR` or `CRITICAL`. | `INFO` |
| `IAN_WORKSPACE` | The workspace a command works in, as `--workspace` sets it (see [Usage](USAGE.md)). | `default` |

The log file is named `app.log`. It starts a new file each day, and also when it reaches one megabyte, and keeps the
last five. These values are fixed.

At startup (including `ian --help`) the application checks the `IAN_` variables.

An `IAN_` variable that matches no setting does not stop the application. It is usually a typo, or a setting that the engine no longer has, such as the `IAN_TELEMETRY_` settings. Another program can also use a variable that starts with `IAN_`. The application prints one sentence that names the variable to the error stream, writes the same sentence to the log, ignores the variable and goes on. Variables that start with `IAN_MCP_` belong to the MCP adapter, and the engine does not check them.

The application prints a one-sentence message that names the variable to the error stream and exits with code 2 in these cases:

- Two variables that differ only by letter case are both set for the same setting.
- The value of a variable is not valid for its setting. The message says what was wrong and never repeats the value.

The application name, version and text encoding are fixed and cannot be overridden.

### Strategy settings files

Some analysis methods have tunable values: Momentum (the two moving-average windows, the RSI period and the first day of the price history), Graham Growth (its constants), Market beta (the window, the minimum number of months and the two default benchmarks) and Portfolio beta (the window and the minimum number of months). Their defaults ship inside the application and are not edited. To use other values, create a file named after the method in the `strategies` folder of your settings folder: `strategies/momentum.toml`, `strategies/graham-growth.toml`, `strategies/beta.toml` or `strategies/portfolio-beta.toml`. The file may hold only the keys you want to change; every other key keeps its shipped default. For example, a `strategies/momentum.toml` holding only `rsi_period = 21` changes the RSI period and nothing else. The keys are listed in each method's guide ([Momentum](strategies/MOMENTUM.md), [Graham Growth](strategies/GRAHAM_GROWTH.md), [Market beta](strategies/BETA.md#settings), [Portfolio beta](strategies/PORTFOLIO_BETA.md)).

Changes take effect at the next command you run. A watchlist selection keeps the windows and RSI period that it was created with. Editing those values therefore changes only selections that you create afterwards. The first day of the price history applies whenever an analysis or refresh runs. A Market beta selection keeps its window and minimum, and a selection that names no benchmark takes the default benchmark when it runs. Graham Growth's constants apply when an analysis runs, and each saved run records the constants it used.

Every file is checked at startup, including by `ian --help`. A missing file of your own is normal. A settings file can be invalid TOML, or it can hold an unknown key or an invalid value. In this case every command stops with exit code 2. It prints one message. The message gives the full path of the file that the key came from, names the key and says what is wrong. The message never repeats the value. Correct the key it names, or delete your file to return to the shipped defaults.

### Provider settings files

SEC EDGAR maps a ticker to a registrant (a CIK) through SEC's own ticker file. The application cannot analyze a ticker from that file when SEC has moved the ticker to a new registrant or lists it under two. To name the registrant yourself, create `providers/sec_edgar.toml` in your settings folder:

```toml
[ticker_overrides]
XOM = 34088
```

Each entry is a ticker and a CIK of up to ten digits, and wins over SEC's file. The shipped table is empty. The file is checked at startup like the strategy files, with the same message for an invalid key or value. [Provider debugging](../project/PROVIDER_DEBUGGING.md#which-registrant-a-ticker-names) lists the messages that point to an override.

---

## 3. Verify the setup

First check the application itself:

```bash
ian --help
```

To see a result without any further setup, look at the sample workspace. It comes with the Engine, needs no internet connection and needs no name and email:

```bash
ian workspace create demo
ian --workspace demo watchlist list
```

[Sample workspaces](WORKSPACE.md#sample-workspaces) explains what the sample holds and how to delete it. The Desktop app shows the same sample on screens.

To check live data, run a Momentum analysis. It reads prices from Yahoo Finance only, so it needs no name and email:

```bash
ian momentum AAPL
```

Once you have [set your name and email](#set-your-name-and-email-with-the-application) (or `SEC_USER_AGENT`), a simple Graham analysis checks the data from the SEC as well:

```bash
ian graham-number KO
```

You can also verify the annual-fundamentals growth strategy:

```bash
ian fcf-growth MSFT
```

Once installation is working, continue with the [Usage Guide](USAGE.md). The [Smoke Testing Commands](SMOKE_TESTING.md) provide a broader human-executed check.

---

## 4. Troubleshooting

### A database readiness error appears

The message identifies the selected database and a next action without requiring
`--diagnostics`. Inspect it with `ian db status`.
For an upgrade-required error, let application processes finish and run `ian db upgrade`
against the same target; it makes a backup of your data first.
Preserve incompatible or corrupt storage for inspection; do not delete it or
stamp its revision. See [Local Database Operations](DATABASE.md) for error codes,
target overrides, locking and recovery.

### "SEC EDGAR access is not configured"

Set your name and email with `ian user set` as [shown above](#set-your-name-and-email-with-the-application). On the command line, `SEC_USER_AGENT` in the `.env` file in your settings folder, or set in the current terminal, also works.

### `git`, `python`, or `uv` is "not recognized" / "command not found"

The corresponding prerequisite is either not installed or its executable is not available to the terminal. Revisit the official installation link for that tool, then open a new terminal and try again.

### `ian` is "not recognized" / "command not found"

Do [Make the `ian` command available](#make-the-ian-command-available), then open a new terminal. If `ian` is still not recognized, the command folder the installer printed is not on the path: run `uv tool update-shell` and open a new terminal.

### `ModuleNotFoundError: No module named 'ian_launcher'`

The copy of the application that `ian` was installed from has been moved or deleted. Run `uv run python -m scripts.install_command` from the current copy to point `ian` at it, or run `uv tool uninstall ian-launcher` to remove the command.

### `uv sync` fails

Confirm that:

- you are inside the `investment-analysis-engine` installation folder;
- your Python version satisfies the project requirement; and
- your Internet connection can reach the package sources used by `uv`.

### An error starts with a line about Yahoo Finance or SEC EDGAR

After a command fails because a data provider failed, the application sends one small test request to that provider
and prints what it found as the first line. It tests the provider, not your request. The line is one of seven; the
examples name Yahoo Finance, and SEC EDGAR reads the same.

- **"is not answering: a test request also failed"**: the provider could not be reached. Check your connection, a
  proxy, and for SEC EDGAR the `SEC_USER_AGENT` identity, then try again.
- **"is limiting requests: a test request was also refused"**: the provider is throttling you. Wait before trying again.
- **"answered a test request in a form this application does not read"**: the provider changed what it sends. This is
  not caused by your command or your settings; report it.
- **"returned no data for a known test ticker. It may be limiting requests."**: the provider answered with nothing for
  a ticker that always has data. Yahoo Finance can do this when it throttles, so wait and try again.
- **"answered a test request normally. The failure may be specific to this request."**: the provider works, so look
  at the ticker, the date or the options you used.
- **"was not checked (the provider check is turned off)"**: you used `--no-provider-check` or set
  `IAN_PROVIDER_CHECK=false`. Remove either to see a verdict.
- **"could not be checked"**: no verdict was reached, for example SEC access is not set up (see above).

Set `IAN_PROVIDER_CHECK=false` to turn the check off for every command, and `IAN_PROVIDER_CHECK_TIMEOUT_SECONDS`
(default `10`) to change its time limit. With `--json` the same request is sent, no line is printed, and the finding
is the document's `provider_check` element; a failed call can then take up to 12 seconds longer per implicated
provider, which `--no-provider-check` avoids. See [Usage](USAGE.md#after-a-provider-failure-the-first-line) for the
details.

### A ticker returns no usable result

That does not necessarily mean installation failed. A security may lack data required by a particular method. See the relevant [Analysis Strategy Guide](strategies/README.md) and use `--details` / `--diagnostics` where appropriate.

---

## Security and privacy reminders

- Do not put real API keys, email addresses, or any other secrets anywhere except in the `.env` file in your settings folder.
- Treat `.env` as private local configuration.
- Use a genuine SEC User-Agent identity suitable for automated access.
- Review the terms, permissions, and licensing of any data service you use.
