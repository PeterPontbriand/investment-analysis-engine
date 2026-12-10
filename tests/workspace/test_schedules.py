"""The schedule rules: due instants in a named time zone, with weekdays, daylight saving and the eight-day window."""

from datetime import UTC, datetime, time

import pytest

from investment_analysis_engine.workspace.schedules import ScheduleSpec, Weekday, latest_due, next_due


def _spec(days: tuple[Weekday, ...], at: str, zone: str) -> ScheduleSpec:
    return ScheduleSpec(days, time.fromisoformat(at), zone)


def _utc(text: str) -> datetime:
    return datetime.fromisoformat(text).astimezone(UTC)


_MON_WED = (Weekday.MONDAY, Weekday.WEDNESDAY)


def test_the_weekday_numbers_follow_the_week_with_monday_first() -> None:
    assert [day.number for day in Weekday] == [0, 1, 2, 3, 4, 5, 6]
    assert Weekday.SUNDAY.value == "sun"


def test_the_next_due_instant_is_the_next_listed_day_at_the_local_time_in_utc() -> None:
    spec = _spec(_MON_WED, "09:30", "America/Toronto")
    # Thursday 2026-12-10: the next listed day is Monday 2026-12-14, 09:30 in winter time, 14:30 UTC.
    assert next_due(spec, _utc("2026-12-10T12:00:00+00:00")) == _utc("2026-12-14T14:30:00+00:00")
    # Monday before the time: the same day.
    assert next_due(spec, _utc("2026-12-14T14:29:59+00:00")) == _utc("2026-12-14T14:30:00+00:00")
    # Exactly at the time: the next one is strictly after, so Wednesday.
    assert next_due(spec, _utc("2026-12-14T14:30:00+00:00")) == _utc("2026-12-16T14:30:00+00:00")


def test_the_latest_due_instant_is_the_latest_listed_day_that_has_passed() -> None:
    spec = _spec(_MON_WED, "09:30", "America/Toronto")
    assert latest_due(spec, _utc("2026-12-10T12:00:00+00:00")) == _utc("2026-12-09T14:30:00+00:00")  # Wednesday
    assert latest_due(spec, _utc("2026-12-14T14:30:00+00:00")) == _utc("2026-12-14T14:30:00+00:00")  # at the instant
    assert latest_due(spec, _utc("2026-12-14T14:29:59+00:00")) == _utc("2026-12-09T14:30:00+00:00")


def test_a_single_day_a_week_is_found_across_the_whole_window() -> None:
    spec = _spec((Weekday.SUNDAY,), "00:00", "UTC")
    assert latest_due(spec, _utc("2026-12-10T12:00:00+00:00")) == _utc("2026-12-06T00:00:00+00:00")
    assert next_due(spec, _utc("2026-12-10T12:00:00+00:00")) == _utc("2026-12-13T00:00:00+00:00")


def test_the_local_time_keeps_its_wall_clock_across_a_change_of_daylight_saving_time() -> None:
    spec = _spec(tuple(Weekday), "09:30", "America/Toronto")
    # Daylight saving time began on 2026-03-08: 09:30 was 14:30 UTC before and is 13:30 UTC after.
    assert next_due(spec, _utc("2026-03-07T15:00:00+00:00")) == _utc("2026-03-08T13:30:00+00:00")
    assert latest_due(spec, _utc("2026-03-08T12:00:00+00:00")) == _utc("2026-03-07T14:30:00+00:00")


def test_a_local_time_that_a_change_skips_runs_with_the_offset_before_the_change() -> None:
    spec = _spec((Weekday.SUNDAY,), "02:30", "America/Toronto")
    # 02:30 does not exist on 2026-03-08; it is read with the winter offset (-05:00), which is 07:30 UTC.
    assert next_due(spec, _utc("2026-03-08T00:00:00+00:00")) == _utc("2026-03-08T07:30:00+00:00")


def test_a_local_time_that_happens_twice_runs_at_its_first_occurrence() -> None:
    spec = _spec((Weekday.SUNDAY,), "01:30", "America/Toronto")
    # 01:30 happens twice on 2026-11-01; the first is in summer time (-04:00), which is 05:30 UTC.
    assert next_due(spec, _utc("2026-11-01T00:00:00+00:00")) == _utc("2026-11-01T05:30:00+00:00")


@pytest.mark.parametrize("zone", ["UTC", "Asia/Kolkata", "Pacific/Auckland"])
def test_a_due_instant_is_strictly_after_the_instant_it_follows_in_every_zone(zone: str) -> None:
    spec = _spec(tuple(Weekday), "23:59", zone)
    after = _utc("2026-12-10T12:00:00+00:00")
    due = next_due(spec, after)
    assert after < due <= _utc("2026-12-12T12:00:00+00:00")
