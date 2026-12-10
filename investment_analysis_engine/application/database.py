"""The openers of a readiness-checked database connection for an application operation."""

from collections.abc import Iterator
from contextlib import contextmanager

from investment_analysis_engine.application.context import ApplicationContext
from investment_analysis_engine.data.repositories.readiness import ensure_database_ready
from investment_analysis_engine.data.repositories.sqlite import SQLiteDatabase
from investment_analysis_engine.data.repositories.workspaces import workspace_database


@contextmanager
def open_database(context: ApplicationContext) -> Iterator[SQLiteDatabase]:
    """Open the database of the active workspace, check that it is ready, yield it and close it.

    The active workspace is read from the user's database each time, so a switch made by another process shows at the
    next call.

    Raises:
        DatabaseError: If the database is missing, busy or not at the expected revision; the error
            passes through unchanged.
        SampleNotBuiltError: If the sample workspace is active and its working copy is missing.
    """
    database = workspace_database(context.settings, context.sample_workspace)
    try:
        ensure_database_ready(database)
        yield database
    finally:
        database.close()


@contextmanager
def open_user_database(context: ApplicationContext) -> Iterator[SQLiteDatabase]:
    """Open the user's own database whichever workspace is active, check that it is ready, yield it and close it.

    Only the operations that record or switch the active workspace use this; every other operation uses
    :func:`open_database`.

    Raises:
        DatabaseError: If the database is busy or not at the expected revision; the error passes through unchanged.
    """
    database = SQLiteDatabase(context.settings)
    try:
        ensure_database_ready(database)
        yield database
    finally:
        database.close()


__all__ = ["open_database", "open_user_database"]
