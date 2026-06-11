"""Cost tracking — writes to SQLite via SQLAlchemy async."""
from __future__ import annotations

import logging
from datetime import datetime

from sqlalchemy import select, func, text

from gateway.config import load_config
from gateway.db.database import get_session_factory
from gateway.db.models import RequestLog

logger = logging.getLogger(__name__)


async def record_request(
    *,
    request_id: str,
    virtual_key_name: str,
    request_model: str,
    served_model: str,
    backend: str,
    prompt_tokens: int,
    completion_tokens: int,
    latency_ms: int,
    cache_hit: bool,
    fallback_used: bool,
    error: bool = False,
    error_message: str | None = None,
) -> None:
    cfg = load_config()
    cost = cfg.cost_for(served_model, prompt_tokens, completion_tokens)

    factory = await get_session_factory()
    async with factory() as session:
        log = RequestLog(
            request_id=request_id,
            virtual_key_name=virtual_key_name,
            request_model=request_model,
            served_model=served_model,
            backend=backend,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=prompt_tokens + completion_tokens,
            cost_usd=cost,
            latency_ms=latency_ms,
            cache_hit=cache_hit,
            fallback_used=fallback_used,
            error=error,
            error_message=error_message,
        )
        session.add(log)
        await session.commit()


async def get_usage_summary(hours: int = 24) -> dict:
    factory = await get_session_factory()
    async with factory() as session:
        result = await session.execute(
            text("""
                SELECT
                    virtual_key_name,
                    served_model,
                    COUNT(*) AS requests,
                    SUM(prompt_tokens) AS prompt_tokens,
                    SUM(completion_tokens) AS completion_tokens,
                    SUM(cost_usd) AS cost_usd,
                    AVG(latency_ms) AS avg_latency_ms,
                    SUM(CASE WHEN cache_hit THEN 1 ELSE 0 END) AS cache_hits,
                    SUM(CASE WHEN error THEN 1 ELSE 0 END) AS errors
                FROM request_logs
                WHERE created_at >= datetime('now', :offset)
                GROUP BY virtual_key_name, served_model
                ORDER BY cost_usd DESC
            """),
            {"offset": f"-{hours} hours"},
        )
        rows = [dict(r._mapping) for r in result]

    total_requests = sum(r["requests"] for r in rows)
    total_cost = sum(r["cost_usd"] for r in rows)
    total_cache_hits = sum(r["cache_hits"] for r in rows)
    cache_hit_rate = total_cache_hits / total_requests if total_requests else 0.0

    return {
        "hours": hours,
        "total_requests": total_requests,
        "total_cost_usd": round(total_cost, 6),
        "cache_hit_rate": round(cache_hit_rate, 4),
        "breakdown": rows,
    }


async def get_timeseries(hours: int = 24, bucket_minutes: int = 15) -> list[dict]:
    factory = await get_session_factory()
    async with factory() as session:
        result = await session.execute(
            text("""
                SELECT
                    strftime('%Y-%m-%dT%H:', created_at) ||
                        printf('%02d', (strftime('%M', created_at) / :bucket) * :bucket) || ':00Z'
                        AS bucket,
                    COUNT(*) AS requests,
                    SUM(cost_usd) AS cost_usd,
                    AVG(latency_ms) AS avg_latency_ms,
                    SUM(CASE WHEN cache_hit THEN 1 ELSE 0 END) AS cache_hits,
                    SUM(CASE WHEN error THEN 1 ELSE 0 END) AS errors
                FROM request_logs
                WHERE created_at >= datetime('now', :offset)
                GROUP BY bucket
                ORDER BY bucket
            """),
            {"offset": f"-{hours} hours", "bucket": bucket_minutes},
        )
        return [dict(r._mapping) for r in result]
