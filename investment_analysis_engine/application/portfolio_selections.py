"""Building a portfolio strategy's selection from its model's fields.

It is the portfolio counterpart of ``build_selection``: it fills the fields the strategy's settings supply, converts
the ``as_of`` boundary and lets the strategy's selection model validate the rest. The command line and the API both
call it, so a rule about a field's value is enforced once, by the model, under the model's field names.
"""

from collections.abc import Mapping
from datetime import date

from pydantic import ValidationError

from investment_analysis_engine.analysis.selection_base import SelectionRuleError
from investment_analysis_engine.application.context import ApplicationContext
from investment_analysis_engine.application.parameters import ActionParameterError
from investment_analysis_engine.application.selections import FIXED_SELECTION_FIELDS, as_of_boundary, parse_as_of_text
from investment_analysis_engine.config.component_settings import load_component_settings
from investment_analysis_engine.core.strategy_errors import find
from investment_analysis_engine.strategies.portfolio_beta.selection import PortfolioBetaSelection
from investment_analysis_engine.strategy_wiring import PORTFOLIO_STRATEGIES, PortfolioStrategyDescriptor

_BY_METHOD_ID = {descriptor.method_id: descriptor for descriptor in PORTFOLIO_STRATEGIES}
_PYDANTIC_MESSAGE = "pydantic_message"


def portfolio_descriptor(method_id: str) -> PortfolioStrategyDescriptor:
    """Return the portfolio strategy declared for ``method_id``.

    Raises:
        ActionParameterError: If ``method_id`` is not a declared portfolio method (parameter ``method_id``).
    """
    descriptor = find(_BY_METHOD_ID, method_id)
    if descriptor is None:
        raise ActionParameterError(
            "{method_id} is not a declared portfolio method.",
            parameters=("method_id",),
            rule="selection.undeclared_portfolio_method",
        )
    return descriptor


def _error_of(entry: Mapping[str, object]) -> ActionParameterError:
    """Return one validation error of a selection model as the action's parameter error."""
    context = entry.get("ctx")
    cause = context.get("error") if isinstance(context, dict) else None
    if isinstance(cause, SelectionRuleError):
        return ActionParameterError(cause.template, parameters=cause.fields, rule=cause.rule, arguments=cause.arguments)
    location = entry["loc"]
    assert isinstance(location, tuple)
    field = ".".join(str(part) for part in location) or "selection"
    message = str(entry["msg"]).removeprefix("Value error, ")
    if entry["type"] == "missing":
        return ActionParameterError(f"{{{field}}} is required.", parameters=(field,), rule="pydantic.missing")
    return ActionParameterError(
        f"Invalid {{{field}}}: {{{_PYDANTIC_MESSAGE}}}",
        parameters=(field,),
        rule=f"pydantic.{entry['type']}",
        arguments={_PYDANTIC_MESSAGE: message},
    )


def build_portfolio_selection(
    context: ApplicationContext, method_id: str, fields: Mapping[str, object]
) -> PortfolioBetaSelection:
    """Build one validated selection for the portfolio strategy ``method_id`` from its model's fields.

    Each field the strategy names in ``selection_settings_fields`` that ``fields`` omits is filled from the strategy's
    settings, loaded through ``context``. ``as_of`` is a date (the end of that day in UTC), a timestamp with a timezone
    offset, or text that is one of those.

    Raises:
        ActionParameterError: If ``method_id`` is not declared, or a field is unknown or breaks a rule; the parameters
            are model field names.
    """
    descriptor = portfolio_descriptor(method_id)
    errors = [
        ActionParameterError(
            f"Invalid {{{fixed}}}: {{{_PYDANTIC_MESSAGE}}}",
            parameters=(fixed,),
            rule="pydantic.extra_forbidden",
            arguments={_PYDANTIC_MESSAGE: "Extra inputs are not permitted"},
        )
        for fixed in FIXED_SELECTION_FIELDS
        if fixed in fields
    ]
    values = {name: value for name, value in fields.items() if name not in FIXED_SELECTION_FIELDS}
    boundary = values.get("as_of")
    if boundary is not None:
        try:
            parsed = parse_as_of_text(boundary) if isinstance(boundary, str) else boundary
            if isinstance(parsed, date):
                values["as_of"] = as_of_boundary(parsed)
            else:
                raise ActionParameterError(
                    "{as_of} must be a date, a timestamp or text.", parameters=("as_of",), rule="selection.as_of_type"
                )
        except ActionParameterError as error:
            errors.append(error)
            del values["as_of"]
    configured = load_component_settings(descriptor.alias, descriptor.settings_type, context.settings.config_dir)
    for name in descriptor.selection_settings_fields:
        values.setdefault(name, getattr(configured, name))
    selection: PortfolioBetaSelection | None = None
    try:
        selection = PortfolioBetaSelection.model_validate(values)
    except ValidationError as error:
        errors.extend(_error_of(entry) for entry in error.errors(include_input=False, include_url=False))
    if errors or selection is None:
        raise ActionParameterError.several(errors)
    return selection
