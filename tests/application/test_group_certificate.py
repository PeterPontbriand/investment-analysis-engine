"""The group's certificate: its fingerprint, its key and its dates."""

from datetime import UTC, datetime, timedelta

from cryptography import x509

from investment_analysis_engine.application.group_certificate import (
    CERTIFICATE_BACKDATE_DAYS,
    CERTIFICATE_VALID_DAYS,
    certificate_der,
    fingerprint,
    fingerprint_of_der,
    key_matches,
    make_group_certificate,
)

NOW = datetime(2026, 12, 29, 12, 0, tzinfo=UTC)


def test_a_certificate_has_a_stable_fingerprint_of_its_der_form() -> None:
    made = make_group_certificate(NOW)

    assert fingerprint(made.certificate_pem) == fingerprint(made.certificate_pem)
    assert fingerprint(made.certificate_pem) == fingerprint_of_der(certificate_der(made.certificate_pem)).hex()
    assert len(fingerprint(made.certificate_pem)) == 64


def test_two_certificates_differ() -> None:
    assert fingerprint(make_group_certificate(NOW).certificate_pem) != fingerprint(
        make_group_certificate(NOW).certificate_pem
    )


def test_the_dates_follow_the_clock() -> None:
    made = make_group_certificate(NOW)
    certificate = x509.load_pem_x509_certificate(made.certificate_pem.encode("ascii"))

    assert certificate.not_valid_before_utc == NOW - timedelta(days=CERTIFICATE_BACKDATE_DAYS)
    assert certificate.not_valid_after_utc == NOW + timedelta(days=CERTIFICATE_VALID_DAYS)


def test_the_key_belongs_to_its_certificate_and_to_no_other() -> None:
    first = make_group_certificate(NOW)
    second = make_group_certificate(NOW)

    assert key_matches(first.certificate_pem, first.key_pem)
    assert not key_matches(first.certificate_pem, second.key_pem)
    assert not key_matches("not a certificate", first.key_pem)
    assert not key_matches(first.certificate_pem, "not a key")
