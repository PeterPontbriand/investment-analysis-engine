#!/bin/sh
# Install the Investment Analysis Engine on macOS or Linux, with no screen.
#
# Usage: sh install.sh [install_engine.py arguments]
#
# With no arguments it runs "install". It uses the uv that is on the PATH when it is version 0.12.4 or newer (older
# versions make a service that opens a console window at each login), or installs a pinned uv into the runtime
# folder, then runs install_engine.py with a uv-managed Python 3.12. install_engine.py is taken from the folder of
# this file, or downloaded from the newest release (the release named by --version when that is given).
set -eu

UV_VERSION="0.12.9"
MINIMUM_UV="0.12.4"
REPOSITORY="PeterPontbriand/investment-analysis-engine"

fail() {
    printf 'install.sh: %s\n' "$1" >&2
    exit 1
}

fetch() {
    # fetch URL [FILE]: write to FILE, or to standard output.
    if command -v curl >/dev/null 2>&1; then
        if [ "$#" -ge 2 ]; then curl -fsSL "$1" -o "$2"; else curl -fsSL "$1"; fi
    elif command -v wget >/dev/null 2>&1; then
        if [ "$#" -ge 2 ]; then wget -q -O "$2" "$1"; else wget -q -O - "$1"; fi
    else
        fail "curl or wget is needed to download files."
    fi
}

if [ -n "${IAN_RUNTIME_DIR:-}" ]; then
    runtime="$IAN_RUNTIME_DIR"
elif [ "$(uname -s)" = "Darwin" ]; then
    runtime="$HOME/Library/Application Support/investment-analysis-engine-runtime"
else
    runtime="$HOME/.local/share/investment-analysis-engine-runtime"
fi

if [ "$#" -eq 0 ]; then
    set -- install
fi

version=""
previous=""
for argument in "$@"; do
    if [ "$previous" = "--version" ]; then version="$argument"; fi
    previous="$argument"
done

uv_is_recent() {
    # uv_is_recent PROGRAM: succeed when PROGRAM reports a version of at least MINIMUM_UV.
    found="$("$1" --version 2>/dev/null | sed -n 's/^uv \([0-9][0-9.]*\).*/\1/p' | head -n 1)"
    [ -n "$found" ] || return 1
    [ "$(printf '%s\n%s\n' "$MINIMUM_UV" "$found" | sort -t. -k1,1n -k2,2n -k3,3n | head -n 1)" = "$MINIMUM_UV" ]
}

if command -v uv >/dev/null 2>&1 && uv_is_recent "$(command -v uv)"; then
    uv="$(command -v uv)"
else
    uv="$runtime/tools/uv-bin/uv"
    if [ ! -x "$uv" ]; then
        mkdir -p "$runtime/tools/uv-bin"
        installer="$(mktemp)"
        fetch "https://github.com/astral-sh/uv/releases/download/$UV_VERSION/uv-installer.sh" "$installer"
        UV_UNMANAGED_INSTALL="$runtime/tools/uv-bin" UV_NO_MODIFY_PATH=1 sh "$installer" >/dev/null
        rm -f "$installer"
    fi
    [ -x "$uv" ] || fail "uv could not be installed."
fi

here="$(cd "$(dirname "$0")" && pwd)"
scratch=""
cleanup() { if [ -n "$scratch" ]; then rm -rf "$scratch"; fi; }
trap cleanup EXIT
if [ -f "$here/install_engine.py" ]; then
    script="$here/install_engine.py"
else
    scratch="$(mktemp -d)"
    if [ -n "$version" ]; then
        tag="v$version"
    else
        tag="$(fetch "https://api.github.com/repos/$REPOSITORY/releases?per_page=1" | sed -n 's/.*"tag_name": *"\([^"]*\)".*/\1/p' | head -n 1)"
    fi
    [ -n "$tag" ] || fail "no release was found."
    fetch "https://github.com/$REPOSITORY/releases/download/$tag/install_engine.py" "$scratch/install_engine.py"
    script="$scratch/install_engine.py"
fi

export UV_CACHE_DIR="$runtime/cache"
export UV_PYTHON_INSTALL_DIR="$runtime/python"
export UV_PYTHON_INSTALL_BIN=0
export UV_PYTHON_PREFERENCE=only-managed
"$uv" run --python 3.12 --no-project "$script" --uv "$uv" "$@"
