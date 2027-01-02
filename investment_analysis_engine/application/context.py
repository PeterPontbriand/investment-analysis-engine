"""The context every application operation takes as its first argument."""

from dataclasses import dataclass
from uuid import UUID

from investment_analysis_engine.config import ProjectSettings
from investment_analysis_engine.data.exchange_rate import RateStore
from investment_analysis_engine.data.listing_link import ListingLinkStore
from investment_analysis_engine.data.request_breaker import RequestBreaker
from investment_analysis_engine.data.sec_edgar.filing_facts import FilingFactsStore


@dataclass(frozen=True)
class ApplicationContext:
    """What an operation needs from its caller.

    The caller builds it at call time, so an operation never reads a module-level settings object.

    Attributes:
        settings: The settings the operation reads, including its database and settings folder.
        listing_links: Where the links of Canadian tickers are kept, set by an operation that already has the database
            open; ``None`` leaves each SEC adapter to keep its own in memory.
        exchange_rates: Where the exchange rates a currency conversion has read are kept, set the same way; ``None``
            leaves each run to keep them in memory.
        environment_sec_identity: Whether ``SEC_USER_AGENT``, from the environment or the settings folder's ``.env``
            file, comes before the name and email of the user who owns the database. True for the command line, for
            developers' scripts and tests; a server sets it false and uses the user's values only.
        sample_workspace: The ID of the sample workspace the operation works in, or ``None`` for the user's own
            database. The caller sets it from the workspace a request or a command names.
        yahoo_breaker: Set by a refresh, which shares one among its jobs so that a Yahoo Finance that keeps failing
            is not asked again; ``None`` everywhere else.
        filing_facts: Where the figures read from an annual report are kept, set as ``listing_links`` is; ``None``
            leaves each SEC adapter to keep its own in memory.
    """

    settings: ProjectSettings
    listing_links: ListingLinkStore | None = None
    exchange_rates: RateStore | None = None
    environment_sec_identity: bool = True
    sample_workspace: UUID | None = None
    yahoo_breaker: RequestBreaker | None = None
    filing_facts: FilingFactsStore | None = None


__all__ = ["ApplicationContext"]
