"""EPS and diluted shares of a company with several SEC tickers: used only on the proof of the annual report's cover."""

from typing import Any

import pytest

from investment_analysis_engine.core.analysis_status import CalculationStatus
from investment_analysis_engine.core.metric_result import ReasonCode
from investment_analysis_engine.core.package_root import PACKAGE_ROOT
from investment_analysis_engine.core.provider_failure_kind import ProviderFailureKind
from investment_analysis_engine.data.financial.facts import (
    FinancialFactRequest,
    FinancialField,
    FinancialProviderError,
    UnprovenCommonShareError,
)
from investment_analysis_engine.data.financial.provenance import FinancialSubjectKind
from investment_analysis_engine.data.financial.resolver import InputResolver
from investment_analysis_engine.data.sec_edgar.cover_listing import (
    CommonShareFinding,
    CoverReaderPolicy,
    read_common_share_finding,
)
from investment_analysis_engine.data.sec_edgar.financial_facts import SEC_PROVIDER_ID, SecEdgarFinancialFactsAdapter
from tests._sec_instants import ANNUAL_FIXTURES, NOW, FixtureFetcher

_COVERS = PACKAGE_ROOT / "evaluation" / "fixtures" / "sec_edgar" / "cover_pages"
_PER_SHARE_FIELDS = (FinancialField.EPS, FinancialField.WEIGHTED_AVERAGE_DILUTED_SHARES)
_PREFIX = "The SEC lists several tickers for this company, and "


def _cover(name: str) -> str:
    return (_COVERS / f"{name}.r1.htm").read_text(encoding="utf-8")


class _Covers:
    """A cover fetcher that serves one page, or answers 404 when it has none."""

    def __init__(self, markup: str | None) -> None:
        self.markup = markup
        self.calls: list[str] = []

    def __call__(
        self,
        url: str,
        *,
        headers: Any,  # noqa: ARG002
        policy: CoverReaderPolicy,  # noqa: ARG002
        not_found: ProviderFailureKind,
        provider_id: str,
    ) -> str:
        self.calls.append(url)
        if self.markup is None:
            raise FinancialProviderError("Not found.", kind=not_found, provider_id=provider_id)
        return self.markup


def _fetcher(*more_tickers: str) -> FixtureFetcher:
    """Return the JPM fixture fetcher with ``more_tickers`` added to the SEC ticker list under the same CIK."""
    fetcher = FixtureFetcher("JPM", folder=ANNUAL_FIXTURES)
    ticker_file: Any = fetcher.documents["company_tickers_exchange.json"]
    cik = ticker_file["data"][0][0]
    ticker_file["data"].extend([cik, "JPM", ticker, "NYSE"] for ticker in more_tickers)
    return fetcher


def _adapter(covers: _Covers, *more_tickers: str) -> SecEdgarFinancialFactsAdapter:
    return SecEdgarFinancialFactsAdapter(
        json_fetcher=_fetcher(*more_tickers), cover_fetcher=covers, clock=lambda: NOW, user_agent="Synthetic test"
    )


def _request(field: FinancialField, ticker: str = "JPM") -> FinancialFactRequest:
    return FinancialFactRequest(
        FinancialSubjectKind.SECURITY,
        ticker,
        field,
        SEC_PROVIDER_ID,
        basis="fiscal_year",
        observation_count=3,
    )


def _resolver(adapter: SecEdgarFinancialFactsAdapter) -> InputResolver:
    return InputResolver(adapter, clock=lambda: NOW)


@pytest.mark.parametrize("field", _PER_SHARE_FIELDS)
def test_a_preferred_share_ticker_does_not_hide_the_common_shares_figures(field: FinancialField) -> None:
    covers = _Covers(_cover("jpm_fy2025"))
    alone = _adapter(_Covers(None)).fetch_facts(_request(field), effective_as_of=NOW)
    adapter = _adapter(covers, "JPM-PC")

    with adapter.analysis_scope(subject_id="JPM", provider_id=SEC_PROVIDER_ID, as_of=None):
        facts = adapter.fetch_facts(_request(field), effective_as_of=NOW)
        adapter.fetch_facts(_request(field), effective_as_of=NOW)

    assert facts
    assert [item.value for item in facts] == [item.value for item in alone]
    assert len(covers.calls) == 1


def test_the_proof_is_the_same_outside_an_analysis_scope() -> None:
    covers = _Covers(_cover("jpm_fy2025"))

    assert _adapter(covers, "JPM-PC").fetch_facts(_request(FinancialField.EPS), effective_as_of=NOW)
    assert len(covers.calls) == 1


def test_a_company_with_one_ticker_reads_no_cover() -> None:
    covers = _Covers(None)

    assert _adapter(covers).fetch_facts(_request(FinancialField.EPS), effective_as_of=NOW)
    assert covers.calls == []


def test_the_three_year_average_eps_is_resolved_for_the_common_share() -> None:
    adapter = _adapter(_Covers(_cover("jpm_fy2025")), "JPM-PC")

    result = _resolver(adapter).resolve_three_year_average_eps(_request(FinancialField.EPS), use_cache=False)

    assert result.status is CalculationStatus.OK


@pytest.mark.parametrize(
    ("markup", "why"),
    [
        (None, "no annual report cover page could be read to show that JPM is its only common share."),
        (
            _cover("jpm_fy2025").replace(">JPM<", ">OTHER<"),
            "the annual report's cover page does not list JPM.",
        ),
    ],
)
def test_without_the_proof_every_resolution_gives_the_real_reason(markup: str | None, why: str) -> None:
    resolver = _resolver(_adapter(_Covers(markup), "JPM-PC"))

    average = resolver.resolve_three_year_average_eps(_request(FinancialField.EPS), use_cache=False)
    single = resolver.resolve(
        FinancialFactRequest(
            FinancialSubjectKind.SECURITY, "JPM", FinancialField.EPS, SEC_PROVIDER_ID, basis="fiscal_year"
        ),
        use_cache=False,
    )
    annual = resolver.resolve_annual_series(_request(FinancialField.WEIGHTED_AVERAGE_DILUTED_SHARES))

    for result in (average, single, annual):
        assert result.status is CalculationStatus.INPUT_UNAVAILABLE
        assert result.reason == _PREFIX + why
        assert result.reason_code is ReasonCode.INCOMPATIBLE_SCOPE


def test_a_preferred_share_ticker_itself_gets_no_eps() -> None:
    adapter = _adapter(_Covers(_cover("jpm_fy2025")), "JPM PR D")

    with pytest.raises(UnprovenCommonShareError, match="does not show that JPM PR D is a common share"):
        adapter.fetch_facts(_request(FinancialField.EPS, "JPM PR D"), effective_as_of=NOW)


@pytest.mark.parametrize(
    ("fixture", "cik", "form", "ticker", "finding"),
    [
        ("jpm_fy2025", "19617", "10-K", "JPM", CommonShareFinding.ONLY_COMMON_SHARE),
        ("bac_fy2025", "70858", "10-K", "BAC", CommonShareFinding.ONLY_COMMON_SHARE),
        ("msft_fy2025", "789019", "10-K", "MSFT", CommonShareFinding.ONLY_COMMON_SHARE),
        ("googl_fy2025", "1652044", "10-K", "GOOGL", CommonShareFinding.SEVERAL_COMMON_SHARES),
        ("googl_fy2025", "1652044", "10-K", "GOOG", CommonShareFinding.SEVERAL_COMMON_SHARES),
        ("brk_fy2025", "1067983", "10-K", "BRK.B", CommonShareFinding.SEVERAL_COMMON_SHARES),
        ("jpm_fy2025", "19617", "10-K", "JPM PR D", CommonShareFinding.NOT_A_COMMON_SHARE),
        ("jpm_fy2025", "19617", "10-K", "NONE", CommonShareFinding.NOT_LISTED),
        ("jpm_fy2025", "1", "10-K", "JPM", CommonShareFinding.COVER_UNUSABLE),
    ],
)
def test_the_finding_of_a_captured_cover(
    fixture: str, cik: str, form: str, ticker: str, finding: CommonShareFinding
) -> None:
    result = read_common_share_finding(
        _cover(fixture),
        ticker=ticker,
        cik=cik,
        accession="0000000001-26-000001",
        form=form,
        accepted_at=NOW,
        boundary=NOW,
        source_url="https://www.sec.gov/Archives/edgar/data/1/000000000126000001/R1.htm",
        retrieved_at=NOW,
    )

    assert result is finding


def test_an_unrecognized_common_stock_title_counts_as_a_possible_second_class() -> None:
    markup = _cover("jpm_fy2025")
    title = (
        ">Depositary Shares, each representing a one-four hundredth interest in a share of 5.75% Non-Cumulative "
        "Preferred Stock, Series DD<span>"
    )
    assert title in markup
    changed = markup.replace(title, ">Series Z Common Stock<span>", 1)

    result = read_common_share_finding(
        changed,
        ticker="JPM",
        cik="19617",
        accession="0000000001-26-000001",
        form="10-K",
        accepted_at=NOW,
        boundary=NOW,
        source_url="https://www.sec.gov/Archives/edgar/data/19617/000000000126000001/R1.htm",
        retrieved_at=NOW,
    )

    assert result is CommonShareFinding.SEVERAL_COMMON_SHARES
