"""The reason message of a run a provider failure stopped, written once for every strategy.

A provider that answered and has nothing (a ``no_data`` failure) is reported in the provider's display name and says
only what the provider returned, never that the ticker does not exist. A ``no_data`` failure whose adapter wrote its
own message to be shown (it names the SEC override file) uses that message unchanged, found by the typed
``own_message`` of the failure record, never by reading text. A failure that says the provider's ticker list does not
include the ticker (``ticker_unlisted``) says so; for SEC EDGAR it also names the input that needed the company
identifier and says SEC lists companies under their US ticker symbols only. The messages of the other kinds stay with
the strategy that writes them.
"""

from typing import Final

from investment_analysis_engine.core.provider_failure_kind import ProviderFailureKind, ProviderFailureRecord
from investment_analysis_engine.data.provider_names import provider_display_name
from investment_analysis_engine.data.sec_edgar.financial_facts import SEC_PROVIDER_ID

_ANNUAL_REPORTS: Final = "annual report filings"
"""How the annual reports an analysis is anchored to are named in a message."""

_INPUT_LABELS: Final = {
    "eps": "earnings per share",
    "bvps": "book value per share",
    "anchor_year_end": _ANNUAL_REPORTS,
    "current_aaa_yield": "AAA corporate bond yield",
    "current_price": "share price",
}
"""How an input is named in a message when its name alone would be shorthand."""

_UNNAMED_INPUT: Final = "the company's financial statements"
"""What SEC EDGAR's unlisted-ticker message says could not be read when the caller names no input."""


def input_label(input_name: str) -> str:
    """Return an input's name as a message states it, without underscores or shorthand."""
    return _INPUT_LABELS.get(input_name, input_name.replace("_", " "))


def no_data_message(record: ProviderFailureRecord, *, what: str, ticker: str) -> str:
    """Return the reason of a run stopped by a ``no_data`` failure.

    Args:
        record: The failure; its kind is ``no_data``.
        what: What the provider returned none of, as a message states it, such as ``"price history"``; for SEC EDGAR's
            unlisted ticker, the input that needed the company identifier, such as ``"earnings per share"``; empty
            when the failure record names none, or the annual reports themselves, which that message words as "the
            company's financial statements".
        ticker: The ticker the run is for.

    Returns:
        The adapter's own message when it wrote one to be shown; when SEC EDGAR's ticker list does not include the
        ticker, ``"SEC EDGAR's ticker list does not include <ticker>, so <what> could not be read from SEC filings.
        SEC EDGAR lists companies under their US ticker symbols only."``; ``"<provider>'s ticker list does not
        include <ticker>."`` for another provider's list; else
        ``"<provider> returned no <what> for <ticker>."``.

    Raises:
        ValueError: If the record is not a ``no_data`` failure.
    """
    if record.kind is not ProviderFailureKind.NO_DATA:
        raise ValueError("A no-data message describes a no_data failure.")
    if record.own_message is not None:
        return record.own_message
    if record.ticker_unlisted and record.provider_id == SEC_PROVIDER_ID:
        read = _UNNAMED_INPUT if not what or what == _ANNUAL_REPORTS else what
        return (
            f"{provider_display_name(record.provider_id)}'s ticker list does not include {ticker}, so {read} could not "
            "be read from SEC filings. SEC EDGAR lists companies under their US ticker symbols only."
        )
    if record.ticker_unlisted:
        return f"{provider_display_name(record.provider_id)}'s ticker list does not include {ticker}."
    return f"{provider_display_name(record.provider_id)} returned no {what} for {ticker}."


def is_no_data(record: ProviderFailureRecord | None) -> bool:
    """Return whether the failure is a classified ``no_data`` failure."""
    return record is not None and record.kind is ProviderFailureKind.NO_DATA


YAHOO_CHANGED_FOUND = "Yahoo Finance has changed how it answers, so this version of the Engine cannot read its prices."
"""What is said when Yahoo Finance answers in a form the Engine does not read (BR8)."""

YAHOO_CHANGED_ADVICE = "Your ticker and settings are not the cause. Check for an Engine update."


def changed_answer_message(record: ProviderFailureRecord | None) -> str | None:
    """Return the message for a Yahoo Finance answer the Engine cannot read, or ``None`` for any other failure."""
    if record is None or record.provider_id != "yfinance":
        return None
    if record.kind is not ProviderFailureKind.UNEXPECTED_RESPONSE:
        return None
    return f"{YAHOO_CHANGED_FOUND} {YAHOO_CHANGED_ADVICE}"


__all__ = [
    "YAHOO_CHANGED_ADVICE",
    "YAHOO_CHANGED_FOUND",
    "changed_answer_message",
    "input_label",
    "is_no_data",
    "no_data_message",
]
