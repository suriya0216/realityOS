from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, Integer, String, Text
from sqlalchemy.orm import Mapped, declarative_base, mapped_column

Base = declarative_base()


class TelemetryRecord(Base):
    __tablename__ = "telemetry_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)

    people_count: Mapped[int] = mapped_column(Integer)
    density_level: Mapped[str] = mapped_column(String(16))
    motion_intensity: Mapped[float] = mapped_column(Float)

    engagement_score: Mapped[float] = mapped_column(Float)
    crowd_stability_score: Mapped[float] = mapped_column(Float)
    risk_index: Mapped[float] = mapped_column(Float)
    engagement_drop: Mapped[bool] = mapped_column(Boolean)
    abnormal_spike: Mapped[bool] = mapped_column(Boolean)

    predicted_people: Mapped[int] = mapped_column(Integer)
    predicted_engagement: Mapped[str] = mapped_column(String(16))
    risk_probability: Mapped[float] = mapped_column(Float)

    decision: Mapped[str] = mapped_column(Text)
    decision_confidence: Mapped[float] = mapped_column(Float)
    alert: Mapped[bool] = mapped_column(Boolean)

    explanation: Mapped[str] = mapped_column(Text)


class AlertEvent(Base):
    __tablename__ = "alert_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    people_count: Mapped[int] = mapped_column(Integer)
    density_level: Mapped[str] = mapped_column(String(16))
    risk_probability: Mapped[float] = mapped_column(Float)
    decision: Mapped[str] = mapped_column(Text)
    explanation: Mapped[str] = mapped_column(Text)
    webhook_sent: Mapped[bool] = mapped_column(Boolean, default=False)
    webhook_status: Mapped[str] = mapped_column(String(255), default="not-configured")


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    event_type: Mapped[str] = mapped_column(String(64), index=True)
    actor_role: Mapped[str] = mapped_column(String(32))
    actor_id: Mapped[str] = mapped_column(String(128))
    source_ip: Mapped[str] = mapped_column(String(64))
    path: Mapped[str] = mapped_column(String(255))
    method: Mapped[str] = mapped_column(String(16))
    status_code: Mapped[int] = mapped_column(Integer)
    trace_id: Mapped[str] = mapped_column(String(128))
    details: Mapped[str] = mapped_column(Text)


class ProjectUser(Base):
    __tablename__ = "project_users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

