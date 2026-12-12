"""Telegram Bot long-polling, alert rule evaluation, and gift catalog management."""

from __future__ import annotations

import asyncio
import datetime
import html
import json
import os
import random
import re
import secrets
import struct
import time
import zlib
from typing import Any, Callable, Optional

import httpx

from db import SniperStorage
from scanner import to_slug

CHANGES_IDS_URL = "https://api.changes.tg/ids"

_PLACEHOLDER_THEMES = (
    ((8, 48, 42), (16, 152, 132), (253, 224, 71)),   # Emerald / Gold
    ((24, 20, 68), (109, 40, 217), (196, 181, 253)), # Indigo / Violet
    ((24, 30, 44), (180, 83, 9), (252, 211, 77)),    # Slate / Amber
    ((15, 23, 42), (190, 24, 93), (249, 168, 212)),  # Midnight / Rose
)
_PLACEHOLDER_PNGS: dict[int, bytes] = {}
_BG_MEDIA_TASKS: set[asyncio.Task[Any]] = set()


def _png_chunk(tag: bytes, data: bytes) -> bytes:
    return struct.pack("!I", len(data)) + tag + data + struct.pack("!I", zlib.crc32(tag + data) & 0xFFFFFFFF)


def _get_placeholder_png(idx: int) -> bytes:
    theme_idx = idx % len(_PLACEHOLDER_THEMES)
    cached = _PLACEHOLDER_PNGS.get(theme_idx)
    if cached is not None:
        return cached

    c1, c2, accent = _PLACEHOLDER_THEMES[theme_idx]
    w = h = 192
    cx = cy = 96
    raw = bytearray()
    for y in range(h):
        raw.append(0)
        fy = y / (h - 1)
        dy = abs(y - cy)
        for x in range(w):
            fx = x / (w - 1)
            t = 0.55 * fx + 0.45 * fy
            r = int(c1[0] + (c2[0] - c1[0]) * t)
            g = int(c1[1] + (c2[1] - c1[1]) * t)
            b = int(c1[2] + (c2[2] - c1[2]) * t)

            # Subtle border & centered glowing diamond emblem
            dist_diamond = abs(x - cx) + dy
            if dist_diamond <= 42:
                glow = 1.0 - (dist_diamond / 42.0) * 0.45
                r = min(255, int(r * (1.0 - glow) + accent[0] * glow))
                g = min(255, int(g * (1.0 - glow) + accent[1] * glow))
                b = min(255, int(b * (1.0 - glow) + accent[2] * glow))
            elif 46 <= dist_diamond <= 49:
                r = min(255, int(r * 0.5 + accent[0] * 0.5))
                g = min(255, int(g * 0.5 + accent[1] * 0.5))
                b = min(255, int(b * 0.5 + accent[2] * 0.5))
            elif x < 4 or x >= w - 4 or y < 4 or y >= h - 4:
                r = min(255, int(r * 0.7 + accent[0] * 0.3))
                g = min(255, int(g * 0.7 + accent[1] * 0.3))
                b = min(255, int(b * 0.7 + accent[2] * 0.3))

            raw.extend((r, g, b))

    ihdr = struct.pack("!IIBBBBB", w, h, 8, 2, 0, 0, 0)
    idat = zlib.compress(bytes(raw), level=6)
    png = b"\x89PNG\r\n\x1a\n" + _png_chunk(b"IHDR", ihdr) + _png_chunk(b"IDAT", idat) + _png_chunk(b"IEND", b"")
    _PLACEHOLDER_PNGS[theme_idx] = png
    return png


def warm_placeholder_pngs() -> None:
    for i in range(len(_PLACEHOLDER_THEMES)):
        _get_placeholder_png(i)


async def drain_bg_media_tasks() -> None:
    for t in list(_BG_MEDIA_TASKS):
        t.cancel()
    if _BG_MEDIA_TASKS:
        await asyncio.gather(*list(_BG_MEDIA_TASKS), return_exceptions=True)
    _BG_MEDIA_TASKS.clear()


def escape_tg_html(val: Any) -> str:
    return html.escape(str(val or ""), quote=False)


def mask_token(tok: str) -> str:
    s = str(tok or "").strip()
    if not s:
        return ""
    if len(s) < 12:
        return "***"
    return f"{s[:6]}...{s[-4:]}"


async def get_runtime_config(storage: SniperStorage) -> dict[str, Any]:
    cfg = await storage.get_json("config", {})
    if not isinstance(cfg, dict):
        cfg = {}
    changed = False
    if not cfg.get("ingestSecret"):
        cfg["ingestSecret"] = secrets.token_hex(16)
        changed = True
    if changed:
        await storage.put_json("config", cfg)

    env_bot = (os.getenv("TG_BOT_TOKEN") or "").strip()
    env_chat = (os.getenv("TG_CHAT_ID") or "").strip()
    env_api_id = (os.getenv("TG_API_ID") or os.getenv("TELEGRAM_API_ID") or "").strip()
    env_api_hash = (os.getenv("TG_API_HASH") or os.getenv("TELEGRAM_API_HASH") or "").strip()
    env_session = (os.getenv("TG_STRING_SESSION") or os.getenv("STRING_SESSION") or "").strip()

    return {
        "botToken": (cfg.get("botToken") or env_bot).strip(),
        "chatId": str(cfg.get("chatId") or env_chat).strip(),
        "ingestSecret": str(cfg.get("ingestSecret") or ""),
        "apiId": str(cfg.get("apiId") or env_api_id).strip(),
        "apiHash": str(cfg.get("apiHash") or env_api_hash).strip(),
        "stringSession": str(cfg.get("stringSession") or env_session).strip(),
        "tgUser": str(cfg.get("tgUser") or "").strip(),
        "placeholderBotId": str(cfg.get("placeholderBotId") or "").strip(),
        "placeholderFileIds": list(cfg.get("placeholderFileIds") or []) if isinstance(cfg.get("placeholderFileIds"), list) else [],
    }


async def fetch_telegram_gift_catalog(storage: SniperStorage, http: httpx.AsyncClient) -> list[dict[str, str]]:
    cached = await storage.get_json("gift_catalog_cache", None)
    now = time.time()
    if (
        isinstance(cached, dict)
        and isinstance(cached.get("collections"), list)
        and cached["collections"]
        and (now - float(cached.get("at") or 0)) < 3600.0
    ):
        return cached["collections"]

    try:
        res = await http.get(
            CHANGES_IDS_URL,
            headers={"Accept": "application/json", "User-Agent": "Mozilla/5.0"},
            timeout=15.0,
        )
        if res.is_success:
            raw = res.json()
            if isinstance(raw, dict):
                cols = [
                    {
                        "giftId": str(gid),
                        "name": str(name),
                        "slug": to_slug(name),
                    }
                    for gid, name in raw.items()
                ]
                cols.sort(key=lambda x: x["name"].lower())
                if cols:
                    await storage.put_json("gift_catalog_cache", {"at": now, "collections": cols})
                    return cols
    except Exception:
        pass
    return (cached.get("collections") if isinstance(cached, dict) else None) or []


async def send_telegram_message(
    http: httpx.AsyncClient,
    bot_token: str,
    chat_id: str,
    text: str,
    photo_url: str = "",
    reply_markup: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    if not bot_token or not chat_id:
        return {"ok": False, "error": "Bot not configured"}
    try:
        method = "sendPhoto" if photo_url else "sendMessage"
        payload: dict[str, Any] = (
            {"chat_id": chat_id, "photo": photo_url, "caption": text, "parse_mode": "HTML"}
            if photo_url
            else {"chat_id": chat_id, "text": text, "parse_mode": "HTML", "disable_web_page_preview": True}
        )
        if reply_markup:
            payload["reply_markup"] = reply_markup

        res = await http.post(f"https://api.telegram.org/bot{bot_token}/{method}", json=payload, timeout=15.0)
        data = res.json()
        if not data.get("ok") and photo_url:
            fb_payload: dict[str, Any] = {
                "chat_id": chat_id,
                "text": text,
                "parse_mode": "HTML",
                "disable_web_page_preview": True,
            }
            if reply_markup:
                fb_payload["reply_markup"] = reply_markup
            fb = await http.post(
                f"https://api.telegram.org/bot{bot_token}/sendMessage",
                json=fb_payload,
                timeout=15.0,
            )
            return fb.json()
        return data
    except Exception as exc:
        return {"ok": False, "error": str(exc)[:160]}


async def _swap_real_photo_bg(
    http: httpx.AsyncClient,
    bot_token: str,
    chat_id: str,
    message_id: int,
    real_image_url: str,
    caption: str,
    reply_markup: Optional[dict[str, Any]],
) -> None:
    """Downloads real NFT image in background and silently replaces placeholder photo."""
    if not real_image_url.startswith("https://"):
        return
    img_bytes: Optional[bytes] = None
    content_type = "image/jpeg"
    for delay in (0.0, 1.2, 2.5):
        if delay > 0.0:
            await asyncio.sleep(delay)
        try:
            res = await http.get(
                real_image_url,
                headers={"User-Agent": "Mozilla/5.0", "Accept": "image/*,*/*;q=0.8"},
                timeout=8.0,
            )
            ctype = (res.headers.get("content-type") or "").lower()
            if res.is_success and len(res.content) > 256 and ("image" in ctype or not ctype):
                img_bytes = res.content
                if ctype.startswith("image/"):
                    content_type = ctype.split(";")[0].strip()
                break
        except asyncio.CancelledError:
            raise
        except Exception:
            pass

    try:
        if img_bytes:
            media_obj = {
                "type": "photo",
                "media": "attach://nft_img",
                "caption": caption,
                "parse_mode": "HTML",
            }
            data_fields: dict[str, str] = {
                "chat_id": str(chat_id),
                "message_id": str(message_id),
                "media": json.dumps(media_obj),
            }
            if reply_markup:
                data_fields["reply_markup"] = json.dumps(reply_markup)
            resp = await http.post(
                f"https://api.telegram.org/bot{bot_token}/editMessageMedia",
                data=data_fields,
                files={"nft_img": ("gift.jpg", img_bytes, content_type)},
                timeout=12.0,
            )
            if resp.is_success and resp.json().get("ok"):
                return

        # Fallback: let Telegram fetch the URL directly if our CDN fetch/upload failed
        fb_payload: dict[str, Any] = {
            "chat_id": chat_id,
            "message_id": message_id,
            "media": {
                "type": "photo",
                "media": real_image_url,
                "caption": caption,
                "parse_mode": "HTML",
            },
        }
        if reply_markup:
            fb_payload["reply_markup"] = reply_markup
        await http.post(f"https://api.telegram.org/bot{bot_token}/editMessageMedia", json=fb_payload, timeout=12.0)
    except asyncio.CancelledError:
        raise
    except Exception:
        pass


async def send_instant_alert_photo(
    http: httpx.AsyncClient,
    storage: SniperStorage,
    bot_token: str,
    chat_id: str,
    caption: str,
    real_image_url: str,
    reply_markup: Optional[dict[str, Any]],
    cfg: dict[str, Any],
) -> dict[str, Any]:
    """Sends alert instantly with cached Telegram file_id (0ms image fetch), then swaps real NFT image in background."""
    if not bot_token or not chat_id:
        return {"ok": False, "error": "Bot not configured"}

    bot_id = bot_token.split(":", 1)[0]
    cached_ids: list[str] = (
        list(cfg.get("placeholderFileIds") or [])
        if cfg.get("placeholderBotId") == bot_id
        else []
    )
    slot = random.randrange(len(_PLACEHOLDER_THEMES))
    use_file_id = cached_ids[slot] if slot < len(cached_ids) and cached_ids[slot] else ""

    data: dict[str, Any] = {}
    used_cached_id = False
    try:
        if use_file_id:
            used_cached_id = True
            payload: dict[str, Any] = {
                "chat_id": chat_id,
                "photo": use_file_id,
                "caption": caption,
                "parse_mode": "HTML",
            }
            if reply_markup:
                payload["reply_markup"] = reply_markup
            res = await http.post(f"https://api.telegram.org/bot{bot_token}/sendPhoto", json=payload, timeout=12.0)
            data = res.json()
        else:
            data_fields: dict[str, str] = {
                "chat_id": str(chat_id),
                "caption": caption,
                "parse_mode": "HTML",
            }
            if reply_markup:
                data_fields["reply_markup"] = json.dumps(reply_markup)
            png_bytes = _get_placeholder_png(slot)
            res = await http.post(
                f"https://api.telegram.org/bot{bot_token}/sendPhoto",
                data=data_fields,
                files={"photo": ("preview.png", png_bytes, "image/png")},
                timeout=12.0,
            )
            data = res.json()
            if data.get("ok"):
                photos = (data.get("result") or {}).get("photo") or []
                if isinstance(photos, list) and photos:
                    new_fid = str(photos[-1].get("file_id") or "")
                    if new_fid:
                        raw_cfg = await storage.get_json("config", {})
                        if not isinstance(raw_cfg, dict):
                            raw_cfg = {}
                        cur_list = (
                            list(raw_cfg.get("placeholderFileIds") or [])
                            if raw_cfg.get("placeholderBotId") == bot_id
                            and isinstance(raw_cfg.get("placeholderFileIds"), list)
                            else []
                        )
                        if new_fid not in cur_list and len(cur_list) < len(_PLACEHOLDER_THEMES):
                            cur_list.append(new_fid)
                        raw_cfg["placeholderBotId"] = bot_id
                        raw_cfg["placeholderFileIds"] = cur_list
                        if hasattr(storage, "put_json_bg"):
                            storage.put_json_bg("config", raw_cfg, min_interval_sec=5.0)
                        else:
                            await storage.put_json("config", raw_cfg)
    except Exception as exc:
        data = {"ok": False, "error": str(exc)[:160]}

    if not data.get("ok"):
        if used_cached_id and use_file_id:
            raw_cfg = await storage.get_json("config", {})
            if isinstance(raw_cfg, dict) and raw_cfg.get("placeholderBotId") == bot_id:
                cur_list = [fid for fid in (raw_cfg.get("placeholderFileIds") or []) if fid != use_file_id]
                raw_cfg["placeholderFileIds"] = cur_list
                if hasattr(storage, "put_json_bg"):
                    storage.put_json_bg("config", raw_cfg, min_interval_sec=5.0)
        return await send_telegram_message(http, bot_token, chat_id, caption, "", reply_markup)

    msg_id = (data.get("result") or {}).get("message_id")
    if msg_id and real_image_url.startswith("https://"):
        try:
            task = asyncio.create_task(
                _swap_real_photo_bg(http, bot_token, chat_id, int(msg_id), real_image_url, caption, reply_markup)
            )
            _BG_MEDIA_TASKS.add(task)
            task.add_done_callback(_BG_MEDIA_TASKS.discard)
        except Exception:
            pass
    return data


def normalize_items(raw_items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    now_ms = int(time.time() * 1000)
    normalized: list[dict[str, Any]] = []
    for it in raw_items:
        if not isinstance(it, dict) or it.get("tonOnly") or it.get("resale_ton_only"):
            continue
        try:
            stars = int(it.get("stars") if it.get("stars") is not None else (it.get("priceStars") or 0))
        except Exception:
            stars = 0
        if stars <= 0:
            continue
        name = str(it.get("name") or "Star Gift")
        normalized.append({
            "id": str(it.get("id") or now_ms),
            "slug": to_slug(it.get("slug") or name) or "stargift",
            "name": name,
            "number": str(it.get("number") or ""),
            "priceStars": stars,
            "model": str(it.get("model") or ""),
            "backdrop": str(it.get("backdrop") or ""),
            "imageUrl": str(it.get("imageUrl") or ""),
            "link": str(it.get("link") or "https://t.me"),
            "updatedAt": now_ms,
        })
    return normalized


def merge_live_catalog(normalized: list[dict[str, Any]], existing: list[dict[str, Any]]) -> list[dict[str, Any]]:
    now_ms = int(time.time() * 1000)
    merged_map: dict[str, dict[str, Any]] = {}
    for old in existing:
        if isinstance(old, dict) and old.get("id") and not old.get("tonOnly"):
            if (now_ms - int(old.get("updatedAt") or 0)) < 1800 * 1000:
                merged_map[str(old["id"])] = old
    for item in normalized:
        merged_map[item["id"]] = item
    return sorted(merged_map.values(), key=lambda x: int(x.get("priceStars") or 0))[:200]


def normalize_and_merge_items(raw_items: list[dict[str, Any]], existing: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    normalized = normalize_items(raw_items)
    merged = merge_live_catalog(normalized, existing)
    return normalized, merged


async def evaluate_and_notify(
    items: list[dict[str, Any]],
    storage: SniperStorage,
    http: httpx.AsyncClient,
) -> int:
    if not items:
        return 0
    rules = await storage.get_json("rules", [])
    if not isinstance(rules, list):
        rules = []
    active_rules = [r for r in rules if isinstance(r, dict) and r.get("enabled")]
    if not active_rules:
        return 0

    cfg, seen, alerts = await asyncio.gather(
        get_runtime_config(storage),
        storage.get_json("seen", {}),
        storage.get_json("alerts", []),
    )
    if not isinstance(seen, dict):
        seen = {}
    if not isinstance(alerts, list):
        alerts = []

    now_ms = int(time.time() * 1000)
    now_iso = datetime.datetime.now(datetime.timezone.utc).isoformat()
    new_count = 0
    tg_payloads: list[dict[str, Any]] = []

    for item in items:
        if item.get("tonOnly") or item.get("resale_ton_only"):
            continue
        price_stars = int(item.get("priceStars") or 0)
        if price_stars <= 0:
            continue
        for rule in active_rules:
            r_slug = str(rule.get("slug") or "all")
            if r_slug != "all" and r_slug != item.get("slug"):
                continue
            if price_stars > int(rule.get("maxPrice") or 0):
                continue

            seen_key = f"{rule.get('id')}:{item['id']}:{price_stars}"
            if seen.get(seen_key):
                continue

            seen[seen_key] = now_ms
            new_count += 1
            rule_label = f"{rule.get('label') or r_slug} (≤ {rule.get('maxPrice')} ★)"
            alert_obj = {
                "id": f"al_{now_ms}_{new_count}",
                "itemKey": item["id"],
                "slug": item.get("slug") or "",
                "name": item.get("name") or "",
                "number": item.get("number") or "",
                "priceStars": price_stars,
                "model": item.get("model") or "",
                "backdrop": item.get("backdrop") or "",
                "imageUrl": item.get("imageUrl") or "",
                "link": item.get("link") or "https://t.me",
                "ruleLabel": rule_label,
                "matchedAt": now_iso,
            }
            alerts.insert(0, alert_obj)

            if cfg["botToken"] and cfg["chatId"] and len(tg_payloads) < 5:
                attrs = " • ".join(x for x in (item.get("model"), item.get("backdrop")) if x)
                safe_name = escape_tg_html(f"{item.get('name', '')}{' #' + str(item['number']) if item.get('number') else ''}")
                safe_attrs = escape_tg_html(attrs)
                safe_rule = escape_tg_html(rule_label)
                safe_link = escape_tg_html(item.get("link") or "https://t.me")
                caption = (
                    "⭐ <b>Stars-Only Telegram NFT Alert!</b>\n\n"
                    f"<b>{safe_name}</b>\n"
                    + (f"Attributes: <i>{safe_attrs}</i>\n" if safe_attrs else "")
                    + f"Price: <b>{price_stars} ★ Stars</b>\n"
                    f"Rule: <code>{safe_rule}</code>\n"
                    f"🔗 {safe_link}"
                )
                link_val = str(item.get("link") or "")
                markup = (
                    {"inline_keyboard": [[{"text": f"⚡ Buy Now • {price_stars} ★", "url": link_val}]]}
                    if link_val.startswith("https://")
                    else None
                )
                tg_payloads.append({
                    "caption": caption,
                    "imageUrl": str(item.get("imageUrl") or ""),
                    "markup": markup,
                })
            break

    if new_count > 0:
        if len(seen) > 1000:
            trimmed = dict(sorted(seen.items(), key=lambda kv: int(kv[1]), reverse=True)[:1000])
        else:
            trimmed = seen
        if hasattr(storage, "put_json_bg"):
            storage.put_json_bg("seen", trimmed, min_interval_sec=2.0)
            storage.put_json_bg("alerts", alerts[:100], min_interval_sec=2.0)
        else:
            await asyncio.gather(
                storage.put_json("seen", trimmed),
                storage.put_json("alerts", alerts[:100]),
            )

    if tg_payloads:
        await asyncio.gather(
            *(
                send_instant_alert_photo(
                    http,
                    storage,
                    cfg["botToken"],
                    cfg["chatId"],
                    p["caption"],
                    p["imageUrl"],
                    p["markup"],
                    cfg,
                )
                for p in tg_payloads
            ),
            return_exceptions=True,
        )

    return new_count


async def find_matching_live_nfts(storage: SniperStorage, slug: str, max_stars: int, limit: int = 8) -> list[dict[str, Any]]:
    live = await storage.get_json("live_catalog", [])
    if not isinstance(live, list):
        return []
    matched = [
        it for it in live
        if isinstance(it, dict)
        and int(it.get("priceStars") or 0) > 0
        and int(it.get("priceStars") or 0) <= max_stars
        and (slug == "all" or it.get("slug") == slug)
    ]
    matched.sort(key=lambda it: int(it.get("priceStars") or 0))
    return matched[:limit]


def format_live_links_list(items: list[dict[str, Any]]) -> str:
    lines = []
    for i, it in enumerate(items, 1):
        title = escape_tg_html(f"{it.get('name', '')}{' #' + str(it['number']) if it.get('number') else ''}")
        link = escape_tg_html(it.get("link") or "https://t.me")
        lines.append(f"{i}. <b>{title}</b> — <b>{it.get('priceStars')} ★</b>\n🔗 {link}")
    return "\n\n".join(lines)


async def handle_telegram_update(
    update: dict[str, Any],
    storage: SniperStorage,
    http: httpx.AsyncClient,
    scanner_status_fn: Callable[[], dict[str, Any]],
    portal_url: str = "",
) -> None:
    msg = update.get("message") or update.get("edited_message")
    if not isinstance(msg, dict) or not msg.get("text"):
        return

    chat_id = str((msg.get("chat") or {}).get("id") or "").strip()
    if not chat_id:
        return
    text = str(msg["text"]).strip()
    cfg = await get_runtime_config(storage)
    if not cfg["botToken"]:
        return

    if not cfg["chatId"]:
        raw_cfg = await storage.get_json("config", {})
        if not isinstance(raw_cfg, dict):
            raw_cfg = {}
        raw_cfg["chatId"] = chat_id
        await storage.put_json("config", raw_cfg)

    last_scan = await storage.get_json("lastScan", None)
    st = scanner_status_fn()
    scanner_online = bool(
        st.get("connected")
        or (
            isinstance(last_scan, dict)
            and int(last_scan.get("count") or 0) > 0
            and (time.time() - float(last_scan.get("ts") or 0)) < 120.0
        )
    )
    offline_notice = (
        ""
        if scanner_online
        else (
            "\n\n⚠️ <b>Scanner Offline (0 Live NFTs Coming Yet)!</b>\n"
            "ওয়েব পোর্টালের <b>🔑 Connect Telegram</b> ট্যাবে গিয়ে আপনার Telegram অ্যাকাউন্ট লগইন করুন বা <code>TG_STRING_SESSION</code> সেট করুন।"
        )
    )

    portal_markup = (
        {"inline_keyboard": [[{"text": "🌐 Open NFT Alert Portal", "url": portal_url}]]}
        if portal_url.startswith("http")
        else None
    )

    async def reply(out: str, markup: Optional[dict[str, Any]] = None) -> None:
        await send_telegram_message(http, cfg["botToken"], chat_id, out, "", markup)

    if text.startswith(("/start", "/help", "/status")):
        if text.startswith("/start "):
            parts = text.split(None, 1)
            try:
                start_stars = int(parts[1])
            except Exception:
                start_stars = 0
            if start_stars > 0:
                cur_rules = await storage.get_json("rules", [])
                filtered = [r for r in (cur_rules or []) if isinstance(r, dict) and r.get("slug") != "all"]
                filtered.insert(0, {
                    "id": f"r_{int(time.time() * 1000)}",
                    "slug": "all",
                    "label": "Any Telegram Gift",
                    "maxPrice": start_stars,
                    "currency": "stars",
                    "enabled": True,
                    "createdAt": datetime.datetime.now(datetime.timezone.utc).isoformat(),
                })
                await storage.put_json("rules", filtered)

        rules = await storage.get_json("rules", [])
        live = await storage.get_json("live_catalog", [])
        status_line = (
            f"🟢 <b>Scanner Live (24/7 Cloud)</b> ({len(live)} NFTs indexed)"
            if scanner_online
            else "🔴 <b>Scanner Offline</b> (Connect Telegram in Portal)"
        )
        rules_summary = (
            "\n<b>Active Rules:</b>\n"
            + "\n".join(
                f"{i}. {escape_tg_html(r.get('label') or r.get('slug'))} ≤ <b>{r.get('maxPrice')} ★</b>"
                for i, r in enumerate((rules or [])[:6], 1)
            )
            if rules
            else "\n<i>No rules set yet. Send /stars 300 or just type 300!</i>"
        )
        await reply(
            "⭐ <b>Telegram App NFT Sniper Bot (24/7)</b>\n\n"
            f"Status: {status_line}\n"
            f"Your Chat ID: <code>{escape_tg_html(chat_id)}</code>"
            f"{rules_summary}\n\n"
            "<b>Commands:</b>\n"
            "• <code>/stars 300</code> — Set global target ≤ 300 ★\n"
            "• <code>/watch plushpepe 2500</code> — Watch specific gift\n"
            "• <code>/floor</code> — Cheapest live Telegram App NFTs\n"
            "• <code>/rules</code> — View active Star rules\n"
            "• <code>/status</code> — Check 24/7 scanner status\n"
            "• <code>/remove 1</code> — Delete rule #1"
            + offline_notice,
            portal_markup,
        )
        return

    if text.startswith("/floor"):
        live = await storage.get_json("live_catalog", [])
        if not live:
            await reply(
                "⏳ <b>No live Telegram App NFTs scanned yet.</b>\n\n"
                "Open the <b>🔑 Connect Telegram</b> tab in your portal and connect your Telegram user session first.",
                portal_markup,
            )
            return
        await reply(
            "⭐ <b>Cheapest Live Telegram App NFTs</b>\n\n" + format_live_links_list(live[:8]),
            portal_markup,
        )
        return

    if text.startswith("/rules"):
        rules = await storage.get_json("rules", [])
        if not rules:
            await reply("No active rules yet. Send:\n<code>/stars 300</code>", portal_markup)
            return
        lines = [
            f"{i}. <b>{escape_tg_html(r.get('label') or r.get('slug'))}</b> ≤ <b>{r.get('maxPrice')} ★</b> ({'Active' if r.get('enabled') else 'Paused'})"
            for i, r in enumerate(rules, 1)
        ]
        await reply("📋 <b>Star Watchlist Rules</b>\n\n" + "\n".join(lines) + offline_notice, portal_markup)
        return

    bare_match = re.fullmatch(r"(\d{1,7})(?:\s*(?:stars?|★))?", text, flags=re.IGNORECASE)
    if text.startswith(("/stars", "/budget")) or bare_match:
        try:
            stars = int(bare_match.group(1)) if bare_match else int(text.split()[1])
        except Exception:
            stars = 0
        if stars <= 0:
            await reply("Usage: <code>/stars 300</code>")
            return

        rules = await storage.get_json("rules", [])
        filtered = [r for r in (rules or []) if isinstance(r, dict) and r.get("slug") != "all"]
        filtered.insert(0, {
            "id": f"r_{int(time.time() * 1000)}",
            "slug": "all",
            "label": "Any Telegram Gift",
            "maxPrice": stars,
            "currency": "stars",
            "enabled": True,
            "createdAt": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        })
        await storage.put_json("rules", filtered)

        matches = await find_matching_live_nfts(storage, "all", stars, 8)
        if matches:
            await reply(
                f"✅ <b>Target Updated:</b> Any Telegram Gift ≤ <b>{stars} ★ Stars</b>\n\n"
                "🎯 <b>Matching Live NFT Links Now:</b>\n\n" + format_live_links_list(matches),
                portal_markup,
            )
        elif not scanner_online:
            await reply(
                f"✅ <b>Target Saved:</b> Any Telegram Gift ≤ <b>{stars} ★ Stars</b>" + offline_notice,
                portal_markup,
            )
        else:
            await reply(
                f"✅ <b>Target Saved:</b> Any Telegram Gift ≤ <b>{stars} ★ Stars</b>\n\n"
                f"🟢 Scanner is live 24/7 — as soon as any NFT lists at ≤ <b>{stars} ★</b>, I will send the direct link here.",
                portal_markup,
            )
        return

    if text.startswith("/watch"):
        parts = text.split()
        slug = to_slug(parts[1] if len(parts) > 1 else "all") or "all"
        try:
            stars = int(parts[2])
        except Exception:
            stars = 0
        if stars <= 0:
            await reply("Usage: <code>/watch all 300</code> or <code>/watch plushpepe 2500</code>")
            return
        rules = await storage.get_json("rules", [])
        if not isinstance(rules, list):
            rules = []
        rules.append({
            "id": f"r_{int(time.time() * 1000)}",
            "slug": slug,
            "label": "Any Telegram Gift" if slug == "all" else slug,
            "maxPrice": stars,
            "currency": "stars",
            "enabled": True,
            "createdAt": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        })
        await storage.put_json("rules", rules)
        matches = await find_matching_live_nfts(storage, slug, stars, 8)
        if matches:
            await reply(
                f"✅ <b>Added Watch:</b> <b>{escape_tg_html(slug)}</b> ≤ <b>{stars} ★ Stars</b>\n\n"
                "🎯 <b>Matching Live NFT Links Now:</b>\n\n" + format_live_links_list(matches),
                portal_markup,
            )
        else:
            await reply(
                f"✅ <b>Added Watch:</b> <b>{escape_tg_html(slug)}</b> ≤ <b>{stars} ★ Stars</b>" + offline_notice,
                portal_markup,
            )
        return

    if text.startswith("/remove"):
        parts = text.split()
        try:
            idx = int(parts[1]) - 1
        except Exception:
            idx = -1
        rules = await storage.get_json("rules", [])
        if not isinstance(rules, list) or idx < 0 or idx >= len(rules):
            await reply("Invalid rule number. Check <code>/rules</code> first.")
            return
        removed = rules.pop(idx)
        await storage.put_json("rules", rules)
        await reply(f"🗑️ Removed rule: <b>{escape_tg_html(removed.get('label') or removed.get('slug'))}</b>")


async def run_bot_polling_forever(
    storage: SniperStorage,
    http: httpx.AsyncClient,
    scanner_status_fn: Callable[[], dict[str, Any]],
    portal_url_fn: Callable[[], str],
    stop_event: asyncio.Event,
) -> None:
    """Polls Telegram Bot API getUpdates 24/7 without requiring public webhook configuration."""
    offset = 0
    cleared_webhook_for = ""

    while not stop_event.is_set():
        try:
            cfg = await get_runtime_config(storage)
            bot_token = cfg["botToken"]
            if not bot_token:
                await asyncio.sleep(5.0)
                continue

            if cleared_webhook_for != bot_token:
                try:
                    await http.post(
                        f"https://api.telegram.org/bot{bot_token}/deleteWebhook",
                        json={"drop_pending_updates": False},
                        timeout=10.0,
                    )
                    cleared_webhook_for = bot_token
                except Exception:
                    await asyncio.sleep(4.0)
                    continue

            res = await http.get(
                f"https://api.telegram.org/bot{bot_token}/getUpdates",
                params={"offset": offset, "timeout": 25, "allowed_updates": '["message","edited_message"]'},
                timeout=35.0,
            )
            data = res.json() if res.is_success else {}
            if not data.get("ok"):
                await asyncio.sleep(4.0)
                continue

            for upd in data.get("result") or []:
                uid = int(upd.get("update_id") or 0)
                if uid >= offset:
                    offset = uid + 1
                try:
                    await handle_telegram_update(upd, storage, http, scanner_status_fn, portal_url_fn())
                except Exception:
                    pass
        except asyncio.CancelledError:
            break
        except Exception:
            await asyncio.sleep(4.0)
