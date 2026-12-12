"""Async key-value storage supporting PostgreSQL (for Render persistence) and local SQLite."""

from __future__ import annotations

import asyncio
import json
import os
import sqlite3
import time
from pathlib import Path
from typing import Any, Optional
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

try:
    import asyncpg  # type: ignore
except ImportError:
    asyncpg = None  # type: ignore


def _prepare_pg_dsn(raw_url: str) -> tuple[str, dict[str, Any]]:
    url = raw_url.replace("postgres://", "postgresql://", 1) if raw_url.startswith("postgres://") else raw_url
    parts = urlsplit(url)
    qs = parse_qsl(parts.query, keep_blank_values=True)
    kwargs: dict[str, Any] = {}
    kept_qs: list[tuple[str, str]] = []
    for k, v in qs:
        lk = k.lower()
        if lk == "sslmode":
            if v.lower() in ("require", "verify-ca", "verify-full"):
                kwargs["ssl"] = "require"
            elif v.lower() == "disable":
                kwargs["ssl"] = False
        elif lk == "channel_binding":
            # libpq-only parameter; asyncpg rejects or ignores it depending on version
            continue
        else:
            kept_qs.append((k, v))
    clean_url = urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(kept_qs), parts.fragment))
    return clean_url, kwargs


class SniperStorage:
    def __init__(self, database_url: str = "", sqlite_path: str = "./data/sniper.db") -> None:
        self.database_url = str(database_url or "").strip()
        self.sqlite_path = sqlite_path
        self._pg_pool: Any = None
        self._sqlite_conn: Optional[sqlite3.Connection] = None
        self._lock = asyncio.Lock()
        self.backend = "sqlite"
        self._cache: dict[str, Any] = {}
        self._pending_bg: dict[str, Any] = {}
        self._bg_tasks: dict[str, asyncio.Task[Any]] = {}
        self._last_bg_flush: dict[str, float] = {}

    @staticmethod
    def _clone_val(val: Any) -> Any:
        if isinstance(val, dict):
            return {k: (dict(v) if isinstance(v, dict) else list(v) if isinstance(v, list) else v) for k, v in val.items()}
        if isinstance(val, list):
            return [dict(x) if isinstance(x, dict) else list(x) if isinstance(x, list) else x for x in val]
        return val

    async def init(self) -> None:
        if self.database_url.startswith(("postgres://", "postgresql://")) and asyncpg is not None:
            pg_url, pg_kwargs = _prepare_pg_dsn(self.database_url)
            last_exc: Optional[Exception] = None
            for attempt in range(3):
                try:
                    self._pg_pool = await asyncpg.create_pool(pg_url, min_size=1, max_size=5, **pg_kwargs)
                    async with self._pg_pool.acquire() as conn:
                        await conn.execute(
                            """
                            CREATE TABLE IF NOT EXISTS nft_sniper_kv (
                                k TEXT PRIMARY KEY,
                                v TEXT NOT NULL,
                                updated_at DOUBLE PRECISION NOT NULL
                            )
                            """
                        )
                    self.backend = "postgres"
                    return
                except Exception as exc:
                    last_exc = exc
                    if self._pg_pool is not None:
                        try:
                            await self._pg_pool.close()
                        except Exception:
                            pass
                        self._pg_pool = None
                    if attempt < 2:
                        await asyncio.sleep(2.0)
            print(f"[SniperStorage] PostgreSQL unavailable ({last_exc}); falling back to SQLite.")

        Path(self.sqlite_path).parent.mkdir(parents=True, exist_ok=True)
        self._sqlite_conn = sqlite3.connect(self.sqlite_path, check_same_thread=False)
        self._sqlite_conn.execute("PRAGMA journal_mode=WAL;")
        self._sqlite_conn.execute(
            """
            CREATE TABLE IF NOT EXISTS nft_sniper_kv (
                k TEXT PRIMARY KEY,
                v TEXT NOT NULL,
                updated_at REAL NOT NULL
            )
            """
        )
        self._sqlite_conn.commit()
        self.backend = "sqlite"

    async def flush_pending(self) -> None:
        tasks = [t for t in self._bg_tasks.values() if not t.done()]
        for key, val in list(self._pending_bg.items()):
            self._pending_bg.pop(key, None)
            try:
                await self._write_db(key, val)
            except Exception:
                pass
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)

    async def close(self) -> None:
        await self.flush_pending()
        if self._pg_pool is not None:
            await self._pg_pool.close()
            self._pg_pool = None
        if self._sqlite_conn is not None:
            self._sqlite_conn.close()
            self._sqlite_conn = None

    async def get_json(self, key: str, fallback: Any = None) -> Any:
        if key in self._cache:
            return self._clone_val(self._cache[key])
        try:
            if self._pg_pool is not None:
                async with self._pg_pool.acquire() as conn:
                    row = await conn.fetchrow("SELECT v FROM nft_sniper_kv WHERE k = $1", key)
                if row and row["v"] is not None:
                    val = json.loads(row["v"])
                    self._cache[key] = val
                    return self._clone_val(val)
                return fallback

            if self._sqlite_conn is not None:
                async with self._lock:
                    cur = self._sqlite_conn.execute("SELECT v FROM nft_sniper_kv WHERE k = ?", (key,))
                    row = cur.fetchone()
                if row and row[0] is not None:
                    val = json.loads(row[0])
                    self._cache[key] = val
                    return self._clone_val(val)
        except Exception:
            return fallback
        return fallback

    async def _write_db(self, key: str, value: Any) -> None:
        raw = json.dumps(value, ensure_ascii=False)
        now = time.time()
        if self._pg_pool is not None:
            async with self._pg_pool.acquire() as conn:
                await conn.execute(
                    """
                    INSERT INTO nft_sniper_kv (k, v, updated_at)
                    VALUES ($1, $2, $3)
                    ON CONFLICT (k) DO UPDATE
                    SET v = EXCLUDED.v, updated_at = EXCLUDED.updated_at
                    """,
                    key,
                    raw,
                    now,
                )
            return

        if self._sqlite_conn is not None:
            async with self._lock:
                self._sqlite_conn.execute(
                    """
                    INSERT INTO nft_sniper_kv (k, v, updated_at)
                    VALUES (?, ?, ?)
                    ON CONFLICT(k) DO UPDATE SET v = excluded.v, updated_at = excluded.updated_at
                    """,
                    (key, raw, now),
                )
                self._sqlite_conn.commit()

    async def put_json(self, key: str, value: Any) -> None:
        snap = self._clone_val(value)
        self._cache[key] = snap
        self._pending_bg.pop(key, None)
        await self._write_db(key, snap)

    def put_json_bg(self, key: str, value: Any, min_interval_sec: float = 0.0) -> None:
        snap = self._clone_val(value)
        self._cache[key] = snap
        self._pending_bg[key] = snap
        existing = self._bg_tasks.get(key)
        if existing is not None and not existing.done():
            return

        async def _flusher() -> None:
            try:
                while key in self._pending_bg:
                    if min_interval_sec > 0.0:
                        elapsed = time.monotonic() - self._last_bg_flush.get(key, 0.0)
                        if elapsed < min_interval_sec:
                            await asyncio.sleep(min_interval_sec - elapsed)
                    val = self._pending_bg.pop(key, None)
                    if val is None:
                        continue
                    try:
                        await self._write_db(key, val)
                    except Exception:
                        pass
                    self._last_bg_flush[key] = time.monotonic()
            finally:
                if self._bg_tasks.get(key) is asyncio.current_task():
                    self._bg_tasks.pop(key, None)

        try:
            task = asyncio.create_task(_flusher())
            task.add_done_callback(lambda t: t.exception() if not t.cancelled() else None)
            self._bg_tasks[key] = task
        except Exception:
            pass

    async def migrate_from(self, source_url: str) -> int:
        src = str(source_url or "").strip()
        if (
            not src
            or src == self.database_url
            or not src.startswith(("postgres://", "postgresql://"))
            or asyncpg is None
            or self._pg_pool is None
        ):
            return 0
        # Only migrate if target DB has no rules/config yet
        existing_cfg = await self.get_json("config", None)
        existing_rules = await self.get_json("rules", None)
        if existing_cfg or existing_rules:
            return 0

        src_dsn, src_kwargs = _prepare_pg_dsn(src)
        copied = 0
        src_conn = None
        try:
            src_conn = await asyncpg.connect(src_dsn, **src_kwargs)
            rows = await src_conn.fetch("SELECT k, v, updated_at FROM nft_sniper_kv")
            if rows:
                async with self._pg_pool.acquire() as dst_conn:
                    for row in rows:
                        await dst_conn.execute(
                            """
                            INSERT INTO nft_sniper_kv (k, v, updated_at)
                            VALUES ($1, $2, $3)
                            ON CONFLICT (k) DO NOTHING
                            """,
                            row["k"],
                            row["v"],
                            float(row["updated_at"] or time.time()),
                        )
                        copied += 1
            print(f"[SniperStorage] Migrated {copied} keys from previous PostgreSQL database.")
        except Exception as exc:
            print(f"[SniperStorage] Migration skipped/failed: {exc}")
        finally:
            if src_conn is not None:
                try:
                    await src_conn.close()
                except Exception:
                    pass
        return copied

