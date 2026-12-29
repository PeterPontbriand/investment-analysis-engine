# Investor & User Documentation

This section is for people **using Investment Analysis Engine**.

## Get the application running

- [Install with the Suite installer](INSTALLATION.md#install-with-the-suite-installer) — the quickest start: one download installs the Engine and the Desktop app, and the Desktop app opens a sample workspace with results.
- [Installation & Configuration](INSTALLATION.md) — patient, beginner-friendly setup instructions with explanations of Git, the installation folder, SEC EDGAR identification, and troubleshooting.
- [Local Database Operations](DATABASE.md) — schema preparation, cache settings, backup, and recovery.
- [Quick Start](QUICKSTART.md) — terse setup for experienced developers and technically comfortable users.
- [Hardware](HARDWARE.md) — what the engine needs. A GPU and an AI model are not required.

## Use the application

- [Usage Guide](USAGE.md) — common command structure, available analysis strategies, presentation modes, historical analysis, overrides, data-source selection, and the technical Golden Suite command.
- [Local Research Workspace](WORKSPACE.md) — saving a result, named watchlists, refreshing many tickers at once, and browsing saved Analysis Runs.
- [Local HTTP API](API.md) — `ian serve`, the engine service (`ian service`) and their authentication, for writing a program on the same computer that reads and changes watchlists, analyzes a ticker, and reads saved runs and run comparisons.
- [MCP Adapter](MCP_ADAPTER.md) — `ian-mcp`, which lets an AI assistant use the engine through the Model Context Protocol: setup, scopes, confirmation of changes and the data-use mode.
- [Smoke Testing Commands](SMOKE_TESTING.md) — representative commands to run after an installation or update, covering direct analysis and the watchlist workflow, and how to record the result.
- [Analysis Strategy Guides](strategies/README.md) — method-specific use, interpretation, assumptions, data sources, comparison points, and limitations.

## Understand the terminology and calculations

- [Beginner’s Guide to Investment Analysis](BEGINNER_GUIDE.md) — a guided introduction to the project’s financial concepts and how facts become metrics, methods, and strategy results.
- [Glossary](GLOSSARY.md) — plain-language definitions of the finance and analysis terms used by the application, with a short section of command-line terms. Terms for people who work on the code are in the [Contributor Glossary](../project/CONTRIBUTOR_GLOSSARY.md).
- [Financial Math & Data Conventions](FINANCE_MATH.md) — authoritative formulas and financial conventions used by implemented analysis strategies.

## For people who work on the code

The design and the contributor rules are in [Project & Technical Documentation](../project/README.md).
