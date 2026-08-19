param(
    [Parameter(ValueFromRemainingArguments = $true)]
    [string[]]$CliArgs
)

$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new()
$OutputEncoding = [System.Text.UTF8Encoding]::new()
$env:PYTHONUTF8 = '1'
$pluginRoot = Split-Path -Parent $PSScriptRoot
$pythonCandidates = @()
$pythonCommand = Get-Command python -ErrorAction SilentlyContinue
if ($pythonCommand) { $pythonCandidates += $pythonCommand.Source }
$pyCommand = Get-Command py -ErrorAction SilentlyContinue
if ($pyCommand) { $pythonCandidates += $pyCommand.Source }
$pythonCandidates += (Join-Path $env:USERPROFILE '.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe')
$pythonPath = $pythonCandidates | Where-Object { $_ -and (Test-Path -LiteralPath $_) } | Select-Object -First 1

if (-not $pythonPath) {
    throw '未找到 Python 3。请安装 Python 3.10+，或在 Codex 桌面应用中运行。'
}

& $pythonPath (Join-Path $pluginRoot 'scripts\interview_cli.py') @CliArgs
exit $LASTEXITCODE
