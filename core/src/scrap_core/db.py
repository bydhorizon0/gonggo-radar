"""SQLite 엔진/세션 생성과 스키마 초기화."""

import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from sqlalchemy import event, text
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker, create_async_engine
from sqlmodel import SQLModel
from sqlmodel.ext.asyncio.session import AsyncSession

from scrap_core import models  # noqa: F401  (테이블 메타데이터 등록)

# KST 기준 날짜 집계용 SQLite date() modifier
KST_OFFSET = "+9 hours"


def default_db_path() -> Path:
    """환경변수 DATABASE_PATH, 없으면 현재 디렉터리의 data/scrap.db."""
    return Path(os.environ.get("DATABASE_PATH") or Path.cwd() / "data" / "scrap.db")


_FTS_DDL = (
    """
    CREATE VIRTUAL TABLE IF NOT EXISTS announcement_fts USING fts5(
        title, content='announcement', content_rowid='id', tokenize='trigram'
    )
    """,
    """
    CREATE TRIGGER IF NOT EXISTS announcement_fts_ai AFTER INSERT ON announcement BEGIN
        INSERT INTO announcement_fts(rowid, title) VALUES (new.id, new.title);
    END
    """,
    """
    CREATE TRIGGER IF NOT EXISTS announcement_fts_ad AFTER DELETE ON announcement BEGIN
        INSERT INTO announcement_fts(announcement_fts, rowid, title)
        VALUES ('delete', old.id, old.title);
    END
    """,
    """
    CREATE TRIGGER IF NOT EXISTS announcement_fts_au AFTER UPDATE OF title ON announcement
    WHEN old.title IS NOT new.title BEGIN
        INSERT INTO announcement_fts(announcement_fts, rowid, title)
        VALUES ('delete', old.id, old.title);
        INSERT INTO announcement_fts(rowid, title) VALUES (new.id, new.title);
    END
    """,
)


def _set_sqlite_pragmas(dbapi_conn: Any, _record: Any) -> None:
    cursor = dbapi_conn.cursor()
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.execute("PRAGMA busy_timeout=5000")
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.execute("PRAGMA synchronous=NORMAL")
    cursor.close()


def make_engine(db_path: str | Path, *, echo: bool = False) -> AsyncEngine:
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    engine = create_async_engine(f"sqlite+aiosqlite:///{path}", echo=echo)
    event.listen(engine.sync_engine, "connect", _set_sqlite_pragmas)
    return engine


def make_session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


def _add_missing_columns(sync_conn: Any) -> None:
    """모델에 새로 생긴 nullable 컬럼을 기존 DB에 추가한다(가벼운 스키마 진화)."""
    for table in SQLModel.metadata.sorted_tables:
        existing = {
            row[1] for row in sync_conn.exec_driver_sql(f'PRAGMA table_info("{table.name}")')
        }
        for col in table.columns:
            if col.name in existing or not col.nullable:
                continue
            col_type = col.type.compile(dialect=sync_conn.dialect)
            sync_conn.exec_driver_sql(
                f'ALTER TABLE "{table.name}" ADD COLUMN "{col.name}" {col_type}'
            )


async def init_db(engine: AsyncEngine) -> None:
    """테이블과 FTS5 인덱스/트리거를 만든다. 여러 번 호출해도 안전하다."""
    async with engine.begin() as conn:
        await conn.run_sync(SQLModel.metadata.create_all)
        await conn.run_sync(_add_missing_columns)
        for ddl in _FTS_DDL:
            await conn.execute(text(ddl))


async def rebuild_fts(engine: AsyncEngine) -> None:
    async with engine.begin() as conn:
        await conn.execute(
            text("INSERT INTO announcement_fts(announcement_fts) VALUES ('rebuild')")
        )


@asynccontextmanager
async def session_scope(
    factory: async_sessionmaker[AsyncSession],
) -> AsyncIterator[AsyncSession]:
    async with factory() as session:
        yield session
