"""The Altman Z-Score calculation: the classic Z for manufacturers and Z'' for other non-financial issuers.

This module is the pure calculation. The strategy's analyzer assembles the inputs and calls ``calculate_altman``.

The function takes a frozen ``AltmanInputs`` and does no I/O and no clock, provider or cache access. Every operand is a
resolved input with its provenance, or the reason it is unavailable. Arithmetic and zone comparisons are exact: each
float operand is converted to a ``Fraction`` without rounding, so a score that sits on a zone cut-off falls in the zone
the cut-off's own rule gives. A reported value is the float nearest the exact one, and a value that does not fit the
finite double range makes its variable unavailable, so no ``NaN`` or ``Inf`` is ever produced.

The two models (Altman 1968 for Z, Altman 1995 for Z'' without the emerging-market constant):

- Z = 1.2 X1 + 1.4 X2 + 3.3 X3 + 0.6 X4 + 0.999 X5, with X4 the market capitalization over total liabilities;
- Z'' = 6.56 X1 + 3.26 X2 + 6.72 X3 + 1.05 X4, with X4 the book equity over total liabilities and no sales term.

X1 is working capital, X2 retained earnings, X3 EBIT and X5 sales, each over total assets. Working capital is current
assets minus current liabilities. Book equity includes the noncontrolling interest, as total liabilities and the other
consolidated figures do.

Rules:

- a variable whose operand is unavailable is unavailable with the operand's own reason code, and the score is
  unavailable when any variable is, so nothing is imputed;
- the monetary operands of one variable share one currency (``incompatible_currency``);
- total assets and total liabilities must be positive wherever they are a denominator (``nonpositive_denominator``);
- a negative retained earnings, EBIT or book equity is a valid number.
"""

from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import date
from fractions import Fraction
from typing import Final

from investment_analysis_engine.analysis.shared.market_cap import MarketCapEvidence
from investment_analysis_engine.analysis.shared.metric_evidence import InputUnavailable, MetricEvidence, Operand
from investment_analysis_engine.core.metric_result import MetricResult, MetricStatus, ReasonCode
from investment_analysis_engine.data.financial.provenance import ResolvedInput
from investment_analysis_engine.strategies.altman.vocabulary import AltmanModel, AltmanZone

CLASSIC_COEFFICIENTS: Final = (Fraction("1.2"), Fraction("1.4"), Fraction("3.3"), Fraction("0.6"), Fraction("0.999"))
"""The coefficients of X1 to X5 in the classic Z (Altman 1968; 0.999 is the published weight of the sales term)."""

CLASSIC_SAFE_ABOVE: Final = Fraction("2.99")
"""The classic Z is in the safe zone above this score."""

CLASSIC_DISTRESS_BELOW: Final = Fraction("1.81")
"""The classic Z is in the distress zone below this score. From it to the safe cut-off, both included, it is grey."""

DOUBLE_PRIME_COEFFICIENTS: Final = (Fraction("6.56"), Fraction("3.26"), Fraction("6.72"), Fraction("1.05"))
"""The coefficients of X1 to X4 in Z'' (Altman 1995), the form without the constant of the emerging-market model."""

DOUBLE_PRIME_SAFE_ABOVE: Final = Fraction("2.60")
"""Z'' is in the safe zone above this score."""

DOUBLE_PRIME_DISTRESS_BELOW: Final = Fraction("1.10")
"""Z'' is in the distress zone below this score. From it to the safe cut-off, both included, it is grey."""

Value = ResolvedInput | InputUnavailable
"""An input value with provenance, or the reason it is unavailable."""

_LABELS: Final = {
    "x1": "Working capital to total assets",
    "x2": "Retained earnings to total assets",
    "x3": "EBIT to total assets",
    "x5": "Sales to total assets",
}
_X4_LABELS: Final = {
    AltmanModel.Z: "Market value of equity to total liabilities",
    AltmanModel.Z_DOUBLE_PRIME: "Book equity including noncontrolling interest to total liabilities",
}


@dataclass(frozen=True)
class AltmanInputs:
    """Every operand of the selected model, each a value with provenance or the reason it is unavailable.

    The classic Z reads ``sales`` and ``market_capitalization``; Z'' reads ``total_equity``. The operands the selected
    model does not read are ``None``.

    Attributes:
        model: The model the issuer's industry class selected.
        current_assets: Current assets at the fiscal year-end.
        current_liabilities: Current liabilities at the fiscal year-end.
        total_assets: Total assets at the fiscal year-end.
        total_liabilities: Total liabilities at the fiscal year-end.
        retained_earnings: Retained earnings at the fiscal year-end; a deficit is negative.
        ebit: The shared EBIT of the fiscal year.
        total_equity: Total equity including the noncontrolling interest at the fiscal year-end (Z'' only).
        sales: Sales of the fiscal year (classic Z only).
        market_capitalization: The shared market capitalization evidence (classic Z only).
        preferred_equity: The preferred share amount of the annual report, added to the market capitalization; ``None``
            when the company has no preferred shares. An unavailable amount is left out (classic Z only).
        year_end: The fiscal year-end, when known; it names the operands in the messages.
    """

    model: AltmanModel
    current_assets: Value
    current_liabilities: Value
    total_assets: Value
    total_liabilities: Value
    retained_earnings: Value
    ebit: MetricEvidence | InputUnavailable
    total_equity: Value | None = None
    sales: Value | None = None
    market_capitalization: MarketCapEvidence | InputUnavailable | None = None
    preferred_equity: Value | None = None
    year_end: date | None = None

    def __post_init__(self) -> None:
        """Require the operands of the selected model and none the other model reads."""
        if self.model is AltmanModel.Z:
            ok = self.sales is not None and self.market_capitalization is not None and self.total_equity is None
        else:
            ok = (
                self.total_equity is not None
                and self.sales is None
                and self.market_capitalization is None
                and self.preferred_equity is None
            )
        if not ok:
            raise ValueError("The inputs hold exactly the operands of the selected model.")


@dataclass(frozen=True)
class AltmanVariable:
    """One variable of the score as a ratio, with the operands behind it.

    Attributes:
        name: ``x1`` to ``x5``.
        label: The variable in words.
        ratio: The ratio as a metric: ``ok`` with a finite value, or ``unavailable`` with the reason.
        operands: Every resolved input used, under the name the calculation gives it.
        diagnostics: Notes on how the ratio was reached.
    """

    name: str
    label: str
    ratio: MetricResult
    operands: tuple[Operand, ...] = ()
    diagnostics: tuple[str, ...] = ()


@dataclass(frozen=True)
class AltmanScore:
    """The score of one model with its variables and its zone.

    Attributes:
        model: The model that was calculated.
        variables: ``x1`` to ``x5`` for the classic Z and ``x1`` to ``x4`` for Z'', in order.
        score: The score as an ``ok`` metric when every variable is ``ok``; otherwise ``unavailable`` with the reason
            of the first variable that is not.
        zone: The zone of the score; ``None`` when the score is unavailable.
    """

    model: AltmanModel
    variables: tuple[AltmanVariable, ...]
    score: MetricResult
    zone: AltmanZone | None

    def __post_init__(self) -> None:
        """Require the variables of the model and a zone exactly when the score is ``ok``."""
        expected = ("x1", "x2", "x3", "x4", "x5") if self.model is AltmanModel.Z else ("x1", "x2", "x3", "x4")
        if tuple(item.name for item in self.variables) != expected:
            raise ValueError("A score holds exactly the variables of its model, in order.")
        if (self.score.status is MetricStatus.OK) != (self.zone is not None):
            raise ValueError("A zone is set exactly when the score is ok.")
        if self.score.status is MetricStatus.OK and any(
            item.ratio.status is not MetricStatus.OK for item in self.variables
        ):
            raise ValueError("A score is ok only when every variable is ok.")


@dataclass(frozen=True)
class _Figure:
    """A usable operand: its exact value, the operands behind it and the notes on it."""

    label: str
    value: Fraction
    operands: tuple[Operand, ...]
    currencies: frozenset[str | None]
    diagnostics: tuple[str, ...] = ()


@dataclass(frozen=True)
class _Gap:
    """An operand that is unavailable, with the reason code and the explanation."""

    code: ReasonCode
    reason: str
    found: tuple[Operand, ...] = ()


def _plain(text: str) -> str:
    """Return a provider's reason with its trailing period removed, so the text can continue after it."""
    return text.strip().rstrip(".")


def _subject(inputs: AltmanInputs, name: str) -> str:
    """Return an operand's name in words, with the fiscal year-end when it is known."""
    return name if inputs.year_end is None else f"{name} for {inputs.year_end.isoformat()}"


def _figure(inputs: AltmanInputs, key: str, name: str, value: Value) -> _Figure | _Gap:
    """Return the resolved operand ``key`` as a figure, or the gap its unavailability makes."""
    label = _subject(inputs, name)
    if isinstance(value, InputUnavailable):
        return _Gap(value.reason_code, f"{label} is unavailable: {_plain(value.reason)}.")
    return _Figure(label, Fraction(value.value), (Operand(key, value),), frozenset({value.currency}))


def _evidence_figure(
    inputs: AltmanInputs, key: str, name: str, evidence: MetricEvidence | InputUnavailable
) -> _Figure | _Gap:
    """Return shared-metric evidence as a figure, keeping its operands, or the gap its outcome makes."""
    label = _subject(inputs, name)
    if isinstance(evidence, InputUnavailable):
        return _Gap(evidence.reason_code, f"{label} is unavailable: {_plain(evidence.reason)}.")
    result = evidence.result
    if result.status is not MetricStatus.OK or result.value is None:
        assert result.reason_code is not None  # a MetricResult that is not ok carries its code
        assert result.reason is not None  # and its reason
        return _Gap(result.reason_code, f"{label} is {result.status.value.replace('_', ' ')}: {_plain(result.reason)}.")
    operands = tuple(Operand(f"{key}:{item.name}", item.input) for item in evidence.operands)
    return _Figure(
        label,
        Fraction(result.value),
        operands,
        frozenset(item.input.currency for item in evidence.operands),
        evidence.diagnostics,
    )


def _market_cap_figure(inputs: AltmanInputs, evidence: MarketCapEvidence | InputUnavailable) -> _Figure | _Gap:
    """Return the market capitalization as a figure, or the gap the shared metric's refusal makes."""
    label = _subject(inputs, "Market capitalization")
    if isinstance(evidence, InputUnavailable):
        return _Gap(evidence.reason_code, f"{label} is unavailable: {_plain(evidence.reason)}.")
    result = evidence.result
    if result.status is not MetricStatus.OK or result.value is None:
        assert result.reason_code is not None  # a MetricResult that is not ok carries its code
        assert result.reason is not None  # and its reason
        return _Gap(result.reason_code, f"{label} is {result.status.value.replace('_', ' ')}: {_plain(result.reason)}.")
    operands = (
        () if evidence.share_count is None else (Operand("market_capitalization:share_count", evidence.share_count),)
    )
    return _Figure(label, Fraction(result.value), operands, frozenset({evidence.filing_currency}))


def _market_value_of_equity(inputs: AltmanInputs) -> _Figure | _Gap:
    """Return the market capitalization plus the preferred share amount, or the market capitalization's gap.

    Altman's market value of equity covers common and preferred shares. A filing gives no market price for preferred
    shares, so the amount it states stands for it.
    """
    assert inputs.market_capitalization is not None  # the inputs hold the operands of the model
    common = _market_cap_figure(inputs, inputs.market_capitalization)
    preferred = inputs.preferred_equity
    if isinstance(common, _Gap) or preferred is None:
        return common
    if isinstance(preferred, InputUnavailable):
        return replace(common, diagnostics=(*common.diagnostics, "Preferred shares are not included in X4."))
    return _Figure(
        _subject(inputs, "Market value of equity"),
        common.value + Fraction(preferred.value),
        (*common.operands, Operand("preferred_equity", preferred)),
        common.currencies | {preferred.currency},
        (
            *common.diagnostics,
            "Market value of equity is the market capitalization plus the preferred share amount of the annual report.",
        ),
    )


def _working_capital(inputs: AltmanInputs) -> _Figure | _Gap:
    """Return current assets minus current liabilities, or the first gap of the two."""
    assets = _figure(inputs, "current_assets", "Current assets", inputs.current_assets)
    liabilities = _figure(inputs, "current_liabilities", "Current liabilities", inputs.current_liabilities)
    for item, other in ((assets, liabilities), (liabilities, assets)):
        if isinstance(item, _Gap):
            return replace(item, found=other.operands) if isinstance(other, _Figure) else item
    assert isinstance(assets, _Figure)
    assert isinstance(liabilities, _Figure)
    return _Figure(
        _subject(inputs, "Working capital"),
        assets.value - liabilities.value,
        assets.operands + liabilities.operands,
        assets.currencies | liabilities.currencies,
        ("Working capital is current assets minus current liabilities.",),
    )


@dataclass(frozen=True)
class _Computed:
    """A variable with its exact ratio, which is ``None`` when the variable is unavailable."""

    variable: AltmanVariable
    exact: Fraction | None


def _unavailable_variable(name: str, label: str, gap: _Gap, *found: _Figure | _Gap) -> _Computed:
    """Return the variable as unavailable for ``gap``, keeping the operands of the figures that were ``found``.

    The kept operands show which figure of an unavailable variable is the missing one.
    """
    operands = gap.found + tuple(operand for item in found if isinstance(item, _Figure) for operand in item.operands)
    return _Computed(
        AltmanVariable(
            name, label, MetricResult.failure(MetricStatus.UNAVAILABLE, gap.code, gap.reason), operands=operands
        ),
        None,
    )


def _variable(name: str, label: str, numerator: _Figure | _Gap, denominator: _Figure | _Gap) -> _Computed:
    """Return ``numerator`` over ``denominator`` as a variable, or the first gap that stops it."""
    for item in (numerator, denominator):
        if isinstance(item, _Gap):
            return _unavailable_variable(name, label, item, numerator, denominator)
    assert isinstance(numerator, _Figure)
    assert isinstance(denominator, _Figure)
    currencies = numerator.currencies | denominator.currencies
    if None in currencies:
        return _unavailable_variable(
            name,
            label,
            _Gap(ReasonCode.INCOMPATIBLE_CURRENCY, f"{label}: a monetary operand does not state its currency."),
            numerator,
            denominator,
        )
    if len(currencies) > 1:
        return _unavailable_variable(
            name,
            label,
            _Gap(
                ReasonCode.INCOMPATIBLE_CURRENCY,
                f"{label}: the operands are in different currencies: {sorted(map(str, currencies))}.",
            ),
            numerator,
            denominator,
        )
    if denominator.value <= 0:
        return _unavailable_variable(
            name,
            label,
            _Gap(
                ReasonCode.NONPOSITIVE_DENOMINATOR,
                f"{denominator.label} is {float(denominator.value)} and must be positive as a denominator.",
            ),
            numerator,
            denominator,
        )
    exact = numerator.value / denominator.value
    try:
        value = float(exact)
    except OverflowError:
        return _unavailable_variable(
            name,
            label,
            _Gap(ReasonCode.INVALID_REQUEST, f"{label} does not fit the finite number range."),
            numerator,
            denominator,
        )
    variable = AltmanVariable(
        name,
        label,
        MetricResult.ok(value),
        operands=numerator.operands + denominator.operands,
        diagnostics=numerator.diagnostics + denominator.diagnostics,
    )
    return _Computed(variable, exact)


def _variables(inputs: AltmanInputs) -> tuple[_Computed, ...]:
    """Return the variables of the selected model, in order."""
    assets = _figure(inputs, "total_assets", "Total assets", inputs.total_assets)
    liabilities = _figure(inputs, "total_liabilities", "Total liabilities", inputs.total_liabilities)
    earnings = _figure(inputs, "retained_earnings", "Retained earnings", inputs.retained_earnings)
    ebit = _evidence_figure(inputs, "ebit", "EBIT", inputs.ebit)
    variables = [
        _variable("x1", _LABELS["x1"], _working_capital(inputs), assets),
        _variable("x2", _LABELS["x2"], earnings, assets),
        _variable("x3", _LABELS["x3"], ebit, assets),
    ]
    if inputs.model is AltmanModel.Z:
        assert inputs.sales is not None  # the inputs hold the operands of the model
        top = _market_value_of_equity(inputs)
        variables.append(_variable("x4", _X4_LABELS[AltmanModel.Z], top, liabilities))
        variables.append(_variable("x5", _LABELS["x5"], _figure(inputs, "sales", "Sales", inputs.sales), assets))
    else:
        assert inputs.total_equity is not None
        equity = _figure(inputs, "total_equity", "Total equity including noncontrolling interest", inputs.total_equity)
        variables.append(_variable("x4", _X4_LABELS[AltmanModel.Z_DOUBLE_PRIME], equity, liabilities))
    return tuple(variables)


def _exact_score(computed: Sequence[_Computed], coefficients: Sequence[Fraction]) -> Fraction:
    """Return the exact weighted sum of the exact ratios of the variables, which are all available."""
    total = Fraction(0)
    for item, weight in zip(computed, coefficients, strict=True):
        assert item.exact is not None  # the caller passes available variables only
        total += weight * item.exact
    return total


def _zone(model: AltmanModel, score: Fraction) -> AltmanZone:
    """Return the zone: safe above the upper cut-off, distress below the lower one, grey from the lower to the upper."""
    safe_above, distress_below = (
        (CLASSIC_SAFE_ABOVE, CLASSIC_DISTRESS_BELOW)
        if model is AltmanModel.Z
        else (DOUBLE_PRIME_SAFE_ABOVE, DOUBLE_PRIME_DISTRESS_BELOW)
    )
    if score > safe_above:
        return AltmanZone.SAFE
    if score < distress_below:
        return AltmanZone.DISTRESS
    return AltmanZone.GREY


def calculate_altman(inputs: AltmanInputs) -> AltmanScore:
    """Return the score of the selected model: every variable, the score and the zone.

    The score is ``unavailable`` when any variable is, with the first such variable's reason code and reason. Nothing
    is imputed.
    """
    computed = _variables(inputs)
    variables = tuple(item.variable for item in computed)
    gone = next((item for item in variables if item.ratio.status is not MetricStatus.OK), None)
    if gone is not None:
        assert gone.ratio.reason_code is not None  # a MetricResult that is not ok carries its code
        assert gone.ratio.reason is not None  # and its reason
        score = MetricResult.failure(MetricStatus.UNAVAILABLE, gone.ratio.reason_code, gone.ratio.reason)
        return AltmanScore(inputs.model, variables, score, None)
    coefficients = CLASSIC_COEFFICIENTS if inputs.model is AltmanModel.Z else DOUBLE_PRIME_COEFFICIENTS
    exact = _exact_score(computed, coefficients)
    try:
        value = float(exact)
    except OverflowError:
        score = MetricResult.failure(
            MetricStatus.UNAVAILABLE, ReasonCode.INVALID_REQUEST, "The score does not fit the finite number range."
        )
        return AltmanScore(inputs.model, variables, score, None)
    return AltmanScore(inputs.model, variables, MetricResult.ok(value), _zone(inputs.model, exact))
