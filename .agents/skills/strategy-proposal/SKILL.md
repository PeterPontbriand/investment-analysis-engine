---
name: strategy-proposal
description: Use when asked to propose a new analysis strategy for this repository. It guides the route from a proposal issue to a decision list. No code is written.
---

# Strategy proposal

This skill ranks below `AGENTS.md`; when they differ, follow `AGENTS.md`.

Use this skill when a user wants to propose a new analysis strategy, such as the Altman Z-Score, for this project. Do
not use it to build a strategy. The maintainer writes the spec first, and the code follows the spec.

## Read first

Read only what the task needs, and read each document where it lives. This skill copies none of their rules.

- [Contributing, "Contribute a strategy"](../../../CONTRIBUTING.md#contribute-a-strategy): the fixed route and its order.
- [Decision list template](../../../docs/project/DECISION_LIST_TEMPLATE.md): the shape of the list, with an example.
- [Strategy Development Guide, "Copy structure, not rules"](../../../docs/project/STRATEGY_DEVELOPMENT.md#copy-structure-not-rules):
  how to learn from an existing strategy without taking its rules.
- [Strategy Development Guide, "Data you may use"](../../../docs/project/STRATEGY_DEVELOPMENT.md#data-you-may-use):
  read this before you plan any fixture.
- [`AGENTS.md` §9](../../../AGENTS.md#9-heterogeneous-strategy-independence): strategies differ in what they compute,
  not in how they are invoked.
- [`AGENTS.md` §2, "Writing style"](../../../AGENTS.md#writing-style): the style of the list.
- [Master Plan, "Strategy growth"](../../../docs/project/MASTER_PLAN.md#strategy-growth): the plan rows a proposal follows.
- [`docs/user/FINANCE_MATH.md`](../../../docs/user/FINANCE_MATH.md): where the formulas of built strategies are defined.
- [Strategy specifications](../../../docs/project/milestones/v0.2/step-3.5/STEP_3_5_STRATEGY_SPECIFICATIONS.md) and
  [Slice inputs](../../../docs/project/milestones/v0.2/step-3.5/STEP_3_5_SLICE_INPUTS.md): where a planned strategy's
  formula and open items are written before it is built.

## The route

1. **Find the plan rows.** Name the strategy and the rows of the Master Plan that it follows. A strategy may already be
   a planned row, with decisions made. Then write a list for the open items only, and link the decisions already made.
   If no row fits, say so in the issue and ask the maintainer; do not invent a row.
2. **Open the issue.** Name the strategy and the plan rows, and link them. If you cannot open an issue, write its text
   for the user to post.
3. **Write the decision list** from the template. Give each open decision its options, one recommendation and the
   reason. Do not leave a decision open; decide, or ask the user. One short section for each open item is enough, and
   five pages in all is the target. In the header, use the issue number if there is one; else write "issue to be filed".
4. **Take the formula from its document.** Link the document that defines it. State no formula, threshold or constant in
   the list. Look in FINANCE_MATH.md for a built strategy, and in the strategy specifications for a planned one. If
   neither defines it, make that a decision with a recommendation.
5. **Plan the data.** Say which structured filing data the strategy reads. Never plan to read a figure from a free-form
   PDF. A fixture uses a clearly synthetic number, never a real Yahoo Finance value.
6. **Check the list.** Use one term for one concept, active voice, short statements. If the list is a Markdown file, run
   `python scripts/check_doc_links.py`; links are relative to the file's own folder.
7. **Post the list** as a comment on the issue, or as a Markdown file in a pull request that changes no code.
8. **Stop.** The project owner approves or amends each decision. Nothing else starts before then.

## Do not

- Do not write code, tests or fixtures. A code pull request is accepted only after the spec exists.
- Do not take another strategy's settings, inputs or result as the template. Each strategy owns its own.
- Do not add a dependency, a registry, a plugin loader or a new way to invoke a strategy.
- Do not add attribution to an AI tool, in the list or anywhere else in the repository.
- Do not claim a document says something that you did not read in it.
