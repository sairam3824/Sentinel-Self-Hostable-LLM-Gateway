"""Token-bucket rate limiter backed by Redis using atomic Lua scripts."""
from __future__ import annotations

import time
from typing import Tuple

import redis.asyncio as aioredis

from gateway.config import load_config, VirtualKey

# Lua: token-bucket refill + consume in one atomic operation
# KEYS[1] = bucket key, ARGV[1] = capacity, ARGV[2] = refill_rate (tokens/s),
# ARGV[3] = tokens_requested, ARGV[4] = now (float seconds)
_BUCKET_SCRIPT = """
local key        = KEYS[1]
local capacity   = tonumber(ARGV[1])
local rate       = tonumber(ARGV[2])
local requested  = tonumber(ARGV[3])
local now        = tonumber(ARGV[4])

local data = redis.call('HMGET', key, 'tokens', 'last_refill')
local tokens     = tonumber(data[1]) or capacity
local last_refill = tonumber(data[2]) or now

local elapsed = math.max(0, now - last_refill)
tokens = math.min(capacity, tokens + elapsed * rate)

if tokens < requested then
    -- persist updated state without consuming
    redis.call('HMSET', key, 'tokens', tokens, 'last_refill', now)
    redis.call('EXPIRE', key, 120)
    return {0, math.ceil((requested - tokens) / rate)}
end

tokens = tokens - requested
redis.call('HMSET', key, 'tokens', tokens, 'last_refill', now)
redis.call('EXPIRE', key, 120)
return {1, 0}
"""

_redis_client: aioredis.Redis | None = None
_script_sha: str | None = None


async def _get_redis() -> aioredis.Redis:
    global _redis_client
    if _redis_client is None:
        cfg = load_config()
        _redis_client = aioredis.from_url(cfg.redis.url, decode_responses=True)
    return _redis_client


async def _get_sha() -> str:
    global _script_sha
    if _script_sha is None:
        r = await _get_redis()
        _script_sha = await r.script_load(_BUCKET_SCRIPT)
    return _script_sha


async def check_rate_limit(vk: VirtualKey, tokens_requested: int = 1) -> Tuple[bool, int]:
    """
    Returns (allowed, retry_after_seconds).
    tokens_requested should be estimated prompt tokens for TPM; pass 1 for RPM.
    """
    r = await _get_redis()
    sha = await _get_sha()
    now = time.time()

    # RPM bucket: capacity = rpm_limit, refill 1 token/s * (rpm/60)
    rpm_key = f"rl:rpm:{vk.name}"
    rpm_cap = vk.rpm_limit
    rpm_rate = vk.rpm_limit / 60.0

    result = await r.evalsha(sha, 1, rpm_key, rpm_cap, rpm_rate, 1, now)
    if result[0] == 0:
        return False, int(result[1])

    # TPM bucket
    tpm_key = f"rl:tpm:{vk.name}"
    tpm_cap = vk.tpm_limit
    tpm_rate = vk.tpm_limit / 60.0

    result = await r.evalsha(sha, 1, tpm_key, tpm_cap, tpm_rate, tokens_requested, now)
    if result[0] == 0:
        return False, int(result[1])

    return True, 0
