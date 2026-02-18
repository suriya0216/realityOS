from datetime import datetime

from pydantic import BaseModel, Field


class PerceptionOutput(BaseModel):
    timestamp: datetime
    people_count: int = Field(ge=0)
    density_level: str
    motion_intensity: float = Field(ge=0, le=1)


class BehavioralOutput(BaseModel):
    engagement_score: float = Field(ge=0, le=1)
    crowd_stability_score: float = Field(ge=0, le=1)
    risk_index: float = Field(ge=0, le=1)
    engagement_drop: bool
    abnormal_spike: bool


class PredictionOutput(BaseModel):
    predicted_people: int = Field(ge=0)
    predicted_engagement: str
    risk_probability: float = Field(ge=0, le=1)


class DecisionOutput(BaseModel):
    decision: str
    confidence: float = Field(ge=0, le=1)
    alert: bool = False


class RuntimeFeatureOutput(BaseModel):
    system_type: str
    trend_direction: str
    predicted_people_5m: int = Field(ge=0)
    predicted_risk_5m: float = Field(ge=0, le=1)
    confidence: float = Field(ge=0, le=1)
    rationale: str


class RealitySnapshot(BaseModel):
    perception: PerceptionOutput
    behavior: BehavioralOutput
    prediction: PredictionOutput
    decision: DecisionOutput
    runtime_feature: RuntimeFeatureOutput | None = None
    explanation: str


class AdminLoginRequest(BaseModel):
    password: str = Field(min_length=4, max_length=256)


class AdminLoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_at: datetime
    role: str = "admin"


class AdminLogoutResponse(BaseModel):
    revoked: bool
    token_id: str


class AlertEventOutput(BaseModel):
    id: int
    timestamp: datetime
    people_count: int = Field(ge=0)
    density_level: str
    risk_probability: float = Field(ge=0, le=1)
    decision: str
    explanation: str
    webhook_sent: bool
    webhook_status: str


class AuditLogOutput(BaseModel):
    id: int
    timestamp: datetime
    event_type: str
    actor_role: str
    actor_id: str
    source_ip: str
    path: str
    method: str
    status_code: int
    trace_id: str
    details: str


class SecurityCheckOutput(BaseModel):
    code: str
    status: str
    message: str


class SecurityInspectionOutput(BaseModel):
    timestamp: datetime
    environment: str
    overall_status: str
    perception_mode: str
    database_backend: str
    active_signing_kid: str
    signing_key_count: int = Field(ge=1)
    key_rotation_enabled: bool
    redis_required_in_production: bool
    session_ttl_minutes: int = Field(ge=1)
    rate_limit_enabled: bool
    rate_limit_backend: str
    token_revocation_enabled: bool
    token_blocklist_backend: str
    audit_log_enabled: bool
    checks: list[SecurityCheckOutput]


class PerceptionModeInspectionOutput(BaseModel):
    runtime_mode: str
    requested_mode: str
    source: str
    simulation_fallback_enabled: bool


class PerceptionModeUpdateRequest(BaseModel):
    mode: str = Field(pattern="^(auto|simulation|live)$")


class PerceptionModeUpdateResponse(BaseModel):
    runtime_mode: str
    requested_mode: str
    source: str
    simulation_fallback_enabled: bool


class AccessRegisterRequest(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    email: str = Field(min_length=5, max_length=255)
    password: str = Field(min_length=6, max_length=256)


class AccessLoginRequest(BaseModel):
    email: str = Field(min_length=5, max_length=255)
    password: str = Field(min_length=6, max_length=256)


class AccessSessionResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_at: datetime
    role: str = "user"
    user_id: str
    name: str
    email: str

