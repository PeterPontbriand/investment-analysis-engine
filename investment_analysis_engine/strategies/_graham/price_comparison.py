"""The comparison of a Graham value with the current price, which the two Graham strategies share."""

from collections.abc import Sequence

from investment_analysis_engine.analysis.shared.financial_resolution import PriceComparison, evaluate_price_comparison
from investment_analysis_engine.analysis.shared.quote_conversion import convert_quote
from investment_analysis_engine.analysis.shared.quote_split_adjustment import adjust_quote_for_splits
from investment_analysis_engine.data.financial.provenance import ResolvedInput
from investment_analysis_engine.data.financial.resolver import InputResolver
from investment_analysis_engine.data.instrument_profile import InstrumentProfile


def compare_with_price(  # noqa: PLR0913
    reference_value: float | None,
    price: ResolvedInput | None,
    *,
    resolver: InputResolver,
    ticker: str,
    per_share_inputs: Sequence[ResolvedInput],
    valuation_currency: str | None,
    instrument_profile: InstrumentProfile | None,
    use_cache: bool,
) -> tuple[ResolvedInput | None, PriceComparison]:
    """Return the price that was compared, and the comparison.

    The price is converted into the currency of the filing. It is then put on the share basis of the filing. The split
    history is read only when everything else allows a comparison.
    """

    def compare(quote: ResolvedInput | None) -> tuple[ResolvedInput | None, PriceComparison]:
        conversion = convert_quote(quote, valuation_currency, resolver.exchange_rates)
        return conversion.price, evaluate_price_comparison(
            reference_value,
            conversion.price,
            valuation_currency=valuation_currency,
            conversion_failure=conversion.failure,
            security_unit_evidence=(
                instrument_profile.security_unit_evidence if instrument_profile is not None else None
            ),
            require_security_unit_evidence=instrument_profile is not None,
            security_unit_resolution=(instrument_profile.security_unit_resolution if instrument_profile else None),
        )

    converted, comparison = compare(price)
    if price is None or comparison.status != "available":
        return converted, comparison
    adjustment = adjust_quote_for_splits(
        price, per_share_inputs, ticker=ticker, split_history=resolver.split_history, use_cache=use_cache
    )
    if adjustment.failure is not None:
        return converted, PriceComparison(
            "unavailable", adjustment.failure, security_unit_resolution=comparison.security_unit_resolution
        )
    return (converted, comparison) if adjustment.price is price else compare(adjustment.price)


__all__ = ["compare_with_price"]
