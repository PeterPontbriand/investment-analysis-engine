# CAN.0 — Survey of sources for companies that do not file with the SEC

> Outcome: CAN.3 was retired on 2026-12-07; none of these sources is pursued. See [A7](CAN_CONTRACT_AND_SLICE_PLAN.md#a7-decisions-ct1-to-ct13-approved-2026-12-07). The survey below is kept as history.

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
| SEDAR+ (the Canadian securities regulators' filing system) | Terms of use not read | Free to search | Filings carry filing dates | Every Canadian reporting issuer | Structured statements are not available. The regulators' own [continuous disclosure FAQ](https://systems.securities-administrators.ca/onlinehelp/faqs/continuous-disclosure/) answers "Can I make XBRL filings on a voluntary basis through SEDAR+?" with "SEDAR+ does not accept filings in XBRL format". The voluntary program described on the Ontario Securities Commission's [XBRL page](https://www.osc.ca/en/xbrl) belonged to the earlier system, and a filing-service provider's [overview](https://www.newsfilecorp.com/xbrl/overview.php) says no plan to mandate it had been announced. No bulk or programmatic access was found. A Canada-only issuer's statements are therefore documents, not data. Unverified: the terms of use |
| Yahoo's fundamentals, through the interface the engine already uses for prices | Not read | Free | Not verified | Broad | Not verified; the engine uses it for prices only, and an unsupported statement source would need its own evidence |
| EODHD | Personal plans, per its [terms](https://eodhd.com/financial-apis/terms-conditions): for an individual's own non-professional investing; storing and analysing the data privately is allowed; selling, redistributing or displaying it to others, or sharing an account, is not. A business or group use needs a commercial plan | Fundamentals Data Feed [$59.99 a month](https://eodhd.com/pricing) (personal); commercial internal-use plan from [$499 a month](https://eodhd.com/commercial-pricing), and a data services agreement only on the higher tiers | The documented sample keys statements by fiscal period end and shows no filing date, so values as first filed are not evident | Fundamentals described for "major US, UK, EU and Asian exchanges"; its pages list TSX symbols, but Canadian statement coverage was not verified | Pricing, personal and commercial terms read; Canadian coverage, IFRS handling and point-in-time behavior not verified |
| Fiscal.ai | Not read; API pricing is not published ([pricing page](https://fiscal.ai/pricing/)), with a "contact sales" route | Not published; a seven-day trial exists for its research product and connectors | Its documentation offers statements "as reported" and a link from each value to the filing | Its [documentation](https://docs.fiscal.ai/docs/introduction) has a Canada column for financials, ratios and prices; which companies and how deep was not verified | Documentation read; licence and price unknown |
| TMX Webstore "Fundamental Data", provided by a third-party vendor (Inovestor) | The [product description](https://api.tmxwebstore.com/commerce/product/docs/view/62/description.pdf) says it is priced for end-user use without redistribution; redistribution rights are priced separately by the vendor | 199 CAD; the billing period and what it includes are not stated | Not stated | Canadian and US companies on the Toronto, New York, NASDAQ, AMEX and over-the-counter markets; the TSX Venture Exchange is not mentioned; whether it covers Canada-only filers is not stated | The one-page description was read. It gives no statement line items, history depth, accounting standard (IFRS or US GAAP), point-in-time behavior or API specification; delivery is "API or widget (on request)" with end-of-day updates. The vendor would have to be asked |
## 3. What the survey does and does not establish

- It establishes that the two vendors whose terms were read do not fit as the project's own feed now: statements for
  Canadian symbols are paid, and the personal licences forbid giving the data on to other people. A product that
  ships to other users would need a commercial agreement, or each user would supply their own personal
  subscription and key (the user then holds the licence; whether that is acceptable is a separate decision).
- It does not establish that a free structured source exists. SEDAR+ takes no structured statements at all, so
  reading it would need document extraction rather than a data feed. A free vendor tier is
  still unverified and should be read before any recommendation.
- Until a source is approved, a Canada-only company keeps the explanation API.23 added, as C17 says.
