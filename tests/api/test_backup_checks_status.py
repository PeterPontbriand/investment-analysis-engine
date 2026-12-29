"""The backup checks in the engine's status: ``GET /v1/service`` of the service and of ``ian serve``."""

from pathlib import Path

from investment_analysis_engine.api.app import backup_checker_of, create_app
from investment_analysis_engine.application.context import ApplicationContext
from investment_analysis_engine.config import ProjectSettings
from investment_analysis_engine.data.repositories.backups import BackupKind, backup_folder, create_backup
from tests._migrated_database import migrated_database_url
from tests.api._support import AUTH, client_for
from tests.api.test_users_and_clients import CREDENTIAL_AUTH, service_client_for

VERSION = "9.9.9"


def _settings(folder: Path) -> ProjectSettings:
    return ProjectSettings(
        database_url=migrated_database_url(folder),
        config_dir=folder / "config",
        data_dir=folder,
        log_dir=folder / "log",
    )


def test_the_status_of_ian_serve_says_the_checks_do_not_run_and_reports_none(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    create_backup(settings, BackupKind.MANUAL, VERSION)

    with client_for(settings) as client:
        status = client.get("/v1/service", headers=AUTH).json()

    assert status["backup_checks"] == {
        "enabled": False,
        "newest_backup_at": None,
        "last_success_at": None,
        "failed": [],
    }


def test_the_status_of_the_service_reports_the_backups_and_a_failed_check(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    good = create_backup(settings, BackupKind.MANUAL, VERSION)
    bad = create_backup(settings, BackupKind.MANUAL, VERSION)
    folder = backup_folder(settings)
    assert folder is not None
    (folder / f"{bad.id}.sqlite3").write_bytes(b"this is not a database" * 400)

    with service_client_for(settings) as client:
        before = client.get("/v1/service", headers=CREDENTIAL_AUTH).json()["backup_checks"]
        checker = backup_checker_of(client.app)  # type: ignore[arg-type]
        assert checker is not None
        checker.run_once()
        after = client.get("/v1/service", headers=CREDENTIAL_AUTH).json()["backup_checks"]

    assert before["enabled"] is True
    assert before["newest_backup_at"] is not None
    assert before["last_success_at"] is None
    assert before["failed"] == []
    assert after["last_success_at"] is not None
    assert [(item["backup_id"], item["reason"]) for item in after["failed"]] == [(bad.id, "integrity_failed")]
    assert good.id not in {item["backup_id"] for item in after["failed"]}


def test_the_service_reports_the_checks_as_off_when_the_setting_says_so(tmp_path: Path) -> None:
    settings = _settings(tmp_path).model_copy(update={"backup_check_enabled": False})

    with service_client_for(settings) as client:
        status = client.get("/v1/service", headers=CREDENTIAL_AUTH).json()

    assert status["backup_checks"]["enabled"] is False


def test_only_the_service_builds_a_checker() -> None:
    context = ApplicationContext(settings=ProjectSettings(database_url="sqlite:///:memory:"))

    serve = create_app(context=context, token="t", port=1, stop_server=lambda: None)
    service = create_app(context=context, token="t", port=1, stop_server=lambda: None, clients=True)

    assert backup_checker_of(serve) is None
    assert backup_checker_of(service) is not None
