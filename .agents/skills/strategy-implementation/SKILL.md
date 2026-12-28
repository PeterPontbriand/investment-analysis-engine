---
name: strategy-implementation
description: Use when building an approved strategy from its spec in this repository. It guides the generator, the status command, the stubs, the reviewed sites and the checks.
---

# Strategy implementation

This skill ranks below `AGENTS.md`; when they differ, follow `AGENTS.md`.

Use this skill when a maintainer asks you to build a strategy whose decision list is approved and whose spec exists.
Do not use it to propose a strategy; use the strategy proposal skill. Do not start without the spec: the spec lists
the allowed files and the steps, and it wins over this skill for the unit.

## Read first

Read only what the step needs. This skill copies none of these rules.

- [`AGENTS.md`](../../../AGENTS.md) §3, §4, §7, §9 and §11: what is forbidden, the edit boundary, how to check, strategy
  independence and when to stop.
- [Strategy Development Guide](../../../docs/project/STRATEGY_DEVELOPMENT.md): the workflow in six steps, the
  [edit sites](../../../docs/project/STRATEGY_DEVELOPMENT.md#edit-sites-of-a-strategy) and the
  [definition of done](../../../docs/project/STRATEGY_DEVELOPMENT.md#definition-of-done).
- [Copy structure, not rules](../../../docs/project/STRATEGY_DEVELOPMENT.md#copy-structure-not-rules): which existing
  strategy to read end to end before you write.
- [Spec workflow](../../../docs/project/SPEC_WORKFLOW.md): your role, and the table of what to escalate.
- [`docs/user/FINANCE_MATH.md`](../../../docs/user/FINANCE_MATH.md): the formulas; the spec says which apply.

## The route

The guide numbers its own six steps, which differ from the numbers here. Each item names the guide step.

1. **Read the spec and the plan row it names.** Note the allowed files. A change outside them is an escalation.
2. **Run the generator.** Follow
   [step 1](../../../docs/project/STRATEGY_DEVELOPMENT.md#1-run-the-generator). It writes stubs and refuses to
   overwrite. Do not write code before it runs, unless the spec says so.
3. **Check the status command.** Follow
   [step 2](../../../docs/project/STRATEGY_DEVELOPMENT.md#2-check-the-status-command). Read each `missing` diagnostic;
   the generator leaves a stub in `selection.py` too, so fill it as the spec says.
4. **Fill the stubs** in the order of [step 3](../../../docs/project/STRATEGY_DEVELOPMENT.md#3-fill-the-stubs). Put a
   capability that another strategy could use in the shared layer, not in the strategy (`AGENTS.md` §9).
5. **Write the reviewed sites** of [step 4](../../../docs/project/STRATEGY_DEVELOPMENT.md#4-write-the-reviewed-sites),
   one by one, and check each with the status command.
6. **Regenerate** the schemas and generated lists
   ([step 5](../../../docs/project/STRATEGY_DEVELOPMENT.md#5-regenerate-the-schemas-and-the-generated-lists)). Read the
   diff of every stored output that changed.
7. **Check as `AGENTS.md` §7 says:** the tests for the code you changed after each step, and the fast check after each
   sub-slice. Before the review, meet the guide's
   [step 6](../../../docs/project/STRATEGY_DEVELOPMENT.md#6-run-the-complete-gate) and its
   [definition of done](../../../docs/project/STRATEGY_DEVELOPMENT.md#definition-of-done): the smoke-testing entry, the
   sample review and the shared-modules list for the report.
8. **Report** what the spec's Report section asks for, including every escalation and the table row that caused it.

## Do not

- Do not edit a file outside the spec's allowed files, and do not settle an ambiguity in code: stop and escalate.
- Do not add a dependency or edit `pyproject.toml` or `uv.lock`.
- Do not build a registry, a plugin loader, a factory or a second way to invoke a strategy.
- Do not leave an `unfilled_stub` call, a `print()` or a bare `except:` in a file you finish.
- Do not copy another strategy's settings, inputs or result as the template.
- Do not put a real Yahoo Finance value in a fixture or sample file.
- Do not add attribution to an AI tool anywhere in the repository.
- Do not open the pull request before the spec author's review is clean.
