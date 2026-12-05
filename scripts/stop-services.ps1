$ErrorActionPreference = "Continue"
$RootDir = Split-Path -Parent $PSScriptRoot
$PidDir = Join-Path $RootDir ".pids"

if (-not (Test-Path $PidDir)) {
    Write-Host "No .pids directory found."
    exit 0
}

Get-ChildItem -Path $PidDir -Filter "*.pid" | ForEach-Object {
    $svcPid = Get-Content $_.FullName
    if ($svcPid) {
        Stop-Process -Id ([int]$svcPid) -Force -ErrorAction SilentlyContinue
        Write-Host "Stopped $($_.BaseName) (PID $svcPid)"
    }
    Remove-Item $_.FullName -Force
}
