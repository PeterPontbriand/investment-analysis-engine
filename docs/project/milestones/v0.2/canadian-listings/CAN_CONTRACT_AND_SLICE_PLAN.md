# CAN — Canadian Listings: Contract and Slice Plan

Makes the analysis strategies that read company financial facts usable for tickers listed in Canada, such as `NTR.TO`
on the Toronto Stock Exchange.

Placement among other work packages: [milestone plan](../IMPLEMENTATION_PLAN.md#sequence-and-status). Umbrella issue:
[#301](https://github.com/PeterPontbriand/investment-analysis-engine/issues/301).

## 1. At a glance

- **What this work package does:** ties a Canadian listing to the company's SEC filings, so the strategies that read
  financial facts run for it, and later converts currencies so price comparisons work across them.
- **What it is not:** a new strategy, a new analysis method, or a source for companies that file only in Canada. Those
  companies are not supported ([CAN.3](#can3--companies-that-file-only-in-canada), retired).
- **Rules every slice follows:** a link between a Canadian ticker and its SEC filer is deterministic and never matched
  by company name; no comparison across currencies without conversion; the link and any exchange rate record their
  evidence and are current only, as every identity is; a new outbound host gets its own decision.
- **Where the history lives:** why this work package exists is in [Background](#5-background);
  the approved decisions are in [Appendix A](#appendix-a-decision-records-and-history).

## 2. Sequence and status

| Slice | Scope | Status | Completed |
| :--- | :--- | :--- | :--- |
| CAN.0 | [Evidence and plan](#can0--evidence-and-plan) | Complete | 2026-12-04 |
| CAN.4 | [Prove no preferred stock from the equity lines](#can4--prove-no-preferred-stock-from-the-equity-lines) | Complete | 2026-12-05 |
| CAN.5 | [Book value per ordinary share for IFRS filers](#can5--book-value-per-ordinary-share-for-ifrs-filers) | Complete | 2026-12-05 |
| CAN.1 | [Link a Canadian ticker to its SEC filer](#can1--link-a-canadian-ticker-to-its-sec-filer) | Complete | 2026-12-06 |
| CAN.2 | [Currency conversion for price comparisons](#can2--currency-conversion) | Complete | 2026-12-06 |
| CAN.6 | [Price comparisons for linked listings](#can6--price-comparisons-for-linked-listings) | Complete | 2026-12-07 |
| CAN.3 | [Companies that file only in Canada](#can3--companies-that-file-only-in-canada) | Retired | |

Engine order around this package: API.24, **CAN.0**, **CAN.1**, issue
[#307](https://github.com/PeterPontbriand/investment-analysis-engine/issues/307), API.20 and API.21, API.25 and API.26,
**CAN.2**, then Step 3.5's 3.5.5 ([API plan C18, C19, R9](../api/API_CONTRACT_AND_SLICE_PLAN.md#a20-sec-edgar-ticker-coverage-explained-and-warned-2026-11-25)).
API.20 through API.26 are complete. By decision [CD2](#a2-decisions-made-while-can0-ran-2026-12-04), the investigation in issue [#357](https://github.com/PeterPontbriand/investment-analysis-engine/issues/357) and issue [#294](https://github.com/PeterPontbriand/investment-analysis-engine/issues/294) come before CAN.1 completes, and both are complete. CAN.1, CAN.2 and CAN.6 are complete.

## 3. The slices

### CAN.0 — Evidence and plan

- **Problem:** the approved direction (Tier 1: Canadian tickers whose company files with the SEC) has not been checked
  against real data, and the linking method, the exchange-rate source and the IFRS scope are open.
- **Decision:** documentation only. The protocol was run against live sources, the captures and findings are recorded,
  and the project owner approved the decision list on 2026-12-04 ([A2](#a2-decisions-made-while-can0-ran-2026-12-04)).
- **Scope:** captures for about ten issuers (NTR, TD, RY, ENB, CNR/CNI, T/TU, SHOP, CP, BN, TECK.B); evaluation of the
  linking methods in [C15](#a1-decisions-c12-to-c17-approved-2026-11-25); the exchange-rate source and its licence;
  a survey of sources for companies that do not file with the SEC; how many targets file under IFRS, which places
  issue [#294](https://github.com/PeterPontbriand/investment-analysis-engine/issues/294).
- **Branch:** `docs/can-0-plan`.
- **Detail:** [CAN0_EVIDENCE_PROTOCOL.md](CAN0_EVIDENCE_PROTOCOL.md), with the results in
  [CAN0_EVIDENCE.md](CAN0_EVIDENCE.md), [CAN0_OVERRIDE_RESULTS_1.md](CAN0_OVERRIDE_RESULTS_1.md),
  [CAN0_OVERRIDE_RESULTS_2.md](CAN0_OVERRIDE_RESULTS_2.md), [CAN0_LICENCES.md](CAN0_LICENCES.md),
  [CAN0_SURVEY.md](CAN0_SURVEY.md) and [CAN0_VERDICTS.md](CAN0_VERDICTS.md).

### CAN.4 — Prove no preferred stock from the equity lines

- **Problem:** Microsoft, Apple and similar US filers tag no preferred concept, so book value per share and the Graham
  Number are unavailable although the filing shows no preferred equity
  ([#307](https://github.com/PeterPontbriand/investment-analysis-engine/issues/307)).
- **Decision:** a third verified shape for zero preferred shares: the equity lines Company Facts holds at the
  year-end add up exactly to total stockholders' equity ([A3](#a3-decisions-be1-approved-2026-12-05)).
- **Scope:** the SEC reader's preferred-share resolution, its tests and the documents that describe it. IFRS filers and
  share classes belong to a later unit (BE2 to BE4 in [CAN_BV_EVIDENCE.md](CAN_BV_EVIDENCE.md)).
- **Branch:** `feat/can-preferred-exact-sum`.
- **Detail:** [specs/CAN.4.md](specs/CAN.4.md)

### CAN.5 — Book value per ordinary share for IFRS filers

- **Problem:** every IFRS filer, such as TD and RY, stops with `unsupported_mapping`, so book value per share and the Graham Number are unavailable
  ([#294](https://github.com/PeterPontbriand/investment-analysis-engine/issues/294)).
- **Decision:** read the filing's XBRL instance and deduct the stated preference capital and other equity instruments from owners' equity, only
  when the filing's own class and component amounts reconcile exactly ([A4](#a4-decisions-ib1-to-ib11-approved-2026-12-05)).
- **Scope:** the SEC reader's IFRS balance-sheet path, one new input of the book value derivation, the Graham Number's explanation for an
  IFRS filer, and the documents that describe them. Nutrien-type filers, TELUS and Brookfield stay unavailable.
- **Branch:** `feat/ifrs-book-value`
- **Detail:** [specs/CAN.5.md](specs/CAN.5.md)

### CAN.1 — Link a Canadian ticker to its SEC filer

- **Problem:** SEC's ticker list holds US symbols only, so every strategy that reads financial facts stops for `NTR.TO`.
- **Decision:** deterministic linking only ([C15](#a1-decisions-c12-to-c17-approved-2026-11-25)). The method is the
  share-class FIGI match with a reviewed table for exceptions, and the investor's declared link stays ([CD1](#a2-decisions-made-while-can0-ran-2026-12-04)).
- **Scope:** the link through OpenFIGI, stored as its own record (`listing_links`) that doubles as the cache, read by the SEC adapter after the override and SEC's list; the explanation and the glossary entries (CIK, share class, FIGI, linked listing). Price comparisons stay suppressed when currencies differ.
- **Branch:** `feat/can-figi-link`
- **Detail:** [specs/CAN.1.md](specs/CAN.1.md); the capture it rests on is [CAN1_FIGI_CAPTURE.md](CAN1_FIGI_CAPTURE.md)

### CAN.2 — Currency conversion

- **Problem:** a quote in Canadian dollars cannot be compared with statements in US dollars, and the reverse holds for
  US listings of companies that report in Canadian dollars.
- **Decision:** official, free, point-in-time rates with a recorded publication time ([C16](#a1-decisions-c12-to-c17-approved-2026-11-25)); the Bank of Canada's daily average, credited to the Bank, labelled indicative, and treated as known from the next day ([CD5](#a2-decisions-made-while-can0-ran-2026-12-04)). The decisions CX1 to CX17 are in [A6](#a6-decisions-cx1-to-cx17-approved-2026-12-06).
- **Scope:** converting a quote in Canadian or US dollars into the currency of the statements for the price comparison of the Graham strategies, with the rate, its date, the day it became usable and when it was read in the quote's provenance; the Bank of Canada reader, the stored rates (`exchange_rates`, migration 0011), the wording, and the documents. Other currency pairs and companies that file only in Canada stay out.
- **Branch:** `feat/can-fx-conversion`
- **Detail:** [CAN2_FX_CAPTURE.md](CAN2_FX_CAPTURE.md) (the capture it rests on) and [A6](#a6-decisions-cx1-to-cx17-approved-2026-12-06).
- **Follow-on:** showing the rate and its date in the Desktop application is a separate unit of that application. It needs no change to the local HTTP API, because the evidence is in the quote's notes. It is recorded as an issue in the Desktop repository and takes its row in that application's plan when it starts.

### CAN.6 — Price comparisons for linked listings

- **Problem:** a Canadian-listed ticker linked to its SEC filer, such as `WCN.TO`, had its price comparison withheld
  (`source_mismatch`): the share-unit check required the filing's cover page to name the quoted ticker, and it accepted
  only "Common Stock" wording, while Waste Connections registers "Common Shares, no par value"
  ([#371](https://github.com/PeterPontbriand/investment-analysis-engine/issues/371)).
- **Decision:** the link's share-class FIGI, SEC's ticker file and the cover page's own symbol together prove the class;
  the cover page must register it under the linked US ticker. The Canadian wording "Common Shares" is accepted for
  every ticker. Decisions SL1 to SL8 are in [A8](#a8-decisions-sl1-to-sl8-approved-2026-12-07).
- **Scope:** the SEC share-unit check, a second mapping identifier for linked results, the investor's evidence line, and
  the documents that describe them. No stored shape, local HTTP API, migration or outbound host changes.
- **Branch:** `fix/can-linked-share-unit`
- **Detail:** [A8](#a8-decisions-sl1-to-sl8-approved-2026-12-07); the filings read are listed there.

### CAN.3 — Companies that file only in Canada

- **Problem:** a company that files only in Canada has no SEC facts.
- **Decision:** retired on 2026-12-07 ([A7](#a7-decisions-ct1-to-ct13-approved-2026-12-07)). The engine does not support
  these companies for the strategies that read company financial statements. No source is planned.
- **What an investor sees:** the run's reason says that the company files only in Canada and is not supported;
  Momentum, which needs only prices, still works.
- **Reopening:** user-entered statements are to be considered if real users' complaints about companies that file only
  in Canada are received ([A7](#a7-decisions-ct1-to-ct13-approved-2026-12-07), CT4 and CT5).
- **Branch:** `docs/can-3-retire`.

## 4. Scope limits and acceptance

- No change to any strategy's formula, classification or result shape in CAN.0.
- CAN.0 changes documentation only: this plan, the capture protocol, its captured evidence, and the plan lines that
  point to CAN.
- CAN.0 is complete when the captures are recorded in the repository, each linking method has a recorded verdict, the
  exchange-rate licence is confirmed or refused, the survey of other sources is written, the IFRS count is stated and
  the project owner has approved CAN.0's decision list.

## 5. Background

On 2026-11-24 the project owner set the goal that the fact-reading strategies work for Canadian tickers, to be planned
as soon as possible. A ticker listed only on a Canadian exchange stopped every one of them as unavailable, while
Momentum worked from price data. Many large Toronto-listed companies file annual reports with the SEC (Form 40-F, 20-F
or 10-K) under a US symbol, and their facts already exist in SEC EDGAR; nothing linked the Canadian ticker to them.
API.23 explained and warned about the gap and added the Canadian listing venues; API.24 explained every result with no
number.

## Appendix A: Decision records and history

### A1. Decisions C12 to C17 (approved 2026-11-25)

The project owner approved these on 2026-11-25. They are copied from the API plan's record
[A.20](../api/API_CONTRACT_AND_SLICE_PLAN.md#a20-sec-edgar-ticker-coverage-explained-and-warned-2026-11-25).

| # | Decision |
| :--- | :--- |
| C12 | `CAN` is a v0.2 work package, row 15B of the implementation plan. Milestone v0.4's Step 5 stays language and number formatting; one line there points to CAN for Canadian market data. The Evidence Provider Roadmap's security-identity row names CAN. |
| C13 | Tier 1: a Canadian-listed ticker whose company files annual reports with the SEC (10-K, 20-F or 40-F). Tier 2: companies that file only in Canada, researched in CAN.0, with no commitment until a data source is approved (C17). |
| C14 | Slices CAN.0 (evidence and plan), CAN.1 (link to the SEC filer), CAN.2 (currency conversion), CAN.3 (only if approved later: a source for companies that do not file with the SEC). CAN.0 places issue #294 from its IFRS count. |
| C15 | Linking is deterministic, never fuzzy name matching. CAN.0 evaluates matching the share-class FIGI of the Canadian and US listings through OpenFIGI, a reviewed link table built from captured evidence, and a link the investor declares, including the existing CIK override file. The link and its evidence show in the instrument profile; like today's identity, it is current only. |
| C16 | Never compare across currencies without conversion. CAN.2 converts with an official, free, point-in-time rate whose publication time is known and recorded in provenance; Bank of Canada daily rates are the first candidate, its licence confirmed in CAN.0. A new outbound host goes through the guarded-egress rule with its own decision. |
| C17 | No source is chosen for companies that do not file with the SEC. CAN.0 surveys candidates (licence for local use, cost, point-in-time, coverage) and brings a separate decision; until then those tickers get the explanation API.23 added. |

Amendment 2026-11-28: issue #293 moved from CAN.1 to API.24.

### A2. Decisions made while CAN.0 ran (2026-12-04)

The project owner decided these after the evidence in [CAN0_VERDICTS.md](CAN0_VERDICTS.md). On 2026-12-04 the project
owner approved CD1, CD3, CD4, CD5, CD7 and CD8 as written in that file.

| # | Decision |
| :--- | :--- |
| CD2 | Order: investigate why the strategies find no earnings, cash flow or net income for several large SEC filers before CAN.1's linking, because a link alone gives a Canadian ticker only what its US ticker gives today. Tracked in issue [#357](https://github.com/PeterPontbriand/investment-analysis-engine/issues/357). |
| X1 | Extracting figures from free-form documents, including SEDAR+ filings, is ruled out: it contradicts the project's rule that a missing value is never guessed. SEDAR+ accepts no structured filings, so a company that files only in Canada has no source here until a structured source is approved (C17, CAN.3). |
| CD1 | Linking method for CAN.1: the share-class FIGI match through OpenFIGI, then the US symbol in SEC's list, with a reviewed table for exceptions and the investor's declared link kept. |
| CD3 | Issue #294 (IFRS book value) is placed with CD2's work, ahead of CAN.1's completion. |
| CD4 | The OpenFIGI host is approved at the start of CAN.1, through the guarded-egress rule, with the result stored as evidence. |
| CD5 | The Bank of Canada host is approved at the start of CAN.2, crediting the Bank, labelling converted comparisons as using an indicative daily average, and treating a day's rate as known from the next day. |
| CD6 | CAN.3 stays deferred with no source chosen ([X1](#a2-decisions-made-while-can0-ran-2026-12-04) and the zero-spend rule). |
| CD7 | The explanation shown for a Canadian ticker mentions the override file, in CAN.1's documentation. |
| CD8 | CAN.0 is complete: these decisions are recorded and the row above is marked Complete. |

### A3. Decisions BE1 (approved 2026-12-05)

The project owner approved the decision list BE1.1 to BE1.11 on 2026-12-05, after the evidence in
[CAN_BV_EVIDENCE.md](CAN_BV_EVIDENCE.md). BE1.1 is answered by [CAN_EQUITY_LINES.md](CAN_EQUITY_LINES.md): Company Facts holds the lines.

| # | Decision |
| :--- | :--- |
| BE1.1 | Confirm the data source with a read-only check of Company Facts before writing the spec. |
| BE1.2 | Preferred shares resolve to zero when the equity lines stated at the same year-end add up exactly to `StockholdersEquity` and no preferred concept has an eligible observation. |
| BE1.3 | If Company Facts lacked the lines, BE1 would fold into the instance-reader unit. It does not apply: the lines are there. |
| BE1.4 | The lines that count are a fixed, named set of balance-sheet equity lines, documented in `FINANCE_MATH.md`; any other equity line or a gap makes the sum fail and the answer stays unavailable. |
| BE1.5 | Noncontrolling interest is not a line of the sum; any preferred concept blocks as today. |
| BE1.6 | The common share count may be direct or derived but is at the same year-end as the equity; the cover-page count is not used. |
| BE1.7 | US GAAP filers only; IFRS filers stay `unsupported_mapping` until the IFRS unit. |
| BE1.8 | Provenance names the evidence pattern and the lines used, and the zero is available at the latest of its parts. No stored shape changes, so no version bump. |
| BE1.9 | Tests cover the five captured filers' figures, an off-by-one sum, a missing line, and future-dated lines. |
| BE1.10 | Documents changed: `FINANCE_MATH.md`, `GLOSSARY.md` and the help bundle. |
| BE1.11 | The unit closes #307 once a smoke check shows Microsoft's Graham Number. |

### A4. Decisions IB1 to IB11 (approved 2026-12-05)

The project owner approved the decision list IB1 to IB10 on 2026-12-05 after the evidence in [CAN_BV_EVIDENCE.md](CAN_BV_EVIDENCE.md), and chose
option B for IB11 the same day. The findings F13 to F18 of the full capture settled the rules the spec writes down.

| # | Decision |
| :--- | :--- |
| IB1 | Scope: IFRS filers whose instance states the ordinary class and reconciles exactly; fixtures from TD and RY. |
| IB2 | Book value per ordinary share is owners' equity, less the stated non-ordinary share capital (preference shares and other equity instruments), over the ordinary shares outstanding at the balance-sheet date. Non-controlling interests are never part of it. |
| IB3 | A combined class member is accepted only because its amount equals the non-ordinary capital the reconciliation leaves; nothing is added twice, and any mismatch makes the value unavailable. |
| IB4 | A filer that does not state an ordinary-class capital amount (Nutrien, Teck, Novo Nordisk) stays unavailable with a plain explanation. A filer whose ordinary class accounts for all its share capital has no preference capital, proven by the exact amounts. Authorised share classes for Nutrien are a later, separate evidence capture. |
| IB5 | A share count only per class, or a total with no class, is never used for a two-class filer; the ordinary class count is the one used. |
| IB6 | The ordinary class count at the balance-sheet date; the cover-page count is never used. |
| IB7 | The instance of the anchor filing is read through the SEC archive host the engine already uses, as a new reader module with its own fixtures, the existing size cap and timeout, no new dependency. |
| IB8 | Facts in another currency than the statements, or with extra dimensions, are not used; TELUS and Brookfield stay unavailable. |
| IB9 | Provenance names the evidence pattern, the accession and every line used; no stored shape changes. |
| IB10 | Documents changed: `FINANCE_MATH.md`, `GLOSSARY.md`, the help bundle, `ARCHITECTURE.md` §7 and this plan; the unit closes #294 after a smoke check. |
| IB11 | The preference deduction reaches the calculation through a new input of the book value derivation (`preference_capital`), not through the preferred share count, so provenance never shows a bank's preference capital as zero. |

### A5. Decisions CL1 to CL15 and their amendments (approved 2026-12-06)

| Id | Decision |
| :--- | :--- |
| CL1 | Scope: the four known Canadian venues (`.TO`, `.V`, `.NE`, `.CN`) whose company has a US listing in SEC's list. Other countries, currency conversion (CAN.2), Canada-only filers (CAN.3) and Nutrien's authorised share classes are out. |
| CL2 | A narrow OpenFIGI reader in the `data` package, injected into the SEC adapter; CIK resolution becomes override, then SEC's list, then the link. Strategies and analyzers do not change. |
| CL3 | A link is attempted only for an unoverridden ticker that SEC's list lacks and that ends in a known venue suffix. The override always wins. |
| CL4 | A fixed table from Yahoo suffix to market identifier code, and one class-marker rule (`-X` becomes `/X`), both captured live first; a form not captured is not linked. |
| CL5 | Two lookups: the ticker on its venue gives exactly one share-class FIGI; that FIGI gives the US tickers of the share class, of which exactly one must be in SEC's list under one CIK. Never by company name. |
| CL6 | Reviewed exceptions go in the shipped `[ticker_overrides]`, which stays empty; no second table. |
| CL7 (amended) | The link is a stored record of its own beside the instrument profile (table `listing_links`, migration 0010); provenance of each fact still carries `cik_source=figi_link`, the FIGI and the US ticker. |
| CL8 | Currency unchanged: a quote in another currency still suppresses price comparisons. |
| CL9 (amended) | The record is also the cache: 30 days when linked, one day when not; a superseded row is kept. Without a database the link is held in memory for the process. |
| CL10 | Failures name OpenFIGI or say no link could be made, and mention the override file (CD7); no guess. |
| CL11 | Only the ticker, exchange code and security type are sent, with a generic client name and never the SEC contact. |
| CL12 | The capture ran on the project owner's PC first; see [CAN1_FIGI_CAPTURE.md](CAN1_FIGI_CAPTURE.md). |
| CL13 | A ticker that links gets no `ticker_not_in_sec_list` warning; the glossary entry describes the link. |
| CL14 | Documents: glossary (including CIK, share class and FIGI), help bundle, `ARCHITECTURE.md` §7, the evidence roadmap row, `PROVIDER_DEBUGGING.md` and this plan. |
| CL15 | Done when the captured issuers and the negative cases pass and `ian graham-number NTR.TO` gives the result of `NTR`. #301 stays open for CAN.2. |

### A6. Decisions CX1 to CX17 (approved 2026-12-06)

Evidence: [CAN2_FX_CAPTURE.md](CAN2_FX_CAPTURE.md), captured on the project owner's PC on 2026-12-06. **F1** `FXUSDCAD` is a business-daily series in Canadian dollars per US dollar, and the answer holds only the terms address, so no observation carries a publication time; the response headers carry only `Date`, `Cache-Control` (30 seconds) and `Expires`, no `Last-Modified`. **F2** Weekends and holidays are absent: at the 2025 year-end the observations run 2025-12-24, then 2025-12-29 (five days), then 2025-12-30, 2025-12-31 and 2026-01-02. **F3** A day with no observation, such as Saturday 2026-12-05, is an answer with an empty list, not an error. **F4** On Sunday 2026-12-06 the newest rate is dated 2026-12-04. **F5** The Bank also publishes the reverse series `FXCADUSD`; CX2 does not use it.

| Id | Decision |
| :--- | :--- |
| CX1 | Scope: the price comparison of the Graham strategies when quote and statements are one in Canadian and one in US dollars. Other currency pairs stay suppressed; companies that file only in Canada (CAN.3), converting statement values and ADR/ADS ratios are out. |
| CX2 | Source and series: Bank of Canada Valet, `FXUSDCAD` only; Canadian to US dollars uses its reciprocal. |
| CX3 | The quote is converted into the statements' currency; the formula and its percentage are unchanged. The original quote, rate and converted quote are shown. |
| CX4 | A quote observed on day Q uses the newest rate dated strictly before Q, with Q the Eastern calendar day of the observation (else of the requested boundary, else of the retrieval). A past date never sees a later rate. |
| CX5 | A rate more than 7 calendar days before Q is refused: the comparison is unavailable with `exchange_rate_stale`. No rate at all is `exchange_rate_unavailable`. |
| CX6 | Rates are kept in their own table `exchange_rates` (migration 0011), one row for each series and date, never rewritten; in memory where no database is open. A missing range is asked for once for a day in a process. |
| CX7 | The conversion is recorded in the quote's notes (`fx_*`), not in a new field, so no stored result shape, version or API schema changes. |
| CX8 | A converted comparison says the quote was converted with the Bank of Canada's indicative daily average rate of a stated date, credits the Bank, and says the quote was changed; nothing implies endorsement. |
| CX9 | The host `www.bankofcanada.ca` is approved through the guarded-egress route (a narrow reader in the `data` package, the existing HTTP JSON helper, no new dependency, nothing about the user sent). |
| CX10 | If the Bank cannot be read, a stored rate no more than 7 days older than Q is still used; otherwise the comparison is unavailable and says so. The strategy's own result is unaffected. |
| CX11 | One request for a range of dates, made at most once for a day in a process, and only when the day before Q has no stored rate. |
| CX12 | The capture ran on the project owner's PC first; see [CAN2_FX_CAPTURE.md](CAN2_FX_CAPTURE.md). |
| CX13 | Documents: glossary (Currency Conversion, Bank of Canada Daily Average Rate), the help bundle, `FINANCE_MATH.md`, the Graham strategy guides, `ARCHITECTURE.md` §7, the evidence roadmap, `PROVIDER_DEBUGGING.md`, `DATABASE.md`, `SMOKE_TESTING.md` and this plan. |
| CX14 | Done when the captured behaviour (weekend, holiday, stale, unreachable) is covered by deterministic tests, and `ian graham-growth WCN.TO` shows the converted quote and the Bank of Canada credit on the project owner's PC. Branch `feat/can-fx-conversion`; the pull request closes #367. |
| CX15 | CAN.2 is one pull request, in the Engine. The Desktop follow-up is a "Follow-on" line in the CAN.2 section and an issue in the Desktop repository; its plan row is added when that unit starts. |
| CX16 | No cross-application sequence table in the suite repository. Each application's plan names the units of other applications it waits on or enables, with a link; the suite repository holds only standing rules. |
| CX17 | The open issues and plans of each repository are the record of what waits across applications; no new document. |

### A7. Decisions CT1 to CT13 (approved 2026-12-07)

The project owner approved these on 2026-12-07, with CT4 and CT5 as written here. They supersede
[C17](#a1-decisions-c12-to-c17-approved-2026-11-25) and CD6. X1 stands.

Why: every route to the figures of a company that files only in Canada is closed. SEDAR+ is closed for good
(decision of 2026-12-05): its public site forbids scraping and building a database from its content, and the regulators'
bulk data service was quoted at CAD 126,000 a year plus a one-time archive fee of CAD 144,000. Extracting figures from
free-form documents is ruled out (X1; project owner's rule of 2026-12-04, reaffirmed on 2026-12-07 after the strongest
case against it was made and did not hold: self-checks of a statement catch internal inconsistency, not a wrong line,
and the engine has no model to read layouts). The vendors read in [CAN0_SURVEY.md](CAN0_SURVEY.md) are paid, and their
personal-use licences forbid giving the data on to others; the budget is zero for paid services until the application
suite earns revenue (decision of 2026-11-30).

| Id | Decision |
| :--- | :--- |
| CT1 | CAN.3 is retired. Companies that file only in Canada are unsupported by decision, not a gap awaiting a source. |
| CT2 | The unit is documents plus one wording change: no source, host, migration, setting or version bump. Branch `docs/can-3-retire`. |
| CT3 | This record; the CAN.3 section and row; the live line in the milestone plan; a pointer at the top of the survey. The dated records C14 and `api-23.md` stay as written. |
| CT4 | Considered and not chosen now: a bring-your-own-key vendor reader (licence, coverage, IFRS handling and point-in-time behaviour unverified; needs its own evidence class); user-entered statements (the user types the few figures a strategy needs, stored as entered by the user with the filing date). User-entered statements are to be considered if real users' complaints about companies that file only in Canada are received. Neither is planned or started. |
| CT5 | Reopening: complaints from real users are the trigger to consider user-entered statements, through a new decision list. SEDAR+, extraction from free-form documents and a paid source stay closed and are not to be proposed again, unless the project owner decides otherwise in writing. |
| CT6 | The reason shown when no US listing of a Canadian ticker is found, or its US listing is not in SEC's list, ends with: "This application reads company statements from SEC filings only. A company that files only in Canada is not supported." and no longer offers the override file, which needs a CIK. The other four outcomes keep their text and the override instruction. |
| CT7 | The warning `ticker_not_in_sec_list` is unchanged. The glossary entry "SEC EDGAR Ticker List" gains a sentence. No new glossary entry. |
| CT8 | One sentence in the README's limitations: companies that file only in Canada are not supported. |
| CT9 | No change to the local HTTP API; the Desktop shows the engine's reason as written. No Desktop issue is needed. |
| CT10 | Deterministic tests for the two changed reasons and the four unchanged ones. |
| CT11 | Issue #371 (the share-unit check fails for a linked Canadian ticker) is a separate defect for a company that does file with the SEC, and needs its own decision list. |
| CT12 | The unit follows CAN.2 and is based on its branch until the CAN.2 pull request merges. |
| CT13 | Done when the documents and tests above are in and CI is green. |

### A8. Decisions SL1 to SL8 (approved 2026-12-07)

The project owner approved these on 2026-12-07 for issue #371.

Evidence: the 2025 annual reports read on 2026-12-07. Waste Connections (CIK 1318220, accession 0001104659-26-013700)
registers "Common Shares, no par value", symbol `WCN`, New York Stock Exchange, with no class dimension; all its
financial share facts are entity-wide. "Toronto Stock Exchange" appears on its cover page as untagged text only.
Restaurant Brands International (`QSR`) registers "Common Shares, without par value". Canadian Pacific Kansas City
(`CP`) registers a Class A member with the issuer's name in the title, and Shopify (`SHOP`) Class A subordinate voting
shares with class-specific facts; both stay refused.

| Id | Decision |
| :--- | :--- |
| SL1 | A linked ticker's filing is accepted only when the link record is `linked` (one share-class FIGI, one US listing), SEC's ticker file lists that US ticker under the filer's CIK, the filer's current tickers include it, and every verified 10-K registers the single common class under it. Never by name; untagged cover text is not evidence. |
| SL2 | A CIK override for a Canadian ticker names a company, not a share class: the comparison stays withheld (`source_mismatch`). |
| SL3 | "Common Shares", "Common Shares, no par value" and "Common Shares, without par value" are accepted single-class titles, for every ticker. |
| SL4 | Linked results carry the mapping identifier `sec_linked_listing_single_common_class_v1`; direct tickers keep `sec_domestic_single_common_class_v1`. No stored shape or API change, so no version bump: the link's FIGI, US ticker and time are in the facts' notes. |
| SL5 | For a linked result, the investor's evidence line says that the filing lists the venue for the company's US listing and that the quote comes from a linked listing of the same share class on another exchange. |
| SL6 | 10-K filers only; point-in-time runs unchanged; `complete_security_unit_profile` unchanged, with a test that it keeps a linked result. No host, migration or dependency. |
| SL7 | One unit, CAN.6, recorded here; the smoke test for `WCN.TO` now expects a price relationship. |
| SL8 | Deterministic tests for the linked match, its refusals and the class titles; one live check of `WCN.TO` and `WCN` on the project owner's PC. |
