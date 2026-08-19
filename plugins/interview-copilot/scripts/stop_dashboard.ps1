$stateDir = Join-Path $env:USERPROFILE '.interview-copilot'
$pidFile = Join-Path $stateDir 'dashboard.pid'
if (-not (Test-Path -LiteralPath $pidFile)) {
    Write-Output '面试助手面板未在运行。'
    exit 0
}
$dashboardPid = Get-Content -LiteralPath $pidFile -ErrorAction SilentlyContinue
if ($dashboardPid) {
    Stop-Process -Id $dashboardPid -ErrorAction SilentlyContinue
}
Remove-Item -LiteralPath $pidFile -Force -ErrorAction SilentlyContinue
Write-Output '面试助手面板已停止。'
