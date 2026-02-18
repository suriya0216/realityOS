from __future__ import annotations

import logging
import threading
from datetime import datetime, timezone

try:
    import redis.asyncio as redis_async
except Exception:  # pragma: no cover - optional runtime dependency
    redis_async = None

from config import Settings


class TokenBlocklist:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.logger = logging.getLogger("realityos.security.token_blocklist")

        self._redis = None
        self._mode = "memory"
        self._lock = threading.Lock()
        self._memory_tokens: dict[str, float] = {}

    @property
    def mode(self) -> str:
        return self._mode

    async def start(self) -> None:
        if not self.settings.auth_token_revocation_enabled:
            self._mode = "disabled"
            self.logger.info("Token revocation disabled")
            return

        if not self.settings.redis_enabled or redis_async is None:
            self._mode = "memory"
            self.logger.info("Token blocklist using in-memory store")
            return

        try:
            self._redis = redis_async.from_url(self.settings.redis_url, decode_responses=True)
            await self._redis.ping()
            self._mode = "redis"
            self.logger.info("Token blocklist using redis backend")
        except Exception as exc:  # pragma: no cover - network variability
            self.logger.warning("Token blocklist redis unavailable, using memory fallback: %s", exc)
            self._redis = None
            self._mode = "memory"

    async def stop(self) -> None:
        if self._redis is not None:
            await self._redis.aclose()
            self._redis = None

    async def revoke(self, token_id: str, expires_at: datetime) -> bool:
        if not self.settings.auth_token_revocation_enabled:
            return False

        ttl_seconds = int((expires_at - datetime.now(timezone.utc)).total_seconds())
        if ttl_seconds <= 0:
            return False

        key = self._token_key(token_id)
        if self._mode == "redis" and self._redis is not None:
            try:
                await self._redis.set(key, "1", ex=ttl_seconds)
                return True
            except Exception as exc:  # pragma: no cover - network variability
                self.logger.warning("Redis revoke failed; using memory fallback: %s", exc)
                self._mode = "memory"

        expiry_epoch = expires_at.timestamp()
        with self._lock:
            self._prune_memory_locked()
            self._memory_tokens[token_id] = expiry_epoch
        return True

    async def is_revoked(self, token_id: str) -> bool:
        if not self.settings.auth_token_revocation_enabled:
            return False

        key = self._token_key(token_id)
        if self._mode == "redis" and self._redis is not None:
            try:
                return bool(await self._redis.exists(key))
            except Exception as exc:  # pragma: no cover - network variability
                self.logger.warning("Redis revoke check failed; using memory fallback: %s", exc)
                self._mode = "memory"

        with self._lock:
            self._prune_memory_locked()
            return token_id in self._memory_tokens

    def _token_key(self, token_id: str) -> str:
        return f"{self.settings.redis_prefix}:revoked:{token_id}"

    def _prune_memory_locked(self) -> None:
        now_epoch = datetime.now(timezone.utc).timestamp()
        expired = [token for token, expiry in self._memory_tokens.items() if expiry <= now_epoch]
        for token in expired:
            self._memory_tokens.pop(token, None)
