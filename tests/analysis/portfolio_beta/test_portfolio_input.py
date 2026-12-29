"""The portfolio input: the limits on lines and cash."""

import pytest
from pydantic import ValidationError

from investment_analysis_engine.analysis.portfolio_input import PortfolioInput


def _line(reference: str = "a", **fields: object) -> dict[str, object]:
    return {"ticker": "aapl", "currency": "usd", "value": "10.50", **fields, "reference": reference}


def test_a_valid_portfolio_is_normalized() -> None:
    portfolio = PortfolioInput.model_validate(
        {"return_currency": "cad", "lines": [_line(label="Apple")], "cash": [{"currency": "usd", "amount": "0"}]}
    )
    assert portfolio.return_currency == "CAD"
    assert portfolio.lines[0].ticker == "AAPL"
    assert portfolio.lines[0].currency == "USD"
    assert str(portfolio.lines[0].value) == "10.50"
    assert portfolio.lines[0].left_out is False


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"value": 10.5}, "decimal text"),
        ({"value": "abc"}, "decimal text"),
        ({"value": "NaN"}, "finite"),
        ({"value": "0"}, "greater than zero"),
        ({"value": "-5"}, "greater than zero"),
        ({"currency": "DOLLARS"}, "ISO 4217"),
        ({"reference": ""}, "at least 1"),
        ({"reference": "x" * 65}, "at most 64"),
        ({"label": "x" * 121}, "at most 120"),
        ({"left_out": "yes"}, "true or false"),
        ({"ticker": ""}, "must be text"),
        ({"extra": 1}, "Extra inputs"),
    ],
)
def test_a_line_that_breaks_a_rule_is_refused(change: dict[str, object], message: str) -> None:
    with pytest.raises(ValidationError, match=message):
        PortfolioInput.model_validate({"return_currency": "USD", "lines": [{**_line(), **change}]})


def test_a_line_may_have_no_ticker() -> None:
    portfolio = PortfolioInput.model_validate({"return_currency": "USD", "lines": [_line(ticker=None)]})
    assert portfolio.lines[0].ticker is None


@pytest.mark.parametrize(
    ("body", "message"),
    [
        ({"return_currency": "EUR", "lines": [_line()]}, "return_currency"),
        ({"return_currency": "USD", "lines": []}, "at least 1"),
        ({"return_currency": "USD", "lines": [_line("a"), _line("a", ticker="msft")]}, "own reference"),
        ({"return_currency": "USD", "lines": [_line("a"), _line("b")]}, "same ticker"),
        ({"return_currency": "USD", "lines": [_line()], "cash": [{"currency": "EUR", "amount": "1"}]}, "USD or CAD"),
        ({"return_currency": "USD", "lines": [_line()], "cash": [{"currency": "USD", "amount": "-1"}]}, "negative"),
        (
            {
                "return_currency": "USD",
                "lines": [_line()],
                "cash": [{"currency": "USD", "amount": "1"}, {"currency": "usd", "amount": "2"}],
            },
            "one amount",
        ),
        ({"return_currency": "USD", "lines": [_line(f"r{i}", ticker=f"T{i}") for i in range(101)]}, "at most 100"),
    ],
)
def test_a_portfolio_that_breaks_a_rule_is_refused(body: dict[str, object], message: str) -> None:
    with pytest.raises(ValidationError, match=message):
        PortfolioInput.model_validate(body)
