"""How a saved run's envelope is stored in the ``envelope_json`` column, and how it is read back.

A run of version 4 stores the envelope as the JSON text. A run of version 5 stores a small JSON object that holds the
envelope compressed: the object names the encoding and carries the compressed bytes in base64 text. The column keeps
its type and its check that the value is a JSON object, so no stored row is rewritten and no table is rebuilt. The
compressed form is about a fifth of the size of the text or less.

The repository, the overview and the comparison read a stored row through :func:`envelope_text`, so none of them
needs to know which form a row holds.
"""

import base64
import json
import zlib
from collections.abc import Mapping
from typing import Any, Final

COMPRESSED_ENCODING: Final = "zlib+base64"
"""The name of the encoding of a compressed envelope."""

FIRST_COMPRESSED_VERSION: Final = 5
"""The first run schema version whose envelope is stored compressed."""

_ZLIB_LEVEL: Final = 9
"""The compression level; a run is written once and read many times."""

MAX_ENVELOPE_BYTES: Final = 64 * 1024 * 1024
"""The most bytes a stored envelope may expand to; a larger value is treated as damaged."""


class StoredEnvelopeError(ValueError):
    """The stored envelope cannot be decoded: it is not in the form its run schema version uses."""


def compress_envelope(text: str) -> str:
    """Return the value of the ``envelope_json`` column for the envelope JSON ``text`` of a version 5 run."""
    packed = zlib.compress(text.encode("utf-8"), _ZLIB_LEVEL)
    return json.dumps(
        {"encoding": COMPRESSED_ENCODING, "data": base64.b64encode(packed).decode("ascii")},
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )


def envelope_text(row: Mapping[str, Any]) -> str:
    """Return the envelope JSON text of a stored row, whichever form its run schema version stores.

    Raises:
        StoredEnvelopeError: If a version 5 value is not a compressed envelope, or does not expand to a JSON text.
    """
    stored = str(row["envelope_json"])
    if row["run_schema_version"] < FIRST_COMPRESSED_VERSION:
        return stored
    try:
        holder = json.loads(stored)
        if (
            not isinstance(holder, dict)
            or holder.get("encoding") != COMPRESSED_ENCODING
            or set(holder) != {"encoding", "data"}
        ):
            raise StoredEnvelopeError("The stored envelope is not a compressed envelope.")
        expander = zlib.decompressobj()
        text = expander.decompress(base64.b64decode(str(holder["data"]), validate=True), MAX_ENVELOPE_BYTES)
        if expander.unconsumed_tail or not expander.eof:
            raise StoredEnvelopeError("The stored envelope is too large or incomplete.")
        return text.decode("utf-8")
    except (ValueError, zlib.error) as exc:
        if isinstance(exc, StoredEnvelopeError):
            raise
        raise StoredEnvelopeError("The stored envelope cannot be expanded.") from exc


__all__ = [
    "COMPRESSED_ENCODING",
    "FIRST_COMPRESSED_VERSION",
    "MAX_ENVELOPE_BYTES",
    "StoredEnvelopeError",
    "compress_envelope",
    "envelope_text",
]
