"""Semantic cache: sentence-transformer embeddings + FAISS ANN + Redis metadata."""
from __future__ import annotations

import hashlib
import json
import logging
import threading
from typing import Optional

import numpy as np
import redis.asyncio as aioredis

from gateway.config import load_config

logger = logging.getLogger(__name__)

# Lazy globals — only initialised when cache is first used.
_model = None
_index = None
_index_lock = threading.Lock()
_id_map: dict[int, str] = {}   # faiss int id -> redis key
_next_id: int = 0

_redis_client: aioredis.Redis | None = None


def _get_embed_model():
    global _model
    if _model is None:
        from sentence_transformers import SentenceTransformer
        _model = SentenceTransformer("all-MiniLM-L6-v2")
    return _model


def _get_index(dim: int = 384):
    global _index
    if _index is None:
        import faiss
        _index = faiss.IndexFlatIP(dim)   # inner product on normalised vectors = cosine
    return _index


async def _get_redis() -> aioredis.Redis:
    global _redis_client
    if _redis_client is None:
        cfg = load_config()
        _redis_client = aioredis.from_url(cfg.redis.url, decode_responses=False)
    return _redis_client


def _messages_to_text(messages: list[dict]) -> str:
    parts = []
    for m in messages:
        role = m.get("role", "")
        content = m.get("content", "")
        if isinstance(content, list):
            content = " ".join(
                p.get("text", "") for p in content if isinstance(p, dict) and p.get("type") == "text"
            )
        parts.append(f"{role}: {content}")
    return "\n".join(parts)


def _embed(text: str) -> np.ndarray:
    model = _get_embed_model()
    vec = model.encode([text], normalize_embeddings=True)
    return vec.astype("float32")


async def cache_lookup(messages: list[dict], model: str) -> Optional[dict]:
    cfg = load_config()
    if not cfg.cache.enabled:
        return None

    text = _messages_to_text(messages)
    vec = _embed(text)

    with _index_lock:
        idx = _get_index(vec.shape[1])
        if idx.ntotal == 0:
            return None
        D, I = idx.search(vec, 1)

    score = float(D[0][0])
    if score < cfg.cache.similarity_threshold:
        return None

    faiss_id = int(I[0][0])
    redis_key = _id_map.get(faiss_id)
    if redis_key is None:
        return None

    r = await _get_redis()
    raw = await r.get(redis_key)
    if raw is None:
        return None

    return json.loads(raw)


async def cache_store(messages: list[dict], model: str, response: dict) -> None:
    global _next_id
    cfg = load_config()
    if not cfg.cache.enabled:
        return

    text = _messages_to_text(messages)
    vec = _embed(text)

    cache_key = "sc:" + hashlib.sha256(text.encode()).hexdigest()
    r = await _get_redis()
    await r.setex(cache_key, cfg.cache.ttl_seconds, json.dumps(response))

    with _index_lock:
        idx = _get_index(vec.shape[1])
        if idx.ntotal >= cfg.cache.max_entries:
            logger.warning("Semantic cache full (%d entries); skipping store", idx.ntotal)
            return
        idx.add(vec)
        _id_map[_next_id] = cache_key
        _next_id += 1
