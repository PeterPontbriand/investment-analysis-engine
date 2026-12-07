"""The context every application operation takes as its first argument."""

from dataclasses import dataclass

from investment_analysis_engine.config import ProjectSettings
from investment_analysis_engine.data.exchange_rate import RateStore
from investment_analysis_engine.data.listing_link import ListingLinkStore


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
    """

    settings: ProjectSettings
    listing_links: ListingLinkStore | None = None
    exchange_rates: RateStore | None = None


__all__ = ["ApplicationContext"]
