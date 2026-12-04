# CAN.0 — Findings, verdicts and decisions

Written from the captured evidence ([CAN0_EVIDENCE.md](CAN0_EVIDENCE.md),
[CAN0_OVERRIDE_RESULTS_1.md](CAN0_OVERRIDE_RESULTS_1.md), [CAN0_OVERRIDE_RESULTS_2.md](CAN0_OVERRIDE_RESULTS_2.md),
[CAN0_LICENCES.md](CAN0_LICENCES.md), [CAN0_SURVEY.md](CAN0_SURVEY.md)). The sample is ten large issuers. A finding
holds for them and is not shown for other companies.

## 1. What the evidence shows

1. **Every Canadian ticker is absent from SEC's list and every company is present under its US symbol.** Seven file a
   40-F and three a 10-K. Tier 1 ([C13](CAN_CONTRACT_AND_SLICE_PLAN.md#a1-decisions-c12-to-c17-approved-2026-11-25))
   covers all ten.
2. **Linking is solved by the identifiers.** The Canadian and US listings of all ten issuers share one share-class
   FIGI, including dual-class companies and tickers that differ (TELUS T and TU, Canadian National CNR and CNI). Company
   names are worded differently between the sources for most of the ten (for example "Canadian National Railway Company", "CANADIAN NATIONAL RAILWAY CO" and "CANADIAN NATL RAILWAY CO"), so name matching would be fragile.
3. **A declared link already reproduces what a US ticker gives.** With the SEC identifier-override file mapping each
   Canadian ticker to its filer, every strategy gives the same outcome as the US ticker without any override
   (results 1 and 2). Linking therefore delivers parity with the US listing and no more.
4. **Parity is poor for these ten.** Outcomes with the filer linked, identical to the US ticker's:

| Issuer | Standard | Quote vs statements | Momentum | Graham Number | Graham Growth | FCF Growth | Piotroski |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| Nutrien | IFRS | CAD vs USD | runs | stops: IFRS book value | runs (comparison suppressed: currencies differ) | passes, yield unavailable (40-F) | partial, 7 of 7 |
| TELUS | IFRS | CAD vs CAD | runs | stops: IFRS book value | runs (comparison suppressed: share units unsupported) | stops: no operating cash flow | stops: 0 of 9 |
| Brookfield | IFRS | CAD vs USD | runs | stops: no 3-year earnings | stops: same | stops: no earnings facts | partial, 5 of 6 |
| Teck | IFRS | CAD vs CAD | runs | stops: no 3-year earnings | stops: same | stops: incompatible currency | partial, 7 of 8 |
| TD, RY | IFRS | CAD vs CAD | runs | stops: no 3-year earnings | stops: same | stops: no operating cash flow | stops: 0 of 9 |
| Enbridge, CNR, CP | US GAAP | CAD vs CAD | runs | stops: no 3-year earnings | stops: same | stops: no operating cash flow | stops: 0 of 9 |
| Shopify | US GAAP | CAD vs USD | runs | stops: no 3-year earnings | stops: same | stops: no operating cash flow | stops: 0 of 9 |

5. **Part of the cause is known and part is not.** IFRS book value (issue #294) alone stops Nutrien's and TELUS's Graham
   Number. Why the US GAAP companies (Enbridge, Canadian National, Canadian Pacific Kansas City, Shopify) and the
   banks show no earnings, cash flow or net income, when the same filings are tagged, is not explained by the ticker,
   and the evidence does not say. It needs its own investigation.
6. **Six of ten file under IFRS** (Nutrien, TD, RY, Brookfield, Teck, and TELUS, whose book-value result says IFRS), and
   the other four under US GAAP.
7. **Currency differs for three** (Nutrien, Brookfield, Shopify report in USD against a CAD quote); Graham Growth for
   Nutrien already says so and suppresses the comparison.
8. **Exchange rate and identifiers are licensable.** Both candidate sources permit the use with conditions
   ([CAN0_LICENCES.md](CAN0_LICENCES.md)). A source for companies that file only in Canada is not found: the one
   vendor read is paid and personal-use, and the regulator's system offers PDF statements with voluntary structured
   data ([CAN0_SURVEY.md](CAN0_SURVEY.md)).

## 2. Verdicts on the linking methods (C15)

| Method | Verdict |
| :--- | :--- |
| Share-class FIGI match through OpenFIGI, then the US symbol in SEC's list | Recommended. Correct for all ten, deterministic, public-domain identifiers, no key needed. Untested: issuers whose Canadian and US listings are different share classes. |
| Reviewed link table built from captured evidence | Keep as the exception list for any pair the FIGI match cannot settle. Does not scale as the only method. |
| Link the investor declares (the SEC override file) | Works today with the same result as the others. Keep as the manual path, and mention it in the unavailable-result explanation for a Canadian ticker. |

## 3. Decisions

The project owner approved CD1, CD3, CD4, CD5, CD7 and CD8 on 2026-12-04, chose CD2 as recommended, and ruled out
document extraction for CD6 (recorded in the [plan](CAN_CONTRACT_AND_SLICE_PLAN.md#a2-decisions-made-while-can0-ran-2026-12-04)).

| # | Decision | Recommendation | Why |
| :--- | :--- | :--- | :--- |
| CD1 | Linking method for CAN.1 | The FIGI match, with the reviewed table for exceptions and the declared link kept | Section 2 |
| CD2 | Order, given that linking gives only parity | Investigate first: file an issue on why the filers in section 1, finding 5 show no earnings, cash flow or net income, and settle it before or inside CAN.1. Linking alone changes little for seven of the ten | A link that leads only to the same "unavailable" result is not what the goal asked for |
| CD3 | Issue #294 (IFRS book value) | Place it with CD2's work, ahead of CAN.1's completion; it alone unlocks Nutrien's and TELUS's Graham Number | Finding 5 |
| CD4 | New outbound host for OpenFIGI | Approve at the start of CAN.1, through the guarded-egress rule, with the result stored as evidence | C16's rule |
| CD5 | New outbound host and conditions for the Bank of Canada rate | Approve at the start of CAN.2: credit the Bank, label converted comparisons as using an indicative daily average, treat a day's rate as known from the next day | CAN0_LICENCES.md |
| CD6 | Companies that file only in Canada (CAN.3) | Stay deferred; no source now, per the zero-spend rule; the two unread free candidates are not worth reading until CD2 settles what the engine can read | Section 1, finding 8 |
| CD7 | Interim help | Mention the override file in the explanation shown for a Canadian ticker, in CAN.1's documentation | Finding 3 |
| CD8 | Closing CAN.0 | When CD1 to CD7 are approved or amended, record them in the plan's appendix and mark CAN.0 complete in the same change | AGENTS.md section 12 |
