"""The tool boundary every strategy is reached through.

A tool is a name (``ToolName``), a strict arguments model (``AnalysisToolArguments``) and a handler that runs one
strategy's analyzer and returns its native typed result. This package holds the dispatcher that runs a handler and
classifies its failure, the registration of the strategies' handlers on it, and the request and result shapes of one
call. Direct commands, the application layer and the Golden Suite all go through it.

The package once also held the loop that let a language model choose tools. The engine has no interaction with models
any more (a model reaches it only through its HTTP API), so that code was removed; it is kept at the tag
``model-loop-snapshot`` of the engine repository and in the Investment Analysis Assistant repository. The package name
no longer describes what it holds, and renaming it is a separate, later unit.
"""
