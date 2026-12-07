"""Capture the Bank of Canada exchange-rate evidence the currency conversion needs, and write it as Markdown.

Standard library only, so it runs on any machine with network access, with no model and no project environment:

    python scripts/can_fx_capture.py OUTPUT.md

The script talks to the Bank of Canada's Valet service only, with a generic client name, and sends no personal contact
and no SEC identity. It makes six requests, one after another with a pause between them. A request that fails is
recorded as an error in its section, so one failure does not lose the rest. It records what the conversion rules
depend on: the series description, the newest observations, a range that crosses year-end holidays, a range that
crosses a weekend, a day with no observation, and the response headers that might say when a rate was published.
"""

from __future__ import annotations

import json
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

BASE = "https://www.bankofcanada.ca/valet"
SERIES = "FXUSDCAD"
USER_AGENT = "investment-analysis-engine-fx-capture"
TIMEOUT_SECONDS = 60
PAUSE_SECONDS = 2.0
HEADER_NAMES: Sequence[str] = ("Date", "Last-Modified", "ETag", "Cache-Control", "Expires", "Age")
Json = Any

# Ranges chosen to show gaps: year-end holidays, a plain weekend (2026-12-05 is a Saturday), and the newest days.
HOLIDAY_RANGE = ("2025-12-19", "2026-01-06")
WEEKEND_RANGE = ("2026-11-27", "2026-12-07")
NO_OBSERVATION_DAY = "2026-12-05"
RECENT_COUNT = 15


def get(path: str) -> tuple[Json, Mapping[str, str]]:
    """Return the decoded JSON and the interesting response headers of one request."""
    call = urllib.request.Request(f"{BASE}{path}", headers={"User-Agent": USER_AGENT, "Accept": "application/json"})  # noqa: S310
    with urllib.request.urlopen(call, timeout=TIMEOUT_SECONDS) as response:  # noqa: S310
        payload: Json = json.load(response)
        headers = {name: response.headers[name] for name in HEADER_NAMES if response.headers.get(name) is not None}
    time.sleep(PAUSE_SECONDS)
    return payload, headers


def safe(label: str, path: str) -> Json:
    """Run one request; on failure return a dict holding the error so the capture continues."""
    try:
        payload, headers = get(path)
    except (urllib.error.URLError, OSError, ValueError) as error:
        return {"error": f"{label}: {type(error).__name__}: {error}"}
    return {"payload": payload, "headers": headers}


def block(value: Json) -> list[str]:
    """A JSON code block as lines."""
    return ["```json", json.dumps(value, indent=2, ensure_ascii=False), "```", ""]


def section(title: str, path: str, note: str) -> list[str]:
    """One captured request: its title, the path asked, the note on why, headers and the observations or detail."""
    answer = safe(title, path)
    lines = [f"## {title}", "", note, "", f"Asked: `{path}`", ""]
    if "error" in answer:
        return [*lines, f"ERROR {answer['error']}", ""]
    payload = answer["payload"]
    lines += ["Response headers (those that could say when a rate was published):", ""]
    lines += block(answer["headers"])
    if isinstance(payload, dict) and "observations" in payload:
        rows = [(item.get("d"), item.get(SERIES, {}).get("v")) for item in payload["observations"]]
        lines += [f"Observations returned: {len(rows)}", "", "| Date | Rate (CAD per USD) |", "| :--- | :--- |"]
        lines += [f"| {date} | {value} |" for date, value in rows]
        lines += ["", "Terms the service gives:", ""] + block(payload.get("terms"))
    else:
        lines += block(payload)
    return lines


def main(output: Path) -> None:
    """Write the capture to ``output``."""
    stamp = datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC")
    lines = [
        "# CAN.2 captured Bank of Canada exchange-rate evidence",
        "",
        f"Captured {stamp} by `scripts/can_fx_capture.py`.",
        f"Source: Bank of Canada Valet, `{BASE}`, series `{SERIES}`, no key, no personal contact sent.",
        "",
    ]
    lines += section(
        "1. Series description", f"/series/{SERIES}/json", "What the series is, its unit and its frequency."
    )
    lines += section(
        "2. Newest observations",
        f"/observations/{SERIES}/json?recent={RECENT_COUNT}",
        "Which days have a rate, to see weekends and the newest date against the capture time.",
    )
    lines += section(
        "3. A range across the year-end holidays",
        f"/observations/{SERIES}/json?start_date={HOLIDAY_RANGE[0]}&end_date={HOLIDAY_RANGE[1]}",
        "Which days are missing around Christmas and New Year, which sets the longest normal gap.",
    )
    lines += section(
        "4. A range across a weekend",
        f"/observations/{SERIES}/json?start_date={WEEKEND_RANGE[0]}&end_date={WEEKEND_RANGE[1]}",
        "A plain weekend, and the answer for the day after the newest rate.",
    )
    lines += section(
        "5. A day with no observation",
        f"/observations/{SERIES}/json?start_date={NO_OBSERVATION_DAY}&end_date={NO_OBSERVATION_DAY}",
        "What the service answers for a Saturday: an empty list, or an error.",
    )
    lines += section(
        "6. The reciprocal series, if one exists",
        "/series/FXCADUSD/json",
        "Whether the Bank publishes the reverse direction as a series of its own.",
    )
    output.write_text("\n".join(lines) + "\n", encoding="utf-8")
    sys.stdout.write(f"Wrote {output}\n")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.stderr.write("usage: python scripts/can_fx_capture.py OUTPUT.md\n")
        raise SystemExit(2)
    main(Path(sys.argv[1]))
