"""A builder of small XBRL instances and the captured figures of three IFRS filers, for tests.

The figures come from ``docs/project/milestones/v0.2/canadian-listings/CAN_IFRS_EQUITY.md``.
"""

from collections.abc import Mapping

from investment_analysis_engine.core.provider_failure_kind import ProviderFailureKind
from investment_analysis_engine.data.sec_edgar.filing_document import FilingReaderPolicy
from investment_analysis_engine.data.sec_edgar.ifrs_equity_instance import InstanceFetcher

_M = 1_000_000
_ORD = "ifrs-full:OrdinarySharesMember"
_PREF = "ifrs-full:PreferenceSharesMember"
_ISSUED = "ifrs-full:IssuedCapitalMember"
_TREASURY = "ifrs-full:TreasurySharesMember"
_OUTSTANDING = "ry:OutstandingCapitalMember"
_CLS = "ifrs-full:ClassesOfShareCapitalAxis"
_CMP = "ifrs-full:ComponentsOfEquityAxis"
_DOC_END = "2026-10-31"


class Instance:
    """Collect contexts and facts, then render one XBRL instance."""

    def __init__(self, period_end: str = _DOC_END) -> None:
        self.period_end = period_end
        self._contexts: dict[tuple[tuple[str, str], ...], str] = {}
        self._body: list[str] = []

    def _context(self, dims: tuple[tuple[str, str], ...], *, instant: str | None = None) -> str:
        key = (*dims, ("instant", instant or self.period_end))
        if key not in self._contexts:
            self._contexts[key] = f"c{len(self._contexts)}"
        return self._contexts[key]

    def money(self, concept: str, value: int, *dims: tuple[str, str], unit: str = "cad") -> "Instance":
        ref = self._context(tuple(dims))
        self._body.append(f'<ifrs-full:{concept} contextRef="{ref}" unitRef="{unit}">{value}</ifrs-full:{concept}>')
        return self

    def shares(self, concept: str, value: int, *dims: tuple[str, str]) -> "Instance":
        ref = self._context(tuple(dims))
        self._body.append(f'<ifrs-full:{concept} contextRef="{ref}" unitRef="shares">{value}</ifrs-full:{concept}>')
        return self

    def raw(self, text: str) -> "Instance":
        self._body.append(text)
        return self

    def render(self, *, with_doc_end: bool = True, prefix: str = "") -> bytes:
        contexts = []
        for key, ref in self._contexts.items():
            *dims, (_, instant) = key
            members = "".join(
                f'<xbrldi:explicitMember dimension="{axis}">{member}</xbrldi:explicitMember>' for axis, member in dims
            )
            segment = f"<segment>{members}</segment>" if members else ""
            contexts.append(
                f'<context id="{ref}"><entity><identifier scheme="s">1</identifier>{segment}</entity>'
                f"<period><instant>{instant}</instant></period></context>"
            )
        doc_end = (
            f'<dei:DocumentPeriodEndDate contextRef="d">{self.period_end}</dei:DocumentPeriodEndDate>'
            if with_doc_end
            else ""
        )
        text = (
            f'{prefix}<xbrli:xbrl xmlns:xbrli="http://www.xbrl.org/2003/instance" '
            'xmlns="http://www.xbrl.org/2003/instance" '
            'xmlns:ifrs-full="https://xbrl.ifrs.org/taxonomy/2025-03-27/ifrs-full" '
            'xmlns:dei="http://xbrl.sec.gov/dei/2025" xmlns:xbrldi="http://xbrl.org/2006/xbrldi">'
            '<context id="d"><entity><identifier scheme="s">1</identifier></entity>'
            "<period><startDate>2025-11-01</startDate><endDate>2026-10-31</endDate></period></context>"
            f"{''.join(contexts)}"
            '<unit id="cad"><measure>iso4217:CAD</measure></unit><unit id="usd"><measure>iso4217:USD</measure></unit>'
            '<unit id="shares"><measure>xbrli:shares</measure></unit>'
            f"{doc_end}{''.join(self._body)}</xbrli:xbrl>"
        )
        return text.encode("utf-8")


def td(period_end: str = _DOC_END) -> Instance:
    """Toronto-Dominion Bank at 2026-10-31."""
    instance = Instance(period_end)
    instance.money("Equity", 125_173 * _M)
    instance.money("Equity", 23_957 * _M, (_CLS, _ORD), (_CMP, _ISSUED))
    instance.money("Equity", -76 * _M, (_CLS, _ORD), (_CMP, _TREASURY))
    instance.money("Equity", 2_850 * _M, (_CLS, _PREF), (_CMP, _ISSUED))
    instance.money("Equity", 10_025 * _M, (_CLS, "ifrs-full:OtherEquitySecuritiesMember"), (_CMP, _ISSUED))
    instance.money("Equity", 12_875 * _M, (_CLS, "td:PreferredSharesAndOtherEquityInstrumentsMember"), (_CMP, _ISSUED))
    instance.money("Equity", -49 * _M, (_CLS, "td:PreferredSharesAndOtherEquityInstrumentsMember"), (_CMP, _TREASURY))
    instance.money("Equity", 78_595 * _M, (_CMP, "ifrs-full:RetainedEarningsMember"))
    instance.money("Equity", 450 * _M, (_CMP, "td:ContributedSurplusMember"))
    instance.money("Equity", 9_421 * _M, (_CMP, "ifrs-full:AccumulatedOtherComprehensiveIncomeMember"))
    instance.money(
        "Equity",
        750 * _M,
        (_CLS, "ifrs-full:OtherEquitySecuritiesMember"),
        (_CMP, _ISSUED),
        ("td:SharesIssuedOrPurchasedByTypeAxis", "td:LimitedRecourseCapitalNotesSeriesFiveMember"),
    )
    instance.shares("NumberOfSharesOutstanding", 1_623_650_000, (_CLS, _ORD), (_CMP, _ISSUED))
    instance.shares("NumberOfSharesOutstanding", 1_623_000_000)
    return instance


def ry(period_end: str = _DOC_END) -> Instance:
    """Royal Bank of Canada at 2026-10-31."""
    instance = Instance(period_end)
    instance.money("Equity", 146_070 * _M)
    instance.money("EquityAttributableToOwnersOfParent", 146_012 * _M)
    instance.money("Equity", 146_012 * _M, (_CMP, "ifrs-full:EquityAttributableToOwnersOfParentMember"))
    instance.money("Equity", 58 * _M, (_CMP, "ifrs-full:NoncontrollingInterestsMember"))
    instance.money("Equity", 104_469 * _M, (_CMP, "ifrs-full:RetainedEarningsMember"))
    instance.money("Equity", 8_736 * _M, (_CMP, "ifrs-full:OtherReservesMember"))
    instance.money("Equity", 20_638 * _M, (_CLS, _ORD), (_CMP, _ISSUED))
    instance.money("Equity", -32 * _M, (_CLS, _ORD), (_CMP, _TREASURY))
    instance.money("Equity", 20_606 * _M, (_CLS, _ORD), (_CMP, _OUTSTANDING))
    instance.money("Equity", 12_254 * _M, (_CLS, _PREF), (_CMP, _ISSUED))
    instance.money("Equity", -53 * _M, (_CLS, _PREF), (_CMP, _TREASURY))
    instance.money("Equity", 12_201 * _M, (_CLS, _PREF), (_CMP, _OUTSTANDING))
    for series, amount in (
        ("Eight", 1_361),
        ("Five", 1_396),
        ("Four", 1_370),
        ("Nine", 1_100),
        ("Seven", 1_869),
        ("Six", 1_708),
        ("Three", 1_000),
    ):
        instance.money(
            "Equity", amount * _M, (_CLS, f"ry:LimitedRecourseCapitalNotesSeries{series}Member"), (_CMP, _ISSUED)
        )
    instance.shares("NumberOfSharesIssued", 1_376_206_000, (_CLS, _ORD), (_CMP, _OUTSTANDING))
    return instance


def nutrien() -> Instance:
    """Nutrien at 2025-12-31: capital is not stated by class."""
    instance = Instance("2025-12-31")
    instance.money("Equity", 25_365 * _M, unit="usd")
    instance.money("EquityAttributableToOwnersOfParent", 25_323 * _M, unit="usd")
    instance.money("Equity", 13_519 * _M, (_CMP, _ISSUED), unit="usd")
    instance.shares("NumberOfSharesOutstanding", 481_962_233, (_CMP, "ifrs-full:OrdinarySharesMember"))
    return instance


def serve(instance: Instance, requested: list[str] | None = None) -> InstanceFetcher:
    """Return an instance transport that serves a filing's index and the given instance, recording each URL."""

    def fetch(
        url: str,
        *,
        headers: Mapping[str, str],  # noqa: ARG001
        policy: FilingReaderPolicy,  # noqa: ARG001
        not_found: ProviderFailureKind,  # noqa: ARG001
        provider_id: str,  # noqa: ARG001
    ) -> str:
        if requested is not None:
            requested.append(url)
        if url.endswith("index.json"):
            return '{"directory": {"item": [{"name": "x_htm.xml"}, {"name": "x.xsd"}]}}'
        return instance.render().decode("utf-8")

    return fetch
