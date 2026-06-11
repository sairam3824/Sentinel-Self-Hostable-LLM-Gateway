from __future__ import annotations

import pytest
from unittest.mock import AsyncMock, patch, MagicMock

from gateway.config import VirtualKey
from gateway.services.rate_limit import check_rate_limit


def _make_vk(rpm=10, tpm=1000):
    return VirtualKey(key="sk-test", name="test", rpm_limit=rpm, tpm_limit=tpm)


@pytest.mark.asyncio
async def test_allowed_under_limit():
    vk = _make_vk(rpm=60, tpm=100_000)

    mock_redis = AsyncMock()
    mock_redis.evalsha = AsyncMock(return_value=[1, 0])

    with patch("gateway.services.rate_limit._get_redis", return_value=mock_redis), \
         patch("gateway.services.rate_limit._get_sha", return_value="abc123"):
        allowed, retry = await check_rate_limit(vk, tokens_requested=100)

    assert allowed is True
    assert retry == 0


@pytest.mark.asyncio
async def test_blocked_by_rpm():
    vk = _make_vk(rpm=1, tpm=100_000)

    call_count = 0

    async def fake_evalsha(sha, num_keys, *args):
        nonlocal call_count
        call_count += 1
        # First call (RPM) fails
        return [0, 5]

    mock_redis = AsyncMock()
    mock_redis.evalsha = fake_evalsha

    with patch("gateway.services.rate_limit._get_redis", return_value=mock_redis), \
         patch("gateway.services.rate_limit._get_sha", return_value="abc123"):
        allowed, retry = await check_rate_limit(vk, tokens_requested=10)

    assert allowed is False
    assert retry == 5


@pytest.mark.asyncio
async def test_blocked_by_tpm():
    vk = _make_vk(rpm=60, tpm=100)

    call_results = [[1, 0], [0, 30]]
    call_idx = 0

    async def fake_evalsha(sha, num_keys, *args):
        nonlocal call_idx
        result = call_results[call_idx]
        call_idx += 1
        return result

    mock_redis = AsyncMock()
    mock_redis.evalsha = fake_evalsha

    with patch("gateway.services.rate_limit._get_redis", return_value=mock_redis), \
         patch("gateway.services.rate_limit._get_sha", return_value="abc123"):
        allowed, retry = await check_rate_limit(vk, tokens_requested=200)

    assert allowed is False
    assert retry == 30
