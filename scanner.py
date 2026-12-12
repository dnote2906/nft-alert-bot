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
        hot_idx = 0
        cold_idx = 0
        cycle_num = 0
        concurrency = 5
        batch_delay = 0.25
        clean_batches = 0
        backoff = 4.0

        while not self._stop_event.is_set():
            client: Optional[TelegramClient] = None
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

                while not self._stop_event.is_set():
                    cur_creds = await self._get_credentials()
                    if str(cur_creds.get("string_session") or "").strip() != session_str:
                        break

                    target = await self._get_scan_target()
                    collections = target.get("collections") or []
                    rules = [r for r in (target.get("rules") or []) if r and r.get("enabled")]

                    if not collections:
                        await asyncio.sleep(5.0)
                        continue

                    has_all_rule = any(r.get("slug") == "all" for r in rules)
                    watched_slugs = {r.get("slug") for r in rules if r.get("slug") and r.get("slug") != "all"}
                    watched_cols = [c for c in collections if c.get("slug") in watched_slugs]
                    other_cols = [c for c in collections if c.get("slug") not in watched_slugs]

                    micro_size = max(2, min(6, concurrency))
                    batch: list[dict[str, Any]] = []
                    seen_batch_slugs: set[str] = set()

                    def _add_col(c: dict[str, Any]) -> None:
                        s = str(c.get("slug") or c.get("giftId") or "")
                        if s and s not in seen_batch_slugs:
                            seen_batch_slugs.add(s)
                            batch.append(c)

                    if watched_cols and not has_all_rule:
                        take = min(micro_size, len(watched_cols))
                        for i in range(take):
                            _add_col(watched_cols[(watch_idx + i) % len(watched_cols)])
                        watch_idx = (watch_idx + take) % len(watched_cols)
                    else:
                        all_prices = [
                            int(r.get("maxPrice") or 0)
                            for r in rules
                            if r.get("slug") == "all" and int(r.get("maxPrice") or 0) > 0
                        ]
                        max_all_price = max(all_prices) if all_prices else 500
                        hot_threshold = max(max_all_price * 3, 1500)

                        pool_src = other_cols if other_cols else collections
                        hot_cols = [c for c in pool_src if self._col_floors.get(c.get("slug", ""), 0) <= hot_threshold]
                        cold_cols = [c for c in pool_src if self._col_floors.get(c.get("slug", ""), 0) > hot_threshold]

                        if watched_cols and (cycle_num % 2 == 0):
                            take_w = min(micro_size, len(watched_cols))
                            for i in range(take_w):
                                _add_col(watched_cols[(watch_idx + i) % len(watched_cols)])
                            watch_idx = (watch_idx + take_w) % len(watched_cols)
                            rem = micro_size - len(batch)
                            fill_pool = hot_cols if hot_cols else cold_cols
                            if rem > 0 and fill_pool:
                                take_f = min(rem, len(fill_pool))
                                base_idx = cold_idx if fill_pool is cold_cols else hot_idx
                                for i in range(take_f):
                                    _add_col(fill_pool[(base_idx + i) % len(fill_pool)])
                                if fill_pool is hot_cols:
                                    hot_idx = (hot_idx + take_f) % len(hot_cols)
                                else:
                                    cold_idx = (cold_idx + take_f) % len(cold_cols)
                        else:
                            if cold_cols:
                                _add_col(cold_cols[cold_idx % len(cold_cols)])
                                cold_idx = (cold_idx + 1) % len(cold_cols)
                            rem = micro_size - len(batch)
                            fill_pool = hot_cols if hot_cols else cold_cols
                            if rem > 0 and fill_pool:
                                take_f = min(rem, len(fill_pool))
                                base_idx = cold_idx if fill_pool is cold_cols else hot_idx
                                for i in range(take_f):
                                    _add_col(fill_pool[(base_idx + i) % len(fill_pool)])
                                if fill_pool is hot_cols:
                                    hot_idx = (hot_idx + take_f) % len(hot_cols)
                                else:
                                    cold_idx = (cold_idx + take_f) % len(cold_cols)
                        cycle_num += 1

                    sem = asyncio.Semaphore(concurrency)

                    async def _scan_one(col: dict[str, Any]) -> tuple[list[dict[str, Any]], int, int, Optional[Exception]]:
                        if self._stop_event.is_set():
                            return [], 0, 0, None
                        gid = int(col["giftId"])
                        c_slug = col["slug"]
                        local_items: list[dict[str, Any]] = []
                        local_ton = 0
                        min_stars: Optional[int] = None
                        saw_gifts = False
                        async with sem:
                            if self._stop_event.is_set():
                                return [], 0, 0, None
                            try:
                                req_kwargs: dict[str, Any] = {
                                    "gift_id": gid,
                                    "offset": "",
                                    "limit": 10,
                                    "sort_by_price": True,
                                }
                                if "stars_only" in REQ_PARAMS:
                                    req_kwargs["stars_only"] = True
                                res = await asyncio.wait_for(
                                    client(functions.payments.GetResaleStarGiftsRequest(**req_kwargs)),
                                    timeout=8.0,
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
                                return local_items, local_ton, 0, None
                            except FloodWaitError as fw:
                                wait_s = max(1, int(getattr(fw, "seconds", 5))) + 1
                                return local_items, local_ton, wait_s, None
                            except (AuthKeyUnregisteredError, SessionRevokedError) as auth_err:
                                return local_items, local_ton, 0, auth_err
                            except Exception as exc:
                                return local_items, local_ton, 0, exc

                    results = await asyncio.gather(*(_scan_one(col) for col in batch))

                    scanned_items: list[dict[str, Any]] = []
                    skipped_ton = 0
                    max_flood_wait = 0
                    auth_fatal: Optional[Exception] = None
                    other_err: Optional[Exception] = None

                    for loc_items, loc_ton, fw_wait, err in results:
                        if loc_items:
                            scanned_items.extend(loc_items)
                        skipped_ton += loc_ton
                        if fw_wait > max_flood_wait:
                            max_flood_wait = fw_wait
                        if isinstance(err, (AuthKeyUnregisteredError, SessionRevokedError)):
                            auth_fatal = err
                        elif err is not None:
                            other_err = err

                    self.last_scan_at = time.time()
                    if scanned_items:
                        self.last_item_count = len(scanned_items)
                        if max_flood_wait == 0 and auth_fatal is None:
                            self.last_error = ""
                        await self._on_items(scanned_items, skipped_ton)

                    if auth_fatal is not None:
                        self.connected = False
                        self.last_error = f"Session revoked/unregistered: {auth_fatal}"
                        raise auth_fatal

                    if max_flood_wait > 0:
                        concurrency = max(2, concurrency - 1)
                        batch_delay = min(1.5, round(batch_delay + 0.35, 2))
                        clean_batches = 0
                        self.last_error = f"Telegram FloodWait {max_flood_wait}s (concurrency={concurrency})"
                        await asyncio.sleep(max_flood_wait)
                    else:
                        if other_err is not None and not scanned_items:
                            self.last_error = str(other_err)[:180]
                        clean_batches += 1
                        if clean_batches >= 15:
                            concurrency = min(5, concurrency + 1)
                            batch_delay = max(0.25, round(batch_delay - 0.15, 2))
                            clean_batches = 0
                        pause = max(batch_delay, 1.0) if not rules else batch_delay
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
