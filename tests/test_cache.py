from __future__ import annotations

import json
import pytest
import pytest_asyncio
from unittest.mock import AsyncMock, patch

from gateway.services import cache


@pytest.mark.asyncio
async def test_cache_miss_on_empty():
    messages = [{"role": "user", "content": "Hello world test message"}]
    # Fresh index has no entries → always miss
    with patch("gateway.services.cache._get_index") as mock_idx:
        import faiss
        idx = faiss.IndexFlatIP(384)
        mock_idx.return_value = idx
        result = await cache.cache_lookup(messages, "gpt-4o-mini")
    assert result is None


@pytest.mark.asyncio
async def test_cache_store_and_hit():
    messages = [{"role": "user", "content": "What is 2+2?"}]
    response = {
        "id": "chatcmpl-test",
        "object": "chat.completion",
        "created": 1700000000,
        "model": "gpt-4o-mini",
        "choices": [{"index": 0, "message": {"role": "assistant", "content": "4"}, "finish_reason": "stop"}],
        "usage": {"prompt_tokens": 10, "completion_tokens": 1, "total_tokens": 11},
    }

    stored_data = {}

    async def fake_setex(key, ttl, val):
        stored_data[key] = val

    async def fake_get(key):
        val = stored_data.get(key)
        return val.encode() if isinstance(val, str) else val

    mock_redis = AsyncMock()
    mock_redis.setex = fake_setex
    mock_redis.get = fake_get

    with patch("gateway.services.cache._get_redis", return_value=mock_redis), \
         patch("gateway.services.cache._redis_client", mock_redis):

        await cache.cache_store(messages, "gpt-4o-mini", response)

        # Same query should hit
        similar_messages = [{"role": "user", "content": "What is 2+2?"}]
        hit = await cache.cache_lookup(similar_messages, "gpt-4o-mini")
        assert hit is not None
        assert hit["choices"][0]["message"]["content"] == "4"


@pytest.mark.asyncio
async def test_cache_below_threshold():
    """Semantically distant query should miss."""
    messages_stored = [{"role": "user", "content": "What is 2+2?"}]
    messages_query = [{"role": "user", "content": "Tell me about quantum physics and string theory"}]

    stored_data = {}

    async def fake_setex(key, ttl, val):
        stored_data[key] = val

    async def fake_get(key):
        val = stored_data.get(key)
        return val.encode() if isinstance(val, str) else val

    mock_redis = AsyncMock()
    mock_redis.setex = fake_setex
    mock_redis.get = fake_get

    response = {"id": "x", "model": "gpt-4o-mini", "choices": [], "usage": {}}

    with patch("gateway.services.cache._get_redis", return_value=mock_redis), \
         patch("gateway.services.cache._redis_client", mock_redis):
        await cache.cache_store(messages_stored, "gpt-4o-mini", response)
        hit = await cache.cache_lookup(messages_query, "gpt-4o-mini")
        assert hit is None
