"""The group's certificate: one self-made certificate that every Engine of a group pins by its fingerprint.

The certificate is not signed by any authority. An Engine that joins the group learns its fingerprint during pairing
and then accepts only a peer whose certificate has that fingerprint, so the certificate needs no host name, no outside
service and no entry in the operating system's trust store.
"""

import hashlib
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Final

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

CERTIFICATE_VALID_DAYS: Final = 3650
"""How many days a group certificate is valid: ten years. Peers compare fingerprints, so a peer never checks the end."""

CERTIFICATE_BACKDATE_DAYS: Final = 1
"""How many days before its creation the certificate starts to be valid, so a computer with a slow clock accepts it."""

CERTIFICATE_SUBJECT: Final = "Investment Analysis Engine group"
"""The common name of the group certificate's subject and issuer."""


@dataclass(frozen=True)
class GroupCertificate:
    """A group certificate and its private key, both as PEM text."""

    certificate_pem: str
    key_pem: str


def make_group_certificate(now: datetime) -> GroupCertificate:
    """Return a new self-signed ECDSA P-256 certificate, valid from one day before ``now`` for ten years."""
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, CERTIFICATE_SUBJECT)])
    certificate = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(days=CERTIFICATE_BACKDATE_DAYS))
        .not_valid_after(now + timedelta(days=CERTIFICATE_VALID_DAYS))
        .sign(key, hashes.SHA256())
    )
    return GroupCertificate(
        certificate_pem=certificate.public_bytes(serialization.Encoding.PEM).decode("ascii"),
        key_pem=key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        ).decode("ascii"),
    )


def certificate_der(certificate_pem: str) -> bytes:
    """Return the DER form of a PEM certificate.

    Raises:
        ValueError: If the text is not a certificate.
    """
    return x509.load_pem_x509_certificate(certificate_pem.encode("ascii")).public_bytes(serialization.Encoding.DER)


def fingerprint_of_der(der: bytes) -> bytes:
    """Return the SHA-256 fingerprint of a certificate in its DER form."""
    return hashlib.sha256(der).digest()


def fingerprint(certificate_pem: str) -> str:
    """Return the SHA-256 fingerprint of a PEM certificate as lower-case hexadecimal text.

    Raises:
        ValueError: If the text is not a certificate.
    """
    return fingerprint_of_der(certificate_der(certificate_pem)).hex()


def key_matches(certificate_pem: str, key_pem: str) -> bool:
    """Return whether the private key belongs to the certificate."""
    try:
        certificate = x509.load_pem_x509_certificate(certificate_pem.encode("ascii"))
        key = serialization.load_pem_private_key(key_pem.encode("ascii"), password=None)
    except ValueError:
        return False
    public = key.public_key().public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
    return public == certificate.public_key().public_bytes(
        serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
    )


__all__ = [
    "CERTIFICATE_BACKDATE_DAYS",
    "CERTIFICATE_SUBJECT",
    "CERTIFICATE_VALID_DAYS",
    "GroupCertificate",
    "certificate_der",
    "fingerprint",
    "fingerprint_of_der",
    "key_matches",
    "make_group_certificate",
]
