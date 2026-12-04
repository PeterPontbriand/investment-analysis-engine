# CAN.0 — Evidence protocol

How CAN.0's captures are made, so a session with network access can run them without further decisions. Plan:
[CAN_CONTRACT_AND_SLICE_PLAN.md](CAN_CONTRACT_AND_SLICE_PLAN.md#can0--evidence-and-plan).

## 1. Rules

- Captures use the engine's own providers and settings, run with `IAN_CONFIG_DIR`, `IAN_DATA_DIR` and `IAN_LOG_DIR`
  under `.tmp/` ([AGENTS.md §10](../../../../../AGENTS.md)). No capture writes to a real profile.
- Each source is asked a handful of requests at most; a response is recorded as shape and the specific values the
  question needs, never the full payload of a licensed source.
- No outbound host outside the engine's approved set is used without the project owner's decision (C16). OpenFIGI and
  Bank of Canada are research targets only until then; their captures are made by hand with a plain HTTP client and
  recorded as evidence, not wired into the engine.
- Nothing secret is recorded. The SEC identity used for a capture is not written to the evidence.

## 2. Issuers

Each issuer is captured with its Canadian ticker, its US ticker where one exists, and the answers below.

| Issuer | Canadian ticker | US ticker |
| :--- | :--- | :--- |
| Nutrien | NTR.TO | NTR |
| Toronto-Dominion Bank | TD.TO | TD |
| Royal Bank of Canada | RY.TO | RY |
| Enbridge | ENB.TO | ENB |
| Canadian National Railway | CNR.TO | CNI |
| TELUS | T.TO | TU |
| Shopify | SHOP.TO | SHOP |
| Canadian Pacific Kansas City | CP.TO | CP |
| Brookfield Corporation | BN.TO | BN |
| Teck Resources | TECK.B.TO | TECK |

## 3. Questions answered per issuer

1. Does the Canadian ticker resolve in the price source, with which venue, currency and name?
2. Is the company in SEC's ticker list, under which symbol and identifier, and which annual form does it file?
3. In which currency, and under which accounting standard (US GAAP or IFRS), are its annual statements reported?
4. Do the Canadian and US listings share a share-class FIGI in OpenFIGI? Record the FIGIs.
5. Does the existing identifier-override file map the Canadian ticker to the filer's identifier, and do the strategies
   then run? Record each strategy's outcome.
6. Which names differ between the sources for the same company?

## 4. Other questions

- **Exchange rate:** the Bank of Canada daily rate series and its terms of use for local use; the publication time of
  each rate; the series' history for point-in-time use.
- **Companies that do not file with the SEC:** candidate sources, each with licence for local use, cost,
  point-in-time support and coverage of Canadian-only filers.
- **IFRS:** the count of the ten issuers (and of the wider Tier 1 set, if the SEC list allows a quick count) that
  report under IFRS, which places issue #294.

## 5. Running the captures

`scripts/can0_capture.py` makes the requests for questions 1 to 4 and 6 and the exchange-rate observations, and writes
the tables. It uses only the standard library, needs no project environment, and runs on any machine that can reach the
SEC, the price source, OpenFIGI and the Bank of Canada:

```bash
CAN0_CONTACT="a contact address" python scripts/can0_capture.py docs/project/milestones/v0.2/canadian-listings/CAN0_EVIDENCE.md
```

SEC requires automated clients to identify themselves, so the contact is read from the environment, sent only to SEC and
never written to the output. A failed request is recorded in its cell and the script exits non-zero; rerun it later for
those. Question 5 is run with `scripts/can0_override_check.ps1`, which runs every strategy for the ten Canadian tickers
with and without the identifier-override file, in a throwaway settings, data and log folder under `.tmp/`, and writes
`CAN0_OVERRIDE_RESULTS.md`:

```powershell
& scripts/can0_override_check.ps1 -Contact "a contact address"
```

The licence terms are in [CAN0_LICENCES.md](CAN0_LICENCES.md). The survey of other sources and the verdicts are written
by reading, not captured.

## 6. Output

The captures, one table per question, and a verdict for each linking method are added to this directory as
`CAN0_EVIDENCE.md`. CAN.0's decision list is then written for the project owner and recorded in the plan's appendix.
