# Watchlists, Runs and Refreshes

This guide explains how the application keeps your analyses: how you group them, how it saves a result and how it brings them up to date. It describes ideas, not screens. Each section answers one question.

## Watchlists and entries

A [watchlist](GLOSSARY.md#watchlist) is a named, ordered list that you want to run and revisit as a group. Each item in it is an [entry](GLOSSARY.md#entry). An entry pairs one ticker with one [selection](GLOSSARY.md#selection), which is one analysis method together with its own configuration.

The same method can appear in several entries, for different tickers or for one ticker with different configuration. A watchlist is one list of entries. It is not a list of tickers beside a separate list of methods.

You can add entries to a watchlist and remove them. You can rename a watchlist or delete it. A watchlist keeps a position number for each entry, counted from 1.

## Saved runs

An [analysis run](GLOSSARY.md#analysis-run) is one saved record of a single analysis attempt. It holds the method, the ticker, the exact configuration used and the result. When no result could be produced, the run records that fact and the reason.

Showing a saved run replays what it captured. It never fetches data again and never calculates again. A saved run therefore keeps showing the same result, even when a data source or your configuration has changed since.

A saved run ends with an [outcome](GLOSSARY.md#outcome-completed). These are the three you meet most:

- [Completed](GLOSSARY.md#outcome-completed): the method calculated a result. It does not say the result is favorable.
- [Unavailable](GLOSSARY.md#outcome-unavailable): an input the method needs was not available. The application never replaces a missing value with zero or an estimate.
- [Failed](GLOSSARY.md#outcome-failed): an input was not valid or a data source failed, so there is no result.

An unavailable run is not a fault. It tells you something about the company's data. See [why a result can be unavailable](GLOSSARY.md#unavailable-by-design).

## Refreshing a watchlist

A [refresh](GLOSSARY.md#refresh) runs every entry of one watchlist and saves each result as its own saved run. You use a refresh to bring a whole watchlist up to date in one action.

One entry's failure never stops the other entries. An entry that ends unavailable or failed is still saved as a run, so you can open it and read the reason. A refresh that ends normally is [completed](GLOSSARY.md#refresh-completed), whatever the outcomes of its entries are.

A refresh limits how many tickers run at once, so it does not flood a data source with requests. A refresh can be stopped. An entry that is already running finishes and keeps its result. An entry that has not begun has no result. See [refresh stopped](GLOSSARY.md#refresh-stopped).

Refreshes run one at a time, in the order they were started, because data sources limit how many requests they accept. A refresh that starts while another one runs is [queued](GLOSSARY.md#refresh-queued). It starts by itself when the one before it ends. If the application stops while a refresh is running or queued, that refresh is [interrupted](GLOSSARY.md#refresh-interrupted).

A [connected application](GLOSSARY.md#client), such as an assistant, can also start a refresh for you. The refresh records which application started it.

## Scheduled refreshes

A watchlist can have a schedule. The application then refreshes the watchlist by itself, on days you choose, at a local time you choose. A watchlist has at most one schedule, and it is refreshed at most once a day.

A scheduled refresh runs only while the application runs. If the computer was off or asleep at the due time, the result depends on how late the application is:

- Less than 24 hours late: the refresh runs once, when the application starts.
- 24 hours late or more: the refresh is [skipped](GLOSSARY.md#schedule-due-skipped-late), and the next due time is the next chance.

When a due time cannot start a refresh, for example because the watchlist is empty or gone, nothing runs for that time. See [scheduled refresh not started](GLOSSARY.md#schedule-due-not-started). A scheduled refresh joins the same line as any other refresh.

Schedules run only in your own workspace. A schedule that you set in a sample workspace never runs.

## Saving and caching are different things

Two things happen when you run an analysis, and they are easy to mix up.

- **Caching** is automatic. The application keeps a [cache](GLOSSARY.md#cache) of the raw data a calculation needs, such as earnings or prices. When you ask for the same data again, it reuses the copy that is still fresh instead of fetching it again. You do nothing, and there is no separate cached result to find later.
- **Saving** keeps the finished result of one analysis attempt as a saved run. A refresh always saves. A single analysis saves only when you ask for it.

You do not need to save a result to avoid fetching the same data twice. Caching already does that. Save a result when you want a permanent copy to come back to.

Some data is kept longer than other data. A quote or a price history is refreshed sooner on purpose, because you want current numbers there.

## Your own workspace and the sample workspace

Your [own workspace](GLOSSARY.md#own-workspace) holds your watchlists, your saved runs and your settings. The application works there unless you choose a sample workspace.

A [sample workspace](GLOSSARY.md#sample-workspace) is a separate workspace of example watchlists and saved runs for well-known US companies. It opens at once, with no network connection. Its figures are those of the day the project prepared it, not today's. You can create several sample workspaces, each with its own name. Each one starts from a fresh copy of the sample.

You can change anything in a sample workspace. When you delete it, everything you added is discarded. Your own workspace is never touched. A refresh in a sample workspace asks the data sources for real data, so it needs a network connection and your [SEC identity](GLOSSARY.md#sec-identity). A sample workspace is not part of a backup, as [Your data and backups](YOUR_DATA_AND_BACKUPS.md#what-a-backup-holds) explains.

## Comparing saved runs

You can open the saved runs that one refresh produced, or compare several runs side by side. A comparison shows each run's [headline](GLOSSARY.md#headline), the few values that the method picks to stand for the run. A run that has no headline shows a dash. See [headline unavailable](GLOSSARY.md#headline-unavailable) for the reasons.

## Where to go next

- [Your data and backups](YOUR_DATA_AND_BACKUPS.md) explains how your saved data stays safe.
- The documentation folder of the application holds the Local Research Workspace page, with the command-line steps for readers who work in a terminal.
