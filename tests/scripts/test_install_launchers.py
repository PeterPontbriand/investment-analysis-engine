"""Tests for ``install.sh`` and ``install.ps1``, the launchers of the install script, with stub programs."""

from __future__ import annotations

import os
import re
import stat
import subprocess
import sys
from pathlib import Path

import pytest

from scripts.install_engine import MINIMUM_UV
from scripts.repository_root import REPOSITORY_ROOT

SCRIPTS = REPOSITORY_ROOT / "scripts"
posix_only = pytest.mark.skipif(sys.platform == "win32", reason="install.sh needs a POSIX shell")


def write_stub(folder: Path, name: str, body: str) -> None:
    path = folder / name
    path.write_text(f"#!/bin/sh\n{body}\n", encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IEXEC)


def run_launcher(launcher: Path, tmp_path: Path, arguments: list[str], stubs: Path) -> subprocess.CompletedProcess[str]:
    environment = {
        "PATH": f"{stubs}{os.pathsep}/usr/bin{os.pathsep}/bin",
        "HOME": str(tmp_path / "home"),
        "IAN_RUNTIME_DIR": str(tmp_path / "runtime"),
    }
    return subprocess.run(  # noqa: S603
        ["/bin/sh", str(launcher), *arguments],
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )


def uv_stub(stubs: Path, log: Path, version: str = "0.12.9", *, record_variables: bool = False) -> None:
    """Write a ``uv`` that reports ``version`` and logs every other call."""
    prefix = "$UV_PYTHON_INSTALL_DIR|" if record_variables else ""
    write_stub(
        stubs,
        "uv",
        f'if [ "$1" = "--version" ]; then echo "uv {version} (stub)"; exit 0; fi\necho "{prefix}$@" >> "{log}"',
    )


@posix_only
def test_install_sh_runs_the_script_next_to_it_with_the_uv_on_the_path(tmp_path: Path) -> None:
    stubs = tmp_path / "stubs"
    stubs.mkdir()
    log = tmp_path / "log.txt"
    uv_stub(stubs, log, record_variables=True)
    folder = tmp_path / "release"
    folder.mkdir()
    (folder / "install.sh").write_bytes((SCRIPTS / "install.sh").read_bytes())
    (folder / "install_engine.py").write_text("", encoding="utf-8")
    done = run_launcher(folder / "install.sh", tmp_path, ["update", "--adapter"], stubs)
    assert done.returncode == 0, done.stderr
    recorded = log.read_text(encoding="utf-8").strip()
    assert recorded.startswith(f"{tmp_path / 'runtime' / 'python'}|run --python 3.12 --no-project ")
    assert recorded.endswith(f"install_engine.py --uv {stubs / 'uv'} update --adapter")


@posix_only
def test_install_sh_with_no_arguments_installs(tmp_path: Path) -> None:
    stubs = tmp_path / "stubs"
    stubs.mkdir()
    log = tmp_path / "log.txt"
    uv_stub(stubs, log)
    folder = tmp_path / "release"
    folder.mkdir()
    (folder / "install.sh").write_bytes((SCRIPTS / "install.sh").read_bytes())
    (folder / "install_engine.py").write_text("", encoding="utf-8")
    assert run_launcher(folder / "install.sh", tmp_path, [], stubs).returncode == 0
    assert log.read_text(encoding="utf-8").strip().endswith(" install")


@posix_only
def test_install_sh_downloads_the_script_of_the_named_release(tmp_path: Path) -> None:
    stubs = tmp_path / "stubs"
    stubs.mkdir()
    log = tmp_path / "log.txt"
    uv_stub(stubs, log)
    write_stub(stubs, "curl", f'echo "$2" >> "{tmp_path / "urls.txt"}"; echo script > "$4"')
    folder = tmp_path / "alone"
    folder.mkdir()
    (folder / "install.sh").write_bytes((SCRIPTS / "install.sh").read_bytes())
    done = run_launcher(folder / "install.sh", tmp_path, ["install", "--version", "0.2.0a14"], stubs)
    assert done.returncode == 0, done.stderr
    urls = (tmp_path / "urls.txt").read_text(encoding="utf-8").split()
    assert urls == [
        "https://github.com/PeterPontbriand/investment-analysis-engine/releases/download/v0.2.0a14/install_engine.py"
    ]


@posix_only
@pytest.mark.parametrize("old_version", ["0.11.32", "0.12.3", "0.9.30"])
def test_install_sh_ignores_a_uv_on_the_path_that_is_too_old(tmp_path: Path, old_version: str) -> None:
    stubs = tmp_path / "stubs"
    stubs.mkdir()
    old_log = tmp_path / "old-log.txt"
    uv_stub(stubs, old_log, old_version)
    urls = tmp_path / "urls.txt"
    write_stub(
        stubs,
        "curl",
        f'echo "$2" >> "{urls}"; printf \'%s\\n\' \'mkdir -p "$UV_UNMANAGED_INSTALL"\' '
        '\'printf "#!/bin/sh\\necho pinned >> $UV_UNMANAGED_INSTALL/log\\n" > "$UV_UNMANAGED_INSTALL/uv"\' '
        '\'chmod +x "$UV_UNMANAGED_INSTALL/uv"\' > "$4"',
    )
    folder = tmp_path / "release"
    folder.mkdir()
    (folder / "install.sh").write_bytes((SCRIPTS / "install.sh").read_bytes())
    (folder / "install_engine.py").write_text("", encoding="utf-8")
    done = run_launcher(folder / "install.sh", tmp_path, [], stubs)
    assert done.returncode == 0, done.stderr
    assert not old_log.exists()
    assert urls.read_text(encoding="utf-8").split() == [
        "https://github.com/astral-sh/uv/releases/download/0.12.9/uv-installer.sh"
    ]


def test_both_launchers_pin_the_same_uv_version_and_repository() -> None:
    shell = (SCRIPTS / "install.sh").read_text(encoding="utf-8")
    shell_version = re.search(r'^UV_VERSION="([^"]+)"', shell, re.MULTILINE)
    powershell = (SCRIPTS / "install.ps1").read_text(encoding="utf-8")
    powershell_version = re.search(r"^\$UvVersion = '([^']+)'", powershell, re.MULTILINE)
    assert shell_version is not None
    assert powershell_version is not None
    assert shell_version[1] == powershell_version[1]
    shell_minimum = re.search(r'^MINIMUM_UV="([^"]+)"', shell, re.MULTILINE)
    powershell_minimum = re.search(r"^\$MinimumUv = \[version\]'([^']+)'", powershell, re.MULTILINE)
    assert shell_minimum is not None
    assert powershell_minimum is not None
    assert shell_minimum[1] == powershell_minimum[1] == ".".join(str(part) for part in MINIMUM_UV)
    assert 'REPOSITORY="PeterPontbriand/investment-analysis-engine"' in shell
    assert "$Repository = 'PeterPontbriand/investment-analysis-engine'" in powershell
