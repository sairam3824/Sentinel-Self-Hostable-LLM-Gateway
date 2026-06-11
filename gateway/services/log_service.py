"""Structured request/response logging with optional PII redaction."""
from __future__ import annotations

import logging
import re
from typing import Any

logger = logging.getLogger("sentinel.access")

_EMAIL_RE = re.compile(r"[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}")
_PHONE_RE = re.compile(r"\b(\+?1[-.\s]?)?\(?\d{3}\)?[-.\s]\d{3}[-.\s]\d{4}\b")
_SSN_RE = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")


def redact_text(text: str) -> str:
    text = _EMAIL_RE.sub("[EMAIL]", text)
    text = _PHONE_RE.sub("[PHONE]", text)
    text = _SSN_RE.sub("[SSN]", text)
    return text


def log_request(request_id: str, key_name: str, model: str, messages: list[dict], pii_redact: bool) -> None:
    if pii_redact:
        safe = []
        for m in messages:
            mc = dict(m)
            if isinstance(mc.get("content"), str):
                mc["content"] = redact_text(mc["content"])
            safe.append(mc)
    else:
        safe = messages
    logger.info(
        "REQUEST id=%s key=%s model=%s messages=%d",
        request_id, key_name, model, len(safe),
    )


def log_response(
    request_id: str,
    served_model: str,
    backend: str,
    usage: dict,
    cache_hit: bool,
    fallback_used: bool,
    latency_ms: int,
) -> None:
    logger.info(
        "RESPONSE id=%s model=%s backend=%s tokens=%d cache=%s fallback=%s latency=%dms",
        request_id, served_model, backend,
        usage.get("total_tokens", 0),
        cache_hit, fallback_used, latency_ms,
    )
