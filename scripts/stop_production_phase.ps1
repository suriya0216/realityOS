param(
    [int]$BackendPort = 8200,
    [int]$FrontendPort = 5174
)

$ErrorActionPreference = 'Continue'

foreach ($port in @($BackendPort, $FrontendPort)) {
    $listeners = Get-NetTCPConnection -State Listen -LocalPort $port -ErrorAction SilentlyContinue
    foreach ($listener in $listeners) {
        try {
            Stop-Process -Id $listener.OwningProcess -Force
            Write-Host "Stopped process $($listener.OwningProcess) on port $port"
        } catch {
            Write-Warning "Unable to stop process on port $port"
        }
    }
}

docker rm -f realityos-prod-postgres realityos-prod-redis | Out-Null 2>$null
Write-Host "Stopped production containers: realityos-prod-postgres, realityos-prod-redis"
