from __future__ import annotations

import asyncio
import logging
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from time import perf_counter
from uuid import uuid4

from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response, WebSocket, WebSocketDisconnect, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import desc, select
from sqlalchemy.exc import IntegrityError

from config import get_settings
from database.db import SessionLocal, init_db
from database.models import AuditLog, ProjectUser
from logging_config import setup_logging
from models.schemas import (
    AccessLoginRequest,
    AccessRegisterRequest,
    AccessSessionResponse,
    AdminLoginRequest,
    AdminLoginResponse,
    AdminLogoutResponse,
    AlertEventOutput,
    AuditLogOutput,
    PerceptionModeInspectionOutput,
    PerceptionModeUpdateRequest,
    PerceptionModeUpdateResponse,
    RealitySnapshot,
    RuntimeFeatureOutput,
    SecurityCheckOutput,
    SecurityInspectionOutput,
)
from observability.metrics import (
    metrics_payload,
    observe_auth_failure,
    observe_http_request,
    observe_rate_limit_block,
    observe_token_revocation,
    observe_token_revoked_rejection,
)
from observability.otel import setup_opentelemetry
from observability.tracing import get_trace_id, reset_trace_id, set_trace_id
from realtime.pipeline import RealityOSPipeline
from security.auth import AdminAuthManager, AuthClaims
from security.posture import evaluate_security_posture, enforce_startup_security
from security.rate_limit import AdaptiveRateLimiter
from security.passwords import create_password_hash, verify_password
from security.token_blocklist import TokenBlocklist

settings = get_settings()
setup_logging(settings.log_level)

app = FastAPI(
    title=settings.app_name,
    version="1.0.0",
    description="RealityOS: Autonomous AI Decision Operating System",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
setup_opentelemetry(app, settings)

pipeline = RealityOSPipeline(settings)
auth_manager = AdminAuthManager(settings)
bearer_scheme = HTTPBearer(auto_error=False)
api_logger = logging.getLogger("realityos.api")
rate_limiter = AdaptiveRateLimiter(settings)
token_blocklist = TokenBlocklist(settings)


@dataclass
class AdminPrincipal:
    claims: AuthClaims
    token: str


@dataclass
class AccessPrincipal:
    claims: AuthClaims
    token: str


_EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")


def _extract_client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        return forwarded.split(",")[0].strip() or "unknown"
    if request.client:
        return request.client.host
    return "unknown"


def _is_rate_limit_exempt(path: str) -> bool:
    for exempt in settings.rate_limit_exempt_paths:
        if path == exempt or path.startswith(exempt + "/"):
            return True
    return False


def _build_security_posture():
    return evaluate_security_posture(
        settings,
        signing_key_count=auth_manager.signing_key_count,
        rate_limit_backend=rate_limiter.mode,
        token_blocklist_backend=token_blocklist.mode,
        perception_mode=pipeline.get_runtime_mode(),
    )


async def _write_audit_event(
    request: Request,
    *,
    event_type: str,
    actor_role: str,
    actor_id: str,
    status_code: int,
    details: str,
    trace_id: str,
) -> None:
    if not settings.audit_log_enabled:
        return

    try:
        async with SessionLocal() as session:
            session.add(
                AuditLog(
                    timestamp=datetime.now(timezone.utc),
                    event_type=event_type,
                    actor_role=actor_role,
                    actor_id=actor_id,
                    source_ip=_extract_client_ip(request),
                    path=request.url.path,
                    method=request.method,
                    status_code=status_code,
                    trace_id=trace_id,
                    details=details,
                )
            )
            await session.commit()
    except Exception as exc:  # pragma: no cover - audit path best-effort
        api_logger.warning("audit_write_failed event_type=%s err=%s", event_type, exc)


@app.middleware("http")
async def security_trace_metrics_middleware(request: Request, call_next):  # type: ignore[no-untyped-def]
    incoming_trace = request.headers.get("x-trace-id", "").strip()
    trace_id = incoming_trace or uuid4().hex
    trace_token = set_trace_id(trace_id)
    started_at = perf_counter()

    rate_headers: dict[str, str] = {}
    rate_limit_key = f"{_extract_client_ip(request)}:{request.url.path}"

    if settings.rate_limit_enabled and not _is_rate_limit_exempt(request.url.path):
        decision = await rate_limiter.evaluate(rate_limit_key)
        rate_headers["X-RateLimit-Limit"] = str(decision.limit)
        rate_headers["X-RateLimit-Remaining"] = str(decision.remaining)
        rate_headers["X-RateLimit-Window"] = str(settings.rate_limit_window_seconds)

        if not decision.allowed:
            duration_seconds = perf_counter() - started_at
            observe_rate_limit_block(request.url.path)
            observe_http_request(request.method, request.url.path, 429, duration_seconds)
            response = JSONResponse(status_code=429, content={"detail": "Rate limit exceeded"})
            response.headers["X-Trace-Id"] = trace_id
            response.headers["Retry-After"] = str(decision.retry_after_seconds)
            for key, value in rate_headers.items():
                response.headers[key] = value

            await _write_audit_event(
                request,
                event_type="security.rate_limit.blocked",
                actor_role="anonymous",
                actor_id="anonymous",
                status_code=429,
                details=f"blocked key={rate_limit_key}",
                trace_id=trace_id,
            )
            api_logger.warning(
                "request_rate_limited method=%s path=%s retry_after=%s",
                request.method,
                request.url.path,
                decision.retry_after_seconds,
            )
            reset_trace_id(trace_token)
            return response

    try:
        response = await call_next(request)
    except Exception:
        duration_seconds = perf_counter() - started_at
        observe_http_request(request.method, request.url.path, 500, duration_seconds)
        api_logger.exception(
            "request_failed method=%s path=%s duration_ms=%.2f",
            request.method,
            request.url.path,
            duration_seconds * 1000.0,
        )
        reset_trace_id(trace_token)
        raise

    duration_seconds = perf_counter() - started_at
    response.headers["X-Trace-Id"] = trace_id
    for key, value in rate_headers.items():
        response.headers[key] = value

    observe_http_request(request.method, request.url.path, response.status_code, duration_seconds)
    api_logger.info(
        "request_complete method=%s path=%s status=%s duration_ms=%.2f",
        request.method,
        request.url.path,
        response.status_code,
        duration_seconds * 1000.0,
    )
    reset_trace_id(trace_token)
    return response


async def require_admin_claims(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> AdminPrincipal:
    trace_id = get_trace_id()
    if credentials is None or credentials.scheme.lower() != "bearer":
        observe_auth_failure("missing-token")
        await _write_audit_event(
            request,
            event_type="auth.token.missing",
            actor_role="anonymous",
            actor_id="anonymous",
            status_code=401,
            details="Missing bearer token",
            trace_id=trace_id,
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Admin authentication required",
        )

    claims = auth_manager.validate(credentials.credentials)
    if claims is None:
        observe_auth_failure("invalid-token")
        await _write_audit_event(
            request,
            event_type="auth.token.invalid",
            actor_role="anonymous",
            actor_id="anonymous",
            status_code=401,
            details="Invalid or expired bearer token",
            trace_id=trace_id,
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired admin token",
        )

    if await token_blocklist.is_revoked(claims.token_id):
        observe_auth_failure("revoked-token")
        observe_token_revoked_rejection()
        await _write_audit_event(
            request,
            event_type="auth.token.revoked",
            actor_role=claims.role,
            actor_id=claims.subject,
            status_code=401,
            details=f"Revoked token used jti={claims.token_id}",
            trace_id=trace_id,
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Admin token has been revoked",
        )

    if claims.role != "admin":
        observe_auth_failure("forbidden-role")
        await _write_audit_event(
            request,
            event_type="auth.token.forbidden",
            actor_role=claims.role,
            actor_id=claims.subject,
            status_code=403,
            details="Token role does not grant admin access",
            trace_id=trace_id,
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Insufficient privileges",
        )

    await _write_audit_event(
        request,
        event_type="auth.token.validated",
        actor_role=claims.role,
        actor_id=claims.subject,
        status_code=200,
        details="Admin token accepted",
        trace_id=trace_id,
    )
    return AdminPrincipal(claims=claims, token=credentials.credentials)


async def require_access_claims(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> AccessPrincipal:
    trace_id = get_trace_id()
    if credentials is None or credentials.scheme.lower() != "bearer":
        observe_auth_failure("missing-token")
        await _write_audit_event(
            request,
            event_type="access.token.missing",
            actor_role="anonymous",
            actor_id="anonymous",
            status_code=401,
            details="Missing bearer token",
            trace_id=trace_id,
        )
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required")

    claims = auth_manager.validate(credentials.credentials)
    if claims is None or claims.role != "user":
        observe_auth_failure("invalid-token")
        await _write_audit_event(
            request,
            event_type="access.token.invalid",
            actor_role="anonymous",
            actor_id="anonymous",
            status_code=401,
            details="Invalid or expired access token",
            trace_id=trace_id,
        )
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired token")

    if await token_blocklist.is_revoked(claims.token_id):
        observe_auth_failure("revoked-token")
        observe_token_revoked_rejection()
        await _write_audit_event(
            request,
            event_type="access.token.revoked",
            actor_role=claims.role,
            actor_id=claims.subject,
            status_code=401,
            details=f"Revoked token used jti={claims.token_id}",
            trace_id=trace_id,
        )
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token revoked")

    await _write_audit_event(
        request,
        event_type="access.token.validated",
        actor_role=claims.role,
        actor_id=claims.subject,
        status_code=200,
        details="Access token accepted",
        trace_id=trace_id,
    )
    return AccessPrincipal(claims=claims, token=credentials.credentials)


@app.on_event("startup")
async def on_startup() -> None:
    await init_db()
    await rate_limiter.start()
    await token_blocklist.start()

    posture = _build_security_posture()
    for check in posture.checks:
        if check.status == "fail":
            api_logger.error("security_posture_check code=%s status=%s message=%s", check.code, check.status, check.message)
        elif check.status == "warn":
            api_logger.warning(
                "security_posture_check code=%s status=%s message=%s",
                check.code,
                check.status,
                check.message,
            )
        else:
            api_logger.info("security_posture_check code=%s status=%s", check.code, check.status)

    enforce_startup_security(settings, posture)
    await pipeline.start()


@app.on_event("shutdown")
async def on_shutdown() -> None:
    await pipeline.stop()
    await token_blocklist.stop()
    await rate_limiter.stop()


@app.get("/health")
async def health() -> dict:
    posture = _build_security_posture()
    return {
        "status": "ok",
        "service": settings.app_name,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "mode": pipeline.get_runtime_mode(),
        "rate_limit_backend": rate_limiter.mode,
        "token_blocklist_backend": token_blocklist.mode,
        "security_posture": posture.overall_status,
    }


@app.get("/metrics", include_in_schema=False)
async def metrics() -> Response:
    payload, content_type = metrics_payload()
    return Response(content=payload, media_type=content_type)


@app.get("/api/v1/latest", response_model=RealitySnapshot)
async def get_latest_snapshot() -> RealitySnapshot:
    snapshot = await pipeline.get_latest_snapshot()
    if snapshot is None:
        raise HTTPException(status_code=503, detail="Snapshot not ready")
    return snapshot


@app.get("/api/v1/runtime/feature", response_model=RuntimeFeatureOutput)
async def get_runtime_feature() -> RuntimeFeatureOutput:
    feature = await pipeline.get_latest_runtime_feature()
    if feature is None:
        raise HTTPException(status_code=503, detail="Runtime feature not ready")
    return feature


@app.post("/api/v1/access/register", response_model=AccessSessionResponse)
async def access_register(request: Request, payload: AccessRegisterRequest) -> AccessSessionResponse:
    name = payload.name.strip()
    email = payload.email.strip().lower()
    if not _EMAIL_RE.match(email):
        raise HTTPException(status_code=422, detail="Invalid email address")

    password_hash = create_password_hash(payload.password)
    user_id = uuid4().hex
    now = datetime.now(timezone.utc)

    async with SessionLocal() as session:
        session.add(
            ProjectUser(
                user_id=user_id,
                name=name,
                email=email,
                password_hash=password_hash,
                is_active=True,
                created_at=now,
                last_login_at=now,
            )
        )
        try:
            await session.commit()
        except IntegrityError:
            await session.rollback()
            raise HTTPException(status_code=409, detail="Account already exists")

    token, expires_at = auth_manager.issue_token(subject=user_id, role="user", ttl_minutes=settings.access_session_ttl_minutes)

    await _write_audit_event(
        request,
        event_type="access.register",
        actor_role="user",
        actor_id=user_id,
        status_code=200,
        details=f"Registered user email={email}",
        trace_id=get_trace_id(),
    )

    return AccessSessionResponse(
        access_token=token,
        expires_at=expires_at,
        role="user",
        user_id=user_id,
        name=name,
        email=email,
    )


@app.post("/api/v1/access/login", response_model=AccessSessionResponse)
async def access_login(request: Request, payload: AccessLoginRequest) -> AccessSessionResponse:
    email = payload.email.strip().lower()
    if not _EMAIL_RE.match(email):
        raise HTTPException(status_code=422, detail="Invalid email address")

    async with SessionLocal() as session:
        result = await session.execute(select(ProjectUser).where(ProjectUser.email == email))
        user = result.scalar_one_or_none()
        if user is None or not user.is_active or not verify_password(payload.password, user.password_hash):
            observe_auth_failure("bad-credentials")
            await _write_audit_event(
                request,
                event_type="access.login.failed",
                actor_role="anonymous",
                actor_id="anonymous",
                status_code=401,
                details="Invalid access credentials",
                trace_id=get_trace_id(),
            )
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")

        user.last_login_at = datetime.now(timezone.utc)
        await session.commit()

        token, expires_at = auth_manager.issue_token(
            subject=user.user_id,
            role="user",
            ttl_minutes=settings.access_session_ttl_minutes,
        )

    await _write_audit_event(
        request,
        event_type="access.login.success",
        actor_role="user",
        actor_id=user.user_id,
        status_code=200,
        details=f"Access login successful email={email}",
        trace_id=get_trace_id(),
    )

    return AccessSessionResponse(
        access_token=token,
        expires_at=expires_at,
        role="user",
        user_id=user.user_id,
        name=user.name,
        email=user.email,
    )


@app.get("/api/v1/access/me", response_model=AccessSessionResponse)
async def access_me(request: Request, principal: AccessPrincipal = Depends(require_access_claims)) -> AccessSessionResponse:
    async with SessionLocal() as session:
        result = await session.execute(select(ProjectUser).where(ProjectUser.user_id == principal.claims.subject))
        user = result.scalar_one_or_none()
        if user is None or not user.is_active:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid user")

    await _write_audit_event(
        request,
        event_type="access.me",
        actor_role=principal.claims.role,
        actor_id=principal.claims.subject,
        status_code=200,
        details="Access session validated",
        trace_id=get_trace_id(),
    )

    return AccessSessionResponse(
        access_token=principal.token,
        expires_at=principal.claims.expires_at,
        role="user",
        user_id=user.user_id,
        name=user.name,
        email=user.email,
    )


@app.post("/api/v1/access/logout", response_model=AdminLogoutResponse)
async def access_logout(
    request: Request,
    principal: AccessPrincipal = Depends(require_access_claims),
) -> AdminLogoutResponse:
    revoked = await token_blocklist.revoke(principal.claims.token_id, principal.claims.expires_at)
    observe_token_revocation("revoked" if revoked else "skipped")
    await _write_audit_event(
        request,
        event_type="access.logout",
        actor_role=principal.claims.role,
        actor_id=principal.claims.subject,
        status_code=200,
        details=f"Access logout processed revoked={revoked} jti={principal.claims.token_id}",
        trace_id=get_trace_id(),
    )
    return AdminLogoutResponse(revoked=revoked, token_id=principal.claims.token_id)


@app.get("/api/v1/history", response_model=list[RealitySnapshot])
async def get_history(limit: int = Query(default=120, ge=1, le=2000)) -> list[RealitySnapshot]:
    return await pipeline.get_history(limit=limit)


@app.post("/api/v1/admin/login", response_model=AdminLoginResponse)
async def admin_login(request: Request, payload: AdminLoginRequest) -> AdminLoginResponse:
    session = auth_manager.login(payload.password)
    if session is None:
        observe_auth_failure("bad-password")
        await _write_audit_event(
            request,
            event_type="auth.login.failed",
            actor_role="anonymous",
            actor_id="anonymous",
            status_code=401,
            details="Invalid admin credentials",
            trace_id=get_trace_id(),
        )
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid admin credentials")

    token, expires_at = session
    await _write_audit_event(
        request,
        event_type="auth.login.success",
        actor_role="admin",
        actor_id="admin",
        status_code=200,
        details="Admin login successful",
        trace_id=get_trace_id(),
    )
    return AdminLoginResponse(access_token=token, expires_at=expires_at, role="admin")


@app.post("/api/v1/admin/logout", response_model=AdminLogoutResponse)
async def admin_logout(request: Request, principal: AdminPrincipal = Depends(require_admin_claims)) -> AdminLogoutResponse:
    revoked = await token_blocklist.revoke(principal.claims.token_id, principal.claims.expires_at)
    observe_token_revocation("revoked" if revoked else "skipped")

    await _write_audit_event(
        request,
        event_type="auth.logout",
        actor_role=principal.claims.role,
        actor_id=principal.claims.subject,
        status_code=200,
        details=f"Admin logout processed revoked={revoked} jti={principal.claims.token_id}",
        trace_id=get_trace_id(),
    )
    return AdminLogoutResponse(revoked=revoked, token_id=principal.claims.token_id)


@app.get("/api/v1/admin/alerts", response_model=list[AlertEventOutput])
async def get_alert_events(
    limit: int = Query(default=50, ge=1, le=500),
    _: AdminPrincipal = Depends(require_admin_claims),
) -> list[AlertEventOutput]:
    return await pipeline.get_alert_events(limit=limit)


@app.get("/api/v1/admin/audit-logs", response_model=list[AuditLogOutput])
async def get_audit_logs(
    request: Request,
    limit: int = Query(default=100, ge=1, le=2000),
    event_type: str | None = Query(default=None),
    principal: AdminPrincipal = Depends(require_admin_claims),
) -> list[AuditLogOutput]:
    async with SessionLocal() as session:
        query = select(AuditLog).order_by(desc(AuditLog.timestamp)).limit(limit)
        if event_type:
            query = query.where(AuditLog.event_type == event_type)
        result = await session.execute(query)
        rows = result.scalars().all()

    await _write_audit_event(
        request,
        event_type="audit.logs.read",
        actor_role=principal.claims.role,
        actor_id=principal.claims.subject,
        status_code=200,
        details=f"Fetched audit logs limit={limit} event_type={event_type or 'all'}",
        trace_id=get_trace_id(),
    )

    return [
        AuditLogOutput(
            id=row.id,
            timestamp=row.timestamp,
            event_type=row.event_type,
            actor_role=row.actor_role,
            actor_id=row.actor_id,
            source_ip=row.source_ip,
            path=row.path,
            method=row.method,
            status_code=row.status_code,
            trace_id=row.trace_id,
            details=row.details,
        )
        for row in rows
    ]


@app.get("/api/v1/admin/security/inspection", response_model=SecurityInspectionOutput)
async def get_security_inspection(
    request: Request,
    principal: AdminPrincipal = Depends(require_admin_claims),
) -> SecurityInspectionOutput:
    posture = _build_security_posture()

    await _write_audit_event(
        request,
        event_type="security.inspection.read",
        actor_role=principal.claims.role,
        actor_id=principal.claims.subject,
        status_code=200,
        details="Fetched security inspection report",
        trace_id=get_trace_id(),
    )

    return SecurityInspectionOutput(
        timestamp=posture.timestamp,
        environment=posture.environment,
        overall_status=posture.overall_status,
        perception_mode=pipeline.get_runtime_mode(),
        database_backend="postgresql" if settings.database_url.startswith("postgresql+asyncpg://") else "sqlite-or-other",
        active_signing_kid=auth_manager.active_kid,
        signing_key_count=auth_manager.signing_key_count,
        key_rotation_enabled=auth_manager.key_rotation_enabled,
        redis_required_in_production=settings.security_require_redis_in_production,
        session_ttl_minutes=settings.admin_session_ttl_minutes,
        rate_limit_enabled=settings.rate_limit_enabled,
        rate_limit_backend=rate_limiter.mode,
        token_revocation_enabled=settings.auth_token_revocation_enabled,
        token_blocklist_backend=token_blocklist.mode,
        audit_log_enabled=settings.audit_log_enabled,
        checks=[
            SecurityCheckOutput(code=check.code, status=check.status, message=check.message)
            for check in posture.checks
        ],
    )


@app.get("/api/v1/admin/perception-mode", response_model=PerceptionModeInspectionOutput)
async def get_perception_mode(
    request: Request,
    principal: AdminPrincipal = Depends(require_admin_claims),
) -> PerceptionModeInspectionOutput:
    mode_state = pipeline.get_perception_mode_state()
    await _write_audit_event(
        request,
        event_type="system.perception_mode.read",
        actor_role=principal.claims.role,
        actor_id=principal.claims.subject,
        status_code=200,
        details=(
            f"Fetched perception mode state requested={mode_state['requested_mode']} "
            f"runtime={mode_state['runtime_mode']}"
        ),
        trace_id=get_trace_id(),
    )
    return PerceptionModeInspectionOutput(
        runtime_mode=str(mode_state["runtime_mode"]),
        requested_mode=str(mode_state["requested_mode"]),
        source=str(mode_state["source"]),
        simulation_fallback_enabled=bool(mode_state["simulation_fallback_enabled"]),
    )


@app.post("/api/v1/admin/perception-mode", response_model=PerceptionModeUpdateResponse)
async def set_perception_mode(
    request: Request,
    payload: PerceptionModeUpdateRequest,
    principal: AdminPrincipal = Depends(require_admin_claims),
) -> PerceptionModeUpdateResponse:
    try:
        mode_state = pipeline.set_perception_mode(payload.mode)
    except ValueError:
        raise HTTPException(status_code=422, detail="Unsupported perception mode")

    await _write_audit_event(
        request,
        event_type="system.perception_mode.update",
        actor_role=principal.claims.role,
        actor_id=principal.claims.subject,
        status_code=200,
        details=(
            f"Updated perception mode requested={mode_state['requested_mode']} "
            f"runtime={mode_state['runtime_mode']}"
        ),
        trace_id=get_trace_id(),
    )

    return PerceptionModeUpdateResponse(
        runtime_mode=str(mode_state["runtime_mode"]),
        requested_mode=str(mode_state["requested_mode"]),
        source=str(mode_state["source"]),
        simulation_fallback_enabled=bool(mode_state["simulation_fallback_enabled"]),
    )


@app.get("/api/v1/admin/export.csv")
async def export_telemetry_csv(
    limit: int = Query(default=2000, ge=100, le=50000),
    _: AdminPrincipal = Depends(require_admin_claims),
) -> Response:
    csv_payload = await pipeline.export_history_csv(limit=limit)
    filename = f"realityos-telemetry-{datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')}.csv"
    return Response(
        content=csv_payload,
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.get("/api/v1/video/frame")
async def get_video_frame() -> Response:
    frame = pipeline.get_latest_frame_jpeg()
    if frame is None:
        raise HTTPException(status_code=503, detail="Frame not available")
    return Response(content=frame, media_type="image/jpeg")


@app.websocket("/ws/live")
async def ws_live(websocket: WebSocket) -> None:
    await pipeline.connection_manager.connect(websocket)

    latest = await pipeline.get_latest_snapshot()
    if latest is not None:
        await websocket.send_json(latest.model_dump(mode="json"))

    try:
        while True:
            await asyncio.sleep(25)
            await websocket.send_json(
                {
                    "type": "heartbeat",
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                }
            )
    except WebSocketDisconnect:
        pipeline.connection_manager.disconnect(websocket)
    except Exception:
        pipeline.connection_manager.disconnect(websocket)
