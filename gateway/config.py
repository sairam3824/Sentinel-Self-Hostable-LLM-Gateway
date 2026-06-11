from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Dict, List, Optional

import yaml
from pydantic import BaseModel, field_validator


class CacheConfig(BaseModel):
    enabled: bool = True
    similarity_threshold: float = 0.92
    max_temperature: float = 0.3
    ttl_seconds: int = 3600
    max_entries: int = 10_000


class VirtualKey(BaseModel):
    key: str
    name: str
    rpm_limit: int = 60
    tpm_limit: int = 100_000


class BackendDef(BaseModel):
    base_url: str
    api_key_env: str
    timeout: int = 30


class RouteBackend(BaseModel):
    backend: str
    model: Optional[str] = None


class Route(BaseModel):
    name: str
    match_models: List[str]
    backends: List[RouteBackend]


class ModelPricing(BaseModel):
    input_per_1m: float
    output_per_1m: float


class RedisConfig(BaseModel):
    url: str = "redis://localhost:6379"


class DatabaseConfig(BaseModel):
    url: str = "sqlite:///./sentinel.db"


class SentinelSettings(BaseModel):
    host: str = "0.0.0.0"
    port: int = 8000
    log_level: str = "info"
    pii_redaction: bool = False


class Config(BaseModel):
    sentinel: SentinelSettings = SentinelSettings()
    redis: RedisConfig = RedisConfig()
    database: DatabaseConfig = DatabaseConfig()
    cache: CacheConfig = CacheConfig()
    virtual_keys: List[VirtualKey] = []
    backends: Dict[str, BackendDef] = {}
    routes: List[Route] = []
    pricing: Dict[str, ModelPricing] = {}

    @field_validator("backends", mode="before")
    @classmethod
    def parse_backends(cls, v):
        if isinstance(v, dict):
            return {k: BackendDef(**val) if isinstance(val, dict) else val for k, val in v.items()}
        return v

    @field_validator("pricing", mode="before")
    @classmethod
    def parse_pricing(cls, v):
        if isinstance(v, dict):
            return {k: ModelPricing(**val) if isinstance(val, dict) else val for k, val in v.items()}
        return v

    def get_key(self, raw_key: str) -> Optional[VirtualKey]:
        for vk in self.virtual_keys:
            if vk.key == raw_key:
                return vk
        return None

    def get_backend_api_key(self, backend_name: str) -> str:
        backend = self.backends.get(backend_name)
        if backend and backend.api_key_env:
            return os.getenv(backend.api_key_env, "")
        return ""

    def find_route(self, model: str) -> Optional[Route]:
        # longest-prefix / most-specific match
        for route in self.routes:
            if model in route.match_models:
                return route
        # fallback: first route that has at least one backend
        return self.routes[0] if self.routes else None

    def cost_for(self, model: str, prompt_tokens: int, completion_tokens: int) -> float:
        pricing = self.pricing.get(model)
        if not pricing:
            return 0.0
        return (prompt_tokens / 1_000_000) * pricing.input_per_1m + \
               (completion_tokens / 1_000_000) * pricing.output_per_1m


@lru_cache(maxsize=1)
def load_config(path: str | None = None) -> Config:
    config_path = path or os.getenv("SENTINEL_CONFIG", "config/default.yaml")
    data = yaml.safe_load(Path(config_path).read_text())
    return Config(**data)
