from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from urllib.parse import urlparse

from config import Settings

_WEAK_JWT_SECRETS = {
    "",
    "change-me-in-production",
    "changeme",
    "secret",
    "password",
    "realityos",
}

_LOCAL_HOSTNAMES = {"localhost", "127.0.0.1", "::1"}


@dataclass(frozen=True)
class SecurityCheck:
    code: str
    status: str
    message: str


@dataclass(frozen=True)
class SecurityPosture:
    timestamp: datetime
    environment: str
    overall_status: str
    checks: list[SecurityCheck]

    @property
    def has_failures(self) -> bool:
        return any(check.status == "fail" for check in self.checks)


def evaluate_security_posture(
    settings: Settings,
    *,
    signing_key_count: int,
    rate_limit_backend: str,
    token_blocklist_backend: str,
    perception_mode: str,
) -> SecurityPosture:
    environment = settings.environment.lower()
    is_production = environment in {"production", "prod"}
    checks: list[SecurityCheck] = []

    secret = settings.auth_jwt_secret.strip()
    weak_secret = secret in _WEAK_JWT_SECRETS or len(secret) < max(8, settings.auth_jwt_min_secret_length)
    if weak_secret:
        checks.append(
            SecurityCheck(
                code="jwt.secret_strength",
                status="fail" if is_production else "warn",
                message=f"JWT secret is weak or shorter than {settings.auth_jwt_min_secret_length} characters",
            )
        )
    else:
        checks.append(SecurityCheck(code="jwt.secret_strength", status="pass", message="JWT secret strength is acceptable"))

    if settings.auth_jwt_algorithm != "HS256":
        checks.append(
            SecurityCheck(
                code="jwt.algorithm",
                status="fail",
                message=f"Unsupported JWT algorithm {settings.auth_jwt_algorithm}; expected HS256",
            )
        )
    else:
        checks.append(SecurityCheck(code="jwt.algorithm", status="pass", message="JWT algorithm is HS256"))

    if signing_key_count > 1:
        checks.append(SecurityCheck(code="jwt.rotation", status="pass", message="JWT key rotation is enabled"))
    else:
        rotation_status = "warn"
        if is_production and settings.security_require_jwt_rotation_in_production:
            rotation_status = "fail"
        checks.append(
            SecurityCheck(
                code="jwt.rotation",
                status=rotation_status,
                message="JWT key rotation is disabled (no previous secrets configured)",
            )
        )

    if settings.admin_password_hash:
        checks.append(SecurityCheck(code="admin.password_hash", status="pass", message="Admin password hash is configured"))
    else:
        checks.append(
            SecurityCheck(
                code="admin.password_hash",
                status="fail" if is_production else "warn",
                message="Admin password hash is not configured",
            )
        )

    if not settings.admin_password_hash and settings.admin_password == "realityos-admin":
        checks.append(
            SecurityCheck(
                code="admin.default_password",
                status="fail" if is_production else "warn",
                message="Default admin password is active",
            )
        )
    else:
        checks.append(SecurityCheck(code="admin.default_password", status="pass", message="Default admin password is not active"))

    if settings.rate_limit_enabled:
        checks.append(
            SecurityCheck(
                code="rate_limit.enabled",
                status="pass",
                message=f"Rate limit enabled using {rate_limit_backend} backend",
            )
        )
    else:
        checks.append(
            SecurityCheck(
                code="rate_limit.enabled",
                status="fail" if is_production else "warn",
                message="Rate limiting is disabled",
            )
        )

    if settings.auth_token_revocation_enabled:
        checks.append(
            SecurityCheck(
                code="token_revocation.enabled",
                status="pass",
                message=f"Token revocation enabled using {token_blocklist_backend} backend",
            )
        )
    else:
        checks.append(
            SecurityCheck(
                code="token_revocation.enabled",
                status="fail" if is_production else "warn",
                message="Token revocation is disabled",
            )
        )

    if settings.audit_log_enabled:
        checks.append(SecurityCheck(code="audit_log.enabled", status="pass", message="Security audit logging is enabled"))
    else:
        checks.append(
            SecurityCheck(
                code="audit_log.enabled",
                status="fail" if is_production else "warn",
                message="Security audit logging is disabled",
            )
        )

    if settings.admin_session_ttl_minutes > 720:
        checks.append(
            SecurityCheck(
                code="admin.session_ttl",
                status="warn",
                message="Admin token TTL is longer than 12 hours",
            )
        )
    else:
        checks.append(SecurityCheck(code="admin.session_ttl", status="pass", message="Admin token TTL is within policy"))

    db_is_postgres = settings.database_url.startswith("postgresql+asyncpg://")
    if db_is_postgres:
        checks.append(SecurityCheck(code="database.backend", status="pass", message="Database backend is PostgreSQL"))
    else:
        db_status = "warn"
        if is_production and settings.security_require_postgres_in_production:
            db_status = "fail"
        checks.append(
            SecurityCheck(
                code="database.backend",
                status=db_status,
                message="Database backend is not PostgreSQL",
            )
        )

    if settings.redis_enabled:
        checks.append(SecurityCheck(code="redis.enabled", status="pass", message="Redis is enabled"))
    else:
        redis_enabled_status = "warn"
        if is_production and settings.security_require_redis_in_production:
            redis_enabled_status = "fail"
        checks.append(
            SecurityCheck(
                code="redis.enabled",
                status=redis_enabled_status,
                message="Redis is disabled",
            )
        )

    redis_backends_ready = rate_limit_backend == "redis" and token_blocklist_backend == "redis"
    if redis_backends_ready:
        checks.append(
            SecurityCheck(
                code="redis.security_backends",
                status="pass",
                message="Rate limit and token blocklist are using Redis backends",
            )
        )
    else:
        redis_backend_status = "warn"
        if is_production and settings.security_require_redis_in_production:
            redis_backend_status = "fail"
        checks.append(
            SecurityCheck(
                code="redis.security_backends",
                status=redis_backend_status,
                message=f"Rate limit={rate_limit_backend}, token_blocklist={token_blocklist_backend}",
            )
        )

    live_input_ok = perception_mode == "live-camera"
    if live_input_ok:
        checks.append(SecurityCheck(code="video.live_input", status="pass", message="Live camera input is active"))
    else:
        live_input_status = "warn"
        if is_production and settings.security_require_live_input_in_production:
            live_input_status = "fail"
        checks.append(
            SecurityCheck(
                code="video.live_input",
                status=live_input_status,
                message=f"Live camera input not active (mode={perception_mode})",
            )
        )

    cors_checks = _evaluate_cors(settings, is_production=is_production)
    checks.extend(cors_checks)

    overall_status = "pass"
    if any(check.status == "fail" for check in checks):
        overall_status = "fail"
    elif any(check.status == "warn" for check in checks):
        overall_status = "warn"

    return SecurityPosture(
        timestamp=datetime.now(timezone.utc),
        environment=settings.environment,
        overall_status=overall_status,
        checks=checks,
    )


def _evaluate_cors(settings: Settings, *, is_production: bool) -> list[SecurityCheck]:
    if not settings.cors_origins:
        return [
            SecurityCheck(
                code="cors.origins",
                status="fail" if is_production else "warn",
                message="No CORS origins configured",
            )
        ]

    origins = [origin.strip() for origin in settings.cors_origins if origin.strip()]
    if "*" in origins:
        return [
            SecurityCheck(
                code="cors.origins",
                status="fail" if is_production else "warn",
                message="Wildcard CORS origin is not allowed",
            )
        ]

    if is_production and settings.security_require_https_cors_in_production:
        has_non_https = False
        has_localhost = False
        for origin in origins:
            parsed = urlparse(origin)
            if parsed.scheme.lower() != "https":
                has_non_https = True
            hostname = (parsed.hostname or "").strip().lower()
            if hostname in _LOCAL_HOSTNAMES:
                has_localhost = True

        if has_non_https or has_localhost:
            return [
                SecurityCheck(
                    code="cors.origins",
                    status="fail",
                    message="Production CORS origins must be HTTPS and non-localhost",
                )
            ]

    return [SecurityCheck(code="cors.origins", status="pass", message=f"Configured CORS origins: {len(origins)}")]


def enforce_startup_security(settings: Settings, posture: SecurityPosture) -> None:
    if not settings.security_fail_fast:
        return
    if posture.has_failures:
        failing_codes = ", ".join(check.code for check in posture.checks if check.status == "fail")
        raise RuntimeError(f"Security posture check failed: {failing_codes}")
