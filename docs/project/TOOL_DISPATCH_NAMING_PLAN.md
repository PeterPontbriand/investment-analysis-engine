# Tool dispatch naming and current ownership

## At a glance

- Rename the Engine's internal `orchestrator` package to `tool_dispatch`.
- Keep its analysis tool names and call contracts. Change no analysis behavior or HTTP API.
- Put cross-application direction in the [Investment Analysis Suite](https://github.com/PeterPontbriand/investment-analysis-suite). The Assistant owns model-based question work and planned multi-step work.

## Sequence and status

| # | Scope | Status | Completed |
| :--- | :--- | :--- | :--- |
| TDN.1 | [Rename the tool-dispatch package and update current guidance](#tdn1-rename-the-tool-dispatch-package-and-update-current-guidance) | In progress | |

## TDN.1: Rename the tool-dispatch package and update current guidance

- **Problem:** The active package name still refers to the retired model loop. Current architecture guidance also names a local-model handler that no longer exists.
- **Decision:** Use `tool_dispatch` as the package name. Keep accurate tool call names. Remove the old import path. State that the Assistant owns model work and the Suite repository owns cross-application direction.
- **Scope:** Rename the package and its test folder. Update active imports, generator paths and current architecture guidance. Keep historical milestone records and archive paths. Complete the Engine-side deployment-document move already requested by the project owner.
- **Branch:** `docs/tool-dispatch-naming`, from `main` at `3db1f114fb0a72dd7053958b78a7181923dfe116`.
- **Detail:** [Spec](specs/tool-dispatch-naming.md).

## Scope limits and acceptance

- Keep analysis calculations, commands, stored result shapes and HTTP API behavior unchanged.
- Keep the retired source snapshot and the Assistant's reference paths unchanged.
- Keep historical milestone text unchanged. Repair any path link that the package move breaks.
- Ensure active Python code and current strategy guidance use `tool_dispatch`.
- Ensure current architecture guidance names the Assistant as the owner of model-based question work and planned multi-step work.
- Ensure current Engine guidance identifies the Suite repository as the source for cross-application direction.
- Pass the package dependency, documentation-link and focused test checks listed in the spec.

## Background and origin

The Engine once used a model loop to choose analysis tools. The project retired that loop on 2026-12-06. The Suite records the cross-application ruling. The Assistant keeps the loop source as a study reference.

## Decision record

Approved by the project owner on 2026-12-10. The approved decisions are D1–D6 in the [decision list](TOOL_DISPATCH_NAMING_DECISION_LIST.md#decisions).