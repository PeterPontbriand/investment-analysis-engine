"""The request rate the engine uses at SEC EDGAR."""

from typing import Final

SEC_EDGAR_REQUESTS_PER_SECOND: Final = 5
"""Requests a second that one engine's computer sends to SEC EDGAR.

SEC allows 10 requests a second in total for one user, across all of the user's computers. An engine cannot see
another computer's engine, so it uses half of the limit, and two computers of one user stay within it.
"""
