from __future__ import annotations

import pytest
from gateway.config import load_config


def test_cost_calculation_openai():
    cfg = load_config()
    # gpt-4o: $2.50/1M input, $10/1M output
    cost = cfg.cost_for("gpt-4o", prompt_tokens=1_000_000, completion_tokens=1_000_000)
    assert abs(cost - 12.50) < 0.001


def test_cost_calculation_mini():
    cfg = load_config()
    cost = cfg.cost_for("gpt-4o-mini", prompt_tokens=100_000, completion_tokens=50_000)
    # 0.1M * 0.15 + 0.05M * 0.60 = 0.015 + 0.030 = 0.045
    assert abs(cost - 0.045) < 0.0001


def test_cost_free_local_model():
    cfg = load_config()
    cost = cfg.cost_for("qwen2.5:7b", prompt_tokens=100_000, completion_tokens=100_000)
    assert cost == 0.0


def test_cost_unknown_model():
    cfg = load_config()
    cost = cfg.cost_for("unknown-model-xyz", prompt_tokens=100_000, completion_tokens=100_000)
    assert cost == 0.0


@pytest.mark.asyncio
async def test_record_and_query():
    from gateway.services.cost import record_request, get_usage_summary
    from gateway.db.database import get_engine
    from gateway.db.models import Base

    engine = await get_engine()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    await record_request(
        request_id="test-001",
        virtual_key_name="test-key",
        request_model="gpt-4o-mini",
        served_model="gpt-4o-mini",
        backend="openai",
        prompt_tokens=100,
        completion_tokens=50,
        latency_ms=350,
        cache_hit=False,
        fallback_used=False,
    )

    summary = await get_usage_summary(hours=1)
    assert summary["total_requests"] >= 1
    assert summary["total_cost_usd"] >= 0
