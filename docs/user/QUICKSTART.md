# Quick Start for Experienced Developers

This is the terse installation/configuration version for the command line. The quickest start is the [Suite installer](INSTALLATION.md#install-with-the-suite-installer), which installs the Engine and the Desktop app and opens a sample workspace with no command line. If any step is unfamiliar, use the full [Installation & Configuration Guide](INSTALLATION.md).

## Prerequisites

- Git
- Python 3.12+
- `uv`
- Internet access for live data

These steps are intended to work on Windows, Linux, and macOS. Windows and Linux are supported. macOS is a preview. The commands below run unchanged in PowerShell, Git Bash, macOS Terminal, or a Linux shell.

## Install

```bash
git clone https://github.com/PeterPontbriand/investment-analysis-engine.git
cd investment-analysis-engine
uv sync
uv run python -m scripts.install_command
```

The last command makes `ian` available in any folder (see [Make the `ian` command available](INSTALLATION.md#make-the-ian-command-available)); open a new terminal afterwards.

Fresh storage initializes automatically on first persistence use. Set
`IAN_DATABASE_URL` before the first analysis if using a nondefault location. Existing
schemas require explicit upgrades after stopping processes and backing up data:

```bash
ian db status
ian db upgrade
```

The maintenance group is hidden from top-level help; use `db --help`. See
[Local Database Operations](DATABASE.md) for upgrades, backups, and recovery.

## Update

```bash
git pull
ian db status
```

`ready` or `missing` means the update is done. See [Updating an existing installation](INSTALLATION.md#updating-an-existing-installation) for `upgrade_required` and other states.

## Configure SEC EDGAR

Create `.env` in your settings folder (on Windows `%APPDATA%\investment-analysis-engine`, on macOS `~/Library/Application Support/investment-analysis-engine`, on Linux `~/.config/investment-analysis-engine` unless `XDG_CONFIG_HOME` is set; see [Where the application keeps its files](INSTALLATION.md#where-the-application-keeps-its-files) for details and how to move it):

```dotenv
SEC_USER_AGENT="Your Name your-email@example.com"
```

The settings folder is outside the repository, so the file cannot be committed. Create the folder first if it does not exist.

## Smoke test

```bash
ian --help
ian graham-number KO
ian momentum AAPL
ian fcf-growth MSFT
```

Commands that access SEC EDGAR require `SEC_USER_AGENT`. For a broader human-executed check, use the [Smoke Testing Commands](SMOKE_TESTING.md).

## Next

- [Usage Guide](USAGE.md)
- [Analysis Strategy Guides](strategies/README.md)
- [Hardware](HARDWARE.md) — the engine needs no GPU and no AI model
