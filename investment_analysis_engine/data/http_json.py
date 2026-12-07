"""Shared HTTP/JSON transport primitives for production financial-facts adapters."""

from __future__ import annotations

import json
import ssl
from collections.abc import Mapping
from http.client import HTTPException
from typing import Protocol
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from investment_analysis_engine.core.provider_failure_kind import ProviderFailureKind
from investment_analysis_engine.data.financial.facts import FinancialProviderError
from investment_analysis_engine.data.provider_failure import DEFECT, FailureRule, call_library


class JsonFetcher(Protocol):
    """Callable transport used by production financial-facts adapters."""

    def __call__(
        self, url: str, *, headers: Mapping[str, str], not_found: ProviderFailureKind, provider_id: str
    ) -> object:
        """Return the decoded JSON payload for *url*.

        ``not_found`` is the kind of an HTTP 404 for this request: ``NO_DATA`` for a per-company document,
        ``UNEXPECTED_RESPONSE`` for a fixed endpoint. ``provider_id`` names the provider the request serves.
        """
        ...


def http_failure_rules(not_found: ProviderFailureKind) -> tuple[FailureRule, ...]:
    """Classify an HTTP failure: a 404 by the caller's kind, a 429 as rate limited, any other fault as unreachable.

    An HTTP 403 stays unreachable: SEC answers it for a blocked client and for a rejected identity alike, so it
    cannot be told apart from a rejected identity.
    """
    return (
        FailureRule((HTTPError,), not_found, when=lambda error: isinstance(error, HTTPError) and error.code == 404),
        FailureRule(
            (HTTPError,),
            ProviderFailureKind.RATE_LIMITED,
            when=lambda error: isinstance(error, HTTPError) and error.code == 429,
        ),
        FailureRule((HTTPError, URLError, TimeoutError, OSError, HTTPException), ProviderFailureKind.UNREACHABLE),
        FailureRule((ValueError, TypeError), DEFECT),
    )


def fetch_json(url: str, *, headers: Mapping[str, str], not_found: ProviderFailureKind, provider_id: str) -> object:
    """Fetch and decode a JSON document using the standard library.

    Raises:
        FinancialProviderError: Carrying the kind of the failure and *provider_id*.
    """
    return _fetch_json(url, headers=headers, not_found=not_found, provider_id=provider_id, trusted_pem=None)


def fetch_json_trusting(trusted_pem: str) -> JsonFetcher:
    """Return a transport that trusts only the certificates in *trusted_pem*, instead of the system's.

    For a server whose chain the system store cannot complete reliably: the result then does not depend on what the
    machine has cached. The server name and the dates are still verified; a server that changes its certificate
    authority fails until *trusted_pem* is updated.
    """

    def fetch(url: str, *, headers: Mapping[str, str], not_found: ProviderFailureKind, provider_id: str) -> object:
        return _fetch_json(url, headers=headers, not_found=not_found, provider_id=provider_id, trusted_pem=trusted_pem)

    return fetch


def _fetch_json(
    url: str,
    *,
    headers: Mapping[str, str],
    not_found: ProviderFailureKind,
    provider_id: str,
    trusted_pem: str | None,
) -> object:
    """Fetch and decode *url*, trusting the system's certificates or only *trusted_pem*."""
    request = Request(url, headers=dict(headers))

    def read() -> bytes:
        if trusted_pem is None:
            context = ssl.create_default_context()
        else:
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)  # verifies the certificate and the host name
            context.load_verify_locations(cadata=trusted_pem)
        try:
            with urlopen(request, timeout=20.0, context=context) as response:  # noqa: S310
                body: bytes = response.read()
        except HTTPError as error:
            error.close()  # an HTTPError holds the response stream; classification reads only its code
            raise
        return body

    payload = call_library(
        read, rules=http_failure_rules(not_found), provider_id=provider_id, message=f"HTTP request failed for {url!r}"
    )
    try:
        decoded: object = json.loads(payload)
        return decoded
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        msg = f"Response from {url!r} was not valid JSON."
        raise FinancialProviderError(
            msg, kind=ProviderFailureKind.UNEXPECTED_RESPONSE, provider_id=provider_id
        ) from exc


class JsonPoster(Protocol):
    """Callable transport for a service that is asked with a JSON body."""

    def __call__(self, url: str, body: object, *, headers: Mapping[str, str], provider_id: str) -> object:
        """Return the decoded JSON payload the service answers to *body*, or raise ``FinancialProviderError``."""
        ...


def post_json(url: str, body: object, *, headers: Mapping[str, str], provider_id: str) -> object:
    """POST *body* as JSON and decode the JSON answer using the standard library.

    A 404 is an unexpected response, because the endpoint is fixed.

    Raises:
        FinancialProviderError: Carrying the kind of the failure and *provider_id*.
    """
    request = Request(
        url,
        data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
        headers={**headers, "Content-Type": "application/json"},
        method="POST",
    )

    def read() -> bytes:
        try:
            with urlopen(request, timeout=20.0) as response:  # noqa: S310
                answer: bytes = response.read()
        except HTTPError as error:
            error.close()  # an HTTPError holds the response stream; classification reads only its code
            raise
        return answer

    payload = call_library(
        read,
        rules=http_failure_rules(ProviderFailureKind.UNEXPECTED_RESPONSE),
        provider_id=provider_id,
        message=f"HTTP request failed for {url!r}",
    )
    try:
        decoded: object = json.loads(payload)
        return decoded
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        msg = f"Response from {url!r} was not valid JSON."
        raise FinancialProviderError(
            msg, kind=ProviderFailureKind.UNEXPECTED_RESPONSE, provider_id=provider_id
        ) from exc
