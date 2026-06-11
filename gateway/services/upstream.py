"""Upstream HTTP calls with retry + exponential backoff + fallback routing."""
from __future__ import annotations

import asyncio
import json
import logging
import random
import time
from typing import AsyncIterator, Tuple

import httpx

from gateway.config import load_config, Route, RouteBackend
from gateway.models import ChatCompletionRequest

logger = logging.getLogger(__name__)

RETRYABLE_STATUS = {429, 500, 502, 503, 504}
MAX_RETRIES = 3
BASE_DELAY = 0.5


class UpstreamError(Exception):
    def __init__(self, status_code: int, detail: str):
        self.status_code = status_code
        self.detail = detail
        super().__init__(detail)


def _build_headers(api_key: str) -> dict:
    h = {"Content-Type": "application/json"}
    if api_key:
        h["Authorization"] = f"Bearer {api_key}"
    return h


def _redact(payload: dict, redact: bool) -> dict:
    if not redact:
        return payload
    out = dict(payload)
    messages = []
    for m in out.get("messages", []):
        redacted = dict(m)
        if isinstance(redacted.get("content"), str):
            redacted["content"] = "[REDACTED]"
        messages.append(redacted)
    out["messages"] = messages
    return out


async def _call_once(
    client: httpx.AsyncClient,
    base_url: str,
    api_key: str,
    payload: dict,
    stream: bool,
    timeout: int,
) -> httpx.Response:
    url = base_url.rstrip("/") + "/chat/completions"
    req = client.build_request(
        "POST", url, json=payload, headers=_build_headers(api_key)
    )
    if stream:
        return await client.send(req, stream=True)
    return await client.send(req)


async def _stream_with_cleanup(resp: httpx.Response, client: httpx.AsyncClient) -> AsyncIterator[bytes]:
    """Yield SSE bytes then close the client — keeps the connection alive for the full stream."""
    try:
        async for chunk in resp.aiter_bytes():
            yield chunk
    finally:
        await client.aclose()


async def call_upstream(
    request: ChatCompletionRequest,
    route: Route,
) -> Tuple[dict | AsyncIterator[bytes], str, str, bool]:
    """
    Returns (response_data_or_stream, served_model, backend_name, fallback_used).
    response_data is a parsed dict for non-streaming, or an async generator of SSE bytes for streaming.
    """
    cfg = load_config()
    pii = cfg.sentinel.pii_redaction
    payload_base = request.model_dump(exclude_none=True, exclude={"model"})

    fallback_used = False
    last_exc: Exception | None = None
    is_streaming = request.stream or False

    for i, rb in enumerate(route.backends):
        if i > 0:
            fallback_used = True

        backend_def = cfg.backends.get(rb.backend)
        if backend_def is None:
            logger.error("Unknown backend %s", rb.backend)
            continue

        served_model = rb.model or request.model
        payload = {"model": served_model, **payload_base}
        if pii:
            payload = _redact(payload, True)

        api_key = cfg.get_backend_api_key(rb.backend)
        timeout = backend_def.timeout

        for attempt in range(MAX_RETRIES):
            # For streaming we manage the client lifetime manually so the
            # connection stays open while the caller consumes the iterator.
            client = httpx.AsyncClient(timeout=timeout)
            try:
                resp = await _call_once(client, backend_def.base_url, api_key, payload, is_streaming, timeout)

                if resp.status_code in RETRYABLE_STATUS and attempt < MAX_RETRIES - 1:
                    body = await resp.aread()
                    await client.aclose()
                    delay = BASE_DELAY * (2 ** attempt) + random.uniform(0, 0.3)
                    logger.warning(
                        "Backend %s returned %d, retry %d in %.2fs",
                        rb.backend, resp.status_code, attempt + 1, delay,
                    )
                    await asyncio.sleep(delay)
                    continue

                if resp.status_code >= 400:
                    body = await resp.aread()
                    await client.aclose()
                    raise UpstreamError(resp.status_code, body.decode()[:512])

                if is_streaming:
                    # _stream_with_cleanup owns client and closes it after the last chunk
                    return _stream_with_cleanup(resp, client), served_model, rb.backend, fallback_used
                else:
                    data = resp.json()
                    await client.aclose()
                    return data, served_model, rb.backend, fallback_used

            except (httpx.TimeoutException, httpx.ConnectError) as exc:
                await client.aclose()
                last_exc = exc
                if attempt < MAX_RETRIES - 1:
                    delay = BASE_DELAY * (2 ** attempt) + random.uniform(0, 0.3)
                    logger.warning("Backend %s network error, retry %d: %s", rb.backend, attempt + 1, exc)
                    await asyncio.sleep(delay)
                    continue
                logger.warning("Backend %s failed after %d retries, trying next", rb.backend, MAX_RETRIES)
                break

            except UpstreamError as exc:
                last_exc = exc
                if exc.status_code not in RETRYABLE_STATUS:
                    logger.warning("Backend %s non-retryable error %d", rb.backend, exc.status_code)
                    break
                if attempt >= MAX_RETRIES - 1:
                    break

            except Exception:
                await client.aclose()
                raise

    raise UpstreamError(502, f"All backends exhausted. Last error: {last_exc}")
