"""
Rate limiting (tiêu chí 7).

Sliding window 60 giây lưu trong Redis sorted set theo từng API key.
"""
import hashlib
import logging
import time
import uuid

from fastapi import HTTPException
from redis.exceptions import RedisError

from app.config import settings
from app.redis_client import r

logger = logging.getLogger(__name__)
WINDOW_SECONDS = 60


def _rate_key(api_key: str) -> str:
    digest = hashlib.sha256(api_key.encode("utf-8")).hexdigest()[:16]
    return f"rate_limit:{digest}"


def check_rate_limit(key: str) -> None:
    """Kiểm tra sliding window 60s trong Redis; vượt giới hạn → HTTP 429."""
    if r is None:
        return

    redis_key = _rate_key(key)
    now = time.time()
    window_start = now - WINDOW_SECONDS
    limit = settings.rate_limit_per_minute

    try:
        pipe = r.pipeline()
        pipe.zremrangebyscore(redis_key, 0, window_start)
        pipe.zcard(redis_key)
        _, current_count = pipe.execute()

        if current_count >= limit:
            raise HTTPException(
                status_code=429,
                detail="Rate limit exceeded",
                headers={"Retry-After": str(WINDOW_SECONDS)},
            )

        member = f"{now}:{uuid.uuid4().hex}"
        pipe = r.pipeline()
        pipe.zadd(redis_key, {member: now})
        pipe.expire(redis_key, WINDOW_SECONDS)
        pipe.execute()
    except HTTPException:
        raise
    except RedisError as exc:
        logger.warning("Rate limiter Redis unavailable", extra={"event": "redis_warn", "error": str(exc)})
