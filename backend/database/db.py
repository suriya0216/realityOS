import logging
from pathlib import Path
from time import time
from collections.abc import AsyncGenerator

from sqlalchemy.engine import make_url
from sqlalchemy.exc import DatabaseError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from config import get_settings
from database.models import Base

settings = get_settings()
logger = logging.getLogger("realityos.database")

engine = create_async_engine(settings.database_url, pool_pre_ping=True)
SessionLocal = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)


async def init_db() -> None:
    global engine
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
    except DatabaseError:
        if not settings.database_url.startswith("sqlite"):
            raise

        db_path = _resolve_sqlite_file_path(settings.database_url)
        if db_path is None or not db_path.exists():
            raise

        await engine.dispose()

        backup = db_path.with_suffix(f"{db_path.suffix}.corrupt-{int(time())}")
        active_url = settings.database_url
        try:
            db_path.replace(backup)
            logger.warning("Recovered from corrupted SQLite file. Backup moved to %s", backup)
        except PermissionError:
            recovery_file = db_path.with_name(f"{db_path.stem}-recovery.db")
            active_url = f"sqlite+aiosqlite:///{recovery_file.as_posix()}"
            logger.warning(
                "Corrupted SQLite file is locked. Falling back to recovery database: %s",
                recovery_file,
            )

        engine = create_async_engine(active_url, pool_pre_ping=True)
        SessionLocal.configure(bind=engine)
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)


async def get_session() -> AsyncGenerator[AsyncSession, None]:
    async with SessionLocal() as session:
        yield session


def _resolve_sqlite_file_path(database_url: str) -> Path | None:
    url = make_url(database_url)
    db_value = url.database
    if not db_value or db_value == ":memory:":
        return None
    return Path(db_value).resolve()

