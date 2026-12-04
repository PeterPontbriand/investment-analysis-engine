<#
.SYNOPSIS
    Runs every strategy for the Canadian tickers with and without the SEC identifier-override file, and writes the
    results as Markdown.

.DESCRIPTION
    Answers question 5 of the Canadian listings evidence protocol. It uses a throwaway settings folder, data folder and
    log folder under the repository's .tmp folder, so it never touches the real profile. The SEC contact is read from
    the Contact parameter, used only for this run's requests to SEC, and never written to the output.

.EXAMPLE
    & scripts/can0_override_check.ps1 -Contact "Your Name your-email@example.com"
#>
param(
    [Parameter(Mandatory = $true)][string]$Contact,
    [string]$Output = "docs/project/milestones/v0.2/canadian-listings/CAN0_OVERRIDE_RESULTS.md"
)

$ErrorActionPreference = "Continue"
$root = (git rev-parse --show-toplevel).Trim()
Set-Location $root
$work = "$root/.tmp/can0-override"
$strategies = @("momentum", "graham-number", "graham-growth", "fcf-growth", "piotroski")
$issuers = [ordered]@{
    "NTR.TO"    = 1725964
    "TD.TO"     = 947263
    "RY.TO"     = 1000275
    "ENB.TO"    = 895728
    "CNR.TO"    = 16868
    "T.TO"      = 868675
    "SHOP.TO"   = 1594805
    "CP.TO"     = 16875
    "BN.TO"     = 1001085
    "TECK-B.TO" = 886986
}

function Initialize-Folders([string]$name, [bool]$withOverrides) {
    $config = "$work/$name/config"
    New-Item -ItemType Directory -Force -Path "$config/providers", "$work/$name/data", "$work/$name/logs" | Out-Null
    $toml = "$config/providers/sec_edgar.toml"
    if ($withOverrides) {
        $lines = @("[ticker_overrides]")
        foreach ($t in $issuers.Keys) { $lines += ('"{0}" = {1}' -f $t, $issuers[$t]) }
        Set-Content -Path $toml -Value $lines -Encoding utf8
    } elseif (Test-Path $toml) {
        Remove-Item $toml
    }
    $env:IAN_CONFIG_DIR = $config
    $env:IAN_DATA_DIR = "$work/$name/data"
    $env:IAN_LOG_DIR = "$work/$name/logs"
    $env:SEC_USER_AGENT = $Contact
}

function Invoke-Strategy([string]$strategy, [string]$ticker) {
    $text = & uv run ian $strategy $ticker 2>&1 | Out-String
    $code = $LASTEXITCODE
    $lines = ($text -split "`r?`n") | Select-Object -First 40
    return @("#### ``ian $strategy $ticker`` (exit code $code)", "", '```text') + $lines + @('```', "")
}

$out = @(
    "# CAN.0 - Identifier-override results",
    "",
    "Run $((Get-Date).ToUniversalTime().ToString('yyyy-MM-dd HH:mm')) UTC by ``scripts/can0_override_check.ps1``.",
    "Protocol question 5: [CAN0_EVIDENCE_PROTOCOL.md](CAN0_EVIDENCE_PROTOCOL.md).",
    ""
)

foreach ($variant in @(@{ Name = "without-overrides"; With = $false; Title = "Without the override file" },
                       @{ Name = "with-overrides"; With = $true; Title = "With the override file" })) {
    Initialize-Folders $variant.Name $variant.With
    & uv run ian db upgrade 2>&1 | Out-Null
    $out += @("## $($variant.Title)", "")
    $tickers = if ($variant.With) { $issuers.Keys } else { @("NTR.TO") }
    foreach ($t in $tickers) {
        $out += @("### $t", "")
        foreach ($s in $strategies) { $out += Invoke-Strategy $s $t }
    }
}

Set-Content -Path $Output -Value $out -Encoding utf8
Write-Output "wrote $Output"
