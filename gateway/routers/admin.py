from __future__ import annotations

from fastapi import APIRouter, Query
from fastapi.responses import JSONResponse

from gateway.services.cost import get_usage_summary, get_timeseries
from gateway.config import load_config

router = APIRouter(prefix="/admin")


@router.get("/usage")
async def usage(hours: int = Query(24, ge=1, le=720)):
    return await get_usage_summary(hours)


@router.get("/timeseries")
async def timeseries(
    hours: int = Query(24, ge=1, le=720),
    bucket_minutes: int = Query(15, ge=1, le=60),
):
    return await get_timeseries(hours, bucket_minutes)


@router.get("/config")
async def config_view():
    cfg = load_config()
    return {
        "routes": [r.model_dump() for r in cfg.routes],
        "backends": list(cfg.backends.keys()),
        "virtual_keys": [{"name": vk.name, "rpm": vk.rpm_limit, "tpm": vk.tpm_limit} for vk in cfg.virtual_keys],
        "cache": cfg.cache.model_dump(),
        "pricing": {k: v.model_dump() for k, v in cfg.pricing.items()},
    }
