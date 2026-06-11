from __future__ import annotations

import os
import pytest
import pytest_asyncio
from httpx import AsyncClient, ASGITransport

os.environ.setdefault("SENTINEL_CONFIG", "config/default.yaml")
os.environ.setdefault("OPENAI_API_KEY", "sk-test-000")

from gateway.main import app


@pytest_asyncio.fixture
async def client():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac


VALID_KEY = "sk-sentinel-dev-0000"
AUTH = {"Authorization": f"Bearer {VALID_KEY}"}
