# CAN.0 — Survey of sources for companies that do not file with the SEC

Candidates for CAN.3 ([C17](CAN_CONTRACT_AND_SLICE_PLAN.md#a1-decisions-c12-to-c17-approved-2026-11-25)), read on
2026-12-04. No source is chosen here; this lists what was verified and what was not, so the project owner's later
decision starts from facts. Criteria: licence for local use, cost, point-in-time support, coverage.

## 1. Constraint from the project owner

The project spends nothing on paid services until the application suite earns revenue (decision of 2026-11-30). A
source with a fee is therefore not eligible now, whatever its quality.

## 2. Candidates

| Source | Licence for local use | Cost | Point in time | Coverage | State of this survey |
| :--- | :--- | :--- | :--- | :--- | :--- |
| Financial Modeling Prep | Every plan is a personal-use licence, per its [pricing page](https://site.financialmodelingprep.com/api/pricing-md) | Statements for Canadian symbols need the Premium plan, listed at $69 a month ($49 a month billed annually); the free plan covers a short list of US symbols | Not verified | US, UK and Canada on Premium | Pricing and licence label read; terms of service and point-in-time behavior not read |
| SEDAR+ (the Canadian securities regulators' filing system) | Not read | Not read | Filings carry filing dates | Every Canadian reporting issuer | Not verified: whether financial statements are available in a structured form, whether a bulk or programmatic access exists, and its terms of use. Results of a search suggest a voluntary structured-data program only; unconfirmed |
| Yahoo's fundamentals, through the interface the engine already uses for prices | Not read | Free | Not verified | Broad | Not verified; the engine uses it for prices only, and an unsupported statement source would need its own evidence |
| EODHD and similar vendors | Not read | Not read | Not read | Not read | Not read |

## 3. What the survey does and does not establish

- It establishes that the one vendor whose terms were read does not fit now: its Canadian statements are paid and its
  licence is personal.
- It does not establish that a free structured source exists. The two free candidates that matter (SEDAR+ and a
  free vendor tier) are unverified and should be read before any recommendation.
- Until a source is approved, a Canada-only company keeps the explanation API.23 added, as C17 says.
