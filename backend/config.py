from functools import lru_cache
from typing import List

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "RealityOS API"
    environment: str = "development"
    log_level: str = "INFO"

    sample_interval_seconds: float = 1.0
    simulation_mode: bool = False
    perception_allow_simulation_fallback: bool = True
    perception_reconnect_interval_seconds: float = 2.5
    perception_max_consecutive_failures: int = 8
    perception_capture_width: int = 1280
    perception_capture_height: int = 720
    perception_capture_buffer_size: int = 2
    perception_rtsp_transport_tcp: bool = True
    video_source: str = "0"
    yolo_model_path: str = "yolov8n.pt"
    yolo_confidence: float = 0.35

    density_medium_threshold: int = 15
    density_high_threshold: int = 35
    engagement_target_count: int = 30
    risk_alert_threshold: float = 0.65
    alert_cooldown_seconds: int = 60
    alert_webhook_url: str | None = None
    alert_slack_webhook_url: str | None = None
    alert_sms_webhook_url: str | None = None
    alert_email_from: str | None = None
    alert_email_to: List[str] | str = Field(default_factory=list)
    alert_retry_attempts: int = 3
    alert_retry_backoff_seconds: float = 1.0
    alert_retry_max_backoff_seconds: float = 8.0
    alert_retry_jitter_seconds: float = 0.35
    alert_http_timeout_seconds: float = 6.0
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_username: str | None = None
    smtp_password: str | None = None
    smtp_use_tls: bool = True
    otel_enabled: bool = False
    otel_service_name: str = "realityos-backend"
    otel_exporter_otlp_endpoint: str = "http://localhost:4318/v1/traces"
    otel_exporter_headers: str | None = None
    otel_sampling_ratio: float = Field(default=1.0, ge=0.0, le=1.0)

    database_url: str = "sqlite+aiosqlite:///./realityos.db"
    cors_origins: List[str] | str = Field(
        default_factory=lambda: ["http://localhost:5173", "http://localhost:5174", "http://localhost:3000"]
    )
    admin_password: str = "realityos-admin"
    admin_password_hash: str | None = None
    admin_session_ttl_minutes: int = 480
    access_session_ttl_minutes: int = 720
    auth_jwt_secret: str = "change-me-in-production"
    auth_jwt_previous_secrets: List[str] | str = Field(default_factory=list)
    auth_jwt_active_kid: str = "primary"
    auth_jwt_min_secret_length: int = 32
    auth_jwt_issuer: str = "realityos"
    auth_jwt_algorithm: str = "HS256"
    auth_token_revocation_enabled: bool = True
    security_fail_fast: bool = True
    security_require_jwt_rotation_in_production: bool = True
    security_require_redis_in_production: bool = True
    security_require_postgres_in_production: bool = True
    security_require_https_cors_in_production: bool = True
    security_require_live_input_in_production: bool = True
    redis_enabled: bool = False
    redis_url: str = "redis://localhost:6379/0"
    redis_prefix: str = "realityos"
    rate_limit_enabled: bool = True
    rate_limit_requests_per_minute: int = 120
    rate_limit_window_seconds: int = 60
    rate_limit_exempt_paths: List[str] | str = Field(
        default_factory=lambda: ["/health", "/metrics", "/docs", "/openapi.json"]
    )
    audit_log_enabled: bool = True

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", case_sensitive=False)

    @field_validator("cors_origins", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: List[str] | str) -> List[str]:
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

    @field_validator("alert_email_to", mode="before")
    @classmethod
    def parse_alert_email_to(cls, value: List[str] | str) -> List[str]:
        if isinstance(value, str):
            return [email.strip() for email in value.split(",") if email.strip()]
        return value

    @field_validator("rate_limit_exempt_paths", mode="before")
    @classmethod
    def parse_rate_limit_exempt_paths(cls, value: List[str] | str) -> List[str]:
        if isinstance(value, str):
            return [path.strip() for path in value.split(",") if path.strip()]
        return value

    @field_validator("auth_jwt_previous_secrets", mode="before")
    @classmethod
    def parse_auth_jwt_previous_secrets(cls, value: List[str] | str) -> List[str]:
        if isinstance(value, str):
            return [secret.strip() for secret in value.split(",") if secret.strip()]
        return value

    @field_validator("database_url", mode="before")
    @classmethod
    def normalize_database_url(cls, value: str) -> str:
        if not isinstance(value, str):
            return value

        url = value.strip()
        if url.startswith("postgres://"):
            return "postgresql+asyncpg://" + url[len("postgres://") :]
        if url.startswith("postgresql://") and "+asyncpg" not in url:
            return "postgresql+asyncpg://" + url[len("postgresql://") :]
        return url


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()

