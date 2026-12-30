# Listing match record

This record holds the decisions behind `GET /v1/listing-match` ([issue #497](https://github.com/PeterPontbriand/investment-analysis-engine/issues/497)) and what OpenFIGI answered when they were checked. It is history. Current behavior is in the [API guide](../user/API.md#listing-match) and the code.

## Decisions

The project owner approved these on 2026-12-29.

| Id | Decision |
| :--- | :--- |
| SI1 | A read route with scope `read` and license class `open`. It changes no stored data. |
| SI2 | The document gives the answer, a reason code, the two tickers, the source and the time. It does not give the FIGI. |
| SI3 | `same` only when each ticker gives exactly one share-class FIGI and the two are equal. Names are never compared. The same ticker twice is refused. |
| SI4 | `different` only when the two FIGIs differ and both tickers are company shares. Otherwise differing FIGIs give `unknown`. |
| SI5 | Every other case is `unknown` with one code of a closed set. |
| SI6 | US tickers and the suffixes `.TO`, `.V`, `.NE` and `.CN` are looked up. Any other form sends nothing. |
| SI7 | No security-type filter. The link of a Canadian ticker to its SEC filer keeps its `Common Stock` filter. |
| SI8 | Capture real answers before building. |
| SI9 | Nothing is stored. |
| SI10 | Every OpenFIGI request goes through the shared limiter at 20 a minute. |
| SI11 | A source that cannot be read gives `unknown`, not a failure. |
| SI12 | Ticker changes are not answered. |
| SI13 | A command and an MCP read tool give the same answer. |
| SI14 | One pull request. It ships in engine 1.3.0. |

The build made one change to SI5 and SI6. The code `ticker_form_not_supported` covers an unsupported venue and an unsupported ticker form, such as a preferred share.

## Capture of 2026-12-29

[`scripts/listing_match_figi_capture.py`](../../scripts/listing_match_figi_capture.py) sent these without a key.

| Tickers | Share-class identifier | Security type |
| :--- | :--- | :--- |
| `DLR` and `DLR/U` (Toronto) | One | Mutual Fund |
| `HXT` and `HXT/U` (Toronto) | One | Mutual Fund |
| `XUS` and `XUS/U`, `ZSP` and `ZSP/U`, `XUU` and `XUU/U` (Toronto) | Two | Mutual Fund |
| `NTR` and `TD` (Toronto and US) | One | Common Stock |
| `RCI/B` (Toronto) and `RCI` (US) | One | Common Stock |
| `RDS/A` (US, a retired ticker) | None found | |
| `FB` (US, a retired ticker) | One, of an unrelated fund | Mutual Fund |
| `REI-U`, `HR-U`, `CAR-U` (Toronto trust units) | One each | REIT |
| `DLR-U`, `DLR.U`, `REI/UN` (Toronto) | None found | |

- The two currency lines of one fund can carry different identifiers. This is why SI4 exists.
- A retired ticker can be reused. This is why the answer is about today's listings.
- OpenFIGI spells a second currency line `/U` and a trust unit `-U`.
