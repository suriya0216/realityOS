# RealityOS

RealityOS is an autonomous AI decision operating system for live environment analytics.

It is a modular perception + prediction + decision pipeline that processes live crowd telemetry in real time and produces explainable recommendations.

## What Is Implemented

- Live video ingestion (camera source or simulation mode)
- Camera reconnect + degraded fallback handling for unstable live feeds
- People detection (YOLOv8-first with fallback detector)
- Motion intensity estimation and density classification
- Rolling behavioral intelligence (engagement, stability, risk)
- 2-minute forecast for crowd, engagement, and risk
- Runtime system-type prediction with 5-minute crowd/risk forecast
- Decision recommendations with confidence scoring
- Human-readable explainability output
- WebSocket push stream for real-time dashboard updates
- Persistent telemetry in PostgreSQL/SQLite
- Access portal with register/login gate before dashboard
- Voice control cockpit for admin commands and decision narration
- Voice command for runtime-feature narration
- JWT-based admin authentication with signed tokens and role claims
- Runtime perception mode control (`auto`, `simulation`, `live`) via admin API
- Configurable API rate limiting with response headers
- Optional Redis-backed distributed rate limiting for multi-instance deployments
- Token revocation on logout with in-memory or Redis-backed blocklist
- Persistent security audit logs for auth/access/rate-limit events
- Prometheus metrics endpoint + trace ID request correlation
- Multi-channel alerting (generic webhook, Slack webhook, SMTP email, SMS webhook)
- Alert retries with exponential backoff + jitter for external channels
- Grafana/Prometheus/Alertmanager stack with preloaded dashboard and alert rules
- Optional OpenTelemetry OTLP trace export for distributed tracing backends
- Historical telemetry CSV export (admin protected)

## Architecture

Backend modules:

1. `backend/perception/engine.py`
2. `backend/intelligence/engine.py`
3. `backend/prediction/engine.py`
4. `backend/decision/engine.py`
5. `backend/explainability/engine.py`

Orchestrator:

- `backend/realtime/pipeline.py` runs the fusion loop at 1Hz.

## Project Structure

```text
realityos/
|- backend/
|  |- main.py
|  |- config.py
|  |- perception/
|  |- intelligence/
|  |- prediction/
|  |- decision/
|  |- explainability/
|  |- alerts/
|  |- security/
|  |- realtime/
|  |- database/
|  |- models/
|  |- requirements.txt
|  `- Dockerfile
|- frontend/
|  |- src/
|  |- package.json
|  |- tailwind.config.js
|  |- vite.config.js
|  `- Dockerfile
|- docker-compose.yml
`- README.md
```

## Backend Setup

```bash
cd backend
python -m venv .venv
# Windows PowerShell
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

Swagger: `http://localhost:8000/docs`

Production profile:

```bash
copy .env.production.example .env
```

Generate admin hash:

```bash
python ..\scripts\hash_admin_password.py
```

## Frontend Setup

```bash
cd frontend
npm install
copy .env.example .env
npm run dev
```

Dashboard: `http://localhost:5173`

Entry flow:

- Step 1: Register/Login access portal
- Step 2: Full RealityOS dashboard

## Frontend Performance

Production optimizations applied:

- lazy-loaded analytics and admin modules (`React.lazy` + `Suspense`)
- vendor chunk splitting in Vite for `recharts`, `lucide-react`, and React runtime
- immutable cache headers for Vercel static assets (`frontend/vercel.json`)

## Verification

Run a full local confidence check before demos:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\demo_check.ps1
```

This runs:

- backend compile checks
- backend API tests
- frontend production build

Strict production phase (isolated local ports):

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\start_production_phase.ps1
powershell -ExecutionPolicy Bypass -File .\scripts\verify_production_posture.ps1 -BackendPort 8200 -AdminPassword realityos-admin
```

Stop this isolated production phase:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\stop_production_phase.ps1
```

This launches:

- backend on `http://localhost:8200`
- PostgreSQL on `localhost:55432`
- Redis on `localhost:57379`
- strict posture checks expected to return `pass`

## Environment Variables (Backend)

Key variables from `backend/.env.example`:

- `SIMULATION_MODE=true|false`
- `PERCEPTION_ALLOW_SIMULATION_FALLBACK=true|false`
- `PERCEPTION_RECONNECT_INTERVAL_SECONDS=2.5`
- `PERCEPTION_MAX_CONSECUTIVE_FAILURES=8`
- `VIDEO_SOURCE=0` (or RTSP URL)
- `PERCEPTION_RTSP_TRANSPORT_TCP=true`
- `DATABASE_URL=...`
- `RISK_ALERT_THRESHOLD=0.65`
- `ALERT_COOLDOWN_SECONDS=60`
- `ALERT_WEBHOOK_URL=`
- `ALERT_SLACK_WEBHOOK_URL=`
- `ALERT_SMS_WEBHOOK_URL=`
- `ALERT_EMAIL_FROM=`
- `ALERT_EMAIL_TO=ops@company.com,lead@company.com`
- `ALERT_RETRY_ATTEMPTS=3`
- `ALERT_RETRY_BACKOFF_SECONDS=1.0`
- `ALERT_RETRY_MAX_BACKOFF_SECONDS=8.0`
- `ALERT_RETRY_JITTER_SECONDS=0.35`
- `ALERT_HTTP_TIMEOUT_SECONDS=6.0`
- `SMTP_HOST=`
- `SMTP_PORT=587`
- `SMTP_USERNAME=`
- `SMTP_PASSWORD=`
- `SMTP_USE_TLS=true`
- `OTEL_ENABLED=false`
- `OTEL_SERVICE_NAME=realityos-backend`
- `OTEL_EXPORTER_OTLP_ENDPOINT=http://localhost:4318/v1/traces`
- `OTEL_EXPORTER_HEADERS=Authorization=Bearer <token>`
- `OTEL_SAMPLING_RATIO=1.0`
- `AUTH_JWT_SECRET=<32+-char-random-secret>`
- `AUTH_JWT_PREVIOUS_SECRETS=<comma-separated-legacy-secrets>`
- `AUTH_JWT_ACTIVE_KID=primary`
- `AUTH_JWT_MIN_SECRET_LENGTH=32`
- `AUTH_JWT_ISSUER=realityos`
- `AUTH_JWT_ALGORITHM=HS256`
- `AUTH_TOKEN_REVOCATION_ENABLED=true`
- `SECURITY_FAIL_FAST=true`
- `SECURITY_REQUIRE_JWT_ROTATION_IN_PRODUCTION=true`
- `SECURITY_REQUIRE_REDIS_IN_PRODUCTION=true`
- `SECURITY_REQUIRE_POSTGRES_IN_PRODUCTION=true`
- `SECURITY_REQUIRE_HTTPS_CORS_IN_PRODUCTION=true`
- `SECURITY_REQUIRE_LIVE_INPUT_IN_PRODUCTION=true`
- `REDIS_ENABLED=false`
- `REDIS_URL=redis://localhost:6379/0`
- `REDIS_PREFIX=realityos`
- `ADMIN_PASSWORD_HASH=<sha256-hex>`
- `RATE_LIMIT_ENABLED=true`
- `RATE_LIMIT_REQUESTS_PER_MINUTE=120`
- `RATE_LIMIT_WINDOW_SECONDS=60`
- `RATE_LIMIT_EXEMPT_PATHS=/health,/metrics,/docs,/redoc,/openapi.json`
- `AUDIT_LOG_ENABLED=true`
- `ADMIN_PASSWORD=realityos-admin`
- `ADMIN_SESSION_TTL_MINUTES=480`
- `ACCESS_SESSION_TTL_MINUTES=720`

## API

Public endpoints:

- `GET /health`
- `GET /api/v1/latest`
- `GET /api/v1/runtime/feature`
- `GET /api/v1/history?limit=120`
- `GET /api/v1/video/frame`
- `GET /metrics` (Prometheus scrape endpoint)
- `WS /ws/live`

Access endpoints (project gate):

- `POST /api/v1/access/register`
  - body: `{"name":"...","email":"...","password":"..."}`
- `POST /api/v1/access/login`
  - body: `{"email":"...","password":"..."}`
- `GET /api/v1/access/me`
  - header: `Authorization: Bearer <token>`
- `POST /api/v1/access/logout`
  - header: `Authorization: Bearer <token>`

Admin endpoints:

- `POST /api/v1/admin/login`
  - body: `{"password": "..."}`
- `GET /api/v1/admin/alerts?limit=50`
  - header: `Authorization: Bearer <token>`
- `POST /api/v1/admin/logout`
  - header: `Authorization: Bearer <token>`
- `GET /api/v1/admin/audit-logs?limit=100`
  - header: `Authorization: Bearer <token>`
- `GET /api/v1/admin/security/inspection`
  - header: `Authorization: Bearer <token>`
- `GET /api/v1/admin/perception-mode`
  - header: `Authorization: Bearer <token>`
- `POST /api/v1/admin/perception-mode`
  - header: `Authorization: Bearer <token>`
  - body: `{"mode":"auto|simulation|live"}`
- `GET /api/v1/admin/export.csv?limit=2000`
  - header: `Authorization: Bearer <token>`

## Security

- Auth tokens are signed (HMAC SHA-256 JWT style) with expiry and issuer validation.
- JWT key rotation is supported via `AUTH_JWT_PREVIOUS_SECRETS` and `kid` headers.
- Admin logout revokes current token until token expiry.
- Admin endpoints enforce role checks (`role=admin`).
- All non-exempt HTTP routes are rate-limited.
- Rate limiter backend is configurable:
  - in-memory (single node)
  - Redis (distributed safe across multiple backend instances)
- Response headers include:
  - `X-RateLimit-Limit`
  - `X-RateLimit-Remaining`
  - `X-RateLimit-Window`
- Health endpoint reports active security backend modes:
  - `rate_limit_backend`
  - `token_blocklist_backend`
- Health endpoint includes `security_posture` status (`pass|warn|fail`).
- Startup security guardrails can fail fast in production (`SECURITY_FAIL_FAST=true`).
- Admin security inspection endpoint exposes detailed check-by-check posture.
- Production posture checks enforce (configurable): JWT rotation, PostgreSQL backend, Redis-backed security controls, HTTPS CORS origins, and live-input mode.
- Security audit events are persisted in `audit_logs` table and retrievable via admin API.

## Observability

- Every HTTP response includes `X-Trace-Id`.
- You can pass your own trace ID in request header `X-Trace-Id` for end-to-end correlation.
- Prometheus metrics include:
  - `realityos_http_requests_total`
  - `realityos_http_request_latency_seconds`
  - `realityos_pipeline_cycles_total`
  - `realityos_pipeline_errors_total`
  - `realityos_live_people_count`
  - `realityos_live_engagement_score`
  - `realityos_live_risk_probability`
  - `realityos_alert_events_total`
  - `realityos_auth_failures_total`
  - `realityos_rate_limit_blocks_total`
  - `realityos_token_revocations_total`
  - `realityos_token_revoked_rejections_total`

### Observability Stack (Docker Compose)

Run:

```bash
docker compose up --build
```

Additional services and ports:

- Prometheus: `http://localhost:9090`
- Alertmanager: `http://localhost:9093`
- Grafana: `http://localhost:3001` (default `admin` / `admin`)

Provisioned files:

- Prometheus scrape + alert rules:
  - `observability/prometheus/prometheus.yml`
  - `observability/prometheus/alerts.yml`
- Alertmanager routing:
  - `observability/alertmanager/alertmanager.yml`
- Grafana datasource + dashboard provisioning:
  - `observability/grafana/provisioning/datasources/datasource.yml`
  - `observability/grafana/provisioning/dashboards/dashboard.yml`
  - `observability/grafana/dashboards/realityos-overview.json`

### OpenTelemetry Export

1. Install optional dependencies:

```bash
cd backend
pip install -r requirements-observability.txt
```

2. Enable in backend env:

- `OTEL_ENABLED=true`
- `OTEL_EXPORTER_OTLP_ENDPOINT=http://<collector-host>:4318/v1/traces`

When enabled, FastAPI and outbound `httpx` calls are traced and exported to OTLP.

## Deployment

### Local production-style

```bash
docker compose up --build
```

Services:

- Backend: `http://localhost:8000`
- Frontend: `http://localhost:8080`
- PostgreSQL: `localhost:5432`
- Redis: `localhost:6379`

### Cloud target

Backend on Render:

- blueprint manifest: `render.yaml`
- creates web service + managed PostgreSQL
- health check path: `/health`
- requires setting `REDIS_URL`, `AUTH_JWT_SECRET`, `AUTH_JWT_PREVIOUS_SECRETS`, `ADMIN_PASSWORD_HASH`, and strict `CORS_ORIGINS` for startup posture pass

Backend on Railway:

- manifest: `railway.toml`
- Docker build points to `backend/Dockerfile`

Frontend on Vercel:

- config manifest: `frontend/vercel.json`
- set:
  - `VITE_API_BASE_URL=https://<backend-domain>`
  - `VITE_WS_URL=wss://<backend-domain>/ws/live`

Database:

- use managed PostgreSQL on platform (Render, Supabase, Neon, Railway, etc.)
- `postgres://` or `postgresql://` URLs are auto-normalized to async SQLAlchemy format in backend config

## Continuous Integration

CI workflow file: `.github/workflows/ci.yml`

Pipelines:

- backend tests (`python -m unittest discover tests -v`)
- frontend production build (`npm run build`)

## Presentation Flow (Demo Script)

1. Start in simulation mode and open the dashboard.
2. Show live cards changing every second.
3. Explain the two trend graphs and risk gauge.
4. Trigger/observe an alert state in decision panel.
5. Open Admin Console and log in.
6. Show alert history feed and export CSV.
7. Open Swagger docs and show module-based API surface.

## Notes

- YOLO model download/runtime depends on deployment environment.
- If YOLO is unavailable, fallback detection keeps the platform demoable.
