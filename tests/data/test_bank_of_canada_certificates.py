"""The extra certificates for the Bank of Canada's server are the ones named, and the transport uses them."""

from __future__ import annotations

import hashlib
import json
import ssl
from typing import Any
from unittest.mock import MagicMock, patch

from investment_analysis_engine.core.provider_failure_kind import ProviderFailureKind
from investment_analysis_engine.data.bank_of_canada.certificates import (
    SECTIGO_OV_E36_PEM,
    SECTIGO_OV_E36_THUMBPRINT,
    SECTIGO_ROOT_E46_PEM,
    SECTIGO_ROOT_E46_THUMBPRINT,
    TRUSTED_CHAIN_PEM,
    USERTRUST_ECC_ROOT_PEM,
    USERTRUST_ECC_ROOT_THUMBPRINT,
)
from investment_analysis_engine.data.http_json import fetch_json, fetch_json_trusting

_URL = "https://example.test/x"


def _thumbprint(pem: str) -> str:
    return hashlib.sha1(ssl.PEM_cert_to_DER_cert(pem), usedforsecurity=False).hexdigest().upper()


def _response() -> MagicMock:
    response = MagicMock()
    response.read.return_value = json.dumps({"a": 1}, ensure_ascii=False).encode()
    response.__enter__.return_value = response
    return response


def _contexts(fetch: Any) -> list[ssl.SSLContext]:
    seen: list[ssl.SSLContext] = []

    def opener(*_: object, context: ssl.SSLContext, **__: object) -> MagicMock:
        seen.append(context)
        return _response()

    with patch("investment_analysis_engine.data.http_json.urlopen", side_effect=opener):
        fetch(_URL, headers={}, not_found=ProviderFailureKind.UNEXPECTED_RESPONSE, provider_id="bank_of_canada")
    return seen


def test_the_certificates_match_their_thumbprints() -> None:
    assert _thumbprint(SECTIGO_OV_E36_PEM) == SECTIGO_OV_E36_THUMBPRINT
    assert _thumbprint(SECTIGO_ROOT_E46_PEM) == SECTIGO_ROOT_E46_THUMBPRINT
    assert _thumbprint(USERTRUST_ECC_ROOT_PEM) == USERTRUST_ECC_ROOT_THUMBPRINT


def test_the_trusting_transport_trusts_only_the_given_certificates_and_keeps_verification_on() -> None:
    (plain,) = _contexts(fetch_json)
    (extended,) = _contexts(fetch_json_trusting(TRUSTED_CHAIN_PEM))
    held = set(extended.get_ca_certs(binary_form=True))
    for pem in (SECTIGO_OV_E36_PEM, SECTIGO_ROOT_E46_PEM, USERTRUST_ECC_ROOT_PEM):
        assert ssl.PEM_cert_to_DER_cert(pem) in held
    assert len(held) == 3  # the system's certificates are not trusted for this server
    assert len(plain.get_ca_certs()) > 3
    assert extended.verify_mode == ssl.CERT_REQUIRED
    assert extended.check_hostname is True
