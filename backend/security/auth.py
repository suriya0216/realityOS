from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from config import Settings


@dataclass
class AuthClaims:
    subject: str
    role: str
    expires_at: datetime
    issued_at: datetime
    token_id: str
    issuer: str


class AdminAuthManager:
    def __init__(self, settings: Settings) -> None:
        self._password = settings.admin_password
        self._password_hash = settings.admin_password_hash
        self._ttl = timedelta(minutes=settings.admin_session_ttl_minutes)
        self._issuer = settings.auth_jwt_issuer
        self._algorithm = settings.auth_jwt_algorithm
        self._active_kid = settings.auth_jwt_active_kid.strip() or "primary"

        self._keys: list[tuple[str, bytes]] = []
        primary_secret = settings.auth_jwt_secret.encode("utf-8")
        self._keys.append((self._active_kid, primary_secret))

        seen = {settings.auth_jwt_secret}
        for index, legacy_secret in enumerate(settings.auth_jwt_previous_secrets):
            secret = legacy_secret.strip()
            if not secret or secret in seen:
                continue
            seen.add(secret)
            self._keys.append((f"legacy-{index + 1}", secret.encode("utf-8")))

    @property
    def active_kid(self) -> str:
        return self._active_kid

    @property
    def signing_key_count(self) -> int:
        return len(self._keys)

    @property
    def key_rotation_enabled(self) -> bool:
        return len(self._keys) > 1

    def login(self, password: str) -> tuple[str, datetime] | None:
        if not self._is_valid_password(password):
            return None

        return self.issue_token(subject="admin", role="admin")

    def issue_token(self, *, subject: str, role: str, ttl_minutes: int | None = None) -> tuple[str, datetime]:
        claims = self._build_claims(role=role, subject=subject, ttl_minutes=ttl_minutes)
        token = self._encode_jwt(claims)
        return token, claims.expires_at

    def validate(self, token: str, required_role: str | None = None) -> AuthClaims | None:
        claims = self._decode_jwt(token)
        if claims is None:
            return None

        if required_role is not None and claims.role != required_role:
            return None

        return claims

    def _is_valid_password(self, password: str) -> bool:
        if self._password_hash:
            incoming_hash = hashlib.sha256(password.encode("utf-8")).hexdigest()
            return secrets.compare_digest(incoming_hash, self._password_hash)

        return secrets.compare_digest(password, self._password)

    def _build_claims(self, role: str, subject: str, ttl_minutes: int | None = None) -> AuthClaims:
        issued_at = datetime.now(timezone.utc)
        ttl = self._ttl if ttl_minutes is None else timedelta(minutes=ttl_minutes)
        expires_at = issued_at + ttl
        return AuthClaims(
            subject=subject,
            role=role,
            expires_at=expires_at,
            issued_at=issued_at,
            token_id=uuid4().hex,
            issuer=self._issuer,
        )

    def _encode_jwt(self, claims: AuthClaims) -> str:
        header = {"alg": self._algorithm, "typ": "JWT", "kid": self._active_kid}
        payload = {
            "sub": claims.subject,
            "role": claims.role,
            "exp": int(claims.expires_at.timestamp()),
            "iat": int(claims.issued_at.timestamp()),
            "iss": claims.issuer,
            "jti": claims.token_id,
        }
        header_b64 = _b64url_encode_json(header)
        payload_b64 = _b64url_encode_json(payload)
        signed = f"{header_b64}.{payload_b64}".encode("utf-8")
        signature = hmac.new(self._keys[0][1], signed, hashlib.sha256).digest()
        return f"{header_b64}.{payload_b64}.{_b64url_encode_bytes(signature)}"

    def _decode_jwt(self, token: str) -> AuthClaims | None:
        parts = token.split(".")
        if len(parts) != 3:
            return None

        header_b64, payload_b64, sig_b64 = parts
        signed = f"{header_b64}.{payload_b64}".encode("utf-8")
        try:
            incoming_sig = _b64url_decode_bytes(sig_b64)
        except Exception:
            return None

        try:
            header = _b64url_decode_json(header_b64)
            payload = _b64url_decode_json(payload_b64)
        except Exception:
            return None

        if header.get("alg") != self._algorithm:
            return None
        if payload.get("iss") != self._issuer:
            return None

        key_id = header.get("kid")
        verification_secrets = self._verification_secrets(key_id if isinstance(key_id, str) else None)

        matched_signature = False
        for secret in verification_secrets:
            expected_sig = hmac.new(secret, signed, hashlib.sha256).digest()
            if secrets.compare_digest(expected_sig, incoming_sig):
                matched_signature = True
                break

        if not matched_signature:
            return None

        exp_raw = payload.get("exp")
        iat_raw = payload.get("iat")
        if not isinstance(exp_raw, int) or not isinstance(iat_raw, int):
            return None

        now = datetime.now(timezone.utc)
        expires_at = datetime.fromtimestamp(exp_raw, tz=timezone.utc)
        issued_at = datetime.fromtimestamp(iat_raw, tz=timezone.utc)
        if expires_at <= now:
            return None
        if issued_at > (now + timedelta(minutes=2)):
            return None

        role = payload.get("role")
        subject = payload.get("sub")
        token_id = payload.get("jti")
        if not isinstance(role, str) or not isinstance(subject, str) or not isinstance(token_id, str):
            return None

        return AuthClaims(
            subject=subject,
            role=role,
            expires_at=expires_at,
            issued_at=issued_at,
            token_id=token_id,
            issuer=self._issuer,
        )

    def _verification_secrets(self, key_id: str | None) -> list[bytes]:
        if not key_id:
            return [secret for _, secret in self._keys]

        keyed = [secret for kid, secret in self._keys if kid == key_id]
        if keyed:
            return keyed
        return [secret for _, secret in self._keys]


def _b64url_encode_json(data: dict) -> str:
    raw = json.dumps(data, separators=(",", ":"), sort_keys=True).encode("utf-8")
    return _b64url_encode_bytes(raw)


def _b64url_decode_json(data: str) -> dict:
    raw = _b64url_decode_bytes(data)
    return json.loads(raw.decode("utf-8"))


def _b64url_encode_bytes(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("utf-8").rstrip("=")


def _b64url_decode_bytes(data: str) -> bytes:
    padding = "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode(data + padding)
