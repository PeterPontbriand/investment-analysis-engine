# Canadian filers' coverage: findings and decisions (#357, with #294)

Evidence: [CAN_COVERAGE_DIAGNOSIS.md](CAN_COVERAGE_DIAGNOSIS.md), SEC submissions and Company Facts for the ten issuers, captured 2026-12-04 by `scripts/can_coverage_diagnose.py`. Engine rule checked: `create_analysis_snapshot` in `data/sec_edgar/financial_facts.py` takes the taxonomy from the anchor filing (the newest filing of the newest fiscal year, an amendment if one exists), and `_enforce_snapshot_regime` returns no facts when that filing has no facts of exactly one taxonomy.

## Findings

| Cause | Issuers | Evidence | What it needs |
| :--- | :--- | :--- | :--- |
| 1. The anchor is an amendment with no financial facts | Enbridge, Shopify, Canadian Pacific Kansas City | Each filed a 10-K/A (Part III style) after the 10-K for 2025; the 10-K/A has no facts in Company Facts, the 10-K has all of them (EPS, operating cash flow, net income, 16+ years) | Engine fix: anchor is the newest filing of that fiscal year that carries facts. Hits every filer with a fact-less amendment, US ones too |
| 2. The newest annual filing is not in Company Facts yet | TD, RY | 40-F for the year ended 2026-10-31 filed 2026-12-03, one day before capture, has no facts; the prior 40-F has them | Transient. Needs an honest "newest report not yet in SEC's structured data" explanation, not a data fix |
| 3. The filings carry no financial facts at all | Canadian National | All eight 40-Fs have no facts; no annual EPS, cash flow or net income exists in SEC data | Cannot be fixed from SEC structured data; extraction from documents is ruled out. Needs a clear explanation |
| 4. One old filing tags two taxonomies | TELUS | Facts are complete under ifrs-full (EPS, operating cash flow, 10 years, 40-F, CAD). The engine run on 2026-12-04 showed that its 2016 and 2017 cash flow facts come from a 2018 filing tagged in both ifrs-full and us-gaap, and the same-taxonomy check rejected the whole series for that | Engine fix (CV7): the check covers only the years in use |
| Works today | Nutrien, Brookfield, Teck | Facts present in the newest filing | Remaining stops are book value (#294) and currency |

Notes: Nutrien and Brookfield report USD against a CAD quote; Teck, Brookfield and others have extra fiscal-period labels (Q4) the engine already filters by `fp == FY`. A superseded original with a later amendment (TELUS 2020) also has no facts; a suspected related strictness in the three-filings check is part of CV4.

## Decisions (CV1 to CV6 approved by the project owner on 2026-12-04)

| # | Decision | Recommendation | Why |
| :--- | :--- | :--- | :--- |
| CV1 | When the anchor-year amendment has no financial facts, anchor on the newest filing of that fiscal year that has facts | Yes | Fixes Enbridge, Shopify, CP and any like filer; the amendment is still listed as the newest filing in provenance |
| CV2 | When the newest annual filing has no facts and no earlier filing of that year does (TD, RY today), stop with a named reason that says the report was filed on a date and is not yet in SEC's structured data; no fallback to the prior year | Yes | A fallback would silently answer for an older year; the gap closes in days |
| CV3 | For filers whose filings never carry facts (Canadian National), keep "unavailable" and word the explanation to say SEC's structured data holds none for the filer's annual reports | Yes | Matches the no-extraction rule |
| CV4 | Before fixing TELUS, run the engine's own snapshot for TU on Hera and report which check rejects its operating cash flow | Yes | The data is complete, so the cause is in the engine; a guess would risk a wrong fix |
| CV5 | #294 (IFRS book value) becomes its own follow-up unit, bundled with #307, starting with an evidence record from filing XBRL; this unit does CV1 to CV4 | Yes | #294 needs share-class evidence Company Facts lacks; CV1 to CV4 are small and unblock four of ten issuers now |
| CV6 | Implement CV1 to CV3 in one cloud branch with tests built from small fixtures of the captured shapes (an amendment with no facts, a filing newer than Company Facts, a filer with no facts) | Yes | Branch pushed for the project owner to open the PR |

## Outcome

- CV1 and CV2 are implemented. CV3 is reduced to keeping the plain no-data outcome: a reason code and explanation of its own would change the shared explanation tables, so it is a separate unit.
- CV4 (TELUS) is answered by `scripts/can_engine_diagnose.py` (cause 4 above). CV7, chosen by the project owner on 2026-12-04: the same-taxonomy check covers only the newest years the analysis uses; a mixed filing under one of them still rejects the series, and an older one is left out.
- CV5: #294 and #307 form the next unit.
