$ErrorActionPreference = "Stop"
$RootDir = Split-Path -Parent $PSScriptRoot
$PidDir = Join-Path $RootDir ".pids"
$LogDir = Join-Path $RootDir ".logs"
New-Item -ItemType Directory -Force -Path $PidDir, $LogDir | Out-Null

$Services = @(
    @{ Name = "auth-service"; Port = 8001 },
    @{ Name = "product-service"; Port = 8002 },
    @{ Name = "order-service"; Port = 8003 },
    @{ Name = "inventory-service"; Port = 8004 },
    @{ Name = "cart-service"; Port = 8005 },
    @{ Name = "payment-service"; Port = 8006 },
    @{ Name = "notification-service"; Port = 8007 },
    @{ Name = "user-service"; Port = 8008 }
)

foreach ($svc in $Services) {
    $svcDir = Join-Path $RootDir "services\$($svc.Name)"
    $venvPy = Join-Path $svcDir ".venv\Scripts\python.exe"
    $pyExe = if (Test-Path $venvPy) { $venvPy } else { "python" }
    Write-Host "Starting $($svc.Name) on port $($svc.Port)..."
    $proc = Start-Process -FilePath $pyExe `
        -ArgumentList "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "$($svc.Port)" `
        -WorkingDirectory $svcDir `
        -RedirectStandardOutput (Join-Path $LogDir "$($svc.Name).out.log") `
        -RedirectStandardError (Join-Path $LogDir "$($svc.Name).err.log") `
        -PassThru
    Set-Content -Path (Join-Path $PidDir "$($svc.Name).pid") -Value $proc.Id
}
Write-Host "All backend services started."
