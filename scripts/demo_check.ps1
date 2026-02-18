param()

$ErrorActionPreference = "Stop"

function Invoke-Step {
    param(
        [string]$Name,
        [scriptblock]$Action
    )

    Write-Host "==> $Name"
    & $Action
    if ($LASTEXITCODE -ne 0) {
        throw "Step failed: $Name"
    }
}

$root = Split-Path -Parent $PSScriptRoot

Invoke-Step -Name "Backend compile check" -Action {
    Push-Location "$root\\backend"
    python -m compileall .
    Pop-Location
}

Invoke-Step -Name "Backend API tests" -Action {
    Push-Location "$root\\backend"
    python -m unittest discover tests -v
    Pop-Location
}

Invoke-Step -Name "Frontend production build" -Action {
    Push-Location "$root\\frontend"
    npm run build
    Pop-Location
}

Write-Host "RealityOS demo verification passed."
