"""The input every portfolio strategy shares: a snapshot of today's holdings.

A portfolio is a set of lines, each one holding with its value in its own currency, and optional cash. The snapshot
carries no weights: a strategy derives them. Amounts are exact decimals, never floats.
"""

from decimal import Decimal, InvalidOperation
from typing import Annotated, Final, Self

from pydantic import BaseModel, ConfigDict, Field, WithJsonSchema, field_validator, model_validator

from investment_analysis_engine.core.tickers import normalize_ticker

MAX_LINES: Final = 100
"""The most lines one portfolio holds."""

MAX_REFERENCE_LENGTH: Final = 64
"""The longest line reference."""

MAX_LABEL_LENGTH: Final = 120
"""The longest line label."""

RETURN_CURRENCIES: Final = ("USD", "CAD")
"""The currencies a portfolio's amounts are measured in: those the Bank of Canada rate converts between."""

_CURRENCY_LENGTH: Final = 3

type DecimalText = Annotated[Decimal, WithJsonSchema({"type": "string", "examples": ["1250.50"]})]
"""An amount, written in JSON as decimal text such as ``"1250.50"``, never as a number, so no digit is lost."""


def _decimal_of(value: object) -> Decimal:
    """Return ``value`` as a finite decimal, accepting decimal text and a decimal, never a float."""
    if isinstance(value, Decimal):
        number = value
    elif isinstance(value, str):
        try:
            number = Decimal(value.strip())
        except InvalidOperation as error:
            raise ValueError("An amount must be written as decimal text, such as 1250.50.") from error
    else:
        raise ValueError("An amount must be written as decimal text, such as 1250.50.")
    if not number.is_finite():
        raise ValueError("An amount must be a finite number.")
    return number


def _currency_of(value: object) -> str:
    """Return ``value`` as an upper-case ISO 4217 code, or raise."""
    if not isinstance(value, str) or len(value) != _CURRENCY_LENGTH or not value.isalpha() or not value.isascii():
        raise ValueError("A currency must be a three-letter ISO 4217 code, such as USD.")
    return value.upper()


class PortfolioLine(BaseModel):
    """One holding of the portfolio.

    Attributes:
        reference: The client's key for the line, echoed back in every result.
        label: A name for the line, text from outside the engine; ``None`` when none is given.
        ticker: The normalized ticker, or ``None`` for a holding with no ticker (a bond, a GIC, a fund without one).
        left_out: Whether the client asks to leave the line out of the calculation.
        currency: The currency of ``value``, an ISO 4217 code.
        value: The market value of the line in ``currency``; greater than zero.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    reference: str = Field(
        min_length=1,
        max_length=MAX_REFERENCE_LENGTH,
        description="The client's key for the line, unique in the portfolio and echoed back in every result.",
    )
    label: str | None = Field(
        default=None, max_length=MAX_LABEL_LENGTH, description="A name for the line, or null; it is text from outside."
    )
    ticker: str | None = Field(
        default=None, description="The ticker, or null for a holding with no ticker, such as a bond or a GIC."
    )
    left_out: bool = Field(
        default=False, description="Whether to leave the line out of the calculation; it is still reported."
    )
    currency: str = Field(description="The currency of the value, a three-letter ISO 4217 code such as USD or CAD.")
    value: DecimalText = Field(description="The market value of the line in its currency, as decimal text above zero.")

    @field_validator("currency", mode="before")
    @classmethod
    def _check_currency(cls, value: object) -> str:
        return _currency_of(value)

    @field_validator("value", mode="before")
    @classmethod
    def _check_value(cls, value: object) -> Decimal:
        number = _decimal_of(value)
        if number <= 0:
            raise ValueError("A line's value must be greater than zero.")
        return number

    @field_validator("ticker", mode="before")
    @classmethod
    def _normalize(cls, value: object) -> str | None:
        if value is None:
            return None
        if not isinstance(value, str) or not value.strip():
            raise ValueError("A ticker must be text, or null for a holding with no ticker.")
        return normalize_ticker(value)

    @field_validator("left_out", mode="before")
    @classmethod
    def _check_flag(cls, value: object) -> bool:
        if not isinstance(value, bool):
            raise ValueError("left_out must be true or false.")
        return value


class CashAmount(BaseModel):
    """Cash held in one currency.

    Attributes:
        currency: ``USD`` or ``CAD``.
        amount: The cash in ``currency``; zero or more.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    currency: str = Field(description="The currency of the cash, USD or CAD.")
    amount: DecimalText = Field(description="The cash in that currency, as decimal text, zero or more.")

    @field_validator("currency", mode="before")
    @classmethod
    def _check_currency(cls, value: object) -> str:
        code = _currency_of(value)
        if code not in RETURN_CURRENCIES:
            raise ValueError(f"Cash can be held in {' or '.join(RETURN_CURRENCIES)} only.")
        return code

    @field_validator("amount", mode="before")
    @classmethod
    def _check_amount(cls, value: object) -> Decimal:
        number = _decimal_of(value)
        if number < 0:
            raise ValueError("A cash amount must not be negative.")
        return number


class PortfolioInput(BaseModel):
    """A snapshot of the holdings of one portfolio.

    Attributes:
        return_currency: The currency every result amount and return is measured in, ``USD`` or ``CAD``.
        lines: One to ``MAX_LINES`` lines with unique references and no ticker twice.
        cash: At most one amount for each currency.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    return_currency: str = Field(
        description="The currency every result amount is measured in, USD or CAD; each line is converted to it."
    )
    lines: tuple[PortfolioLine, ...] = Field(
        min_length=1,
        max_length=MAX_LINES,
        description=f"One to {MAX_LINES} lines, each with its own reference and no ticker twice.",
    )
    cash: tuple[CashAmount, ...] = Field(default=(), description="The cash held, at most one amount for each currency.")

    @field_validator("return_currency", mode="before")
    @classmethod
    def _check_return_currency(cls, value: object) -> str:
        code = _currency_of(value)
        if code not in RETURN_CURRENCIES:
            raise ValueError(f"return_currency must be one of {', '.join(RETURN_CURRENCIES)}.")
        return code

    @model_validator(mode="after")
    def _check_lines(self) -> Self:
        references = [line.reference for line in self.lines]
        if len(set(references)) != len(references):
            raise ValueError("Each line needs its own reference.")
        by_ticker: dict[str, str] = {}
        for line in self.lines:
            if line.ticker is None:
                continue
            if line.ticker in by_ticker:
                raise ValueError(
                    f"Lines {by_ticker[line.ticker]} and {line.reference} hold the same ticker, {line.ticker}; "
                    "add them into one line."
                )
            by_ticker[line.ticker] = line.reference
        cash_currencies = [item.currency for item in self.cash]
        if len(set(cash_currencies)) != len(cash_currencies):
            raise ValueError("Cash has at most one amount for each currency.")
        return self
