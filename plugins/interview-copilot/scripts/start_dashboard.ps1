param([int]$Port = 8765)

$ErrorActionPreference = 'Stop'
$pluginRoot = Split-Path -Parent $PSScriptRoot
$stateDir = Join-Path $env:USERPROFILE '.interview-copilot'
$pidFile = Join-Path $stateDir 'dashboard.pid'
New-Item -ItemType Directory -Path $stateDir -Force | Out-Null

if (Test-Path -LiteralPath $pidFile) {
    $existingPid = Get-Content -LiteralPath $pidFile -ErrorAction SilentlyContinue
    if ($existingPid -and (Get-Process -Id $existingPid -ErrorAction SilentlyContinue)) {
        Start-Process "http://127.0.0.1:$Port"
        Write-Output "面试助手面板已在运行：http://127.0.0.1:$Port"
        exit 0
    }
}

$runner = Join-Path $pluginRoot 'scripts\run.ps1'
$process = Start-Process powershell -ArgumentList @(
    '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', $runner,
    'serve', '--host', '127.0.0.1', '--port', "$Port"
) -WindowStyle Hidden -PassThru
Set-Content -LiteralPath $pidFile -Value $process.Id -Encoding ascii
Start-Sleep -Milliseconds 900
Start-Process "http://127.0.0.1:$Port"
Write-Output "面试助手面板已启动：http://127.0.0.1:$Port"
