# Assistant support plan

## At a glance

- **What this is:** three Engine changes that Investment Analysis Assistant needs, approved by the project owner on 2027-01-01.
- **What it is not:** model code in the Engine, a spec or a design. The Engine still has no interaction with a language model.
- **Rules it follows:** the [local HTTP API rules](../../ARCHITECTURE.md#local-http-api-rules). Each change is additive within `/v1`.

## Sequence and status

| Unit | Scope | Status | Completed |
| :--- | :--- | :--- | :--- |
| [FA.1](#fa1-the-mcp-adapter-keeps-the-users-records-private) | The MCP adapter hides portfolio analyses, watchlists and saved runs by default | Complete | 2027-01-02 |
| [FA.2](#fa2-short-text-for-answer-cards) | Short "what it means" and "what it does not show" help text | Next | |
| [FA.3](#fa3-a-token-scope-for-public-data-only) | A token scope for public data only | Planned | |

## FA.1: The MCP adapter keeps the user's records private

- **Problem:** the adapter starts with the `read` scope. With it, an MCP host with a cloud model can read watchlists and saved runs, which show the companies that interest the user. The default data-use mode withholds a saved portfolio analysis only because it also holds personal-use data. In the `share` mode, the holdings with their values and weights pass. This finding comes from reading the code, and no run has confirmed it.
- **Decision:** the adapter hides portfolio analyses, watchlists and saved runs until the user turns them on with one command. That command is separate from `ian-mcp data-use share`.
- **Scope:** the adapter and its guide. The unit does not wait for FA.3.
- **Branch:** `feat/fa-1-mcp-private-records`.
- **Built:** `ian-mcp records [hide|share]` keeps the setting, and `hide` is the default. Hidden tools are those that read or return a watchlist, a schedule, a saved run, a refresh or a portfolio analysis, including the tools that start or change them. `analyze` stays, because it returns only the analysis that the host asked for. A hidden tool answers `records_hidden`. The adapter has no slice plan, because the decision above holds the design.
- **Detail:** [MCP adapter guide](../../../user/MCP_ADAPTER.md#your-own-records).

## FA.2: Short text for answer cards

- **Problem:** the strategy guides say what a result means and what it does not show, but the text is long and mixed with command-line text. An application cannot show it on a card.
- **Decision:** a small, additive help entry for each strategy and each zone, with one or two sentences of meaning and of limits. The project owner approves the text. Any application can use it.
- **Scope:** the help content and the help endpoints. No calculation changes. The Assistant's first window needs this unit.
- **Branch:** to be named when the unit starts.
- **Detail:** ⚠ no slice plan yet

## FA.3: A token scope for public data only

- **Problem:** no scope lets a client that faces a cloud model read public data without the user's records.
- **Decision:** a new scope covers help, market data and analyses that are not saved. It excludes saved runs, watchlists, portfolio analyses, the user's name and email, and all administration.
- **Scope:** the scope and its checks. It is built before the first client that faces a cloud model.
- **Branch:** to be named when the unit starts.
- **Detail:** ⚠ no slice plan yet

## Scope limits and acceptance criteria

- The Engine calls no model and stores no prompt or answer.
- A client with only the `read` scope keeps every right that it has today. FA.1 changes the adapter, not the scope.
- Each unit gets its own slice plan, and each open decision in it goes to the project owner.

## Background

The project owner approved the Assistant's goals on 2026-12-31: the user's holdings and records stay local by default, and the data source enforces that boundary. The Assistant's decision list of 2027-01-01 holds the decisions behind these units (AA58, AA66 and AA67 in the Assistant's plan).
