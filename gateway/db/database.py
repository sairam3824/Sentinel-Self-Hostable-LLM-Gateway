import os

from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
from sqlalchemy.orm import DeclarativeBase

from gateway.config import load_config

_engine = None
_session_factory = None


def _make_url(raw: str) -> str:
    if raw.startswith("sqlite:///"):
        return raw.replace("sqlite:///", "sqlite+aiosqlite:///", 1)
    return raw


async def get_engine():
    global _engine
    if _engine is None:
        cfg = load_config()
        db_url = os.getenv("DATABASE_URL", cfg.database.url)
        _engine = create_async_engine(_make_url(db_url), echo=False)
    return _engine


async def get_session_factory():
    global _session_factory
    if _session_factory is None:
        engine = await get_engine()
        _session_factory = async_sessionmaker(engine, expire_on_commit=False)
    return _session_factory


async def get_session() -> AsyncSession:
    factory = await get_session_factory()
    async with factory() as session:
        yield session


class Base(DeclarativeBase):
    pass
