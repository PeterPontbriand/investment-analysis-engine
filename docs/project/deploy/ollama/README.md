# Ollama Deployment Artifacts

This directory holds one historical Ollama Modelfile. The engine has no application model: it does not interact with language models, and the Modelfile that once configured one was removed on 2026-12-06 (it is kept at the tag [`model-loop-snapshot`](https://github.com/PeterPontbriand/investment-analysis-engine/tree/model-loop-snapshot)).

## Historical Step 2.5 Cline implementation model

`Modelfile.cline-step-2.5` preserves the local model configuration tested while implementing the Step 2.5 Golden Suite. The installed `qwen3-coder:30b` tag resolved to the intended 30.5B-total/3.3B-active `Q4_K_M` model with tool support, but the implementation experiment was subsequently rejected after repeated incomplete artifacts and false verification reports. This file is historical evidence, not an active model recommendation.

Create the dedicated alias from the repository root with:

```powershell
ollama create financial-data-agents-step-2-5 -f docs/project/deploy/ollama/Modelfile.cline-step-2.5
```

Section 19 and the audit record in the [Step 2.5 Golden Suite Slice Plan](../../milestones/v0.2/step-2.5/STEP_2_5_GOLDEN_SUITE_SLICE_PLAN.md) explain the historical configuration and failure. Do not use that retired workflow to begin new implementation work.

Choose and verify the implementation model for the current task.
