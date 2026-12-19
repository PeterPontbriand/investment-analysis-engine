<#
.SYNOPSIS
Installs the Investment Analysis Engine on Windows, with no screen.

.DESCRIPTION
Usage: powershell -ExecutionPolicy Bypass -File install.ps1 [install_engine.py arguments]

With no arguments it runs "install". It uses the uv that is on the PATH when it is version 0.12.4 or newer (older
versions make a service that opens a console window at each login), or installs a pinned uv into the runtime
folder, then runs install_engine.py with a uv-managed Python 3.12. install_engine.py is taken from the folder of this
file, or downloaded from the newest release (the release named by --version when that is given).
#>
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'

$UvVersion = '0.12.9'
$MinimumUv = [version]'0.12.4'
$Repository = 'PeterPontbriand/investment-analysis-engine'

if ($env:IAN_RUNTIME_DIR) {
    $runtime = $env:IAN_RUNTIME_DIR
} else {
    $runtime = Join-Path $env:LOCALAPPDATA 'investment-analysis-engine-runtime'
}

$arguments = @($args)
if ($arguments.Count -eq 0) { $arguments = @('install') }

$version = ''
for ($i = 0; $i -lt $arguments.Count - 1; $i++) {
    if ($arguments[$i] -eq '--version') { $version = $arguments[$i + 1] }
}

$uv = $null
$uvCommand = Get-Command uv -ErrorAction SilentlyContinue
if ($uvCommand) {
    $reported = (& $uvCommand.Source --version 2>$null) -join ' '
    if ($reported -match '(\d+\.\d+\.\d+)' -and [version]$Matches[1] -ge $MinimumUv) { $uv = $uvCommand.Source }
}
if (-not $uv) {
    $uvFolder = Join-Path $runtime 'tools\uv-bin'
    $uv = Join-Path $uvFolder 'uv.exe'
    if (-not (Test-Path $uv)) {
        New-Item -ItemType Directory -Force -Path $uvFolder | Out-Null
        $installer = Join-Path ([System.IO.Path]::GetTempPath()) ("uv-installer-" + [guid]::NewGuid().ToString('N') + '.ps1')
        Invoke-WebRequest -UseBasicParsing -Uri "https://github.com/astral-sh/uv/releases/download/$UvVersion/uv-installer.ps1" -OutFile $installer
        $env:UV_UNMANAGED_INSTALL = $uvFolder
        $env:UV_NO_MODIFY_PATH = '1'
        try { & powershell -NoProfile -ExecutionPolicy Bypass -File $installer | Out-Null } finally { Remove-Item $installer -Force -ErrorAction SilentlyContinue }
    }
    if (-not (Test-Path $uv)) { throw 'install.ps1: uv could not be installed.' }
}

$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$scratch = $null
try {
    if (Test-Path (Join-Path $here 'install_engine.py')) {
        $script = Join-Path $here 'install_engine.py'
    } else {
        $scratch = Join-Path ([System.IO.Path]::GetTempPath()) ("ian-install-" + [guid]::NewGuid().ToString('N'))
        New-Item -ItemType Directory -Force -Path $scratch | Out-Null
        if ($version) {
            $tag = "v$version"
        } else {
            $releases = Invoke-RestMethod -UseBasicParsing -Uri "https://api.github.com/repos/$Repository/releases?per_page=1"
            $tag = @($releases)[0].tag_name
        }
        if (-not $tag) { throw 'install.ps1: no release was found.' }
        $script = Join-Path $scratch 'install_engine.py'
        Invoke-WebRequest -UseBasicParsing -Uri "https://github.com/$Repository/releases/download/$tag/install_engine.py" -OutFile $script
    }
    $env:UV_CACHE_DIR = Join-Path $runtime 'cache'
    $env:UV_PYTHON_INSTALL_DIR = Join-Path $runtime 'python'
    $env:UV_PYTHON_INSTALL_BIN = '0'
    $env:UV_PYTHON_PREFERENCE = 'only-managed'
    & $uv run --python 3.12 --no-project $script --uv $uv @arguments
    exit $LASTEXITCODE
} finally {
    if ($scratch) { Remove-Item $scratch -Recurse -Force -ErrorAction SilentlyContinue }
}
