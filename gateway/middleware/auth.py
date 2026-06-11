from __future__ import annotations

import json

from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import Response

from gateway.config import load_config

PASSTHROUGH_PATHS = {"/health", "/docs", "/openapi.json", "/redoc"}


def _json_error(status: int, detail: str) -> Response:
    body = json.dumps({"detail": detail})
    return Response(content=body, status_code=status, media_type="application/json")


class AuthMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        if request.url.path in PASSTHROUGH_PATHS:
            return await call_next(request)

        auth = request.headers.get("Authorization", "")
        if not auth.startswith("Bearer "):
            return _json_error(401, "Missing Bearer token")

        raw_key = auth.removeprefix("Bearer ").strip()
        cfg = load_config()
        vk = cfg.get_key(raw_key)
        if vk is None:
            return _json_error(401, "Invalid API key")

        request.state.virtual_key = vk
        return await call_next(request)
