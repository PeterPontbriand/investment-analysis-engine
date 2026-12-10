"""The stored form of a saved run's envelope: compressed from version 5, plain text before, damage refused."""

import base64
import json
import zlib

import pytest

from investment_analysis_engine.workspace.repositories.run_envelope import (
    COMPRESSED_ENCODING,
    MAX_ENVELOPE_BYTES,
    StoredEnvelopeError,
    compress_envelope,
    envelope_text,
)

_TEXT = json.dumps(
    {"ticker": "KO", "rows": [{"price": 1.5, "kind": "close"}] * 500}, separators=(",", ":"), ensure_ascii=False
)


def _row(stored: str, version: int) -> dict[str, object]:
    return {"envelope_json": stored, "run_schema_version": version}


def test_a_version_5_envelope_round_trips_and_is_much_smaller_than_its_text() -> None:
    stored = compress_envelope(_TEXT)

    assert json.loads(stored)["encoding"] == COMPRESSED_ENCODING
    assert envelope_text(_row(stored, 5)) == _TEXT
    assert len(stored) < len(_TEXT) / 2


def test_the_same_text_always_compresses_to_the_same_value() -> None:
    assert compress_envelope(_TEXT) == compress_envelope(_TEXT)


def test_a_version_4_envelope_is_read_as_the_text_it_is() -> None:
    assert envelope_text(_row(_TEXT, 4)) == _TEXT


@pytest.mark.parametrize(
    "stored",
    [
        "{}",
        "[]",
        "not json",
        json.dumps({"encoding": "gzip", "data": ""}, ensure_ascii=False),
        json.dumps({"encoding": COMPRESSED_ENCODING}, ensure_ascii=False),
        json.dumps({"encoding": COMPRESSED_ENCODING, "data": "!!!"}, ensure_ascii=False),
        json.dumps({"encoding": COMPRESSED_ENCODING, "data": base64.b64encode(b"plain").decode()}, ensure_ascii=False),
        json.dumps({"encoding": COMPRESSED_ENCODING, "data": "", "extra": 1}, ensure_ascii=False),
    ],
)
def test_a_damaged_version_5_value_is_refused(stored: str) -> None:
    with pytest.raises(StoredEnvelopeError):
        envelope_text(_row(stored, 5))


def test_a_value_that_expands_past_the_limit_is_refused() -> None:
    bomb = zlib.compress(b" " * (MAX_ENVELOPE_BYTES + 1), 9)
    stored = json.dumps({"encoding": COMPRESSED_ENCODING, "data": base64.b64encode(bomb).decode()}, ensure_ascii=False)

    with pytest.raises(StoredEnvelopeError):
        envelope_text(_row(stored, 5))


def test_a_truncated_value_is_refused() -> None:
    packed = zlib.compress(_TEXT.encode(), 9)[:-6]
    stored = json.dumps(
        {"encoding": COMPRESSED_ENCODING, "data": base64.b64encode(packed).decode()}, ensure_ascii=False
    )

    with pytest.raises(StoredEnvelopeError):
        envelope_text(_row(stored, 5))
