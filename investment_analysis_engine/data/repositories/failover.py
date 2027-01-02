"""The failover counter: the number that rises by one each time a computer becomes the Engine host.

It is kept in one small file in the settings folder, and every backup records the value it had when the backup was
made. A computer that was never the Engine host has no file and reads zero.
"""

import json
import os
from typing import Final

from investment_analysis_engine.config import ProjectSettings

FAILOVER_FILE_NAME: Final = "failover.json"
"""The file of the settings folder that holds the counter."""


def read_failover_counter(settings: ProjectSettings) -> int:
    """Return the counter, or zero when the file does not exist or cannot be read."""
    try:
        return int(json.loads((settings.config_dir / FAILOVER_FILE_NAME).read_text(encoding="utf-8"))["counter"])
    except (OSError, ValueError, KeyError, TypeError):
        return 0


def write_failover_counter(settings: ProjectSettings, counter: int) -> None:
    """Keep the counter.

    Raises:
        OSError: If the file cannot be written.
    """
    settings.config_dir.mkdir(parents=True, exist_ok=True)
    path = settings.config_dir / FAILOVER_FILE_NAME
    pending = path.with_name(f"{path.name}.partial")
    pending.write_text(json.dumps({"schema_version": 1, "counter": counter}, ensure_ascii=False), encoding="utf-8")
    os.replace(pending, path)


__all__ = ["FAILOVER_FILE_NAME", "read_failover_counter", "write_failover_counter"]
