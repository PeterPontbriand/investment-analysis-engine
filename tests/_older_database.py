"""A database one revision step behind the current one, holding a row of data, for the tests of an upgrade."""

from pathlib import Path

from investment_analysis_engine.config import ProjectSettings
from investment_analysis_engine.data.repositories import migrations
from investment_analysis_engine.data.repositories.sqlite import SQLiteDatabase

OLDER_REVISION = "0001_persistence"
"""The revision :func:`older_database_settings` leaves the database at."""

RETAINED_KEY = "retained_test_value"
"""The key of the row the older database holds, which an upgrade or a restore must keep."""


def older_database_settings(folder: Path, name: str = "older.sqlite3") -> ProjectSettings:
    """Create a database called ``name`` at :data:`OLDER_REVISION` in ``folder`` and return the settings naming it."""
    settings = ProjectSettings(database_url=f"sqlite:///{(folder / name).as_posix()}")
    database = SQLiteDatabase(settings)
    try:
        with database.transaction() as connection:
            migrations.upgrade_database_revision(connection, migrations.migration_resources(), OLDER_REVISION)
            connection.exec_driver_sql(f"INSERT INTO schema_metadata VALUES ('{RETAINED_KEY}', 42)")
    finally:
        database.close()
    return settings
