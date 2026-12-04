<#
.SYNOPSIS
    Runs every strategy for the Canadian tickers with and without the SEC identifier-override file, plus a control on the US tickers, and writes the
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
    [string]$Output = "docs/project/milestones/v0.2/canadian-listings/CAN0_OVERRIDE_RESULTS.md",
    [string[]]$Variants = @("without", "with", "growth", "control")
)

$ErrorActionPreference = "Continue"
$root = (git rev-parse --show-toplevel).Trim()
Set-Location $root
$work = "$root/.tmp/can0-override"
$strategies = @("momentum", "graham-number", "graham-growth", "fcf-growth", "piotroski")
$extraArguments = @{ "graham-growth" = @("--expected-growth", "5", "--aaa-yield", "4.5") }
$usTickers = [ordered]@{
    "NTR" = 1725964; "TD" = 947263; "RY" = 1000275; "ENB" = 895728; "CNI" = 16868
    "TU" = 868675; "SHOP" = 1594805; "CP" = 16875; "BN" = 1001085; "TECK" = 886986
}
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
    $more = @(); if ($extraArguments.ContainsKey($strategy)) { $more = $extraArguments[$strategy] }
    $text = & uv run ian $strategy $ticker @more 2>&1 | Out-String
    $code = $LASTEXITCODE
    $lines = ($text -split "`r?`n") | Select-Object -First 40
    return @("#### ``ian $strategy $ticker $($more -join ' ')`` (exit code $code)", "", '```text') + $lines + @('```', "")
}

$out = @(
    "# CAN.0 - Identifier-override results",
    "",
    "Run $((Get-Date).ToUniversalTime().ToString('yyyy-MM-dd HH:mm')) UTC by ``scripts/can0_override_check.ps1``.",
    "Protocol question 5: [CAN0_EVIDENCE_PROTOCOL.md](CAN0_EVIDENCE_PROTOCOL.md).",
    ""
)

$plans = @(
    @{ Key = "without"; Folder = "without-overrides"; With = $false; Title = "Canadian tickers without the override file"
       Tickers = @("NTR.TO"); Strategies = $strategies },
    @{ Key = "with"; Folder = "with-overrides"; With = $true; Title = "Canadian tickers with the override file"
       Tickers = @($issuers.Keys); Strategies = @($strategies | Where-Object { $_ -ne "graham-growth" }) },
    @{ Key = "growth"; Folder = "with-overrides"; With = $true; Title = "Graham Growth with the override file"
       Tickers = @($issuers.Keys); Strategies = @("graham-growth") },
    @{ Key = "control"; Folder = "control"; With = $false; Title = "Control: the US tickers, no override file"
       Tickers = @($usTickers.Keys); Strategies = $strategies }
)

foreach ($plan in $plans) {
    if ($Variants -notcontains $plan.Key) { continue }
    Initialize-Folders $plan.Folder $plan.With
    & uv run ian db upgrade 2>&1 | Out-Null
    $out += @("## $($plan.Title)", "")
    foreach ($t in $plan.Tickers) {
        $out += @("### $t", "")
        foreach ($s in $plan.Strategies) { $out += Invoke-Strategy $s $t }
    }
}

Set-Content -Path $Output -Value $out -Encoding utf8
Write-Output "wrote $Output"
