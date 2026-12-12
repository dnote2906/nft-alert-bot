#!/usr/bin/env python3
"""24/7 Telegram Star Resale Marketplace Scanner (Render/Cloud & Termux/CLI compatible)."""

from __future__ import annotations

import asyncio
import inspect
import os
import re
import time
from typing import Any, Awaitable, Callable, Optional

import httpx
from telethon import TelegramClient, functions
from telethon.errors import AuthKeyUnregisteredError, FloodWaitError, SessionRevokedError
from telethon.sessions import StringSession

try:
    from telethon.network.connection import ConnectionTcpAbridged
except Exception:
    ConnectionTcpAbridged = None  # type: ignore

REQ_PARAMS = set(inspect.signature(functions.payments.GetResaleStarGiftsRequest.__init__).parameters.keys())


def to_slug(name: Any) -> str:
    return re.sub(r"[^a-z0-9]", "", str(name or "").lower())


def is_valid_creds(api_id: Any, api_hash: Any) -> bool:
    try:
        aid = int(api_id)
        ah = str(api_hash or "").strip()
        return (1 <= aid <= 2147483647) and bool(re.fullmatch(r"[0-9a-fA-F]{32}", ah))
    except Exception:
        return False


def is_ton_only_gift(gift: Any) -> bool:
    for flag_name in ("resale_ton_only", "resell_ton_only", "resalable_ton_only", "ton_only"):
        if getattr(gift, flag_name, False):
            return True
    try:
        d = gift.to_dict() if hasattr(gift, "to_dict") else {}
        for flag_name in ("resale_ton_only", "resell_ton_only", "resalable_ton_only", "ton_only"):
            if d.get(flag_name):
                return True
    except Exception:
        pass
    return False


def extract_stars(gift: Any) -> Optional[int]:
    if is_ton_only_gift(gift):
        return None
    resell_amt = getattr(gift, "resell_amount", None)
    if resell_amt:
        amts = resell_amt if isinstance(resell_amt, list) else [resell_amt]
        for amt in amts:
            if type(amt).__name__ == "StarsAmount":
                val = getattr(amt, "amount", None)
                if val is not None and int(val) > 0:
                    return int(val)
        return None
    legacy = getattr(gift, "resell_stars", None)
    return int(legacy) if legacy is not None and int(legacy) > 0 else None


def extract_attrs(gift: Any) -> tuple[str, str]:
    model = ""
    backdrop = ""
    for attr in getattr(gift, "attributes", []) or []:
        tname = type(attr).__name__
        name = getattr(attr, "name", "")
        if "Model" in tname and name:
            model = str(name)
        elif "Backdrop" in tname and name:
            backdrop = str(name)
    return model, backdrop


class ResaleScanner:
    """Continuously scans Telegram Star Resale NFTs and dispatches batches."""

    def __init__(
        self,
        get_credentials: Callable[[], Awaitable[dict[str, Any]]],
        get_scan_target: Callable[[], Awaitable[dict[str, Any]]],
        on_items: Callable[[list[dict[str, Any]], int], Awaitable[None]],
    ) -> None:
        self._get_credentials = get_credentials
        self._get_scan_target = get_scan_target
        self._on_items = on_items
        self.running = False
        self.connected = False
        self.tg_user: str = ""
        self.last_scan_at: Optional[float] = None
        self.last_item_count: int = 0
        self.last_error: str = ""
        self._stop_event = asyncio.Event()
        self._col_floors: dict[str, int] = {}

    def stop(self) -> None:
        self._stop_event.set()

    def status(self) -> dict[str, Any]:
        return {
            "running": self.running,
            "connected": self.connected,
            "tg_user": self.tg_user,
            "last_scan_at": self.last_scan_at,
            "last_item_count": self.last_item_count,
            "last_error": self.last_error,
        }

    async def run_forever(self) -> None:
        self.running = True
        watch_idx = 0
        ultra_idx = 0
        warm_idx = 0
        cold_idx = 0
        pick_step = 0
        req_interval = 1.55
        clean_calls = 0
        backoff = 4.0

        while not self._stop_event.is_set():
            client: Optional[TelegramClient] = None
            pending_tasks: set[asyncio.Task[Any]] = set()
            dispatch_task: Optional[asyncio.Task[Any]] = None
            try:
                creds = await self._get_credentials()
                api_id = creds.get("api_id")
                api_hash = str(creds.get("api_hash") or "").strip()
                session_str = str(creds.get("string_session") or "").strip()

                if not is_valid_creds(api_id, api_hash) or not session_str:
                    self.connected = False
                    self.tg_user = ""
                    await asyncio.sleep(5.0)
                    continue

                client_kwargs: dict[str, Any] = {
                    "connection_retries": 20,
                    "retry_delay": 2,
                    "auto_reconnect": True,
                    "flood_sleep_threshold": 0,
                }
                if ConnectionTcpAbridged is not None:
                    client_kwargs["connection"] = ConnectionTcpAbridged

                client = TelegramClient(
                    StringSession(session_str),
                    int(api_id),
                    api_hash,
                    **client_kwargs,
                )
                await client.connect()
                if not await client.is_user_authorized():
                    self.connected = False
                    self.last_error = "Telegram StringSession expired or unauthorized — reconnect in Connect Telegram tab."
                    await asyncio.sleep(15.0)
                    continue

                me = await client.get_me()
                if getattr(me, "bot", False):
                    self.connected = False
                    self.last_error = "Bot session cannot scan Star Resale marketplace; connect a User account."
                    await asyncio.sleep(30.0)
                    continue

                self.connected = True
                self.tg_user = getattr(me, "username", None) or getattr(me, "first_name", "User")
                self.last_error = ""
                backoff = 4.0

                dispatch_queue: asyncio.Queue[tuple[list[dict[str, Any]], int]] = asyncio.Queue()
                flood_until = 0.0
                last_flood_bump = 0.0
                fatal_auth_err: Optional[Exception] = None
                in_flight_sem = asyncio.Semaphore(4)

                async def _dispatch_loop() -> None:
                    while not self._stop_event.is_set():
                        items_batch, ton_skipped = await dispatch_queue.get()
                        try:
                            await self._on_items(items_batch, ton_skipped)
                        except asyncio.CancelledError:
                            raise
                        except Exception as exc:
                            self.last_error = str(exc)[:180]
                        finally:
                            dispatch_queue.task_done()

                dispatch_task = asyncio.create_task(_dispatch_loop())

                def _pick_next_col(collections: list[dict[str, Any]], rules: list[dict[str, Any]]) -> Optional[dict[str, Any]]:
                    nonlocal watch_idx, ultra_idx, warm_idx, cold_idx, pick_step
                    if not collections:
                        return None
                    has_all_rule = any(r.get("slug") == "all" for r in rules)
                    watched_slugs = {r.get("slug") for r in rules if r.get("slug") and r.get("slug") != "all"}
                    watched_cols = [c for c in collections if c.get("slug") in watched_slugs]
                    other_cols = [c for c in collections if c.get("slug") not in watched_slugs]

                    if watched_cols and not has_all_rule:
                        col = watched_cols[watch_idx % len(watched_cols)]
                        watch_idx = (watch_idx + 1) % len(watched_cols)
                        return col

                    all_prices = [
                        int(r.get("maxPrice") or 0)
                        for r in rules
                        if r.get("slug") == "all" and int(r.get("maxPrice") or 0) > 0
                    ]
                    max_all = max(all_prices) if all_prices else 500
                    ultra_cap = max(int(max_all * 1.22), max_all + 80)
                    warm_cap = max(int(max_all * 2.2), 1000)

                    pool_src = other_cols if other_cols else collections
                    ultra_cols = [c for c in pool_src if self._col_floors.get(c.get("slug", ""), 0) <= ultra_cap]
                    warm_cols = [c for c in pool_src if ultra_cap < self._col_floors.get(c.get("slug", ""), 0) <= warm_cap]
                    cold_cols = [c for c in pool_src if self._col_floors.get(c.get("slug", ""), 0) > warm_cap]

                    if watched_cols:
                        pattern = ("W", "A", "W", "A", "A", "W", "A", "B", "W", "A", "W", "A", "C")
                    else:
                        pattern = ("A", "A", "A", "A", "A", "B", "A", "A", "A", "A", "A", "C")

                    tier = pattern[pick_step % len(pattern)]
                    pick_step = (pick_step + 1) % len(pattern)

                    def _take_from(bucket_name: str) -> Optional[dict[str, Any]]:
                        nonlocal watch_idx, ultra_idx, warm_idx, cold_idx
                        if bucket_name == "W" and watched_cols:
                            c = watched_cols[watch_idx % len(watched_cols)]
                            watch_idx = (watch_idx + 1) % len(watched_cols)
                            return c
                        if bucket_name == "A" and ultra_cols:
                            c = ultra_cols[ultra_idx % len(ultra_cols)]
                            ultra_idx = (ultra_idx + 1) % len(ultra_cols)
                            return c
                        if bucket_name == "B" and warm_cols:
                            c = warm_cols[warm_idx % len(warm_cols)]
                            warm_idx = (warm_idx + 1) % len(warm_cols)
                            return c
                        if bucket_name == "C" and cold_cols:
                            c = cold_cols[cold_idx % len(cold_cols)]
                            cold_idx = (cold_idx + 1) % len(cold_cols)
                            return c
                        return None

                    chosen = _take_from(tier)
                    if chosen is not None:
                        return chosen
                    for fb in ("A", "W", "B", "C"):
                        chosen = _take_from(fb)
                        if chosen is not None:
                            return chosen
                    return collections[0]

                async def _scan_one(col: dict[str, Any]) -> None:
                    nonlocal flood_until, last_flood_bump, req_interval, clean_calls, fatal_auth_err
                    gid = int(col["giftId"])
                    c_slug = col["slug"]
                    local_items: list[dict[str, Any]] = []
                    local_ton = 0
                    min_stars: Optional[int] = None
                    saw_gifts = False
                    async with in_flight_sem:
                        if self._stop_event.is_set() or fatal_auth_err is not None:
                            return
                        try:
                            req_kwargs: dict[str, Any] = {
                                "gift_id": gid,
                                "offset": "",
                                "limit": 5,
                                "sort_by_price": True,
                            }
                            if "stars_only" in REQ_PARAMS:
                                req_kwargs["stars_only"] = True
                            res = await asyncio.wait_for(
                                client(functions.payments.GetResaleStarGiftsRequest(**req_kwargs)),
                                timeout=5.0,
                            )
                            gifts = getattr(res, "gifts", []) or []
                            saw_gifts = bool(gifts)
                            for g in gifts:
                                if is_ton_only_gift(g):
                                    local_ton += 1
                                    continue
                                stars = extract_stars(g)
                                if stars is None or stars <= 0:
                                    continue
                                if min_stars is None or stars < min_stars:
                                    min_stars = stars
                                slug_full = getattr(g, "slug", "") or ""
                                title = getattr(g, "title", None) or col["name"]
                                num = str(getattr(g, "num", "") or "")
                                model, backdrop = extract_attrs(g)
                                img_url = f"https://nft.fragment.com/gift/{slug_full.lower()}.medium.jpg" if slug_full else ""
                                link = f"https://t.me/nft/{slug_full}" if slug_full else "https://t.me"
                                local_items.append({
                                    "id": slug_full or f"{c_slug}-{num}",
                                    "slug": to_slug(title) or c_slug,
                                    "name": title,
                                    "number": num,
                                    "stars": stars,
                                    "tonOnly": False,
                                    "model": model,
                                    "backdrop": backdrop,
                                    "imageUrl": img_url,
                                    "link": link,
                                })
                            if min_stars is not None:
                                self._col_floors[c_slug] = min_stars
                            elif saw_gifts:
                                self._col_floors[c_slug] = 999999
                            self.last_scan_at = time.time()
                            clean_calls += 1
                            if clean_calls >= 100:
                                req_interval = max(1.1, round(req_interval - 0.05, 2))
                                clean_calls = 0
                            if local_items:
                                self.last_item_count = len(local_items)
                                self.last_error = ""
                                dispatch_queue.put_nowait((local_items, local_ton))
                        except FloodWaitError as fw:
                            wait_s = max(1, int(getattr(fw, "seconds", 3))) + 1
                            now_m = time.monotonic()
                            if now_m + wait_s > flood_until:
                                flood_until = now_m + wait_s
                            if now_m - last_flood_bump >= 2.0:
                                if wait_s >= 15:
                                    req_interval = min(2.8, round(max(req_interval + 0.45, req_interval * 1.35), 2))
                                else:
                                    req_interval = min(2.8, round(req_interval + 0.15, 2))
                                last_flood_bump = now_m
                            clean_calls = 0
                            self.last_error = f"Telegram FloodWait {wait_s}s (pace={req_interval}s)"
                        except (AuthKeyUnregisteredError, SessionRevokedError) as auth_err:
                            fatal_auth_err = auth_err
                        except Exception as exc:
                            if not self.last_error:
                                self.last_error = str(exc)[:180]

                while not self._stop_event.is_set():
                    if fatal_auth_err is not None:
                        self.connected = False
                        self.last_error = f"Session revoked/unregistered: {fatal_auth_err}"
                        raise fatal_auth_err

                    now_m = time.monotonic()
                    if now_m < flood_until:
                        await asyncio.sleep(min(flood_until - now_m, 1.0))
                        continue

                    cur_creds = await self._get_credentials()
                    if str(cur_creds.get("string_session") or "").strip() != session_str:
                        break

                    target = await self._get_scan_target()
                    collections = target.get("collections") or []
                    rules = [r for r in (target.get("rules") or []) if r and r.get("enabled")]

                    if not collections:
                        await asyncio.sleep(3.0)
                        continue

                    col = _pick_next_col(collections, rules)
                    if col is not None:
                        task = asyncio.create_task(_scan_one(col))
                        pending_tasks.add(task)
                        task.add_done_callback(pending_tasks.discard)

                    pause = max(req_interval, 1.0) if not rules else req_interval
                    await asyncio.sleep(pause)

            except (AuthKeyUnregisteredError, SessionRevokedError):
                await asyncio.sleep(30.0)
            except asyncio.CancelledError:
                break
            except Exception as exc:
                self.connected = False
                self.last_error = str(exc)[:180]
                await asyncio.sleep(backoff)
                backoff = min(60.0, backoff * 1.5)
            finally:
                for t in list(pending_tasks):
                    t.cancel()
                if pending_tasks:
                    await asyncio.gather(*list(pending_tasks), return_exceptions=True)
                pending_tasks.clear()
                if dispatch_task is not None:
                    dispatch_task.cancel()
                    await asyncio.gather(dispatch_task, return_exceptions=True)
                if client is not None:
                    try:
                        await client.disconnect()
                    except Exception:
                        pass

        self.running = False
        self.connected = False


async def _standalone_bridge_cli() -> None:
    """Allows running scanner.py directly on Termux/PC or generating TG_STRING_SESSION."""
    portal_origin = (os.getenv("PORTAL_ORIGIN") or "").strip().rstrip("/")
    ingest_key = (os.getenv("INGEST_KEY") or "").strip()
    raw_id = (os.getenv("TG_API_ID") or os.getenv("TELEGRAM_API_ID") or "").strip()
    raw_hash = (os.getenv("TG_API_HASH") or os.getenv("TELEGRAM_API_HASH") or "").strip()
    sess = (os.getenv("TG_STRING_SESSION") or os.getenv("STRING_SESSION") or "").strip()

    if not is_valid_creds(raw_id, raw_hash):
        print("\n--- Telegram App Credentials (from https://my.telegram.org/apps) ---")
        while True:
            raw_id = input("Enter App api_id: ").strip()
            raw_hash = input("Enter App api_hash: ").strip()
            if is_valid_creds(raw_id, raw_hash):
                break
            print("[ERROR] Invalid api_id or api_hash! Try again.")

    if not sess:
        client = TelegramClient(StringSession(), int(raw_id), raw_hash)
        await client.start(
            phone=lambda: input("Enter Telegram PHONE NUMBER (e.g. +8801XXXXXXXXX): ").strip()
        )
        sess = client.session.save()
        me = await client.get_me()
        await client.disconnect()
        if getattr(me, "bot", False):
            raise SystemExit("Bot tokens cannot scan Star Resale NFTs. Use a user phone number.")
        print("\n" + "=" * 60)
        print("COPY THIS FOR RENDER (TG_STRING_SESSION):")
        print(sess)
        print("=" * 60 + "\n")

    if not portal_origin or not ingest_key:
        print("TG_STRING_SESSION generated successfully. Set PORTAL_ORIGIN + INGEST_KEY to push to a portal.")
        return

    async with httpx.AsyncClient(timeout=20.0) as http:
        async def _get_creds() -> dict[str, Any]:
            return {"api_id": int(raw_id), "api_hash": raw_hash, "string_session": sess}

        async def _get_target() -> dict[str, Any]:
            res = await http.get(
                f"{portal_origin}/api/scanner-config",
                headers={"X-Ingest-Key": ingest_key},
            )
            return res.json() if res.is_success else {}

        async def _push(items: list[dict[str, Any]], skipped_ton: int) -> None:
            r = await http.post(
                f"{portal_origin}/api/ingest-stars",
                json={"items": items},
                headers={"X-Ingest-Key": ingest_key},
            )
            print(f"[Push] Sent {len(items)} NFTs (skipped {skipped_ton} TON-only) -> {r.text}")

        scanner = ResaleScanner(_get_creds, _get_target, _push)
        await scanner.run_forever()


if __name__ == "__main__":
    asyncio.run(_standalone_bridge_cli())
