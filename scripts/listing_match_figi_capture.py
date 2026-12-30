"""Capture what OpenFIGI answers about pairs of listings, for the listing match record.

Standard library only:

    python scripts/listing_match_figi_capture.py

The script sends tickers and exchange codes to OpenFIGI only, with a generic client name. It prints the share-class
identifiers and security types of each ticker, and pauses between requests to stay below the limit without a key.
"""

import json
import sys
import time
import urllib.request
from typing import Final

URL: Final = "https://api.openfigi.com/v3/mapping"
USER_AGENT: Final = "investment-analysis-engine-listing-capture"
PAUSE_SECONDS: Final = 3.0

PAIRS: Final = (
    ("DLR@XTSE", "DLR/U@XTSE"),
    ("HXT@XTSE", "HXT/U@XTSE"),
    ("XUS@XTSE", "XUS/U@XTSE"),
    ("ZSP@XTSE", "ZSP/U@XTSE"),
    ("XUU@XTSE", "XUU/U@XTSE"),
    ("NTR@XTSE", "NTR@US"),
    ("TD@XTSE", "TD@US"),
    ("RCI/B@XTSE", "RCI@US"),
    ("RDS/A@US", "FB@US"),
    ("REI-U@XTSE", "HR-U@XTSE"),
    ("CAR-U@XTSE", "REI/UN@XTSE"),
    ("DLR-U@XTSE", "DLR.U@XTSE"),
)


def _job(written: str) -> dict[str, str]:
    symbol, venue = written.split("@")
    return {"idType": "TICKER", "idValue": symbol} | ({"exchCode": venue} if venue == "US" else {"micCode": venue})


def main() -> int:
    """Ask about every pair and print the answers."""
    headers = {"Content-Type": "application/json", "User-Agent": USER_AGENT}
    for pair in PAIRS:
        body = json.dumps([_job(written) for written in pair], ensure_ascii=False).encode("utf-8")
        with urllib.request.urlopen(urllib.request.Request(URL, data=body, headers=headers), timeout=60) as response:
            answers = json.load(response)
        for written, answer in zip(pair, answers, strict=True):
            found = sorted({(row.get("shareClassFIGI"), row.get("securityType2")) for row in answer.get("data", [])})
            sys.stdout.write(f"{written}: {found or 'none found'}\n")
        time.sleep(PAUSE_SECONDS)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
