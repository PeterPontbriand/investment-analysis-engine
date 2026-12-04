# CAN.0 — Captured evidence

Captured 2026-12-04 18:53 UTC by `scripts/can0_capture.py`.
Protocol: [CAN0_EVIDENCE_PROTOCOL.md](CAN0_EVIDENCE_PROTOCOL.md).

## 1. Price source: the Canadian ticker

| Issuer | Symbol | Currency | Venue | Full venue | Type | Name |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| Nutrien | NTR.TO | CAD | TOR | Toronto | EQUITY | Nutrien Ltd. |
| Toronto-Dominion Bank | TD.TO | CAD | TOR | Toronto | EQUITY | The Toronto-Dominion Bank |
| Royal Bank of Canada | RY.TO | CAD | TOR | Toronto | EQUITY | Royal Bank of Canada |
| Enbridge | ENB.TO | CAD | TOR | Toronto | EQUITY | Enbridge Inc. |
| Canadian National Railway | CNR.TO | CAD | TOR | Toronto | EQUITY | Canadian National Railway Company |
| TELUS | T.TO | CAD | TOR | Toronto | EQUITY | TELUS Corporation |
| Shopify | SHOP.TO | CAD | TOR | Toronto | EQUITY | Shopify Inc. |
| Canadian Pacific Kansas City | CP.TO | CAD | TOR | Toronto | EQUITY | Canadian Pacific Kansas City Limited |
| Brookfield Corporation | BN.TO | CAD | TOR | Toronto | EQUITY | Brookfield Corporation |
| Teck Resources | TECK-B.TO | CAD | TOR | Toronto | EQUITY | Teck Resources Limited |

## 2 and 3. SEC list, annual form, standard and currency

| Issuer | Canadian ticker in SEC list | US ticker in SEC list | CIK | SEC name | SEC exchange | Annual form (filed) | Statement standard | Statement currency |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| Nutrien | no | yes | 1725964 | Nutrien Ltd. | NYSE | 40-F (2026-02-27) | ifrs-full | USD |
| Toronto-Dominion Bank | no | yes | 947263 | TORONTO DOMINION BANK | NYSE | 40-F (2026-12-03) | ifrs-full | CAD |
| Royal Bank of Canada | no | yes | 1000275 | ROYAL BANK OF CANADA | NYSE | 40-F (2026-12-03) | ifrs-full | CAD |
| Enbridge | no | yes | 895728 | ENBRIDGE INC | NYSE | 10-K (2026-02-13) | us-gaap | CAD |
| Canadian National Railway | no | yes | 16868 | CANADIAN NATIONAL RAILWAY CO | NYSE | 40-F (2026-02-04) | us-gaap | CAD |
| TELUS | no | yes | 868675 | TELUS CORP | NYSE | 40-F (2026-02-12) | ifrs-full, us-gaap | CAD |
| Shopify | no | yes | 1594805 | SHOPIFY INC. | Nasdaq | 10-K (2026-02-11) | us-gaap | USD |
| Canadian Pacific Kansas City | no | yes | 16875 | CANADIAN PACIFIC KANSAS CITY LTD/CN | NYSE | 10-K (2026-02-26) | us-gaap | CAD |
| Brookfield Corporation | no | yes | 1001085 | BROOKFIELD Corp /ON/ | NYSE | 40-F (2026-03-18) | ifrs-full | USD |
| Teck Resources | no | yes | 886986 | TECK RESOURCES LTD | NYSE | 40-F (2026-02-19) | ifrs-full | CAD |

## 4. Share-class FIGI of the Canadian and US listings (OpenFIGI)

| Issuer | Canadian share-class FIGI | US share-class FIGI | Same | Canadian names | US names |
| :--- | :--- | :--- | :--- | :--- | :--- |
| Nutrien | BBG00JM9SM69 | BBG00JM9SM69 | yes | NUTRIEN LTD | NUTRIEN LTD |
| Toronto-Dominion Bank | BBG001S60L15 | BBG001S60L15 | yes | TORONTO-DOMINION BANK | TORONTO-DOMINION BANK |
| Royal Bank of Canada | BBG001S60869 | BBG001S60869 | yes | ROYAL BANK OF CANADA | ROYAL BANK OF CANADA |
| Enbridge | BBG001S6Q6D7 | BBG001S6Q6D7 | yes | ENBRIDGE INC | ENBRIDGE INC |
| Canadian National Railway | BBG001S8WVQ7 | BBG001S8WVQ7 | yes | CANADIAN NATL RAILWAY CO | CANADIAN NATL RAILWAY CO |
| TELUS | BBG001S60K53 | BBG001S60K53 | yes | TELUS CORP | TELUS CORP |
| Shopify | BBG004DW5NC7 | BBG004DW5NC7 | yes | SHOPIFY INC - CLASS A | SHOPIFY INC - CLASS A |
| Canadian Pacific Kansas City | BBG001S7F4Z8 | BBG001S7F4Z8 | yes | CANADIAN PACIFIC KANSAS CITY | CANADIAN PACIFIC KANSAS CITY |
| Brookfield Corporation | BBG026SRVW18 | BBG026SRVW18 | yes | BROOKFIELD CORP LTD-CL A | BROOKFIELD CORP LTD-CL A |
| Teck Resources | BBG001S60LH8 | BBG001S60LH8 | yes | TECK RESOURCES LTD-CLS B | TECK RESOURCES LTD-CLS B |

## 6. Names that differ between sources

| Issuer | Price source name | SEC name | OpenFIGI Canadian name | OpenFIGI US name |
| :--- | :--- | :--- | :--- | :--- |
| Nutrien | Nutrien Ltd. | Nutrien Ltd. | NUTRIEN LTD | NUTRIEN LTD |
| Toronto-Dominion Bank | The Toronto-Dominion Bank | TORONTO DOMINION BANK | TORONTO-DOMINION BANK | TORONTO-DOMINION BANK |
| Royal Bank of Canada | Royal Bank of Canada | ROYAL BANK OF CANADA | ROYAL BANK OF CANADA | ROYAL BANK OF CANADA |
| Enbridge | Enbridge Inc. | ENBRIDGE INC | ENBRIDGE INC | ENBRIDGE INC |
| Canadian National Railway | Canadian National Railway Company | CANADIAN NATIONAL RAILWAY CO | CANADIAN NATL RAILWAY CO | CANADIAN NATL RAILWAY CO |
| TELUS | TELUS Corporation | TELUS CORP | TELUS CORP | TELUS CORP |
| Shopify | Shopify Inc. | SHOPIFY INC. | SHOPIFY INC - CLASS A | SHOPIFY INC - CLASS A |
| Canadian Pacific Kansas City | Canadian Pacific Kansas City Limited | CANADIAN PACIFIC KANSAS CITY LTD/CN | CANADIAN PACIFIC KANSAS CITY | CANADIAN PACIFIC KANSAS CITY |
| Brookfield Corporation | Brookfield Corporation | BROOKFIELD Corp /ON/ | BROOKFIELD CORP LTD-CL A | BROOKFIELD CORP LTD-CL A |
| Teck Resources | Teck Resources Limited | TECK RESOURCES LTD | TECK RESOURCES LTD-CLS B | TECK RESOURCES LTD-CLS B |

## 7. Bank of Canada daily USD/CAD rate

Series detail:

```json
{
  "terms": {
    "url": "https://www.bankofcanada.ca/terms/"
  },
  "seriesDetails": {
    "name": "FXUSDCAD",
    "label": "USD/CAD",
    "description": "Daily average exchange rate of the US dollar in Canadian dollars.",
    "dateFormat": "daily",
    "metadata": {
      "frequency": "Business daily",
      "unit": "Canadian dollars per US dollar"
    }
  }
}
```

Terms the service gives:

```json
{
  "url": "https://www.bankofcanada.ca/terms/"
}
```

Five most recent observations (each date is the rate's own date; no publication time is in the response):

```json
[
  {
    "d": "2026-12-03",
    "FXUSDCAD": {
      "v": "1.4266"
    }
  },
  {
    "d": "2026-12-02",
    "FXUSDCAD": {
      "v": "1.4235"
    }
  },
  {
    "d": "2026-12-01",
    "FXUSDCAD": {
      "v": "1.4265"
    }
  },
  {
    "d": "2026-11-30",
    "FXUSDCAD": {
      "v": "1.4275"
    }
  },
  {
    "d": "2026-11-27",
    "FXUSDCAD": {
      "v": "1.4247"
    }
  }
]
```

## 5. Not captured by this script

Question 5 (the identifier-override file and each strategy's outcome) needs the engine and is run by hand. The licence terms of each source, the survey of sources for companies that do not file with the SEC, and the verdicts are written by reading, not captured.
