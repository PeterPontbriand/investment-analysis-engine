# Strategy design decisions plan

The plan for showing, inside the suite applications, the decisions behind each strategy's calculation and their public
sources. It serves the [Strategy growth](../../MASTER_PLAN.md#strategy-growth) work.

## At a glance

- **What it is:** a "Design decisions" section in each strategy guide, linked from the end of the strategy's glossary
  entry. A competent user or reviewer can judge the design without reading code or repository documents.
- **What it is not:** a change to a stored shape or to the local HTTP API's shape. A calculation changes only where it
  departs from the strategy's originator and the project owner approves the change. No
  decision is attached to a result, and no decision carries a review status.
- **Rules it follows:** `AGENTS.md`, its interface text rules for the served text, and the decisions DD1 to DD13 in
  [Appendix A](#appendix-a-decisions-dd1-to-dd13). A strategy that carries an originator's name follows the
  originator's decisions ([Appendix B](#appendix-b-decisions-of-2027-01-01)).

## Sequence and status

| Order | Work | Status | Completed |
| :--- | :--- | :--- | :--- |
| 1 | [Plan record (DD.0)](#dd0-plan-record) | Complete | 2026-12-31 |
| 2 | [Graham Number pilot (DD.1)](#dd1-graham-number-pilot) | Complete | 2027-01-01 |
| 3 | [Every other strategy, and the checks (DD.2)](#dd2-every-other-strategy-and-the-checks) | In progress | |
| 4 | [Portfolio shows the section (DD.3)](#dd3-portfolio-shows-the-section) | Planned | |
| 5 | [Assistant shows the section (DD.4)](#dd4-assistant-shows-the-section) | Planned | |

## Work units

### DD.0 plan record

- **Problem:** the reasons behind a calculation are spread over guides and past plans, and few name a public source.
- **Decision:** DD1 to DD13, approved by the project owner on 2026-12-31.
- **Scope:** this plan and its entries in the Master Plan and the milestone index.
- **Branch:** `docs/strategy-design-decisions`.
- **Detail:** [Appendix A](#appendix-a-decisions-dd1-to-dd13).

### DD.1 Graham Number pilot

- **Problem:** the form of a section needs approval before it is repeated.
- **Decision:** DD13. Write the Graham Number section, the shared decisions that it uses, and the glossary link. The
  project owner reads them in the Desktop application.
- **Scope:** `docs/user/strategies/GRAHAM_NUMBER.md`, `docs/user/FINANCE_MATH.md`, `docs/user/GLOSSARY.md` and the
  generated help bundle. The Graham Number's book value per share now subtracts goodwill and other intangible assets:
  the shared SEC reading, the derivation, the method version and the tests.
- **Branch:** `docs/dd-1-graham-number-decisions`.
- **Detail:** DD1 to DD8 and DD10 in [Appendix A](#appendix-a-decisions-dd1-to-dd13), and
  [Appendix B](#appendix-b-decisions-of-2027-01-01). ⚠ no slice plan yet.

### DD.2 every other strategy, and the checks

- **Problem:** the other strategies have no section, and nothing keeps a section present.
- **Decision:** DD9 and DD13. Check each calculation against its originator's rules first. A difference goes to the
  project owner. Write the other sections, portfolio beta included. Add the rule and the
  check. The generator writes no guide, so the status command reports a missing section instead.
- **Scope:** the other strategy guides, the shared decisions, the glossary, the help bundle, the guide check
  of the status command, and the rule in the [Strategy Development Guide](../../STRATEGY_DEVELOPMENT.md). Three
  strategies change: the RSI of Momentum and its choice of method, the classic Z of Altman, and the default earnings
  of Graham Growth.
- **Branch:** `docs/dd-2-strategy-decisions`.
- **Detail:** DD1 to DD10 in [Appendix A](#appendix-a-decisions-dd1-to-dd13), and OR1 to OR6 in
  [Appendix C](#appendix-c-decisions-or1-to-or6). ⚠ no slice plan yet.

### DD.3 Portfolio shows the section

- **Problem:** Investment Analysis Portfolio shows the portfolio beta measure's definition, and it shows a link to a
  guide as plain text.
- **Decision:** DD11. The definition gets the same link, and the side pane opens the section.
- **Scope:** one unit in the Portfolio repository, after DD.2 ships in an Engine release.
- **Branch:** named by the Portfolio plan.
- **Detail:** DD11 in [Appendix A](#appendix-a-decisions-dd1-to-dd13). ⚠ no slice plan yet.

### DD.4 Assistant shows the section

- **Problem:** the Assistant explains results, and a model can restate a calculation rule wrongly.
- **Decision:** DD12.
- **Scope:** an entry in the Assistant's plan now. The build comes with the Assistant's explanation work.
- **Branch:** named by the Assistant plan.
- **Detail:** DD12 in [Appendix A](#appendix-a-decisions-dd1-to-dd13). ⚠ no slice plan yet.

## Scope limits

- No application collects reviewers' comments. A reviewer files a GitHub issue that names the strategy and the
  decision's title.
- The Desktop application needs no code change. It follows the link as it follows other guide links. It gets the text
  with a new Engine release.
- Investment Analysis Suite Manager shows no strategy definitions, so it does not change.
- No section states a formula differently from [Financial Math](../../../user/FINANCE_MATH.md). A section gives the
  choice and the reason, and links the formula.

## Acceptance criteria

- Every strategy and portfolio strategy has a "Design decisions" section, and its glossary entry ends with the link
  "How this strategy was designed".
- Each decision has a plain title that states the choice, the reason, the main alternative rejected and the source.
- Each cited source was opened and read.
- A test fails when a section or a link is missing, or when a decision has no source line.

## Background

Models do no calculations in this project. The project owner asked how a user or reviewer can judge the calculation
rules without having to trust the project owner or a language model. Public sources and plain reasons, shown beside each
definition, let a competent reader check them.

## Appendix A. Decisions DD1 to DD13

Approved by the project owner on 2026-12-31, all as recommended.

| # | Decision | Ruling | Why |
| :--- | :--- | :--- | :--- |
| DD1 | What counts as a design decision? | Every choice that can change a number or an outcome: formula, constant, input, period, date rule, applicability, missing data. Software design is left out. | These are what a financial reviewer can judge. |
| DD2 | Where do one strategy's decisions live: in its guide, in a new guide of their own, or in the glossary entry? | A "Design decisions" section at the end of its strategy guide. | No new documents clutter the Help list, and the glossary stays short. |
| DD3 | Where do decisions that several strategies share live? | Once, in a "Shared design decisions" section of Financial Math. Each strategy section links to the ones it uses. | A decision written twice will drift. |
| DD4 | What does the user activate: a link in the text, or a new button in each application? | A last line in each strategy's glossary entry: "How this strategy was designed". | The Desktop application needs no code change, only an Engine release. |
| DD5 | What does each decision show? | A plain title that states the choice, then the reason, the main alternative rejected, and the source. No identifiers. | Codes are noise to users. A reviewer can quote the title or link to it. |
| DD6 | How are sources cited? | Cite only a source that was opened and read. Give the exact page or section, and a free public copy where one legally exists. If the original work could not be read, say which source was read instead. | A model can cite from memory and be wrong. |
| DD7 | What if no public source exists? | Say "No published source. This is a project choice." and give the reason. Never stretch a loosely related source. | Many rules are the project's own. This is not a review-status mark. |
| DD8 | What if a source disagrees with the Engine? | File an issue, state the difference in the section, and change the calculation only with the project owner's approval. | The text must describe what the Engine really does. |
| DD9 | How do the sections stay true? | A rule that a calculation change updates its section, plus a test that every strategy has one, is linked to it, and gives a source line for every decision. The new-strategy generator adds the empty section. | A missing section fails the build. A stale statement still needs review. |
| DD10 | What about older saved results? | A dated line in the section when a decision changes, naming the Engine version. Nothing is added to results. | It explains a difference between an old and a new number. |
| DD11 | What does Portfolio do? | Its portfolio beta definition gets the same link, and its side pane opens the section. This is one small Portfolio unit. | Portfolio users then get it without the Desktop application. |
| DD12 | How does the Assistant explain a result's design? | It finds the section by the result's strategy, shows the text as written with a link, and keeps any comment of its own separate. This goes into the Assistant plan now, and is built later. | The model does not restate calculation rules in its own words. |
| DD13 | All strategies at once, or one first? | Graham Number first. The project owner reads it in the Desktop application. Then the rest, portfolio beta included. | The form is approved before it is repeated. |

An example of one decision, for a rule with no published source:

> **An exchange rate more than 7 calendar days old is not used.** The price comparison then gives no result and says
> why. *Why:* the longest normal gap between published rates is about 4 days. *Rejected:* use the latest rate of any
> age. *Source:* no published source. This is a project choice.

## Appendix B. Decisions of 2027-01-01

Made by the project owner while reading the Graham Number pilot.

- A strategy that carries the name of its originator follows the originator's decisions. The project does not override
  them, because the applications are an educational tool.
- The Graham Number subtracts goodwill and other intangible assets from book value, as Graham defined it. The change is
  part of DD.1 and does not wait for an issue (this replaces DD8's order of work for this case).
- The Graham Number also subtracts unpaid cumulative preferred dividends, as Graham's page on book value says
  (*The Interpretation of Financial Statements*, chapter 20, page 41).
- A source line names the page that was read and what it is. It does not say that a book was not read (this replaces
  the last part of DD6).

## Appendix C. Decisions OR1 to OR6

Approved by the project owner on 2027-01-01. They settle where a strategy differs from its originator, or where the
originator left a choice open.

| # | Decision | Ruling | Why |
| :--- | :--- | :--- | :--- |
| OR1 | Which averages does the RSI of Momentum use? | Wilder's smoothed averages by default. The user can choose Cutler's simple averages instead. A watchlist entry saved before the choice existed uses Wilder's. A saved result keeps its number and says that it used Cutler's. | Wilder created the RSI. Every release up to 1.5.0 used Cutler's variant. |
| OR2 | Does the classic Altman Z-Score count preferred shares in X4? | Yes, at the amount in the filing. When the filing gives no usable amount, the score is still calculated, with a warning that it can be slightly too low. | Altman's market value of equity includes preferred shares. |
| OR3 | How does the Piotroski dilution test decide that a company issued shares? | Keep: it compares the number of shares with a year before. | Filings do not reliably separate a share sale from shares that employees receive. |
| OR4 | Does a company with no long-term debt pass the Piotroski test of leverage? | Keep: it passes. | The test looks for a company that depends more on debt than before. |
| OR5 | Which figure is the earnings before interest and taxes of Altman? | Keep operating income. | Companies report operating income directly. |
| OR6 | Which earnings does Graham Growth use by default? | The latest fiscal year. The three-year average stays as a choice. | Graham's formula uses current normal earnings, and his own examples use one year (*The Intelligent Investor*, 2006 revised edition, page 295). |
