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
