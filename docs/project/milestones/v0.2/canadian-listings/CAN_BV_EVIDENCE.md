# Book value evidence: share classes and preferred stock in filings (#294, #307)

Source: [CAN_BV_CAPTURE.md](CAN_BV_CAPTURE.md), captured 2026-12-04 by `scripts/can_bv_capture.py` from the XBRL instance of each issuer's newest original annual filing (structured data the filing carries; no free-form pages). Twelve issuers: seven IFRS filers, three US GAAP filers that tag nothing about preferred stock, two US GAAP filers with preferred stock. A finding holds for these twelve and is not shown for other companies.

## Findings

| # | Finding | Issuers |
| :--- | :--- | :--- |
| F1 | Every IFRS filer states equity attributable to owners (`EquityAttributableToOwnersOfParent`, or `Equity` with the owners member) and shares outstanding, with the share class in a dimension (`ClassesOfShareCapital`, `ComponentsOfEquity`) | Nutrien, TELUS, TD, RY, Teck, Novo Nordisk |
| F2 | Preference shares are stated as their own class with their own equity amount. TD and RY give ordinary-share capital, preference-share capital and other equity instruments (limited recourse capital notes) separately. TELUS gives `IssuedCapitalPreferenceShares` and the authorized preferred classes. Brookfield does too, split again by a capital-management dimension (the corporation, managed investments, eliminations) | TD, RY, TELUS, BN |
| F3 | Nutrien, Teck and Novo Nordisk state no preference-share fact. The absence is not proof of none | Nutrien, Teck, Novo Nordisk |
| F4 | Two ordinary classes: Teck (Class A and Class B) and Novo Nordisk (A and B) state class counts and a total share count with no class dimension | Teck, Novo Nordisk |
| F5 | The cover page gives the shares outstanding at a later date than the balance sheet date, per class where there are classes | all |
| F6 | Currency of the statements differs from a CAD or USD quote for some (Novo Nordisk in DKK, Nutrien and Brookfield in USD), the existing currency rule applies | Nutrien, BN, Novo Nordisk |
| F7 | A US GAAP filer with no preferred concept can still prove it has no preferred equity: the equity components stated on the balance sheet date (common stock and paid-in capital, retained earnings, accumulated other comprehensive income) add up exactly to total stockholders' equity, and none is a preferred member. Microsoft: 117,406 + 328,265 - 3,284 = 442,387 million USD. Apple: 104,815 + 13,700 - 6,422 = 112,093. Costco also states preferred stock value and shares as zero (a pattern the engine already accepts) | MSFT, AAPL, COST |
| F8 | Filers with preferred stock state it by class with value and shares (JPMorgan, Duke Energy), so the rule tells the two kinds apart | JPM, DUK |

## Decisions (BE1 to BE6 approved by the project owner on 2026-12-04)

| # | Decision | Recommendation | Why |
| :--- | :--- | :--- | :--- |
| BE1 | New verified evidence path for no preferred stock (#307): the stated equity components at the fiscal year-end sum exactly to total stockholders' equity and none is a preferred or other-equity-instrument member | Yes | F7 proves it from the filing's own numbers; no inference from absence; an exact sum is the test, never a tolerance |
| BE2 | IFRS book value per ordinary share (#294): ordinary-share equity is owners' equity minus the stated preference-share capital and other equity instruments, over the shares outstanding at the balance sheet date in the ordinary class | Yes, for filers that state their classes (TD, RY, TELUS, BN); not for filers whose preference classes are not stated (Nutrien, Teck, Novo Nordisk) until BE1's exact-sum test, adapted to IFRS components, proves it | The Phase B2 record's rule: no zero from absence |
| BE3 | Two ordinary classes (Teck, Novo Nordisk): the share count is the total with no class dimension; a count only per class stays unavailable | Yes | Per-class value rights are not in the data |
| BE4 | Reading source: the filing's XBRL instance (as in this capture), not Company Facts, because Company Facts has no class dimensions | Yes, as a new capability of the SEC reader with its own fixtures | Needs a spec and a design decision list before code |
| BE5 | Scope of the next unit: BE1 first (smallest, fixes Microsoft, Apple and similar US filers), then BE2 to BE4 as a second unit | Yes | BE1 reads Company Facts components if the dimensions are present there; to be confirmed in the spec |
| BE6 | Brookfield's capital-management dimension and the TELUS preference amounts (274 million CAD and 200 million USD) need a closer look before BE2 covers them | Yes, leave both out of the first IFRS unit | Ambiguous presentation, shown in the capture |

## Follow-up: equity lines in Company Facts (BE1.1, captured 2026-12-05)

Source: [CAN_EQUITY_LINES.md](CAN_EQUITY_LINES.md), captured by `scripts/can_equity_components_check.py` from SEC Company Facts at each issuer's newest annual year-end. Five US GAAP issuers; a finding holds for these five.

| # | Finding | Issuers |
| :--- | :--- | :--- |
| F9 | Company Facts holds the balance-sheet equity lines without a dimension, so the exact-sum test of F7 needs no filing instance. The lines that appear: `CommonStocksIncludingAdditionalPaidInCapital` (Microsoft, Apple) or `CommonStockValue` with `AdditionalPaidInCapitalCommonStock` (Costco, JPMorgan, Duke Energy), `RetainedEarningsAccumulatedDeficit`, `AccumulatedOtherComprehensiveIncomeLossNetOfTax`, and `TreasuryStockCommonValue` (JPMorgan, positive, subtracted) | MSFT, AAPL, COST, JPM, DUK |
| F10 | The lines add up to `StockholdersEquity` exactly, difference 0: Microsoft 442,387 million USD, Apple 112,093 million, Costco 35,803 million | MSFT, AAPL, COST |
| F11 | The sum does not reach the total where preferred stock exists: JPMorgan is short by 20,045 million, which is exactly its `PreferredStockIncludingAdditionalPaidInCapitalNetOfDiscount`; Duke Energy is short by 973 million although Company Facts holds no preferred concept for that year-end, so the sum catches a preferred line that a search of concept names misses | JPM, DUK |
| F12 | Noncontrolling interest is outside `StockholdersEquity` (Duke Energy: 51,842 million parent equity, 53,019 million with the noncontrolling interest of 1,177 million), so it is not a line of the sum | DUK |

BE1.1 is answered: Company Facts holds the lines, so BE1 reads Company Facts and needs no new reader (BE1.3 does not apply).

## Follow-up: IFRS equity facts in full (captured 2026-12-05)

Source: [CAN_IFRS_EQUITY.md](CAN_IFRS_EQUITY.md), captured by `scripts/can_ifrs_equity_capture.py` at each issuer's newest year-end (Nutrien 2025-12-31; TD and RY 2026-10-31). A finding holds for these three issuers.

| # | Finding | Issuers |
| :--- | :--- | :--- |
| F13 | The total `Equity` with no dimension, and the equity components with only `ComponentsOfEquityAxis` (retained earnings, reserves, contributed surplus, non-controlling interests), are stated by every issuer. TD states no `EquityAttributableToOwnersOfParent`; RY does, and it equals total equity less the non-controlling interest (146,070 - 58 = 146,012 million CAD) | TD, RY |
| F14 | Share capital is stated by class: `Equity` with `ClassesOfShareCapitalAxis` and `ComponentsOfEquityAxis` = issued capital, treasury shares or (RY) an outstanding-capital member. Net capital is outstanding, or issued plus treasury. TD ordinary 23,957 - 76 = 23,881; RY ordinary 20,606 and preference 12,201 million CAD | TD, RY |
| F15 | The classes and the other components add up to total equity exactly. TD: 23,881 + 12,826 (preferred shares and other equity instruments, 12,875 - 49) + 78,595 + 450 + 9,421 = 125,173. RY: 20,606 + 12,201 + 104,469 + 8,736 + 58 = 146,070. The limited recourse capital notes of RY (nine series, 9,804 million) are inside its 12,201 and must not be added again | TD, RY |
| F16 | TD's custom member "preferred shares and other equity instruments" (12,875) equals its preference shares (2,850) plus other equity instruments (10,025); the treasury line (-49) is stated only for the combined member | TD |
| F17 | The ordinary share count outstanding is stated for the ordinary class: TD `NumberOfSharesOutstanding` 1,623,650,000; RY `NumberOfSharesIssued` with the outstanding-capital member 1,376,206,000. TD's undimensioned `NumberOfSharesOutstanding` is rounded to the million (1,623,000,000) and is not used | TD, RY |
| F18 | Nutrien states total equity, owners' equity, issued capital and components, but no class dimension on capital and no ordinary-class amount, so the preference question is not answered by the filing | Nutrien |

Book value per ordinary share these findings give: TD (125,173 - 12,826) / 1,623.65 million = 69.19 CAD; RY (146,012 - 12,201) / 1,376.206 million = 97.23 CAD.

