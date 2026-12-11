"""The tool boundary every strategy is reached through.

A tool is a name (``ToolName``), a strict arguments model (``AnalysisToolArguments``) and a handler that runs one
strategy's analyzer and returns its native typed result. This package holds the dispatcher that runs a handler and
classifies its failure, the registration of the strategies' handlers on it, and the request and result shapes of one
call. Direct commands, the application layer and the Golden Suite all go through it.

The Engine retired its model-selection loop on 2026-12-06. The Assistant owns the planned model-based question flow and
multi-step loop. The retired source remains at the ``model-loop-snapshot`` tag and in the Assistant repository for
study. The Suite repository owns cross-application direction.
"""
