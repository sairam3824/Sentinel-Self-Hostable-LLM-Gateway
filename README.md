# Sentinel — Self-Hostable LLM Gateway

> **OpenAI-compatible proxy with semantic caching, cost tracking, rate limiting, and fallback routing.**
> Point any OpenAI SDK client at Sentinel by changing only `base_url` — zero code changes.

---

## ✨ Features

| Feature | Description |
|---------|-------------|
| 🔌 **OpenAI-Compatible API** | Drop-in replacement — just change `base_url` in any OpenAI SDK client |
| 🧠 **Semantic Caching** | FAISS + sentence-transformers cosine similarity cache. Repeated/similar prompts return instantly (~4ms vs ~820ms) |
| 💰 **Cost Tracking** | Per-request token counting & USD cost logging to SQLite (swappable to Postgres) |
| 🚦 **Rate Limiting** | Per-key RPM/TPM limits via atomic Redis Lua token-bucket — no race conditions |
| 🔄 **Fallback Routing** | Ordered backend list per route with retries + exponential backoff + jitter |
| 🔑 **Virtual API Keys** | Issue scoped keys with individual rate limits — no sharing your real OpenAI key |
| 🛡️ **PII Redaction** | Optional regex-based redaction of emails, phone numbers, and SSNs from logs |
| 📊 **Admin Dashboard** | Next.js admin UI with usage charts, cost breakdowns, and config viewer |
| 🐳 **One-Command Deploy** | `docker compose up` spins up Gateway + Redis + Admin UI |

---

## 🏗️ Architecture

```
┌──────────────────────────────────────────────────────────────────┐
│                        Client (OpenAI SDK)                       │
│              base_url = "http://localhost:8000/v1"                │
└──────────────────────┬───────────────────────────────────────────┘
                       │ POST /v1/chat/completions
                       ▼
┌──────────────────────────────────────────────────────────────────┐
│                      Sentinel Gateway (FastAPI)                   │
│                                                                   │
│  ┌─────────────┐  ┌──────────────┐  ┌─────────────────────────┐  │
│  │    Auth      │  │ Rate Limiter │  │    Semantic Cache        │  │
│  │  Middleware  │→ │   (Redis)    │→ │  (FAISS + Redis)        │  │
│  └─────────────┘  └──────────────┘  └────────┬────────────────┘  │
│                                        miss  │  hit → fast path  │
│                                              ▼                    │
│                                     ┌────────────────┐            │
│                                     │     Router     │            │
│                                     │ (match_models) │            │
│                                     └───┬────────┬───┘            │
│                                         │        │                │
│                              ┌──────────┘        └──────────┐    │
│                              ▼                               ▼    │
│                     ┌──────────────┐               ┌────────────┐ │
│                     │   OpenAI     │  fallback →   │   Ollama   │ │
│                     │   Backend    │               │   Backend  │ │
│                     └──────────────┘               └────────────┘ │
│                              │                                    │
│                              ▼                                    │
│                     ┌──────────────┐                              │
│                     │  Cost Logger │                              │
│                     │  (SQLite)    │                              │
│                     └──────────────┘                              │
└──────────────────────────────────────────────────────────────────┘
```

### Request Flow

```mermaid
sequenceDiagram
    participant C as Client (OpenAI SDK)
    participant S as Sentinel Gateway
    participant RL as Rate Limiter (Redis)
    participant SC as Semantic Cache (FAISS+Redis)
    participant R as Router
    participant OA as OpenAI
    participant OL as Ollama (fallback)
    participant DB as SQLite (cost log)

    C->>S: POST /v1/chat/completions<br/>Authorization: Bearer sk-sentinel-...
    S->>S: Auth middleware — validate virtual key
    S->>RL: check_rate_limit(key, est_tokens)
    RL-->>S: allowed / 429 + Retry-After
    alt temperature <= cache.max_temperature
        S->>SC: cache_lookup(messages)
        SC-->>S: hit → cached response<br/>(X-Sentinel-Cache: hit)
        S-->>C: cached response (fast path)
    end
    S->>R: find_route(model)
    R-->>S: ordered backend list
    loop for each backend (with retries + backoff)
        S->>OA: POST /v1/chat/completions
        OA-->>S: 200 OK  OR  5xx / timeout
        alt error → try next backend
            S->>OL: POST /v1/chat/completions
            OL-->>S: 200 OK
        end
    end
    S->>SC: cache_store(messages, response)
    S->>DB: record_request(tokens, cost, latency…)
    S-->>C: response<br/>X-Sentinel-Cache: miss<br/>X-Sentinel-Backend: openai<br/>X-Sentinel-Fallback: false
```

---

## 🚀 Quick Start

### Prerequisites

- **Docker** & **Docker Compose** (recommended)
- **OpenAI API key** (for the OpenAI backend)
- *Optional*: **Ollama** running locally (for fallback routing)

### 1. Clone & configure

```bash
git clone https://github.com/yourusername/Sentinel.git
cd Sentinel
cp .env.example .env
```

Edit `.env` and add your OpenAI API key:

```
OPENAI_API_KEY=sk-your-actual-key-here
SENTINEL_CONFIG=config/default.yaml
```

### 2. Start everything

```bash
make up
```

This builds and starts all three services:

| Service | URL | Description |
|---------|-----|-------------|
| **Gateway** | http://localhost:8000 | LLM proxy API |
| **API Docs** | http://localhost:8000/docs | Interactive Swagger docs |
| **Admin UI** | http://localhost:3001 | Dashboard for usage & costs |

### 3. Send your first request

```python
from openai import OpenAI

client = OpenAI(
    base_url="http://localhost:8000/v1",
    api_key="sk-sentinel-dev-0000",  # virtual key from config
)

response = client.chat.completions.create(
    model="gpt-4o-mini",
    messages=[{"role": "user", "content": "Hello from Sentinel!"}],
    temperature=0.0,
)
print(response.choices[0].message.content)
```

That's it! Your OpenAI SDK is now routed through Sentinel with caching, rate limiting, and cost tracking.

---

## 🧪 Running Without Docker (Local Development)

```bash
# 1. Install Python dependencies
pip install -r requirements.txt

# 2. Install Admin UI dependencies
cd admin-ui && npm install && cd ..

# 3. Start Redis (required)
#    Option A: via Docker
docker run -d --name sentinel-redis -p 6379:6379 redis:7.4-alpine
#    Option B: install locally via brew
brew install redis && brew services start redis

# 4. Set environment variables
export OPENAI_API_KEY="sk-your-key-here"
export SENTINEL_CONFIG="config/default.yaml"

# 5. Start the gateway
make dev-gateway    # runs on http://localhost:8000

# 6. (Optional) Start Admin UI in a separate terminal
make dev-ui         # runs on http://localhost:3001
```

---

## 📡 API Reference

### Core Endpoints

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| `POST` | `/v1/chat/completions` | `Bearer <virtual-key>` | OpenAI-compatible chat completions (streaming supported) |
| `GET` | `/v1/models` | `Bearer <virtual-key>` | List all configured models |
| `GET` | `/health` | — | Liveness probe (no auth required) |

### Admin Endpoints

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| `GET` | `/admin/usage?hours=24` | `Bearer <virtual-key>` | Usage summary + cost for last N hours |
| `GET` | `/admin/timeseries?hours=24&bucket_minutes=15` | `Bearer <virtual-key>` | Bucketed time-series data for charts |
| `GET` | `/admin/config` | `Bearer <virtual-key>` | Active configuration snapshot |

### Response Headers

Every proxied response includes these custom headers:

| Header | Values | Description |
|--------|--------|-------------|
| `X-Sentinel-Cache` | `hit` / `miss` | Whether the response came from semantic cache |
| `X-Sentinel-Backend` | `openai` / `ollama` / ... | Which backend served the request |
| `X-Sentinel-Fallback` | `true` / `false` | Whether a fallback backend was used |

---

## ⚙️ Configuration

All configuration lives in [`config/default.yaml`](config/default.yaml).

### Key Settings

| Section | Key | Default | Description |
|---------|-----|---------|-------------|
| `cache` | `similarity_threshold` | `0.92` | Cosine similarity floor for a cache hit (0–1) |
| `cache` | `max_temperature` | `0.3` | Skip cache for requests with temperature above this |
| `cache` | `ttl_seconds` | `3600` | Redis TTL per cached entry |
| `cache` | `max_entries` | `10000` | Max FAISS index entries |
| `sentinel` | `pii_redaction` | `false` | Redact emails/phones/SSNs from logs |

### Adding a Virtual Key

```yaml
virtual_keys:
  - key: "sk-sentinel-team-0042"
    name: "data-team"
    rpm_limit: 120        # requests per minute
    tpm_limit: 250000     # tokens per minute
```

### Adding a Route with Fallback

```yaml
routes:
  - name: "gpt4-with-local-fallback"
    match_models: ["gpt-4o"]
    backends:
      - backend: openai
        model: "gpt-4o"
      - backend: ollama       # auto-fallback if OpenAI fails
        model: "llama3.2"
```

### Adding a Custom Backend

```yaml
backends:
  my-provider:
    base_url: "https://api.my-provider.com/v1"
    api_key_env: "MY_PROVIDER_API_KEY"
    timeout: 30
```

### Pricing Configuration

```yaml
pricing:
  gpt-4o:
    input_per_1m: 2.50      # USD per 1M prompt tokens
    output_per_1m: 10.00    # USD per 1M completion tokens
```

---

## 📊 Benchmark — Cache Hit Savings

Tested against a 50-query repeated workload (10 unique questions × 5 repeats):

```
Metric           Value
─────────────────────────────────
Requests         50
Cache hits       40  (80%)
Avg latency      miss = 820ms, hit = 4ms   (~200× faster)
Tokens saved     ~18,400 prompt tokens
Cost saved       ~$0.0028 (gpt-4o-mini pricing)
```

---

## 📁 Project Structure

```
Sentinel/
├── gateway/                   # FastAPI backend (Python)
│   ├── main.py                # App entrypoint, lifespan, health routes
│   ├── config.py              # YAML config loader + Pydantic models
│   ├── models.py              # Pydantic request/response schemas
│   ├── middleware/
│   │   └── auth.py            # Virtual key auth middleware
│   ├── routers/
│   │   ├── chat.py            # /v1/chat/completions handler
│   │   └── admin.py           # /admin/* usage & config endpoints
│   ├── services/
│   │   ├── cache.py           # Semantic cache (FAISS + Redis)
│   │   ├── cost.py            # Token counting + cost calculation
│   │   ├── rate_limit.py      # Redis Lua token-bucket rate limiter
│   │   ├── upstream.py        # Backend routing + fallback logic
│   │   └── log_service.py     # Request logging service
│   └── db/
│       ├── database.py        # SQLAlchemy async engine
│       └── models.py          # DB models (request logs)
├── admin-ui/                  # Next.js admin dashboard
│   ├── src/app/               # App router pages
│   ├── package.json           # React + Recharts + TypeScript
│   └── Dockerfile             # Admin UI container
├── config/
│   └── default.yaml           # Main configuration file
├── examples/
│   └── client_example.py      # OpenAI SDK usage example
├── tests/
│   ├── test_cache.py          # Semantic cache tests
│   ├── test_cost.py           # Cost calculation tests
│   ├── test_fallback.py       # Fallback routing tests
│   └── test_rate_limit.py     # Rate limiter tests
├── docker-compose.yml         # Full stack: Gateway + Redis + Admin UI
├── Dockerfile                 # Gateway container
├── Makefile                   # Dev & deployment shortcuts
├── requirements.txt           # Python dependencies
├── .env.example               # Environment variable template
└── LICENSE                    # MIT License
```

---

## 🧑‍💻 Development

```bash
make install          # Install all deps (pip + npm)
make dev-gateway      # Start gateway with hot-reload on :8000
make dev-ui           # Start admin UI on :3001
make test             # Run pytest suite
make up               # Docker: build + start everything
make down             # Docker: stop everything
make logs             # Docker: tail all container logs
make restart          # Docker: restart the gateway container
```

### Running Tests

```bash
# Run full test suite
make test

# Or run directly with pytest
SENTINEL_CONFIG=config/default.yaml pytest tests/ -v
```

---

## 🔧 Tech Stack

| Component | Technology |
|-----------|------------|
| **Gateway** | Python 3.11, FastAPI, Uvicorn |
| **Semantic Cache** | sentence-transformers (`all-MiniLM-L6-v2`, 384-dim), FAISS (`IndexFlatIP`) |
| **Rate Limiting** | Redis + Lua token-bucket scripts |
| **Cost Database** | SQLite + aiosqlite (swappable to PostgreSQL via `postgresql+asyncpg://`) |
| **Admin Dashboard** | Next.js 14, React 18, Recharts, TypeScript |
| **Containerization** | Docker, Docker Compose |
| **Token Counting** | tiktoken |

---

## 🤝 Contributing

Contributions are welcome! Here's how:

1. **Fork** the repository
2. **Create** a feature branch (`git checkout -b feature/amazing-feature`)
3. **Commit** your changes (`git commit -m 'Add amazing feature'`)
4. **Push** to the branch (`git push origin feature/amazing-feature`)
5. **Open** a Pull Request

---

## 📄 License

This project is licensed under the **MIT License** — see the [LICENSE](LICENSE) file for details.

