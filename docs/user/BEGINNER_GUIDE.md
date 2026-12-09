# A Beginner's Guide to Investment Analysis

You do not need a background in finance to start exploring this application. This guide introduces the basic ideas behind the numbers it works with, shows how those numbers become an analysis, and points to deeper explanations. It is an orientation, not an investing course.

## Words you'll meet first

A few everyday investing words appear throughout this guide and the rest of the documentation:

- **Share (stock):** a small unit of ownership in a company. Owning shares means owning a slice of the company; “stock” usually means shares in general.
- **Stock exchange:** a regulated marketplace where shares of publicly traded companies are bought and sold, such as the New York Stock Exchange.
- **Ticker symbol:** the short code that identifies a company's shares on an exchange, such as KO for Coca-Cola. You give this application a [ticker](GLOSSARY.md#ticker) to say which company to analyze.
- **Market price and quote:** the market price is what shares have recently been bought and sold for. A [quote](GLOSSARY.md#current-quote) is the price a data service reports at a given moment; it changes throughout the trading day.
- **Valuation:** estimating what a share might be worth by a stated method, usually to compare that estimate with the market price. Different methods give different answers, and no [valuation](GLOSSARY.md#valuation) is a prediction or a recommendation.
- **Financial report (filing):** a document a company publishes about its finances. In the United States, companies file these reports with the [SEC](GLOSSARY.md#sec).
- **Fiscal year:** a company's twelve-month accounting year, which need not match the calendar year. See [fiscal year](GLOSSARY.md#fiscal-year).
- **Data source:** a service this application gets information from. It uses Yahoo Finance for share prices and the SEC's [EDGAR](GLOSSARY.md#edgar) system for company reports.

For more everyday investing terms, the SEC's investor-education site has a plain-language [glossary](https://www.investor.gov/introduction-investing/investing-basics/glossary).

## Investment analysis, in everyday terms

Investment analysis means examining information about a business and the market for its shares to understand what the information may suggest. Someone might look at a company's reported earnings, the cash it generates, how those figures have changed, or how a share price compares with a particular measure.

“Quantitative investment research” means using numbers and explicit calculation rules as part of that research. Here, **quantitative** does not necessarily mean advanced mathematics: an average or a comparison can also be quantitative. The important point is that the calculation is defined and repeatable. This application performs financial arithmetic; an artificial intelligence (AI) model is not treated as a calculator or source of financial facts.

Numbers can help organize evidence and raise questions. Their meaning depends on definitions, dates, and business context, and a result is not by itself a recommendation.

Publicly traded companies periodically publish financial reports and other information about their business for investors and regulators. This information can include revenue (money from sales), expenses (business costs), assets (what the company owns), liabilities (what it owes), cash flows (money coming in and going out), earnings (profit), and share information.

In the United States, companies file reports with the [Securities and Exchange Commission (SEC)](GLOSSARY.md#sec). The SEC's [EDGAR](GLOSSARY.md#edgar) system provides public access to filings and related data.

These reports are the original source of the company's figures. This application selects and prepares relevant values as financial facts for a requested analysis; deterministic calculations then produce metrics from those inputs.

A reporting period tells you what span of time a figure describes. A filing or availability date tells you when the information became public. Both dates matter when analyzing the past, as explained below.

## Facts, metrics, methods, and strategies

These four terms describe different layers:

- A **financial fact** is a reported or observed input, such as earnings for a reporting period, a share count, or a historical market price.
- A **metric** is a measurement calculated from facts, such as free cash flow per share or a growth rate. Some measures, including [earnings per share (EPS)](GLOSSARY.md#eps), may also be reported directly by a company and used as an input. The important distinction is whether a value is reported evidence or a result calculated from other inputs in the particular analysis.
- An **analysis method** applies a defined calculation to selected inputs to address a particular question.
- An **analysis strategy** organizes one or more methods around an analytical question and presents the result, including relevant evidence and limits.

Here is a deliberately simplified example using the [Graham Number](GLOSSARY.md#graham-number) method. EPS is profit attributable to common shareholders for each share. [Book value per share (BVPS)](GLOSSARY.md#bvps) is the company's reported assets minus its liabilities, attributed to common shareholders and expressed per share; it is not the market price. A [fiscal year](GLOSSARY.md#fiscal-year) is a company's annual accounting period.

```text
Reported annual diluted earnings per share, plus accounting and share information that meets the method's requirements (such as the right periods and share counts)
                              ↓
 Three-year average earnings per share and derived book value per share
                              ↓
       Graham Number calculation (analysis method)
                              ↓
          Graham Analysis Strategy (strategy)
                              ↓
 A screening ceiling, with its inputs, sources, dates, and limitations
```

In the standard Graham Number path, this application uses reported diluted EPS from three completed fiscal years to form an average. "Diluted" means the share calculation also allows for certain shares that could be created, for example through employee options.

This application derives BVPS from year-end accounting facts that meet the method's data rules. These include common shareholders' equity (the accounting value left for common owners after liabilities and other claims) and shares outstanding.

The method combines the average EPS and BVPS to produce a [maximum indicated price](GLOSSARY.md#maximum-indicated-price), or screening ceiling (a price limit indicated by this formula). If this application has a current share price for the same kind of share and currency as the financial figures, the result can show how they compare.

This is one limited screen, not a complete judgment of what a company is worth or whether its shares are suitable for someone. See the [Graham Number strategy guide](strategies/GRAHAM_NUMBER.md) and [Financial Math & Data Conventions](FINANCE_MATH.md#graham-number-strategy) for the exact inputs, formula, and data rules.

The arrows show the relationship between these ideas; they are not a literal map of every software operation. The diagram is conceptual, not a substitute for the actual formula.

## What kinds of information are involved?

Different analyses use different kinds of information. A term may be useful background even when it is not an input to a particular strategy.

### Company facts and per-share measures

Companies report financial information for defined periods. **Earnings** describe profit under an accounting basis. **EPS** is earnings per share. Basic and diluted EPS use different share assumptions. **Shares outstanding** is a share count at one point in time. Weighted-average shares are averages across a reporting period. These distinctions matter because a per-share figure depends on which earnings and share basis are used. See [EPS](GLOSSARY.md#eps), [diluted EPS](GLOSSARY.md#basic-and-diluted-eps), and [shares outstanding](GLOSSARY.md#shares-outstanding).

**[Free cash flow (FCF)](GLOSSARY.md#free-cash-flow)** is an analytical measure of cash generated after spending on long-lived assets such as buildings or equipment (capital expenditures). Different sources may define it differently. In the Free Cash Flow & Earnings Growth strategy, this application calculates annual FCF as cash generated by normal business operations minus capital expenditures, then also calculates FCF per diluted share. See the [strategy guide](strategies/FCF_GROWTH.md) for the calculation and its limits.

### Change over time

A **growth rate** describes how a value changes across a period. **[CAGR (compound annual growth rate)](GLOSSARY.md#cagr)** is the constant annual rate that connects a beginning value to an ending value over a stated number of years. It summarizes the endpoints. It does not mean that the value changed at that steady rate each year. A historical CAGR describes the past and does not predict the future.

### Prices, yields, and valuation measures

A **historical price** is one observed share price in a series of prices over time. The current market price is a separate kind of input: it is a quote, and the time this application retrieves it does not necessarily establish when the underlying trade occurred.

A **[yield](GLOSSARY.md#yield)** expresses an amount of income relative to an investment's price or value, usually as a percentage. In the [Graham Growth Value](strategies/GRAHAM_GROWTH.md#graham-growth-value) method, you supply an expected growth estimate and the yield on AAA-rated (highest credit category) corporate bonds. This application does not currently provide a live series of that yield. See the glossary's [AAA definition](GLOSSARY.md#aaa-rating).

**Market capitalization** is the market value of a company's shares, generally calculated from share price and shares outstanding. It is different from accounting book value. **Valuation measures** compare a price or market value with a financial measure. For example, the [price-to-earnings ratio (P/E)](GLOSSARY.md#pe-ratio) compares price per share with EPS; the [price-to-book ratio (P/B)](GLOSSARY.md#pb-ratio) compares price per share with BVPS. A ratio can help frame a comparison, but it does not establish what a business should be worth. In the current FCF strategy, market capitalization may support an optional, informational [FCF yield](GLOSSARY.md#fcf-yield); it does not determine the growth classification.

Relevant inputs can also include economic or market data. For example, the Graham Growth Value calculation refers to a corporate-bond yield. Not every strategy needs every type of information.

## Why examine these measurements—and what are their limits?

An investor may examine earnings and EPS to understand reported profitability per share. An investor may examine cash flow to consider the cash that a company generates after investment in long-lived assets. An investor may examine growth to summarize how a measure changed across years. Price comparisons and valuation measures put a share price alongside selected financial information. Historical prices can be used to describe price trends and changes in those trends.

These measurements answer limited questions. Earnings depend on accounting definitions and reporting periods. FCF is not defined identically by every source or analyst. Growth depends on the chosen start and end values, the length of the period, and whether the values are comparable. Per-share measurements depend on share basis and share-count changes. Price-based comparisons also depend on quote timing and compatible units or currency. Business circumstances can make the same measurement more or less informative in different cases.

Treat a metric as evidence to inspect, not as a verdict. A historical growth rate is not a forecast; a valuation formula is not a complete valuation; and no one metric determines whether a security is good or bad for an investor.

## How the project applies this model today

A few of this application's strategies, offered only as examples, show how different analytical questions can be:

- The **Graham Number** method combines earnings and book value per share to produce a screening ceiling. Positive EPS and BVPS are required. A current-price comparison is optional and depends on compatible evidence.
- **Graham Growth Value** is a separate calculation that depends on estimates about future growth. Under the current implementation, the user supplies an expected growth estimate and a current AAA corporate-bond yield; the method is not the Graham Number.
- **Momentum** examines recent share-price behavior using simple moving averages (averages over selected numbers of past prices) and whether their relationship changes, called a crossover. It also reports [RSI (Relative Strength Index)](GLOSSARY.md#rsi), a momentum indicator—a score that compares recent price gains with losses. The strategy describes price behavior; it does not assess business quality or estimate [intrinsic value](GLOSSARY.md#intrinsic-value), meaning what an investment may be economically worth.

These examples have different purposes and inputs. They are illustrations, not a complete list: the set of strategies can evolve as this application grows, and a future strategy need not use the same measures. Each strategy's own guide describes its inputs, sources and limits.

## Where values come from, and why dates matter

Financial facts and market observations come from sources with different roles. For some annual company facts, this application uses [SEC filings](GLOSSARY.md#sec) available through [EDGAR](GLOSSARY.md#edgar) that meet its data rules.

This application uses a software component called `yfinance` to access Yahoo Finance historical prices and certain current share prices. `yfinance` is a third-party open-source library; it is not affiliated with, endorsed by, or vetted by Yahoo.

The default price source is Yahoo Finance. Its terms allow personal use only. Use it for your own analysis. If you need to share or sell results, use a price source whose license allows it. Company facts from the SEC are free to use and share. The SEC asks you to cite it as the source. The Bank of Canada exchange rates are free to use and share. Name the Bank of Canada as the source and say if you changed a rate.

Some analyses also accept user-provided overrides—values supplied for a particular run rather than confirmed by a data service. Each strategy guide describes its specific sources.

A **fiscal period** is the period a reported figure describes. The date that period ended is not necessarily when investors could first know the figure: a company may file its report weeks or months later. For a historical analysis, using a fact before its public release would use information that arrived later, an error called [look-ahead bias](GLOSSARY.md#look-ahead-bias). The [`as_of`](GLOSSARY.md#as-of-date) date is a cutoff: where the source supports it, the analysis only uses information available by that date. A current-only quote does not become a historical quote just because an analysis has an earlier `as_of` date. See [filing and publication dates](GLOSSARY.md#availability-date) for more detail.

**[Provenance](GLOSSARY.md#provenance)** means the record of where a value came from and how it was changed or calculated. Source details, reporting periods, availability dates, and when data were retrieved help someone inspect or reconstruct what an analysis used. They do not prove that a source is complete or correct, that a measure suits every purpose, or that the result predicts future performance.

## What the project does not establish

This application does not provide personalized investment advice, guarantee source-data quality or future performance, or turn one formula or metric into a complete valuation or investment decision. Its results have to be understood in context, and decisions require judgment beyond the calculation. Read the [limitations and disclaimer](https://github.com/PeterPontbriand/investment-analysis-engine/blob/main/README.md#limitations--disclaimer) and the limitations in the relevant strategy guide.

## Where to go next

### First steps after this guide
<!-- help:exclude -->

Want to try the software? If you are new to Git or Python, follow the [Installation & Configuration Guide](INSTALLATION.md). If you are already comfortable with Python development, use the shorter [Quick Start](QUICKSTART.md).

After installation, run this from the project folder to try the same KO Graham Number example shown in the [root README](../../README.md#see-what-it-does-first):

```bash
ian graham-number KO
```

The README's sample result is illustrative; live prices and newly published filings change over time.

### Further reading

- [Financial Math & Data Conventions](FINANCE_MATH.md) — authoritative formulas and calculation semantics.
- [Investor.gov glossary](https://www.investor.gov/introduction-investing/investing-basics/glossary) — the SEC's plain-language definitions of everyday investing terms.
