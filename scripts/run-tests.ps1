$ErrorActionPreference = "Stop"
$RootDir = Split-Path -Parent $PSScriptRoot

$Services = @(
    "auth-service",
    "product-service",
    "order-service",
    "inventory-service",
    "cart-service",
    "payment-service",
    "notification-service",
    "user-service"
)

foreach ($svc in $Services) {
    Write-Host "=== Testing $svc ===" -ForegroundColor Cyan
    Push-Location (Join-Path $RootDir "services\$svc")
    try {
        python -m pytest -v
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    } finally {
        Pop-Location
    }
}

Write-Host "=== Running cross-service integration tests ===" -ForegroundColor Cyan
Push-Location $RootDir
try {
    python -m pytest tests -v
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
} finally {
    Pop-Location
}
