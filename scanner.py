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
        offset_idx = 0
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

                client = TelegramClient(
                    StringSession(session_str),
                    int(api_id),
                    api_hash,
                    connection_retries=20,
                    retry_delay=2,
                    auto_reconnect=True,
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

                    batch: list[dict[str, Any]] = []
                    if watched_cols and not has_all_rule:
                        batch_size = min(10, len(watched_cols))
                        for i in range(batch_size):
                            batch.append(watched_cols[(offset_idx + i) % len(watched_cols)])
                        offset_idx = (offset_idx + batch_size) % len(watched_cols)
                    else:
                        for c in watched_cols[:6]:
                            batch.append(c)
                        rem_pool = other_cols if other_cols else collections
                        rem_count = max(4, 10 - len(batch))
                        for i in range(min(rem_count, len(rem_pool))):
                            batch.append(rem_pool[(offset_idx + i) % len(rem_pool)])
                        offset_idx = (offset_idx + rem_count) % len(rem_pool)

                    scanned_items: list[dict[str, Any]] = []
                    skipped_ton = 0

                    for col in batch:
                        if self._stop_event.is_set():
                            break
                        gid = int(col["giftId"])
                        c_slug = col["slug"]
                        try:
                            req_kwargs: dict[str, Any] = {
                                "gift_id": gid,
                                "offset": "",
                                "limit": 20,
                                "sort_by_price": True,
                            }
                            if "stars_only" in REQ_PARAMS:
                                req_kwargs["stars_only"] = True
                            res = await client(functions.payments.GetResaleStarGiftsRequest(**req_kwargs))
                            for g in getattr(res, "gifts", []) or []:
                                if is_ton_only_gift(g):
                                    skipped_ton += 1
                                    continue
                                stars = extract_stars(g)
                                if stars is None or stars <= 0:
                                    continue
                                slug_full = getattr(g, "slug", "") or ""
                                title = getattr(g, "title", None) or col["name"]
                                num = str(getattr(g, "num", "") or "")
                                model, backdrop = extract_attrs(g)
                                img_url = f"https://nft.fragment.com/gift/{slug_full.lower()}.medium.jpg" if slug_full else ""
                                link = f"https://t.me/nft/{slug_full}" if slug_full else "https://t.me"
                                scanned_items.append({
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
                        except FloodWaitError as fw:
                            wait_s = max(1, int(getattr(fw, "seconds", 5))) + 1
                            self.last_error = f"Telegram FloodWait {wait_s}s"
                            await asyncio.sleep(wait_s)
                        except (AuthKeyUnregisteredError, SessionRevokedError) as auth_err:
                            self.connected = False
                            self.last_error = f"Session revoked/unregistered: {auth_err}"
                            raise
                        except Exception as exc:
                            self.last_error = str(exc)[:180]
                        await asyncio.sleep(1.2)

                    self.last_scan_at = time.time()
                    self.last_item_count = len(scanned_items)
                    if scanned_items:
                        self.last_error = ""
                        await self._on_items(scanned_items, skipped_ton)

                    await asyncio.sleep(4.0)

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
