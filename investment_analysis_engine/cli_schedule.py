"""The ``schedule`` command group: when the engine service refreshes a watchlist on its own.

A schedule names the days of the week, a local time and a time zone. It is stored with the watchlist, in the
workspace the command works in. The engine service starts the scheduled refreshes, and only while it runs, only for
the workspace ``default``, and at most once a day for each watchlist; a run missed while the service was off runs once
at the next start when it is less than 24 hours late.
"""

from datetime import datetime
from typing import Annotated, Final

import typer

from investment_analysis_engine.application.schedules import (
    get_schedule,
    list_schedules,
    remove_schedule,
    set_schedule,
)
from investment_analysis_engine.application.watchlists import PageQueryNames, check_page
from investment_analysis_engine.cli_support import (
    application_context,
    document_json,
    parameter_failures,
    watchlist_action,
    workspace_failures,
)
from investment_analysis_engine.core.clock import utc_now
from investment_analysis_engine.workspace.schedules import Schedule
from investment_analysis_engine.workspace.watchlists import (
    WATCHLIST_PAGE_DEFAULT_LIMIT,
    WATCHLIST_PAGE_MAX_LIMIT,
    WatchlistName,
)
from investment_analysis_engine.workspace_documents.schedules import (
    build_schedule_document,
    build_schedule_list_document,
)

schedule_app = typer.Typer(help="Show, set or remove the schedule on which the engine service refreshes a watchlist.")

_JSON_OPTION: Final = typer.Option("--json", help="Emit the schedule document.")
_WATCHLIST_ARGUMENT: Final = typer.Argument(help="Watchlist name.")
_SET_PARAMETERS: Final = {"days": "--days", "local_time": "--local-time", "time_zone": "--time-zone"}


_RESULT_TEXT: Final = {
    "started": "a refresh started",
    "skipped_late": "skipped, 24 hours or more late",
    "not_started": "the refresh could not start",
}


def _line(schedule: Schedule, now: datetime) -> str:
    document = build_schedule_document(schedule, now)
    days = ",".join(document.days)
    line = (
        f"{document.watchlist_name}: {days} at {document.local_time} {document.time_zone}; "
        f"next run {document.next_run_at.isoformat(timespec='minutes')}"
    )
    if document.last_due_at is None or document.last_due_result is None:
        return line
    last = f"last due {document.last_due_at.isoformat(timespec='minutes')}: {_RESULT_TEXT[document.last_due_result]}"
    if document.last_refresh_id is not None:
        last = f"{last} (refresh {document.last_refresh_id})"
    return f"{line}; {last}"


def _report(schedule: Schedule, *, json_output: bool, now: datetime) -> None:
    if json_output:
        typer.echo(document_json(build_schedule_document(schedule, now)))
    else:
        typer.echo(_line(schedule, now))


_PAGE_QUERY_NAMES = PageQueryNames(limit="--limit", offset="--offset")


@schedule_app.command("list")
def schedule_list(
    *,
    limit: Annotated[
        int, typer.Option("--limit", help=f"Maximum rows (1-{WATCHLIST_PAGE_MAX_LIMIT}).")
    ] = WATCHLIST_PAGE_DEFAULT_LIMIT,
    offset: Annotated[int, typer.Option("--offset", help="Rows to skip.")] = 0,
    json_output: Annotated[bool, _JSON_OPTION] = False,
) -> None:
    """List the schedules of the watchlists that have one, one page at a time."""
    with parameter_failures(json_output=json_output):
        check_page(_PAGE_QUERY_NAMES, limit=limit, offset=offset)
    with workspace_failures("schedule list", json_output=json_output):
        schedules, has_more = list_schedules(application_context(), limit=limit, offset=offset)
    now = utc_now()
    if json_output:
        typer.echo(document_json(build_schedule_list_document(schedules, now, has_more=has_more)))
        return
    if not schedules:
        typer.echo(
            "No watchlist has a schedule. Set one with `ian schedule set`." if offset == 0 else "No more schedules."
        )
        return
    for schedule in schedules:
        typer.echo(_line(schedule, now))
    if has_more:
        typer.echo(f"More schedules follow; show them with --offset {offset + len(schedules)}.")


@schedule_app.command("show")
def schedule_show(
    watchlist: Annotated[str, _WATCHLIST_ARGUMENT], *, json_output: Annotated[bool, _JSON_OPTION] = False
) -> None:
    """Show the schedule of one watchlist."""
    with workspace_failures("schedule show", json_output=json_output):
        schedule = get_schedule(application_context(), WatchlistName(watchlist))
    _report(schedule, json_output=json_output, now=utc_now())


@schedule_app.command("set")
def schedule_set(
    watchlist: Annotated[str, _WATCHLIST_ARGUMENT],
    *,
    days: Annotated[
        str,
        typer.Option("--days", help="Days of the week, separated by commas: mon, tue, wed, thu, fri, sat, sun."),
    ],
    local_time: Annotated[str, typer.Option("--local-time", help="Time of day, HH:MM on a 24-hour clock.")],
    time_zone: Annotated[
        str, typer.Option("--time-zone", help="Time zone the time is read in, such as America/Toronto or UTC.")
    ],
    json_output: Annotated[bool, _JSON_OPTION] = False,
) -> None:
    """Set the schedule of a watchlist, or replace it.

    The engine service refreshes the watchlist on those days at that time, while the service runs.
    """
    with watchlist_action("schedule set", _SET_PARAMETERS, json_output=json_output):
        schedule = set_schedule(
            application_context(),
            WatchlistName(watchlist),
            days=[day for day in days.split(",") if day.strip()],
            local_time=local_time,
            time_zone=time_zone,
        )
    _report(schedule, json_output=json_output, now=utc_now())


@schedule_app.command("remove")
def schedule_remove(
    watchlist: Annotated[str, _WATCHLIST_ARGUMENT], *, json_output: Annotated[bool, _JSON_OPTION] = False
) -> None:
    """Remove the schedule of a watchlist. Refreshes already started are not affected."""
    with workspace_failures("schedule remove", json_output=json_output):
        schedule = remove_schedule(application_context(), WatchlistName(watchlist))
    if json_output:
        typer.echo(document_json(build_schedule_document(schedule, utc_now())))
    else:
        typer.echo(f"Removed the schedule of watchlist {schedule.watchlist_name!r}.")


def register(app: typer.Typer) -> None:
    """Register the ``schedule`` group on the root Typer app."""
    app.add_typer(schedule_app, name="schedule")


__all__ = ["register", "schedule_app"]
