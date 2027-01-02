"""A builder of small US GAAP instances for tests."""

from collections.abc import Mapping

from investment_analysis_engine.core.provider_failure_kind import ProviderFailureKind
from investment_analysis_engine.data.sec_edgar.filing_document import FilingReaderPolicy
from investment_analysis_engine.data.sec_edgar.filing_instance import InstanceFetcher

CLASS_AXIS = "us-gaap:StatementClassOfStockAxis"


class UsGaapInstance:
    """Collect US GAAP facts at one date, then render one XBRL instance."""

    def __init__(self, period_end: str = "2025-12-31") -> None:
        self._period_end = period_end
        self._parts: list[str] = []
        self._count = 0

    def fact(  # noqa: PLR0913
        self,
        concept: str,
        value: object,
        *dimensions: tuple[str, str],
        unit: str = "usd",
        decimals: str = "0",
        instant: str | None = None,
        start: str | None = None,
        prefix: str = "us-gaap",
    ) -> "UsGaapInstance":
        """Add one fact, for a period when ``start`` is given; each dimension is an axis and its member."""
        self._count += 1
        members = "".join(
            f'<xbrldi:explicitMember dimension="{axis}">{member}</xbrldi:explicitMember>' for axis, member in dimensions
        )
        segment = f"<segment>{members}</segment>" if members else ""
        day = instant or self._period_end
        when = (
            f"<instant>{day}</instant>" if start is None else f"<startDate>{start}</startDate><endDate>{day}</endDate>"
        )
        self._parts.append(
            f'<context id="c{self._count}"><entity><identifier scheme="s">1</identifier>{segment}</entity>'
            f"<period>{when}</period></context>"
            f'<{prefix}:{concept} contextRef="c{self._count}" unitRef="{unit}" decimals="{decimals}">{value}'
            f"</{prefix}:{concept}>"
        )
        return self

    def of_class(self, concept: str, value: object, member: str, *, unit: str = "usd", decimals: str = "0") -> None:
        """Add one fact of one share class."""
        self.fact(concept, value, (CLASS_AXIS, member), unit=unit, decimals=decimals)

    def render(self) -> bytes:
        """Return the instance document."""
        return (
            '<xbrli:xbrl xmlns:xbrli="http://www.xbrl.org/2003/instance" xmlns="http://www.xbrl.org/2003/instance" '
            'xmlns:us-gaap="http://fasb.org/us-gaap/2025" xmlns:dei="http://xbrl.sec.gov/dei/2025" xmlns:xbrldi="http://xbrl.org/2006/xbrldi">'
            '<unit id="usd"><measure>iso4217:USD</measure></unit>'
            '<unit id="cad"><measure>iso4217:CAD</measure></unit>'
            '<unit id="shares"><measure>xbrli:shares</measure></unit>'
            '<unit id="pershare"><divide><unitNumerator><measure>iso4217:USD</measure></unitNumerator>'
            "<unitDenominator><measure>xbrli:shares</measure></unitDenominator></divide></unit>"
            '<unit id="cadpershare"><divide><unitNumerator><measure>iso4217:CAD</measure></unitNumerator>'
            "<unitDenominator><measure>xbrli:shares</measure></unitDenominator></divide></unit>"
            f"{''.join(self._parts)}</xbrli:xbrl>"
        ).encode()


def serve_us_gaap(instance: UsGaapInstance | None = None, requested: list[str] | None = None) -> InstanceFetcher:
    """Return a transport that serves a filing's index and the instance; without one, the index names no instance."""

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
            name = "x.xsd" if instance is None else "x_htm.xml"
            return f'{{"directory": {{"item": [{{"name": "{name}"}}]}}}}'
        assert instance is not None
        return instance.render().decode()

    return fetch
