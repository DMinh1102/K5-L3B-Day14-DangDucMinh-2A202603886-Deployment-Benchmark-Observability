"""
Cost guard (tiêu chí 8).

Cộng dồn chi phí LLM (USD) vào Redis theo ngày và tháng.
Vượt DAILY_BUDGET_USD hoặc MONTHLY_BUDGET_USD → HTTP 402.
"""
import logging
import time

from fastapi import HTTPException
from redis.exceptions import RedisError

from app.config import settings
from app.redis_client import r

logger = logging.getLogger(__name__)

# Giá USD / 1K tokens (tham khảo gpt-4o-mini)
PRICE_INPUT_PER_1K = 0.00015
PRICE_OUTPUT_PER_1K = 0.0006


def _daily_key() -> str:
    return f"cost:daily:{time.strftime('%Y-%m-%d', time.gmtime())}"


def _monthly_key() -> str:
    return f"cost:monthly:{time.strftime('%Y-%m', time.gmtime())}"


def check_budget() -> None:
    """Gọi TRƯỚC khi gọi LLM. Hết budget → raise HTTPException(status_code=402)."""
    if r is None:
        return
    try:
        daily_spent = float(r.get(_daily_key()) or 0.0)
        monthly_spent = float(r.get(_monthly_key()) or 0.0)
        if daily_spent >= settings.daily_budget_usd or monthly_spent >= settings.monthly_budget_usd:
            raise HTTPException(status_code=402, detail="LLM budget exceeded")
    except HTTPException:
        raise
    except RedisError as exc:
        logger.warning("Cost guard Redis unavailable", extra={"event": "redis_warn", "error": str(exc)})


def record_cost(input_tokens: int, output_tokens: int) -> float:
    """Gọi SAU khi gọi LLM. Cộng chi phí của request vào Redis, trả về chi phí request."""
    cost = (input_tokens / 1000.0) * PRICE_INPUT_PER_1K + (output_tokens / 1000.0) * PRICE_OUTPUT_PER_1K
    if r is not None:
        try:
            dkey = _daily_key()
            mkey = _monthly_key()
            pipe = r.pipeline()
            pipe.incrbyfloat(dkey, cost)
            pipe.expire(dkey, 2 * 24 * 3600)
            pipe.incrbyfloat(mkey, cost)
            pipe.expire(mkey, 35 * 24 * 3600)
            pipe.execute()
        except RedisError as exc:
            logger.warning("Failed to record cost in Redis", extra={"event": "redis_warn", "error": str(exc)})
    return round(cost, 8)
