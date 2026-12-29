# Portfolio beta plan

The plan for portfolio beta, the engine's first operation that takes holdings in a request. It follows the
[Market beta plan](MARKET_BETA_PLAN.md), whose decision BT18 reserved it, and it serves Investment Analysis
Portfolio ([Portfolio plan](https://github.com/PeterPontbriand/investment-analysis-portfolio/blob/main/docs/PLAN.md)).

## At a glance

- **What it is:** an operation that returns one beta for a list of holdings and their weights, against one benchmark,
  in one return currency, over the months that every holding shares. It also returns the beta of the whole portfolio
  with a cash share, the list of holdings it left out and why, and the month-by-month return pairs. The operation
  has an HTTP endpoint and an MCP operation.
- **What it is not:** a valuation of holdings (Investment Analysis Portfolio does that), a blended benchmark, a
  forecast, a recommendation to buy or sell, or a change to the Market beta strategy.
- **Rules it follows:** `AGENTS.md`, the [local HTTP API rules](../../ARCHITECTURE.md#local-http-api-rules), the
  Market beta decisions BT1 to BT20, and the decisions PB1 to PB14 in [Appendix A](#appendix-a-decisions-pb1-to-pb14).
  It adds no data provider and costs $0.
- **When:** after release 1.1.0. The code ships in release 1.2.0. Investment Analysis Portfolio needs it for its Beta
  screen (unit PF.3a in its plan).

## Sequence and status

| Order | Work | Status | Completed |
| :--- | :--- | :--- | :--- |
| 1 | [Plan record](#bt3-plan-record) | Complete | 2026-12-29 |
| 2 | [Portfolio beta operation (BT.3)](#bt3-portfolio-beta-operation) | Next | |

## Work units

### BT.3 plan record

- **Problem:** the Market beta plan leaves the portfolio operation to the Portfolio plan, and the Portfolio plan left
  portfolio beta out of its version 1.
- **Decision:** PB1 to PB14, approved by the project owner on 2026-12-29.
- **Scope:** this plan, its entry in the Master Plan, and a link from the Market beta plan.
- **Branch:** `docs/bt3-portfolio-beta-plan`.
- **Detail:** [Appendix A](#appendix-a-decisions-pb1-to-pb14).

### BT.3 portfolio beta operation

- **Problem:** a client cannot get a correct beta for a list of holdings. A weighted average of stored single-ticker
  betas is wrong when the holdings use different months (BT18).
- **Decision:** PB1 to PB11 and PB13.
- **Scope:** the shared capability that recomputes each holding's beta on the common months from the return pairs of
  Market beta; the endpoint `POST /v1/portfolio-analyses` with scope `analyze`, a feature name in `GET /v1/info`, and
  the saved run with its holdings lines; the matching MCP operation, from a regenerated `operations.json`, with portfolio
  runs withheld from a model by default; the CLI command if the direct-command rules require one; the user guide, the
  glossary terms and the `FINANCE_MATH.md` section; Golden Suite cases for exact common-month results, a shortened
  window, too few common months, a left-out holding, cash, and a converted holding with synthetic rates; regenerated
  schemas.
- **Branch:** `feat/bt-3-portfolio-beta`.
- **Detail:** ⚠ no slice plan yet. A decision list for the exact request and result shape comes before any code, as
  PB10 says.

## Scope limits

- The operation takes weights from the request. The engine does not value holdings and does not read a portfolio.
- No blended benchmark, no weekly or daily returns and no risk-free rate (BT5, BT19).
- No beta that follows the changing holdings over time. That needs prices at every flow date and belongs to the
  Portfolio plan (PB1).
- The endpoint is additive to `/v1`. It changes no existing response.
- The Investment Analysis Portfolio app calls the HTTP API and not the MCP adapter.

## Acceptance criteria

- The result for holdings that share all months equals the weighted average of their single-ticker betas, and the
  tests show it.
- The result for holdings that differ in months equals the beta of the fixed-weight portfolio on the common months,
  and the tests show that an average of stored betas would differ.
- A window under 36 common months gives no number, and the result names the holdings that limit it.
- Each left-out holding has a reason, and the result states the share of invested value that the number covers.
- Cash has beta zero, and the result carries both the invested-part beta and the whole-portfolio beta.
- The saved run keeps the holdings lines and the license classes of its inputs. The MCP adapter withholds it from a
  model unless the project owner chooses `share`.
- Every check in `AGENTS.md` section 7 passes, and the OpenAPI file, the MCP operations and the generated help are
  current.

## Background

On 2026-12-17 the project owner asked for the engine to be ready for portfolio beta, one of the first features of
Investment Analysis Portfolio. The Market beta plan fixed three rules for it (BT18). On 2026-12-28 the project owner
asked to import the real portfolio into the Portfolio app and see its beta. The decision list below came from that
request. It also answers the open questions of the Market beta plan: the endpoint, cash, holdings without a beta, and
whether the saved run keeps the holdings.

## Appendix A: decisions PB1 to PB14

Approved by the project owner on 2026-12-29. The list is kept word for word, with its headings one level lower. The
answers to its questions: only Wealthsimple accounts are the real portfolio today, and nothing stops the real import.

### PB1. Scope of the first beta.

Recommendation: one beta for the whole portfolio, and one for each account, of today's holdings. It answers "how has my current mix behaved against the market over the past five years". It is not a forecast and not the beta of the past holdings. Rejected: a beta that follows the changing holdings over time (needs history of prices at every flow date, which PF.4 builds).

### PB2. Where the calculation runs.

Recommendation: in the Engine, as BT18 and the suite Direction of 2026-12-15 require. The Portfolio app sends weights and shows the result. It does no beta math. Rejected: the Portfolio app averaging the single-ticker betas, because BT18 rule 2 shows that this gives a wrong number when holdings use different months.

### PB3. Weights.

Recommendation: each holding's weight is its current market value divided by the total, in the return currency, from the PF.3 valuation. The weights are fixed for the whole window. The app shows the date of the prices that made the weights.

### PB4. Benchmark and return currency.

Recommendation: one benchmark for the whole run. The default follows the home currency: Canadian dollars with XIC.TO. The project owner can switch the run to US dollars with SPY. A holding in the other currency is converted with the Bank of Canada rate, by the rule the Engine already uses for market beta (BT12). Rejected for v1: a blended benchmark (BT19), which needs weights that the investor chooses.

### PB5. Common months.

Recommendation: the Engine recomputes every holding's beta on the months that all holdings share, as BT18 rule 2 says. Window: 60 months at most, 36 at least, as for market beta. The result names the holdings that shortened the window.

### PB6. Too few common months.

Recommendation: the Engine gives no number, and names the holdings that limit the window and the months each one has. The Portfolio screen lets the project owner leave one of them out of the beta and run again. The screen then states the share of value that is left out. The Engine never drops a holding by itself.

### PB7. Holdings without a beta.

Recommendation: funds without a ticker, bonds, GICs, crypto and any holding without an Engine ticker or with too little history are left out of the weights. Each one is listed with its reason and its share of invested value. The result states "covers X% of invested value". The screen shows a warning below 80% coverage and still shows the number. The 80% is a named setting in the Portfolio app, not a hidden constant.

### PB8. Cash.

Recommendation: cash has a beta of zero by definition. The request carries the cash amount as one extra line, and the Engine returns two numbers: the beta of the invested part, and the beta of the whole portfolio with cash. The screen shows the whole-portfolio number first. The cash amount comes from the ledger at face value (PF13).

### PB9. What the screen shows.

Recommendation: a new screen named Beta in the side panel. It shows:
- the adjusted beta as the main figure, and the raw beta beside it, each with a plain-words line;
- the benchmark, the return currency, the number of months, the end month and R-squared;
- a table of the holdings: weight, beta and contribution (weight times beta), sorted by contribution;
- the left-out holdings with reasons and the coverage line;
- one fixed sentence that the number describes the past and is not a forecast;
- no "buy" or "sell" wording anywhere.
Wording follows the Portfolio wording rules (one word per concept, no third-person "the app", tooltips instead of help icons).

### PB10. Engine endpoint.

Recommendation: a new additive endpoint, `POST /v1/portfolio-analyses`, scope `analyze`, with a new feature name in `GET /v1/info`. The request holds a list of lines (ticker, weight), an optional cash amount, the benchmark choice and the return currency. The Engine plan for this unit fixes the exact shape. The Portfolio app checks the feature name and not the version, as PF20 says. MCP clients: the BT.3 unit also adds the operation to the MCP adapter in the same release (1.2.0), so an MCP client can run a portfolio beta from holdings that it supplies. The adapter builds its tools from the API description in `operations.json`, so this is a regenerated file plus tests, not a new design. The Portfolio app itself calls the HTTP API directly (WP21), not the adapter. Rejected: a new strategy in the watchlist (a portfolio is not a ticker).

### PB11. Saved runs and privacy.

Recommendation: the Engine saves the run with its holdings lines, so the number can be checked later. The holdings stay in the project owner's own Engine database and leave the machine nowhere. The MCP adapter withholds portfolio runs from a model by default (data-use mode `withhold`, MA17) until the project owner chooses `share`. Version 1 of the Portfolio app sends no holdings to a model, as PF21 says.

### PB12. Data terms.

Recommendation: Yahoo Finance prices stay `personal_use_only`, as PF21 says. Using them for the project owner's own beta on his own devices is allowed. A separate decision is needed before the app is public or paid. The run keeps the license classes of its inputs.

### PB13. Order of work.

Recommendation, in this order:
1. Engine 1.1.0 is tagged on commit 253b43e (release PR #504 is already merged). The Portfolio app and the Engine plan wait only for the tag and the published files.
2. In parallel: Portfolio PF.3 valuation (needs the 1.1.0 exchange-rate endpoint), and a new Engine unit BT.3 "Portfolio beta operation" planned and built in a thread of its own, shipping in Engine 1.2.0.
3. Portfolio unit PF.3a "Portfolio beta" (the Beta screen), minimum Engine 1.2.0.
4. The Portfolio plan changes PF26: portfolio beta moves from "not in version 1" to PF.3a. The Engine plan gets the BT.3 row.
Rejected as the fast path: showing the weighted average of the single-ticker betas from Engine 1.1.0 now. It is one step faster and gives a number that BT18 says can be wrong.

### PB14. Getting the real portfolio in.

Recommendation: PF.2, PF.2a and PF.2c already import the real Wealthsimple files. What beta still needs from the import is an Engine ticker on every holding that has one (Canadian listings end in `.TO`). The PF.3 preview asks for the missing tickers, and asks the Engine first whether two tickers are one instrument (Engine issue #497). The project owner says what, if anything, still stops the real import today. PF.2b (the new-user guide) is not needed for beta and stays Planned.
