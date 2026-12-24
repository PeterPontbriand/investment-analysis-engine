# Yahoo Finance fallback record

This record states what stops working if Yahoo Finance stops serving the engine, what keeps working, and how the project would replace it at no cost. It builds nothing. It is not legal advice. The provider's terms are in [Data-provider terms](PROVIDER_TERMS.md).

## At a glance

- Yahoo Finance is the only source of prices, price history, instrument kind, quote currency and company details. It is an unofficial route (the `yfinance` library) with no promise of service, and its terms allow personal use only.
- If Yahoo stops, the SEC facts and the Bank of Canada rates keep working. Everything that needs a price stops, and a result says so by name. No result silently uses another source.
- No replacement is chosen. This record sets the test a replacement must pass, and the first step if Yahoo fails.
- The budget is $0. A paid provider is out of scope until the suite earns revenue.

## What Yahoo supplies today

The code that reads Yahoo is `data/yfinance/` (`client.py` and `financial_facts.py`).

| Capability | Used for |
| :--- | :--- |
| Split-adjusted price history | Momentum. The planned market beta. |
| Current quote | The price comparison in the Graham analyses. The shared market capitalization. The price lookup for watchlists. |
| Quote currency | Currency checks and conversion. |
| Instrument kind | Whether a strategy applies to a ticker (equity, ETF, cryptocurrency). |
| Security identity and company details | Names and listing venues from Yahoo. The company panel in the Desktop application. |

## What stops, and what keeps working

| Part | If Yahoo stops |
| :--- | :--- |
| Financial statements and ratios from SEC filings | Keep working. |
| Exchange rates (Bank of Canada) and ticker links (OpenFIGI) | Keep working. |
| Graham, FCF growth, Piotroski, Altman | Work without a price. The price comparison and any measure that needs market capitalization are left out, with the failed source named. |
| Momentum, market beta | Stop. They need price history. |
| Instrument kind | The kind stays unknown. A strategy that needs it refuses with a reason code and does not guess. |
| Prices on a watchlist, company panel | Show no value. |
| Saved runs and the sample database | Stay readable. The sample holds SEC facts only. |

## Steps that cost nothing today

1. Keep the provider check (`ian health --provider yfinance`) in the release routine. It tells a block from a format change.
2. Keep the quote cache and the shared limiter. They lower the request count and the chance of a block.
3. Keep Yahoo behind the existing narrow boundaries, so that a second provider needs a new client and a mapping entry, not changes to a strategy.

## The test a replacement must pass

A candidate source is chosen only when every row below is answered from its published terms and documentation, read on a stated date.

| Question | Why |
| :--- | :--- |
| Do the terms allow automated personal use at no cost? | The budget is $0. |
| What is the free limit (requests, symbols, history length)? | A watchlist refresh must fit. |
| Does it supply split-adjusted and dividend-adjusted daily closes? | Momentum and beta need both kinds. |
| Does it cover `.TO` and other Canadian tickers, and state the currency? | The Canadian work depends on it. |
| Does it return instrument kind or enough to derive it without guessing? | Strategy applicability is fail-closed. |
| Does it say when a price was last traded? | A quote shows its observation time. |
| What license class does it get in `license_classes.py`? | The class decides which uses are allowed. |

## Candidates

Alpha Vantage, Tiingo, Twelve Data, Stooq and the Canadian exchanges' own data pages are the names that came up in a first search on 2026-12-23. The search returned titles only. **No candidate's terms have been read.** None is a recommendation. Reading the terms against the table above is the first piece of work if Yahoo fails or a paid use is planned.

## What starts the work

- Yahoo blocks or changes its service for longer than a week, or the provider check fails on two releases in a row.
- A paid or shared use that shows Yahoo data is planned. The [provider terms](PROVIDER_TERMS.md) already rule this out without written permission.

The first step in either case is a decision list that picks one candidate by the test above. The change that adds the provider also adds its license class and its request limiter.
