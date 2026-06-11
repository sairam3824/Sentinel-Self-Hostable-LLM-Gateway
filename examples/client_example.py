"""
Sentinel client example — drop-in for OpenAI SDK by changing base_url.

Demonstrates:
  1. Normal (non-streaming) request → shows cache MISS header
  2. Same request again             → shows cache HIT header (if temp <= 0.3)
  3. Streaming request
  4. Fallback: uses a model that routes openai -> ollama on error

Run:
    SENTINEL_KEY=sk-sentinel-dev-0000 python examples/client_example.py
"""
import os, time
from openai import OpenAI

SENTINEL_URL = os.getenv("SENTINEL_URL", "http://localhost:8000")
SENTINEL_KEY = os.getenv("SENTINEL_KEY", "sk-sentinel-dev-0000")

client = OpenAI(base_url=SENTINEL_URL + "/v1", api_key=SENTINEL_KEY)


def print_header(resp, name):
    raw = resp.model_extra or {}
    # httpx/openai SDK surfaces raw response headers via _response
    try:
        hdrs = resp._response.headers  # type: ignore[attr-defined]
        cache = hdrs.get("x-sentinel-cache", "?")
        backend = hdrs.get("x-sentinel-backend", "?")
        fallback = hdrs.get("x-sentinel-fallback", "?")
    except Exception:
        cache = backend = fallback = "n/a"
    print(f"[{name}] cache={cache}  backend={backend}  fallback={fallback}")


# ── 1. Non-streaming, deterministic (should cache) ──────────────────────────
PROMPT = [{"role": "user", "content": "In one sentence, what is the capital of France?"}]

print("=== Request 1 (expect cache MISS) ===")
r1 = client.chat.completions.create(
    model="gpt-4o-mini",
    messages=PROMPT,
    temperature=0.0,
)
print_header(r1, "req1")
print("Content:", r1.choices[0].message.content)
print()

time.sleep(0.5)

print("=== Request 2 — identical query (expect cache HIT) ===")
r2 = client.chat.completions.create(
    model="gpt-4o-mini",
    messages=PROMPT,
    temperature=0.0,
)
print_header(r2, "req2")
print("Content:", r2.choices[0].message.content)
print()

# ── 2. Streaming ──────────────────────────────────────────────────────────────
print("=== Request 3 — streaming ===")
stream = client.chat.completions.create(
    model="gpt-4o-mini",
    messages=[{"role": "user", "content": "Count to 5, one number per line."}],
    temperature=0.7,
    stream=True,
)
print("Stream: ", end="", flush=True)
for chunk in stream:
    delta = chunk.choices[0].delta.content or ""
    print(delta, end="", flush=True)
print("\n")

# ── 3. Cost summary ───────────────────────────────────────────────────────────
import httpx

resp = httpx.get(
    f"{SENTINEL_URL}/admin/usage",
    headers={"Authorization": f"Bearer {SENTINEL_KEY}"},
)
if resp.status_code == 200:
    data = resp.json()
    print(f"=== Admin: last 24h usage ===")
    print(f"  Requests : {data['total_requests']}")
    print(f"  Spend    : ${data['total_cost_usd']:.6f}")
    print(f"  Cache    : {data['cache_hit_rate']*100:.1f}% hit rate")
