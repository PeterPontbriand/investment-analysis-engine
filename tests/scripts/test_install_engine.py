"""Tests for the engine install script, with a fake ``uv`` and a fake engine so that no network or install is used."""

from __future__ import annotations

import hashlib
import json
import os
import sys
from collections.abc import Sequence
from pathlib import Path

import pytest

from investment_analysis_engine.application.engine_uninstall import (
    PROFILE_END,
    PROFILE_START,
    remove_profile_entries,
)
from investment_analysis_engine.config.user_folders import user_runtime_folder
from scripts import install_engine as ie

VERSION = "0.2.0a14"


class FakeUserPath:
    """A stand-in for the Windows registry value."""

    def __init__(self, value: str | None = None) -> None:
        """Start with ``value``, or with no ``Path`` value."""
        self.value = value

    def get(self) -> tuple[str, int] | None:
        return None if self.value is None else (self.value, 2)

    def set(self, value: str, kind: int) -> None:
        assert kind == 2
        self.value = value


class Fake:
    """Plays ``uv`` and the installed ``ian`` for the script and records what it was asked."""

    def __init__(self, windows: bool = False) -> None:
        """Start with no service running."""
        self.windows = windows
        self.calls: list[list[str]] = []
        self.running_version: str | None = None
        self.login = False
        self.busy = 0
        self.fail_pip_on: str | None = None
        self.uninstalled = False
        self.uv_version = "0.12.9"
        self.pythonw_subsystem = ie.WINDOWS_GUI_SUBSYSTEM

    def __call__(self, command: Sequence[str | Path], _env: object) -> ie.Outcome:
        parts = [str(part) for part in command]
        self.calls.append(parts)
        if parts[0].endswith("uv"):
            return self._uv(parts)
        return self._ian(parts)

    def _uv(self, parts: list[str]) -> ie.Outcome:
        if parts[1] == "--version":
            return ie.Outcome(0, f"uv {self.uv_version} (stub 2026-01-01)\n", "")
        if parts[1] == "venv":
            folder = Path(parts[-1])
            scripts = folder / ("Scripts" if self.windows else "bin")
            scripts.mkdir(parents=True)
            suffix = ".exe" if self.windows else ""
            (scripts / f"python{suffix}").write_text("", encoding="utf-8")
            if self.windows and folder.name == "venv":
                (scripts / "pythonw.exe").write_bytes(windows_program(self.pythonw_subsystem))
            name = "ian-mcp" if folder.name == "mcp" else "ian"
            (scripts / f"{name}{suffix}").write_text("", encoding="utf-8")
            return ie.Outcome(0, "", "")
        if self.fail_pip_on is not None and self.fail_pip_on in parts[-1]:
            return ie.Outcome(2, "", "error: hash mismatch\n")
        return ie.Outcome(0, "", "")

    def _ian(self, parts: list[str]) -> ie.Outcome:  # noqa: PLR0911
        install = Path(parts[0]).parents[2].name
        version = install.rsplit("-", 1)[0]
        tail = parts[1:]
        if tail[:2] == ["about", "--json"]:
            return ie.Outcome(0, json.dumps({"engine_version": version}, ensure_ascii=False), "")
        if tail[:2] == ["service", "status"]:
            service = {"engine_version": self.running_version} if self.running_version else None
            document = {"running": self.running_version is not None, "login_start": self.login, "service": service}
            return ie.Outcome(0, json.dumps(document, ensure_ascii=False), "")
        if tail[:2] == ["service", "stop"]:
            if self.busy:
                return ie.Outcome(1, json.dumps({"error": {"code": "operation_in_progress"}}, ensure_ascii=False), "")
            self.running_version = None
            return ie.Outcome(0, "{}", "")
        if tail[:2] == ["service", "start"]:
            self.running_version = version
            return ie.Outcome(0, "{}", "")
        if tail[:2] == ["service", "enable"]:
            self.login = True
            return ie.Outcome(0, "{}", "")
        if tail[:2] == ["service", "uninstall"]:
            self.uninstalled = True
            return ie.Outcome(0, json.dumps({"runtime_folder_removed": True}, ensure_ascii=False), "")
        raise AssertionError(parts)


def windows_program(subsystem: int) -> bytes:
    """Return the smallest header that :func:`ie.pe_subsystem` reads, with ``subsystem`` set."""
    header = bytearray(0x40 + 4 + 20 + 70)
    header[0x3C:0x40] = (0x40).to_bytes(4, "little")
    header[0x40:0x44] = b"PE\0\0"
    header[0x40 + 4 + 20 + 68 : 0x40 + 4 + 20 + 70] = subsystem.to_bytes(2, "little")
    return bytes(header)


def make_context(tmp_path: Path, fake: Fake, *, windows: bool = False) -> ie.Context:
    home = tmp_path / "home"
    home.mkdir(exist_ok=True)
    return ie.Context(
        runtime=tmp_path / "runtime",
        home=home,
        windows=windows,
        uv="uv",
        run=fake,
        user_path=lambda: ctx_registry,
        sleep=lambda _seconds: None,
        shell="/bin/zsh",
    )


ctx_registry = FakeUserPath()


def make_release(folder: Path, version: str = VERSION, *, adapter: bool = True) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    files = {f"investment_analysis_engine-{version}-py3-none-any.whl": "engine", "requirements.txt": "reqs"}
    if adapter:
        files[f"investment_analysis_mcp-{version}-py3-none-any.whl"] = "adapter"
        files["requirements-mcp.txt"] = "mcp reqs"
    lines = []
    for name, text in files.items():
        (folder / name).write_text(text, encoding="utf-8")
        lines.append(f"{hashlib.sha256(text.encode()).hexdigest()}  {name}\n")
    (folder / "SHA256SUMS").write_text("".join(lines), encoding="utf-8")
    return folder


def run_install(  # noqa: PLR0913
    ctx: ie.Context,
    release: Path,
    *,
    adapter: bool = False,
    login: bool = True,
    wait: bool = False,
    update: bool = False,
    without_login: bool = False,
) -> dict[str, object]:
    return ie.install(
        ctx,
        ie.check_release_folder(release),
        adapter=adapter,
        login_start=login,
        wait=wait,
        update=update,
        start_without_login=without_login,
    )


def test_fresh_install_writes_everything_and_starts_the_service(tmp_path: Path) -> None:
    fake = Fake()
    ctx = make_context(tmp_path, fake)
    result = run_install(ctx, make_release(tmp_path / "rel"))
    assert result["install"] == f"{VERSION}-1"
    marker = json.loads(ctx.marker.read_text(encoding="utf-8"))
    assert marker["install"] == f"{VERSION}-1"
    assert marker["engine_version"] == VERSION
    assert set(marker) == {"install", "engine_version", "wheel_sha256", "requirements_sha256"}
    shim = (ctx.bin_dir / "ian").read_text(encoding="utf-8")
    assert shim == f'#!/bin/sh\nexec "$(dirname "$0")/../installs/{VERSION}-1/venv/bin/ian" "$@"\n'
    if os.name == "posix":  # Windows has no execute bit
        assert (ctx.bin_dir / "ian").stat().st_mode & 0o111
    assert not (ctx.bin_dir / "ian-mcp").exists()
    assert fake.running_version == VERSION
    assert fake.login is True
    steps = [call[1] for call in fake.calls if call[0] == "uv"]
    assert steps == ["--version", "venv", "pip", "pip"]
    pip = [call for call in fake.calls if call[0] == "uv" and call[1] == "pip"]
    assert "--require-hashes" in pip[0]
    assert "--no-deps" in pip[1]


def test_a_uv_older_than_the_minimum_is_refused_and_nothing_is_built(tmp_path: Path) -> None:
    fake = Fake()
    fake.uv_version = "0.11.32"
    ctx = make_context(tmp_path, fake)
    with pytest.raises(ie.InstallError, match="update the installer first"):
        run_install(ctx, make_release(tmp_path / "rel"))
    assert not any(call[1] == "venv" for call in fake.calls if call[0].endswith("uv"))
    assert not (ctx.installs_dir / f"{VERSION}-1").exists()


def test_the_minimum_uv_itself_is_accepted(tmp_path: Path) -> None:
    fake = Fake()
    fake.uv_version = ".".join(str(part) for part in ie.MINIMUM_UV)
    run_install(make_context(tmp_path, fake), make_release(tmp_path / "rel"))


def test_a_console_pythonw_on_windows_is_refused_and_the_new_folder_is_deleted(tmp_path: Path) -> None:
    fake = Fake(windows=True)
    fake.pythonw_subsystem = 3
    ctx = make_context(tmp_path, fake, windows=True)
    with pytest.raises(ie.InstallError, match="console window"):
        run_install(ctx, make_release(tmp_path / "rel"))
    assert not (ctx.installs_dir / f"{VERSION}-1").exists()


def test_a_windowless_pythonw_on_windows_is_accepted(tmp_path: Path) -> None:
    fake = Fake(windows=True)
    run_install(make_context(tmp_path, fake, windows=True), make_release(tmp_path / "rel"))


def test_pe_subsystem_reads_the_header_and_refuses_other_files(tmp_path: Path) -> None:
    program = tmp_path / "program.exe"
    program.write_bytes(windows_program(3))
    assert ie.pe_subsystem(program) == 3
    program.write_bytes(b"\0" * 200)
    with pytest.raises(ie.InstallError, match="not a Windows program"):
        ie.pe_subsystem(program)


def test_no_login_start_on_a_fresh_install(tmp_path: Path) -> None:
    fake = Fake()
    run_install(make_context(tmp_path, fake), make_release(tmp_path / "rel"), login=False)
    assert fake.login is False


def test_start_without_login_is_passed_to_the_enable_command_only_when_asked(tmp_path: Path) -> None:
    for name in ("plain", "asked"):
        (tmp_path / name).mkdir()
    plain = Fake()
    run_install(make_context(tmp_path / "plain", plain), make_release(tmp_path / "plain-rel"))
    asked = Fake()
    run_install(make_context(tmp_path / "asked", asked), make_release(tmp_path / "asked-rel"), without_login=True)

    assert [call[1:] for call in plain.calls if call[1:3] == ["service", "enable"]] == [["service", "enable", "--json"]]
    assert [call[1:] for call in asked.calls if call[1:3] == ["service", "enable"]] == [
        ["service", "enable", "--json", "--start-without-login"]
    ]


def test_update_installs_beside_stops_switches_and_removes_the_old_install(tmp_path: Path) -> None:
    fake = Fake()
    ctx = make_context(tmp_path, fake)
    run_install(ctx, make_release(tmp_path / "one", "0.2.0a13"))
    result = run_install(ctx, make_release(tmp_path / "two"), update=True)
    assert result["install"] == f"{VERSION}-1"
    assert result["old_installs_removed"] == 1
    assert sorted(path.name for path in ctx.installs_dir.iterdir()) == [f"{VERSION}-1"]
    assert fake.running_version == VERSION
    assert any("--when-idle" in call for call in fake.calls)
    assert json.loads(ctx.marker.read_text(encoding="utf-8"))["engine_version"] == VERSION


def test_update_keeps_the_start_at_login_choice_and_the_adapter(tmp_path: Path) -> None:
    fake = Fake()
    ctx = make_context(tmp_path, fake)
    run_install(ctx, make_release(tmp_path / "one", "0.2.0a13"), adapter=True, login=False)
    assert fake.login is False
    run_install(ctx, make_release(tmp_path / "two"), update=True)
    assert fake.login is False
    assert (ctx.bin_dir / "ian-mcp").is_file()
    assert (ctx.installs_dir / f"{VERSION}-1" / "mcp" / "bin" / "ian-mcp").is_file()


def test_the_same_version_again_makes_the_next_install_folder(tmp_path: Path) -> None:
    ctx = make_context(tmp_path, Fake())
    release = make_release(tmp_path / "rel")
    run_install(ctx, release)
    result = run_install(ctx, release)
    assert result["install"] == f"{VERSION}-2"
    assert [path.name for path in ctx.installs_dir.iterdir()] == [f"{VERSION}-2"]


def test_an_older_version_is_refused_and_nothing_changes(tmp_path: Path) -> None:
    ctx = make_context(tmp_path, Fake())
    run_install(ctx, make_release(tmp_path / "new"))
    before = ctx.marker.read_text(encoding="utf-8")
    with pytest.raises(ie.InstallError, match="older than the installed"):
        run_install(ctx, make_release(tmp_path / "old", "0.2.0a13"))
    assert ctx.marker.read_text(encoding="utf-8") == before
    assert [path.name for path in ctx.installs_dir.iterdir()] == [f"{VERSION}-1"]


def test_update_without_an_install_is_refused(tmp_path: Path) -> None:
    with pytest.raises(ie.InstallError, match="Use the install command"):
        run_install(make_context(tmp_path, Fake()), make_release(tmp_path / "rel"), update=True)


def test_a_failed_step_deletes_the_new_folder_and_keeps_the_old_install(tmp_path: Path) -> None:
    fake = Fake()
    ctx = make_context(tmp_path, fake)
    run_install(ctx, make_release(tmp_path / "one", "0.2.0a13"))
    fake.fail_pip_on = f"investment_analysis_engine-{VERSION}"
    with pytest.raises(ie.InstallError, match="hash mismatch"):
        run_install(ctx, make_release(tmp_path / "two"), update=True)
    assert [path.name for path in ctx.installs_dir.iterdir()] == ["0.2.0a13-1"]
    assert json.loads(ctx.marker.read_text(encoding="utf-8"))["install"] == "0.2.0a13-1"
    assert fake.running_version == "0.2.0a13"


def test_a_refresh_in_progress_stops_the_update_with_exit_code_3(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    fake = Fake()
    ctx = make_context(tmp_path, fake)
    run_install(ctx, make_release(tmp_path / "one", "0.2.0a13"))
    fake.busy = 1
    ctx.emit_json = True
    make_release(tmp_path / "two")
    code = ie.main(["--json", "update", "--release-dir", str(tmp_path / "two")], context=ctx)
    assert code == 3
    assert json.loads(capsys.readouterr().out.splitlines()[-1])["reason"] == "refresh_in_progress"
    assert [path.name for path in ctx.installs_dir.iterdir()] == ["0.2.0a13-1"]
    assert fake.running_version == "0.2.0a13"


def test_wait_polls_until_the_refresh_has_ended(tmp_path: Path) -> None:
    fake = Fake()
    ctx = make_context(tmp_path, fake)
    run_install(ctx, make_release(tmp_path / "one", "0.2.0a13"))
    fake.busy = 1
    sleeps: list[float] = []

    def sleep(seconds: float) -> None:
        sleeps.append(seconds)
        fake.busy = 0

    ctx.sleep = sleep
    run_install(ctx, make_release(tmp_path / "two"), wait=True, update=True)
    assert sleeps == [5.0]
    assert fake.running_version == VERSION


def test_a_changed_file_is_refused_before_anything_is_installed(tmp_path: Path) -> None:
    release = make_release(tmp_path / "rel")
    (release / "requirements.txt").write_text("changed", encoding="utf-8")
    with pytest.raises(ie.InstallError, match="does not match its checksum"):
        ie.check_release_folder(release)


def test_a_release_without_the_engine_wheel_is_refused(tmp_path: Path) -> None:
    release = make_release(tmp_path / "rel")
    sums = (release / "SHA256SUMS").read_text(encoding="utf-8").splitlines(keepends=True)
    (release / "SHA256SUMS").write_text("".join(line for line in sums if "engine-" not in line), encoding="utf-8")
    with pytest.raises(ie.InstallError, match="lacks the engine's wheel"):
        ie.check_release_folder(release)


def test_a_file_the_checksums_do_not_list_is_not_used(tmp_path: Path) -> None:
    release = make_release(tmp_path / "rel", adapter=False)
    (release / f"investment_analysis_mcp-{VERSION}-py3-none-any.whl").write_text("x", encoding="utf-8")
    assert ie.check_release_folder(release).adapter_wheel is None


def test_the_profile_block_matches_what_the_engine_removes(tmp_path: Path) -> None:
    ctx = make_context(tmp_path, Fake())
    (ctx.home / ".bashrc").write_text("export A=1\n", encoding="utf-8")
    assert ie.add_path_entry(ctx) == [str(ctx.home / ".bashrc")]
    text = (ctx.home / ".bashrc").read_text(encoding="utf-8")
    assert text == f'export A=1\n\n{PROFILE_START}\nexport PATH="{ctx.runtime / "bin"}:$PATH"\n{PROFILE_END}\n'
    assert ie.add_path_entry(ctx) == []
    assert (ctx.home / ".bashrc").read_text(encoding="utf-8").count(PROFILE_START) == 1
    assert remove_profile_entries(ctx.home) is True
    assert (ctx.home / ".bashrc").read_text(encoding="utf-8") == "export A=1\n"


def test_the_script_and_the_engine_use_the_same_markers() -> None:
    assert (ie.PROFILE_START, ie.PROFILE_END) == (PROFILE_START, PROFILE_END)


def test_without_a_profile_file_the_script_makes_one_and_for_zsh_a_second(tmp_path: Path) -> None:
    ctx = make_context(tmp_path, Fake())
    ie.add_path_entry(ctx)
    assert (ctx.home / ".profile").is_file()
    assert (ctx.home / ".zprofile").is_file()
    assert sorted(ie.remove_path_entry(ctx)) == sorted([str(ctx.home / ".profile"), str(ctx.home / ".zprofile")])
    assert PROFILE_START not in (ctx.home / ".profile").read_text(encoding="utf-8")


def test_a_changed_runtime_folder_replaces_the_block(tmp_path: Path) -> None:
    ctx = make_context(tmp_path, Fake())
    (ctx.home / ".profile").write_text(
        f'{PROFILE_START}\nexport PATH="/old/bin:$PATH"\n{PROFILE_END}\n', encoding="utf-8"
    )
    ie.add_path_entry(ctx)
    text = (ctx.home / ".profile").read_text(encoding="utf-8")
    assert "/old/bin" not in text
    assert str(ctx.runtime / "bin") in text
    assert text.count(PROFILE_START) == 1


def test_windows_path_entry_is_added_once_and_removed(tmp_path: Path) -> None:
    registry = FakeUserPath("C:\\Tools;C:\\Other")
    ctx = make_context(tmp_path, Fake(windows=True), windows=True)
    ctx.user_path = lambda: registry
    assert ie.add_path_entry(ctx)
    assert registry.value == f"C:\\Tools;C:\\Other;{ctx.bin_dir}"
    assert ie.add_path_entry(ctx) == []
    assert ie.remove_path_entry(ctx)
    assert registry.value == "C:\\Tools;C:\\Other"
    assert ie.remove_path_entry(ctx) == []


def test_windows_shims_and_executables(tmp_path: Path) -> None:
    fake = Fake(windows=True)
    ctx = make_context(tmp_path, fake, windows=True)
    ctx.user_path = FakeUserPath
    run_install(ctx, make_release(tmp_path / "rel"), adapter=True)
    text = (ctx.bin_dir / "ian.cmd").read_bytes().decode("utf-8")
    assert text == f'@echo off\r\n"%~dp0..\\installs\\{VERSION}-1\\venv\\Scripts\\ian.exe" %*\r\n'
    assert (ctx.bin_dir / "ian-mcp.cmd").is_file()


def test_adapter_add_and_remove(tmp_path: Path) -> None:
    ctx = make_context(tmp_path, Fake())
    release = make_release(tmp_path / "rel")
    run_install(ctx, release)
    result = ie.adapter_add(ctx, ie.check_release_folder(release))
    assert result["next"] == "ian-mcp setup"
    assert "mcp/bin/ian-mcp" in (ctx.bin_dir / "ian-mcp").read_text(encoding="utf-8")
    ie.adapter_remove(ctx)
    assert not (ctx.bin_dir / "ian-mcp").exists()
    assert not (ctx.installs_dir / f"{VERSION}-1" / "mcp").exists()


def test_adapter_add_refuses_a_release_of_another_version(tmp_path: Path) -> None:
    ctx = make_context(tmp_path, Fake())
    run_install(ctx, make_release(tmp_path / "rel"))
    with pytest.raises(ie.InstallError, match="does not match the installed engine"):
        ie.adapter_add(ctx, ie.check_release_folder(make_release(tmp_path / "other", "0.2.0a15")))


def test_install_with_adapter_needs_the_adapter_files(tmp_path: Path) -> None:
    ctx = make_context(tmp_path, Fake())
    with pytest.raises(ie.InstallError, match="no adapter wheel"):
        run_install(ctx, make_release(tmp_path / "rel", adapter=False), adapter=True)
    assert not ctx.installs_dir.exists() or not list(ctx.installs_dir.iterdir())


def test_remove_runs_the_service_uninstall_of_the_live_install(tmp_path: Path) -> None:
    fake = Fake()
    ctx = make_context(tmp_path, fake)
    run_install(ctx, make_release(tmp_path / "rel"))
    result = ie.remove(ctx, force=True)
    assert fake.uninstalled
    assert result["uninstalled"] is True
    assert "--force" in fake.calls[-1]


def test_remove_without_an_engine_removes_only_what_is_ours(tmp_path: Path) -> None:
    ctx = make_context(tmp_path, Fake())
    ctx.runtime.mkdir()
    (ctx.runtime / "current.json").write_text("broken", encoding="utf-8")
    ie.add_path_entry(ctx)
    result = ie.remove(ctx, force=False)
    assert result["uninstalled"] is False
    assert not ctx.runtime.exists()
    assert PROFILE_START not in (ctx.home / ".profile").read_text(encoding="utf-8")


def test_remove_never_deletes_a_folder_that_is_not_a_runtime_folder(tmp_path: Path) -> None:
    ctx = make_context(tmp_path, Fake())
    ctx.runtime.mkdir()
    (ctx.runtime / "notes.txt").write_text("mine", encoding="utf-8")
    ie.remove(ctx, force=False)
    assert (ctx.runtime / "notes.txt").is_file()


def test_check_reports_and_fails_on_a_missing_install(tmp_path: Path) -> None:
    ctx = make_context(tmp_path, Fake())
    with pytest.raises(ie.InstallError, match="No engine is installed"):
        ie.check(ctx)
    run_install(ctx, make_release(tmp_path / "rel"))
    report = ie.check(ctx)
    assert report["engine_version"] == VERSION
    assert report["service_running"] is True
    assert report["adapter"] is False
    (ctx.installs_dir / f"{VERSION}-1" / "venv" / "bin" / "ian").unlink()
    with pytest.raises(ie.InstallError, match="not there"):
        ie.check(ctx)


def test_download_release_writes_the_assets_of_the_named_version(tmp_path: Path) -> None:
    requested: list[str] = []
    listing = {
        "tag_name": f"v{VERSION}",
        "assets": [{"name": "SHA256SUMS", "browser_download_url": "https://x/SHA256SUMS"}],
    }

    def opener(url: str) -> bytes:
        requested.append(url)
        return json.dumps(listing, ensure_ascii=False).encode() if "api.github.com" in url else b"data"

    ctx = make_context(tmp_path, Fake())
    ctx.opener = opener
    target = tmp_path / "dl"
    target.mkdir()
    ie.download_release(ctx, VERSION, target)
    assert requested[0].endswith(f"/releases/tags/v{VERSION}")
    assert (target / "SHA256SUMS").read_bytes() == b"data"


def test_download_release_takes_the_newest_release_and_refuses_an_unsafe_name(tmp_path: Path) -> None:
    listing = [{"tag_name": "v1", "assets": [{"name": "../evil", "browser_download_url": "https://x/e"}]}]
    ctx = make_context(tmp_path, Fake())
    ctx.opener = lambda _url: json.dumps(listing, ensure_ascii=False).encode()
    with pytest.raises(ie.InstallError, match="unsafe name"):
        ie.download_release(ctx, None, tmp_path)


def test_version_order() -> None:
    order = ["0.2.0a9", "0.2.0a13", "0.2.0b1", "0.2.0rc1", "0.2.0", "1.0.0"]
    keys = [ie.version_key(version) for version in order]
    assert keys == sorted(keys)
    with pytest.raises(ie.InstallError):
        ie.version_key("latest")


def test_the_runtime_folder_defaults_match_the_engine(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("IAN_RUNTIME_DIR", raising=False)
    got = ie.default_runtime_folder(
        {"LOCALAPPDATA": str(Path.home() / "AppData" / "Local")} if sys.platform == "win32" else {},
        Path.home(),
        windows=sys.platform == "win32",
        macos=sys.platform == "darwin",
    )
    assert got == user_runtime_folder().resolve() or got == user_runtime_folder()


def test_the_runtime_variable_wins_and_must_be_absolute(tmp_path: Path) -> None:
    assert (
        ie.default_runtime_folder({"IAN_RUNTIME_DIR": str(tmp_path)}, tmp_path, windows=False, macos=False) == tmp_path
    )
    with pytest.raises(ie.InstallError, match="absolute"):
        ie.default_runtime_folder({"IAN_RUNTIME_DIR": "relative"}, tmp_path, windows=False, macos=False)


def test_main_prints_json_steps_and_a_result(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    ctx = make_context(tmp_path, Fake())
    release = make_release(tmp_path / "rel")
    assert ie.main(["--json", "install", "--release-dir", str(release)], context=ctx) == 0
    lines = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert lines[-1]["event"] == "result"
    assert lines[-1]["ok"] is True
    assert lines[-1]["engine_version"] == VERSION
    assert {line["step"] for line in lines if line["event"] == "step"} >= {
        "engine-built",
        "switched",
        "service-running",
    }


def test_main_returns_1_with_one_line_on_a_failure(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    ctx = make_context(tmp_path, Fake())
    assert ie.main(["check"], context=ctx) == 1
    assert capsys.readouterr().err.startswith("install_engine: No engine is installed")
