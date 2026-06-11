from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from gateway.config import load_config
from gateway.db.database import get_engine
from gateway.db.models import Base
from gateway.middleware.auth import AuthMiddleware
from gateway.routers import chat, admin

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    cfg = load_config()
    logging.getLogger().setLevel(cfg.sentinel.log_level.upper())
    engine = await get_engine()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    logging.info("Sentinel gateway started")
    yield


app = FastAPI(title="Sentinel LLM Gateway", version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(AuthMiddleware)

app.include_router(chat.router)
app.include_router(admin.router)


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.get("/v1/models")
async def list_models():
    cfg = load_config()
    models = []
    for route in cfg.routes:
        for m in route.match_models:
            models.append({"id": m, "object": "model", "owned_by": "sentinel"})
    seen = set()
    unique = []
    for m in models:
        if m["id"] not in seen:
            seen.add(m["id"])
            unique.append(m)
    return {"object": "list", "data": unique}
