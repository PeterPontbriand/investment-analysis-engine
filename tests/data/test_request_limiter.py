"""The request limiter spaces requests across callers that share one state file; no network."""

import logging
import multiprocessing
import time
from collections.abc import Callable
from pathlib import Path

import pytest

from investment_analysis_engine.application.context import ApplicationContext
from investment_analysis_engine.application.providers import (
    build_provider_clients,
    build_sec_edgar_adapter,
    sec_request_limiter,
)
from investment_analysis_engine.application.service_store import load_store
from investment_analysis_engine.application.users import set_name_and_email
from investment_analysis_engine.config import ProjectSettings
from investment_analysis_engine.data.provider_checks import SecTransport
from investment_analysis_engine.data.request_limiter import RequestLimiter, limited, limiter_state_path
from investment_analysis_engine.data.sec_edgar.request_rate import SEC_EDGAR_REQUESTS_PER_SECOND


class _Time:
    """A clock that moves only when a limiter sleeps, so no test waits for real time."""

    def __init__(self, start: float = 1_000.0) -> None:
        self.now = start
        self.sleeps: list[float] = []

    def clock(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds


def _limiter(path: Path, fake: _Time, rate: float = 5.0) -> RequestLimiter:
    return RequestLimiter(path, requests_per_second=rate, clock=fake.clock, sleep=fake.sleep)


def test_the_first_request_starts_at_once_and_later_ones_are_spaced(tmp_path: Path) -> None:
    fake = _Time()
    limiter = _limiter(tmp_path / "limiters" / "p.state", fake)

    starts = []
    for _ in range(4):
        limiter.wait_for_slot()
        starts.append(fake.now)

    assert starts == pytest.approx([1_000.0, 1_000.2, 1_000.4, 1_000.6])


def test_two_limiters_on_one_file_share_one_rate(tmp_path: Path) -> None:
    fake = _Time()
    first = _limiter(tmp_path / "p.state", fake)
    second = _limiter(tmp_path / "p.state", fake)

    starts = []
    for limiter in (first, second, first, second):
        limiter.wait_for_slot()
        starts.append(fake.now)

    assert starts == pytest.approx([1_000.0, 1_000.2, 1_000.4, 1_000.6])


def test_limiters_on_different_files_do_not_slow_each_other(tmp_path: Path) -> None:
    fake = _Time()
    first = _limiter(tmp_path / "a.state", fake)
    second = _limiter(tmp_path / "b.state", fake)

    first.wait_for_slot()
    second.wait_for_slot()

    assert fake.sleeps == []


def test_idle_time_does_not_build_up_a_burst(tmp_path: Path) -> None:
    fake = _Time()
    limiter = _limiter(tmp_path / "p.state", fake)
    limiter.wait_for_slot()

    fake.now += 3_600.0
    limiter.wait_for_slot()
    limiter.wait_for_slot()

    assert fake.sleeps == pytest.approx([0.2])


def test_a_reservation_far_in_the_future_is_taken_as_a_clock_that_moved_back(tmp_path: Path) -> None:
    fake = _Time()
    path = tmp_path / "p.state"
    path.write_text(repr(fake.now + 86_400.0), encoding="utf-8")

    _limiter(path, fake).wait_for_slot()

    assert fake.sleeps == []


@pytest.mark.parametrize("content", ["", "not a number", "nan-ish\x00"])
def test_an_unreadable_state_starts_again(tmp_path: Path, content: str) -> None:
    fake = _Time()
    path = tmp_path / "p.state"
    path.write_text(content, encoding="utf-8")

    _limiter(path, fake).wait_for_slot()

    assert fake.sleeps == []


def test_an_unusable_state_folder_spaces_this_process_and_warns_once(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    blocker = tmp_path / "blocker"
    blocker.write_text("a file, not a folder", encoding="utf-8")
    fake = _Time()
    limiter = _limiter(blocker / "p.state", fake)

    with caplog.at_level(logging.WARNING):
        for _ in range(3):
            limiter.wait_for_slot()

    assert fake.sleeps == pytest.approx([0.2, 0.2])
    assert len([record for record in caplog.records if "cannot be used" in record.message]) == 1


def test_a_rate_that_is_not_positive_is_refused(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="positive"):
        RequestLimiter(tmp_path / "p.state", requests_per_second=0)


def test_limited_waits_for_a_slot_before_each_call_and_keeps_the_arguments(tmp_path: Path) -> None:
    fake = _Time()
    limiter = _limiter(tmp_path / "p.state", fake)

    def fetch(url: str, *, headers: str) -> str:
        """Fetch."""
        return f"{url}|{headers}"

    wrapped = limited(fetch, limiter)

    assert wrapped("u1", headers="h") == "u1|h"
    assert wrapped("u2", headers="h") == "u2|h"
    assert fake.sleeps == pytest.approx([0.2])
    assert wrapped.__doc__ == "Fetch."


def _worker(path: str, rate: float, count: int, queue: "multiprocessing.Queue[float]") -> None:
    limiter = RequestLimiter(Path(path), requests_per_second=rate)
    for _ in range(count):
        limiter.wait_for_slot()
        queue.put(time.time())


def test_separate_processes_share_one_rate(tmp_path: Path) -> None:
    rate = 40.0
    spacing = 1.0 / rate
    context = multiprocessing.get_context("spawn")
    queue: multiprocessing.Queue[float] = context.Queue()
    path = str(tmp_path / "limiters" / "p.state")
    processes = [context.Process(target=_worker, args=(path, rate, 6, queue)) for _ in range(3)]
    for process in processes:
        process.start()
    stamps = sorted(queue.get(timeout=30) for _ in range(18))
    for process in processes:
        process.join(timeout=30)
    queue.close()
    queue.join_thread()

    assert all(process.exitcode == 0 for process in processes)
    # A single gap is not checked: stamps are taken after the wait, so a process that wakes late can stamp within
    # microseconds of the next one on a loaded runner. The span of all stamps shows that the processes share one rate.
    assert stamps[-1] - stamps[0] >= spacing * 17 * 0.8


def test_the_sec_share_is_half_of_the_sec_limit() -> None:
    assert SEC_EDGAR_REQUESTS_PER_SECOND == 5


def test_the_sec_limiter_lives_in_the_data_folder(isolated_cli_settings: ProjectSettings) -> None:
    context = ApplicationContext(settings=isolated_cli_settings)

    assert limiter_state_path(isolated_cli_settings.data_dir, "sec_edgar").parent == (
        isolated_cli_settings.data_dir / "limiters"
    )
    first, second = sec_request_limiter(context), sec_request_limiter(context)
    assert first is not second  # each call builds a limiter; the file is what is shared


@pytest.mark.usefixtures("stub_yahoo_identity_metadata")
def test_every_sec_transport_of_the_composition_waits_for_the_limiter(
    isolated_cli_settings: ProjectSettings, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = isolated_cli_settings.config_dir
    set_name_and_email(folder, load_store(folder).administrator().user_id, "Someone", "someone@example.com")
    waits: list[int] = []
    monkeypatch.setattr(RequestLimiter, "wait_for_slot", lambda _self: waits.append(1))
    context = ApplicationContext(settings=isolated_cli_settings)

    adapter = build_sec_edgar_adapter(context)
    transport = build_provider_clients(context).sec
    assert isinstance(transport, SecTransport)
    fetchers: list[Callable[..., object]] = [
        adapter._fetch_json,  # noqa: SLF001
        adapter._filing_fetcher,  # noqa: SLF001
        adapter._header_fetcher,  # noqa: SLF001
        adapter._cover_fetcher,  # noqa: SLF001
        adapter._instance_fetcher,  # noqa: SLF001
        transport.json_fetcher,
    ]
    for fetcher in fetchers:
        with pytest.raises(Exception):  # noqa: B017, PT011 - the call is refused or fails; only the wait matters
            fetcher("not a url")

    assert len(waits) == 6


def test_a_slot_too_far_ahead_is_refused_and_not_reserved(tmp_path: Path) -> None:
    fake = _Time()
    limiter = _limiter(tmp_path / "p.state", fake, rate=0.25)

    assert limiter.try_wait_for_slot(5.0)
    assert limiter.try_wait_for_slot(5.0)
    assert fake.sleeps == [4.0]
    fake.now -= 2.0
    assert not limiter.try_wait_for_slot(5.0)
    fake.now += 2.0
    assert limiter.try_wait_for_slot(5.0)
    assert fake.sleeps == [4.0, 4.0]
