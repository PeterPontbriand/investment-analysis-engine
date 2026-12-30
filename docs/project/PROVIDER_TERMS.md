# Data-provider terms

This record states what each data provider's published terms say, and what the project does about them. It is not legal advice. If the project ever sells the application or hosts it for other people, a lawyer reads the Yahoo terms first.

## At a glance

- The engine reads data from four providers. Two are open (SEC EDGAR and OpenFIGI). One needs attribution (Bank of Canada). One allows personal use only (Yahoo Finance, read through `yfinance`).
- Today one investor runs the engine on their own computers. Every provider allows that use. The Yahoo terms leave one doubt, described under [Yahoo Finance](#yahoo-finance).
- The license of the project's code (Apache-2.0) does not cover provider data. Each provider's terms apply to its data.
- This record holds the terms and the use rules. It does not describe code. The engine does not yet mark each fact with its license class. A later change adds that mark.

## What each provider's terms say

The pages below were read on 2026-12-08, and again on 2026-12-28 before release 1.0.0. The Yahoo terms had a new version, dated 2026-12-11. Its sections 2(d), 2(e) and 2(h) still say what the table states. No page has a change that affects the project's rules. Read the pages again before each release that adds a provider and before any hosted or paid use.

| Provider (`provider_id`) | What the engine takes | Terms, in short | Source |
| :--- | :--- | :--- | :--- |
| SEC EDGAR (`sec_edgar`) | Company facts, filing lists, the ticker map | Free to copy and redistribute. The SEC asks for a citation. A request must declare a User-Agent. The SEC may throttle or block an IP address. Do not use the SEC seal or the EDGAR logo. | [Accessing EDGAR data](https://www.sec.gov/os/accessing-edgar-data); [SEC privacy and website policy](https://www.sec.gov/about/privacy-information) |
| Yahoo Finance, through `yfinance` (`yfinance`) | Prices, price history, some financial facts, company details | Not allowed without written permission: commercial use, redistribution, and automated collection of data. The `yfinance` project says the Yahoo API is "intended for personal use only". | [Yahoo terms, sections 2(d), 2(e) and 2(h)](https://legal.yahoo.com/us/en/yahoo/terms/otos/index.html); [`yfinance` README](https://github.com/ranaroussi/yfinance#readme) |
| Bank of Canada (`bank_of_canada`) | Daily exchange rates (Valet API) | Free to use, copy and distribute. Name the Bank of Canada as the source and say if you changed the data. If you sell a document that holds the data, tell the buyer that the data is free on the Bank's site. No key. No numeric limit, but do not circumvent the Bank's limits. The rates are "for statistical and analytical purposes only". Do not use the Bank's logo. | [Terms of use](https://www.bankofcanada.ca/terms/); [Valet how-to](https://www.bankofcanada.ca/valet-api-how-to/) |
| OpenFIGI (`openfigi`) | FIGI identifiers, to link a Canadian ticker to a filer and to say whether two tickers are one instrument | FIGI identifiers are public domain. Any use is allowed, commercial or not. No attribution. The API does not return other vendors' identifiers. | [Terms of service](https://openfigi.com/docs/terms-of-service); [API documentation](https://www.openfigi.com/api/documentation) |

The `yfinance` Python library is Apache-2.0. That license covers the library's code, not Yahoo's data. `yfinance` has no tie to Yahoo.

### Yahoo Finance

- The Yahoo terms ban automated collection of data. `yfinance` is an automated reader. So even use A (below) is in a grey area: the terms give no permission for it.
- The [Yahoo Finance fallback record](YAHOO_FALLBACK_RECORD.md) states what stops if Yahoo stops and how a replacement would be chosen.
- The project keeps Yahoo as the default price source for use A only. Yahoo can block or change its service at any time. When a price cannot be read, the engine names the failed source and leaves out the price comparison. Facts from the SEC still work.
- The user documents tell the investor that Yahoo prices are for their own use. They call Yahoo the default price source. They do not call `yfinance` an official Yahoo interface.
- "No" for Yahoo below means that the terms ban the use unless Yahoo gives written permission. It does not mean that the law bans it.

### Where an application names the source

- An application that shows a Bank of Canada rate names the Bank of Canada as the source.
- An application that shows SEC data names the SEC.
- No application uses the SEC seal, the EDGAR logo or the Bank of Canada logo.

## Four kinds of use

| Use | What it means |
| :--- | :--- |
| A | The investor, on their own computers. One engine on a home or office network, used by that investor's own applications on other computers, is still use A. |
| B | Shared with other people, as when one engine serves several users or a household. |
| C | Sent to a language model provider. A model that runs on the investor's own computer is not another party. |
| D | Sold, or part of a paid application. |

| Use | SEC | Bank of Canada | OpenFIGI | Yahoo |
| :--- | :--- | :--- | :--- | :--- |
| A | Yes | Yes | Yes | Yes, with the grey area above |
| B | Yes | Yes, with attribution | Yes | No |
| C | Yes | Yes, with attribution | Yes | No, unless the project owner opts in |
| D | Yes | Yes, with attribution and the notice | Yes | No |

The test is who receives the data, not how far the network reaches. The project builds no use B or use D of Yahoo data. A paid application needs a new decision first.

## Request limits

These are the limits that each provider's terms state. The engine stays at or under them.

| Provider | Limit |
| :--- | :--- |
| SEC EDGAR | 10 requests a second in total, across all machines of one user. |
| OpenFIGI | 25 mapping requests a minute without a key. 250 with a free key. |
| Bank of Canada | No numeric limit. The engine fetches each daily rate once and keeps it. |
| Yahoo Finance | No stated limit. |

The engine spaces its SEC requests at 5 a second for one computer, which is half of SEC's limit, so two computers of one user stay within it. Run one engine and connect your other devices to it. The engine spaces its OpenFIGI requests at 20 a minute for one computer, below the limit without a key. Yahoo Finance requests are paced by the `yahoo_finance_requests_per_second` setting. The Bank of Canada has no limiter.
