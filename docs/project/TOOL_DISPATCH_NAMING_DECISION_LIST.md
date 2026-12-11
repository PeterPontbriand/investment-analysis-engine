# Tool dispatch naming: align the package with its current role (decision list)

Status: **Approved by the project owner on 2026-12-10.** Checked against `main` at `3db1f114fb0a72dd7053958b78a7181923dfe116`. Tracking issue: none assigned.

## What is true today

- The active `investment_analysis_engine/orchestrator/` package holds tool registration, dispatch, argument models, runtime types, and request/result shapes ([package docstring](https://github.com/PeterPontbriand/investment-analysis-engine/blob/3db1f114fb0a72dd7053958b78a7181923dfe116/investment_analysis_engine/orchestrator/__init__.py)).
- The package docstring says its name no longer describes its contents. It says a rename is a separate unit.
- The model loop is absent from the active package. The retired code remains at the [`model-loop-snapshot` tag](https://github.com/PeterPontbriand/investment-analysis-engine/tree/model-loop-snapshot) and in the [Assistant reference copy](https://github.com/PeterPontbriand/investment-analysis-assistant/tree/main/reference/ian-loop).
- Applications reach the Engine through its versioned local HTTP API. They do not import its Python packages ([suite rules](https://github.com/PeterPontbriand/investment-analysis-suite/blob/main/docs/DIRECTION.md)).
- The Architecture Guide still describes a local-model tool handler receiving strategy settings ([Strategy settings](ARCHITECTURE.md#strategy-settings)). No such handler remains active.

## Decisions

| # | Decision | Recommendation | Why |
| :--- | :--- | :--- | :--- |
| TD1 | What should replace the `orchestrator` package name: keep it, use `tool_dispatch`, or use another name? | Rename the package to `tool_dispatch`. | The package dispatches named analysis calls and does not choose or plan work. |
| TD2 | Should the package rename also replace `AsyncToolDispatcher`, `ToolName`, `AnalysisToolArguments`, `ToolCallRequest`, `ToolCallResult`, `ToolRuntime`, and `register_analysis_tools` with operation or invocation terms? | Keep these tool-dispatch names. | They describe the asynchronous dispatcher and the request, handler, and runtime contracts that active callers use. |
| TD3 | Should the old `investment_analysis_engine.orchestrator` path remain as a compatibility alias? | Remove the old path without an alias. | The Engine supports cross-application access through its versioned HTTP API, not Python imports. |
| TD4 | How should current documentation describe the renamed package and settings flow? | Update active architecture text and the module-boundary table to use `tool_dispatch`. Replace the local-model handler description with the current settings flow through the composition roots. | The current guide must describe active behavior and use the package's approved name. |
| TD5 | What should historical references to the retired loop say after the rename? | Keep the snapshot tag and Assistant archive paths unchanged. State that the Assistant owns the planned loop function and keeps the retired code for study. | Historical records must keep pointing to the archived files that they describe. |
| TD6 | Which repository owns cross-application direction? | Use the Investment Analysis Suite repository as the authoritative source. | One suite-level record keeps application boundaries and shared plans consistent. |
## Not decided here

- The implementation inventory, import changes, generator updates, documentation changes, and checks are defined in the approved spec.
- This unit changes no strategy behavior, CLI command, HTTP API route, request shape, or result shape.
- This unit does not restore model interaction in the Engine or change the Assistant's archive.
- General uses of "orchestration" that mean composition or coordination outside this package stay in place unless the implementation inventory finds a misleading reference.
