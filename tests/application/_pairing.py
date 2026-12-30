"""Pair a second Engine with a running host in one call, confirming the number on both sides."""

from pathlib import Path

from investment_analysis_engine.application.group import GroupState, open_pairing
from investment_analysis_engine.application.group_join import collect_join, start_join
from investment_analysis_engine.application.group_pairing import decide
from tests.application._lan_server import RunningLan


def pair(joiner: Path, running: RunningLan, *, name: str = "laptop") -> GroupState:
    """Join the group of ``running`` from the settings folder ``joiner``."""
    open_pairing(running.folder)
    pending = start_join(joiner, address=running.address, port=running.port, name=name)
    decide(running.folder, pending.request_id, accept=True)
    state = collect_join(joiner, pending)
    assert state is not None
    return state
