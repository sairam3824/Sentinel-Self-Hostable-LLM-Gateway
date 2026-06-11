from __future__ import annotations

import asyncio
import json
import time
import uuid
from typing import AsyncIterator

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import StreamingResponse

from gateway.config import load_config, VirtualKey
from gateway.models import ChatCompletionRequest, ChatCompletionResponse, UsageInfo
from gateway.services import cache, cost, rate_limit, upstream, log_service

router = APIRouter()


def _get_vk(request: Request) -> VirtualKey:
    return request.state.virtual_key


def _estimate_tokens(messages: list[dict]) -> int:
    total = 0
    for m in messages:
        content = m.get("content", "")
        if isinstance(content, str):
            total += len(content) // 4
    return max(total, 10)


@router.post("/v1/chat/completions")
async def chat_completions(
    body: ChatCompletionRequest,
    request: Request,
    vk: VirtualKey = Depends(_get_vk),
):
    cfg = load_config()
    request_id = "sentinel-" + uuid.uuid4().hex[:12]
    start_ms = time.time()

    # Rate limit check
    estimated_tokens = _estimate_tokens([m.model_dump() for m in body.messages])
    allowed, retry_after = await rate_limit.check_rate_limit(vk, estimated_tokens)
    if not allowed:
        raise HTTPException(
            status_code=429,
            detail=f"Rate limit exceeded. Retry after {retry_after}s",
            headers={"Retry-After": str(retry_after)},
        )

    # Log request
    log_service.log_request(
        request_id, vk.name, body.model,
        [m.model_dump() for m in body.messages],
        cfg.sentinel.pii_redaction,
    )

    # Semantic cache lookup (non-streaming only; skip for high temperature)
    cache_hit = False
    temperature = body.temperature if body.temperature is not None else 1.0
    if not body.stream and temperature <= cfg.cache.max_temperature:
        cached = await cache.cache_lookup([m.model_dump() for m in body.messages], body.model)
        if cached is not None:
            cache_hit = True
            latency_ms = int((time.time() - start_ms) * 1000)
            asyncio.create_task(cost.record_request(
                request_id=request_id,
                virtual_key_name=vk.name,
                request_model=body.model,
                served_model=cached.get("model", body.model),
                backend="cache",
                prompt_tokens=cached.get("usage", {}).get("prompt_tokens", 0),
                completion_tokens=cached.get("usage", {}).get("completion_tokens", 0),
                latency_ms=latency_ms,
                cache_hit=True,
                fallback_used=False,
            ))
            return Response(
                content=json.dumps(cached),
                media_type="application/json",
                headers={"X-Sentinel-Cache": "hit", "X-Sentinel-Request-Id": request_id},
            )

    # Route
    route = cfg.find_route(body.model)
    if route is None:
        raise HTTPException(status_code=400, detail=f"No route configured for model: {body.model}")

    # Call upstream
    try:
        result, served_model, backend_name, fallback_used = await upstream.call_upstream(body, route)
    except upstream.UpstreamError as exc:
        latency_ms = int((time.time() - start_ms) * 1000)
        asyncio.create_task(cost.record_request(
            request_id=request_id,
            virtual_key_name=vk.name,
            request_model=body.model,
            served_model=body.model,
            backend="unknown",
            prompt_tokens=0,
            completion_tokens=0,
            latency_ms=latency_ms,
            cache_hit=False,
            fallback_used=False,
            error=True,
            error_message=exc.detail[:256],
        ))
        raise HTTPException(status_code=exc.status_code, detail=exc.detail)

    # Streaming response
    if body.stream:
        async def stream_generator(byte_iter: AsyncIterator[bytes]):
            async for chunk in byte_iter:
                yield chunk

        return StreamingResponse(
            stream_generator(result),
            media_type="text/event-stream",
            headers={
                "X-Sentinel-Cache": "miss",
                "X-Sentinel-Request-Id": request_id,
                "X-Sentinel-Backend": backend_name,
                "X-Sentinel-Fallback": str(fallback_used).lower(),
            },
        )

    # Non-streaming
    latency_ms = int((time.time() - start_ms) * 1000)
    usage = result.get("usage", {})
    prompt_tokens = usage.get("prompt_tokens", 0)
    completion_tokens = usage.get("completion_tokens", 0)

    log_service.log_response(
        request_id, served_model, backend_name,
        usage, cache_hit, fallback_used, latency_ms,
    )

    # Store in cache
    if temperature <= cfg.cache.max_temperature:
        asyncio.create_task(cache.cache_store(
            [m.model_dump() for m in body.messages], served_model, result
        ))

    asyncio.create_task(cost.record_request(
        request_id=request_id,
        virtual_key_name=vk.name,
        request_model=body.model,
        served_model=served_model,
        backend=backend_name,
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        latency_ms=latency_ms,
        cache_hit=False,
        fallback_used=fallback_used,
    ))

    return Response(
        content=json.dumps(result),
        media_type="application/json",
        headers={
            "X-Sentinel-Cache": "miss",
            "X-Sentinel-Request-Id": request_id,
            "X-Sentinel-Backend": backend_name,
            "X-Sentinel-Fallback": str(fallback_used).lower(),
        },
    )
