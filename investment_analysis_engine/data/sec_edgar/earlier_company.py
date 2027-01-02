"""The company whose annual report a new holding company has not replaced yet.

A company can move its shares to a new holding company, as Exxon Mobil did on July 1, 2026. SEC's ticker list then names
the new company, which files no annual report for up to a year. The last annual report is the earlier company's.

The earlier report is used only on the filings' own proof that the business and the number of shares are the same:

- the new company has filed no annual report;
- one quarterly report is filed under both companies;
- a quarterly report of the new company alone states the same equity and the same number of shares as the earlier
  company's last annual report, for the date of that report. Each old share then became one new share.

The rules are written in the "A company that moved to a new holding company" section of ``docs/user/FINANCE_MATH.md``.
"""

import re
from collections.abc import Collection, Iterator, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Final

QUARTERLY_FORM: Final = "10-Q"
_CIK: Final = re.compile(r"[0-9]{10}")
_EQUITY_CONCEPTS: Final = (
    "StockholdersEquity",
    "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest",
)
_SHARE_CONCEPTS: Final = ("CommonStockSharesOutstanding", "CommonStockSharesIssued")


@dataclass(frozen=True)
class EarlierCompany:
    """The earlier company of a ticker, with what proves that the new company is the same business.

    Attributes:
        cik: The earlier company's ten-digit CIK, whose filings are read.
        name: The earlier company's name as SEC writes it.
        successor_cik: The ten-digit CIK that SEC's ticker list names.
        successor_name: The new company's name as SEC writes it.
        tickers: The new company's tickers.
        year_end: The date of the earlier company's last annual report, for which both companies state the same figures.
    """

    cik: str
    name: str
    successor_cik: str
    successor_name: str
    tickers: tuple[str, ...]
    year_end: date

    @property
    def explanation(self) -> str:
        """The message a result carries when its figures come from the earlier company's reports."""
        return (
            f"The figures come from the annual report of {self.name.rstrip('.')}. {self.successor_name} replaced it as "
            "the listed company and has not filed an annual report. The new company's quarterly report states the same "
            f"equity and the same number of shares for {self.year_end.isoformat()}."
        )


def candidate_ciks(forms: Mapping[str, str], cik: str) -> tuple[str, ...]:
    """Return the companies that filed a quarterly report listed under ``cik``, other than ``cik`` itself.

    The first ten digits of an accession number are the CIK of whoever submitted the filing. That can also be a filing
    agent, which the caller rules out because an agent does not list the report as its own.
    """
    found = (accession.partition("-")[0] for accession, form in forms.items() if form == QUARTERLY_FORM)
    return tuple(dict.fromkeys(item for item in found if item != cik and _CIK.fullmatch(item)))


def states_the_same_year_end(
    successor_facts: object, earlier_facts: object, *, own_reports: Collection[str], annual_report: str, year_end: date
) -> bool:
    """Return whether the new company's own reports repeat the equity and the shares of the earlier annual report."""
    for concepts in (_EQUITY_CONCEPTS, _SHARE_CONCEPTS):
        same = False
        for concept in concepts:
            new = set(_values(successor_facts, concept, own_reports, year_end))
            old = set(_values(earlier_facts, concept, (annual_report,), year_end))
            if new and old:
                if new != old or len(new) != 1:
                    return False
                same = True
        if not same:
            return False
    return True


def _values(company_facts: object, concept: str, accessions: Collection[str], day: date) -> Iterator[tuple[str, float]]:
    """Yield each value, with its unit, that the named filings state for a US GAAP concept at ``day``."""
    facts = company_facts.get("facts") if isinstance(company_facts, Mapping) else None
    namespace = facts.get("us-gaap") if isinstance(facts, Mapping) else None
    stated = namespace.get(concept) if isinstance(namespace, Mapping) else None
    units = stated.get("units") if isinstance(stated, Mapping) else None
    for unit, observations in units.items() if isinstance(units, Mapping) else ():
        if not isinstance(observations, Sequence) or isinstance(observations, (str, bytes)):
            continue
        for item in observations:
            if (
                isinstance(item, Mapping)
                and item.get("accn") in accessions
                and item.get("end") == day.isoformat()
                and "start" not in item
                and isinstance(item.get("val"), (int, float))
            ):
                yield str(unit), float(item["val"])
