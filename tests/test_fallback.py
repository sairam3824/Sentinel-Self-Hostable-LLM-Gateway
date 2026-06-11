from __future__ import annotations

import json
import pytest
from unittest.mock import AsyncMock, patch, MagicMock
import httpx

from gateway.config import load_config
from gateway.models import ChatCompletionRequest
from gateway.services.upstream import call_upstream, UpstreamError


def _make_request(model="gpt-4o-mini", stream=False):
    return ChatCompletionRequest(
        model=model,
        messages=[{"role": "user", "content": "Hi"}],
        temperature=0.0,
        stream=stream,
    )


FAKE_RESPONSE = {
    "id": "chatcmpl-abc",
    "object": "chat.completion",
    "created": 1700000000,
    "model": "gpt-4o-mini",
    "choices": [{"index": 0, "message": {"role": "assistant", "content": "Hello"}, "finish_reason": "stop"}],
    "usage": {"prompt_tokens": 5, "completion_tokens": 2, "total_tokens": 7},
}


@pytest.mark.asyncio
async def test_primary_success():
    cfg = load_config()
    route = cfg.find_route("gpt-4o-mini")
    req = _make_request()

    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = FAKE_RESPONSE

    with patch("gateway.services.upstream._call_once", new=AsyncMock(return_value=mock_resp)):
        data, served, backend, fallback = await call_upstream(req, route)

    assert served == "gpt-4o-mini"
    assert fallback is False
    assert data["choices"][0]["message"]["content"] == "Hello"


@pytest.mark.asyncio
async def test_fallback_on_500():
    cfg = load_config()
    route = cfg.find_route("gpt-4o-mini")
    req = _make_request()

    call_count = 0

    async def fake_call(client, base_url, api_key, payload, stream, timeout):
        nonlocal call_count
        call_count += 1
        if "openai.com" in base_url:
            r = MagicMock()
            r.status_code = 500
            r.aread = AsyncMock(return_value=b"Internal Server Error")
            return r
        # ollama
        r = MagicMock()
        r.status_code = 200
        r.json.return_value = {**FAKE_RESPONSE, "model": "qwen2.5:7b"}
        return r

    with patch("gateway.services.upstream._call_once", new=fake_call):
        data, served, backend, fallback = await call_upstream(req, route)

    assert fallback is True
    assert backend == "ollama"


@pytest.mark.asyncio
async def test_all_backends_fail():
    cfg = load_config()
    route = cfg.find_route("gpt-4o-mini")
    req = _make_request()

    async def fake_call(client, base_url, api_key, payload, stream, timeout):
        r = MagicMock()
        r.status_code = 503
        r.aread = AsyncMock(return_value=b"Service Unavailable")
        return r

    with patch("gateway.services.upstream._call_once", new=fake_call):
        with pytest.raises(UpstreamError) as exc_info:
            await call_upstream(req, route)

    assert exc_info.value.status_code == 502
