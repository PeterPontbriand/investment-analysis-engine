# Decision List Template

The shape of a decision list in the [spec workflow](SPEC_WORKFLOW.md). A decision list is the first document of every
unit of work. An outside contributor who proposes a strategy writes this document and nothing else
([Contributing](../../CONTRIBUTING.md#contribute-a-strategy)).

## How to use it

- Write one decision for each open item that the unit's inputs leave open. For a strategy slice, the open items are
  listed in the slice's section of the [Step 3.5 slice inputs](milestones/v0.2/step-3.5/STEP_3_5_SLICE_INPUTS.md) and in
  the [strategy specifications](milestones/v0.2/step-3.5/STEP_3_5_STRATEGY_SPECIFICATIONS.md).
- Give each decision its options, one recommendation and the reason for it. Do not leave a decision open: "open items"
  are not an acceptable outcome of a decision list ([`AGENTS.md` §4](../../AGENTS.md#4-scope-preservation)).
- Keep the list short. The target is five pages or fewer, and ten pages is the most the maintainer asks for. The list
  covers decisions, not edge cases. The spec that the maintainer writes after approval holds the edge cases, the tests
  and the steps.
- Do not write code, tests or fixtures before the maintainer approves the list and writes the spec.
- Follow the writing style rules in [`AGENTS.md` §2](../../AGENTS.md#writing-style): short statements, the active
  voice, one term for one concept.
- The project owner approves or amends each decision. Approval is recorded in the plan that owns the unit, with the
  decision identifiers you chose.

## Skeleton

````markdown
# <Unit>: <title> (decision list)

Status: **DRAFT for the project owner's approval.** Checked against `main` at <commit>. Tracking issue: #<number>.

## What is true today

Three to six bullets. State the facts that the decisions depend on, each with a link to the document or the code that
shows it. State what is already built and complete, so that nobody plans it again.

## Decisions

| # | Decision | Recommendation | Why |
| :--- | :--- | :--- | :--- |
| D1 | The question, in one sentence, with the options. | The option you recommend, in one or two sentences. | The reason, in one sentence. |

## Not decided here

What this unit leaves out, and where it is decided instead.
````

## Example

The example below is a short extract of an approved decision list: the list for currency conversion of price
comparisons. It shows the depth that the maintainer asks for. Each row names its options, recommends one and gives the
reason. The extract is an example of form. Its content does not bind any other list.

````markdown
# CAN.2: currency conversion for price comparisons (decision list)

Status: **DRAFT for the project owner's approval.** Checked against `main` of 2026-12-06. Tracking issue: #367.

## What is true today

- The price comparison returns the reason `currency_mismatch` when the currency of the statements differs from the
  currency of the quote.
- The Bank of Canada publishes the series `FXUSDCAD` (Canadian dollars for one US dollar) once for each business day.
  The rate is published after 16:30 Eastern, so a day's rate is known from the next calendar day.

## Decisions

| # | Decision | Recommendation | Why |
| :--- | :--- | :--- | :--- |
| CX1 | Scope: which currency pairs? | Only Canadian and US dollars. Every other pair stays unavailable with today's reason. | One pair needs one series, and the plan scopes this unit to it. |
| CX3 | What is converted: the quote or the statement values? | Convert the quote into the currency of the statements. The comparison percentage does not change with the side, so no formula changes. | Keeps the reference values in the currency of the filing. |
| CX4 | Which day's rate does a quote use? | The latest rate dated before the quote's day. A run at a past day never sees a later rate. | This keeps the point-in-time invariant. The next-day rule is the only publication evidence the Bank gives. |
| CX5 | What if the newest usable rate is old? | If it is more than 7 calendar days old, convert nothing and report the reason `exchange_rate_unavailable`. | The longest normal gap is about 4 days. Seven days leaves margin and never uses an old rate silently. |

## Not decided here

- Showing the rate in the desktop application is a separate unit.
- Other currencies need a second reader and more evidence, so they stay unavailable.
````

Four things make the extract useful. Each decision is one row. Each row has more than one option, or a yes-or-no
question, and one recommendation. The reason is one sentence. The "Not decided here" section stops the list from
growing.
