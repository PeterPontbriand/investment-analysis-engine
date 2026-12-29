"""The invocation envelope of the portfolio strategies, the second family beside ``BaseAnalyzer``."""

from abc import ABC, abstractmethod
from typing import get_args, get_origin

from investment_analysis_engine.analysis.base_analyzer import AnalysisContext
from investment_analysis_engine.analysis.portfolio_input import PortfolioInput


class PortfolioAnalysisStopped(Exception):  # noqa: N818 - a signal, not a failure
    """A run was stopped before every holding was read; it has no result.

    Every portfolio strategy that reads its holdings one at a time raises it when its cancellation is set, so the code
    that runs a strategy as a job treats a stop alike for each of them.
    """


class BasePortfolioAnalyzer[ResultT, ConfigT](ABC):
    """Abstract base class of every portfolio-wide strategy.

    A portfolio strategy is invoked as ``run_analysis(portfolio, context, config)``. ``portfolio`` is a typed snapshot
    of the holdings, ``context`` is the same ``AnalysisContext`` the instrument strategies receive, and ``config`` is
    the strategy's one typed configuration. ``ResultT`` is the complete evidence type that callers consume.
    Dependencies (providers, rate sources, the holding runner, the clock) arrive at construction.
    """

    @abstractmethod
    def run_analysis(self, portfolio: PortfolioInput, context: AnalysisContext, config: ConfigT) -> ResultT:
        """Execute the strategy for the portfolio under the shared execution context.

        Args:
            portfolio: The snapshot of the holdings.
            context: Cross-cutting execution concerns for the run.
            config: The strategy's own typed configuration.
        """


def portfolio_analyzer_types(analyzer_class: type) -> tuple[type, type] | None:
    """Return the ``(ResultT, ConfigT)`` an analyzer class declares, or ``None`` when it declares none or not both."""
    for base in getattr(analyzer_class, "__orig_bases__", ()):
        if get_origin(base) is BasePortfolioAnalyzer:
            arguments = get_args(base)
            if len(arguments) == 2 and all(isinstance(argument, type) for argument in arguments):  # noqa: PLR2004
                return arguments[0], arguments[1]
    return None
