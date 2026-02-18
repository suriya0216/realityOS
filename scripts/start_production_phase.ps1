param(
    [int]$BackendPort = 8200,
    [int]$PostgresPort = 55432,
    [int]$RedisPort = 57379,
    [string]$PostgresUser = "realityos",
    [string]$PostgresPassword = "realityos_pw",
    [string]$PostgresDb = "realityos",
    [string]$AdminPassword = "realityos-admin",
    [string]$CorsOrigin = "https://dashboard.realityos.app",
    [string]$VideoSource = "0"
)

$ErrorActionPreference = "Stop"

Write-Host "==> Starting production dependencies (PostgreSQL + Redis)"
docker rm -f realityos-prod-postgres realityos-prod-redis | Out-Null 2>$null
docker run -d --name realityos-prod-postgres `
  -e POSTGRES_USER=$PostgresUser `
  -e POSTGRES_PASSWORD=$PostgresPassword `
  -e POSTGRES_DB=$PostgresDb `
  -p "${PostgresPort}:5432" `
  postgres:16-alpine | Out-Null
if ($LASTEXITCODE -ne 0) {
    throw "Failed to start postgres container on port $PostgresPort"
}

docker run -d --name realityos-prod-redis `
  -p "${RedisPort}:6379" `
  redis:7-alpine redis-server --save "" --appendonly no | Out-Null
if ($LASTEXITCODE -ne 0) {
    throw "Failed to start redis container on port $RedisPort"
}

Write-Host "==> Waiting for PostgreSQL readiness"
Start-Sleep -Seconds 6

$adminHash = python -c "import hashlib; print(hashlib.sha256('$AdminPassword'.encode()).hexdigest())"
$jwtSecret = python -c "import secrets; print(secrets.token_hex(32))"
$jwtPrevious = python -c "import secrets; print(secrets.token_hex(32))"

Write-Host "==> Starting RealityOS backend in strict production mode"
$listener = Get-NetTCPConnection -State Listen -LocalPort $BackendPort -ErrorAction SilentlyContinue
if ($listener) {
    try {
        Stop-Process -Id $listener.OwningProcess -Force
    } catch {
        Write-Warning "Unable to stop existing process on port $BackendPort"
    }
}

$logsDir = "c:\Users\jegan\Documents\realityOS\scripts\logs"
if (-not (Test-Path $logsDir)) {
    New-Item -Path $logsDir -ItemType Directory | Out-Null
}
$stamp = Get-Date -Format "yyyyMMdd-HHmmss"
$stdoutLog = Join-Path $logsDir "prod-backend-$stamp.out.log"
$stderrLog = Join-Path $logsDir "prod-backend-$stamp.err.log"
$runnerFile = Join-Path $logsDir "prod-backend-runner-$stamp.cmd"

$runnerLines = @(
    "@echo off",
    "set APP_NAME=RealityOS API",
    "set ENVIRONMENT=production",
    "set LOG_LEVEL=INFO",
    "set SAMPLE_INTERVAL_SECONDS=1.0",
    "set SIMULATION_MODE=false",
    "set PERCEPTION_ALLOW_SIMULATION_FALLBACK=true",
    "set PERCEPTION_RECONNECT_INTERVAL_SECONDS=2.5",
    "set PERCEPTION_MAX_CONSECUTIVE_FAILURES=8",
    "set PERCEPTION_CAPTURE_WIDTH=1280",
    "set PERCEPTION_CAPTURE_HEIGHT=720",
    "set PERCEPTION_CAPTURE_BUFFER_SIZE=2",
    "set PERCEPTION_RTSP_TRANSPORT_TCP=true",
    "set VIDEO_SOURCE=$VideoSource",
    "set YOLO_MODEL_PATH=yolov8n.pt",
    "set YOLO_CONFIDENCE=0.35",
    "set DENSITY_MEDIUM_THRESHOLD=15",
    "set DENSITY_HIGH_THRESHOLD=35",
    "set ENGAGEMENT_TARGET_COUNT=30",
    "set RISK_ALERT_THRESHOLD=0.65",
    "set ALERT_COOLDOWN_SECONDS=60",
    "set ALERT_RETRY_ATTEMPTS=3",
    "set ALERT_RETRY_BACKOFF_SECONDS=1.0",
    "set ALERT_RETRY_MAX_BACKOFF_SECONDS=8.0",
    "set ALERT_RETRY_JITTER_SECONDS=0.35",
    "set ALERT_HTTP_TIMEOUT_SECONDS=6.0",
    "set OTEL_ENABLED=false",
    "set AUTH_JWT_SECRET=$jwtSecret",
    "set AUTH_JWT_PREVIOUS_SECRETS=$jwtPrevious",
    "set AUTH_JWT_ACTIVE_KID=k2",
    "set AUTH_JWT_MIN_SECRET_LENGTH=32",
    "set AUTH_JWT_ISSUER=realityos",
    "set AUTH_JWT_ALGORITHM=HS256",
    "set AUTH_TOKEN_REVOCATION_ENABLED=true",
    "set SECURITY_FAIL_FAST=true",
    "set SECURITY_REQUIRE_JWT_ROTATION_IN_PRODUCTION=true",
    "set SECURITY_REQUIRE_REDIS_IN_PRODUCTION=true",
    "set SECURITY_REQUIRE_POSTGRES_IN_PRODUCTION=true",
    "set SECURITY_REQUIRE_HTTPS_CORS_IN_PRODUCTION=true",
    "set SECURITY_REQUIRE_LIVE_INPUT_IN_PRODUCTION=true",
    "set REDIS_ENABLED=true",
    "set REDIS_URL=redis://localhost:$RedisPort/0",
    "set REDIS_PREFIX=realityos",
    "set ADMIN_PASSWORD_HASH=$adminHash",
    "set ADMIN_PASSWORD=unused-when-hash-set",
    "set ADMIN_SESSION_TTL_MINUTES=240",
    "set ACCESS_SESSION_TTL_MINUTES=720",
    "set RATE_LIMIT_ENABLED=true",
    "set RATE_LIMIT_REQUESTS_PER_MINUTE=120",
    "set RATE_LIMIT_WINDOW_SECONDS=60",
    "set RATE_LIMIT_EXEMPT_PATHS=/health,/metrics,/docs,/redoc,/openapi.json",
    "set AUDIT_LOG_ENABLED=true",
    "set DATABASE_URL=postgresql+asyncpg://${PostgresUser}:${PostgresPassword}@localhost:${PostgresPort}/${PostgresDb}",
    "set CORS_ORIGINS=$CorsOrigin",
    "python -m uvicorn main:app --host 0.0.0.0 --port $BackendPort"
)
$runnerLines | Set-Content -Path $runnerFile -Encoding ascii

$backendProcess = Start-Process -FilePath cmd.exe `
  -ArgumentList "/c `"$runnerFile`"" `
  -WorkingDirectory "c:\Users\jegan\Documents\realityOS\backend" `
  -RedirectStandardOutput $stdoutLog `
  -RedirectStandardError $stderrLog `
  -PassThru

Write-Host "==> Waiting for backend health on port $BackendPort"
Start-Sleep -Seconds 6

try {
    $health = Invoke-RestMethod -Method Get -Uri "http://localhost:$BackendPort/health" -TimeoutSec 12
    Write-Host "Backend status: $($health.status) | mode=$($health.mode) | posture=$($health.security_posture)"
} catch {
    if (Test-Path $stderrLog) {
        Write-Host ""
        Write-Host "---- backend stderr ----"
        Get-Content -Path $stderrLog -Tail 80
    }
    if (Test-Path $stdoutLog) {
        Write-Host ""
        Write-Host "---- backend stdout ----"
        Get-Content -Path $stdoutLog -Tail 80
    }
    Write-Error "Backend did not become healthy. Check process $($backendProcess.Id)"
    exit 1
}

Write-Host ""
Write-Host "Production phase runtime is active."
Write-Host "Backend URL: http://localhost:$BackendPort/docs"
Write-Host "Admin password: $AdminPassword"
Write-Host "Backend PID: $($backendProcess.Id)"
Write-Host "Postgres container: realityos-prod-postgres (localhost:$PostgresPort)"
Write-Host "Redis container: realityos-prod-redis (localhost:$RedisPort)"
