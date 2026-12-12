"""Main entrypoint for the 24/7 Telegram NFT Alert Bot & Star Gift Sniper (Render / Docker / Local)."""

from __future__ import annotations

import asyncio
import datetime
import os
import secrets
import time
from contextlib import asynccontextmanager
from typing import Any, Optional

import httpx
import uvicorn
from dotenv import load_dotenv
from fastapi import FastAPI, Header, Request
from fastapi.responses import HTMLResponse, JSONResponse
from telethon import TelegramClient
from telethon.errors import SessionPasswordNeededError
from telethon.sessions import StringSession

from bot_service import (
    drain_bg_media_tasks,
    evaluate_and_notify,
    fetch_telegram_gift_catalog,
    get_runtime_config,
    mask_token,
    merge_live_catalog,
    normalize_and_merge_items,
    normalize_items,
    run_bot_polling_forever,
    send_telegram_message,
    warm_placeholder_pngs,
)
from db import SniperStorage
from portal_html import PORTAL_HTML
from scanner import ResaleScanner, is_valid_creds, to_slug

load_dotenv()

PENDING_LOGINS: dict[str, dict[str, Any]] = {}


def _get_public_url(fallback: str = "") -> str:
    return (
        os.getenv("PUBLIC_URL")
        or os.getenv("RENDER_EXTERNAL_URL")
        or fallback
        or ""
    ).strip().rstrip("/")


class AppRuntime:
    def __init__(self) -> None:
        self.storage = SniperStorage(
            database_url=os.getenv("DATABASE_URL", ""),
            sqlite_path=os.path.join(os.getenv("DATA_DIR", "./data"), "sniper.db"),
        )
        self.http: Optional[httpx.AsyncClient] = None
        self.scanner: Optional[ResaleScanner] = None
        self.stop_event = asyncio.Event()
        self.tasks: list[asyncio.Task[Any]] = []
        self.bridge_origin = (os.getenv("PORTAL_ORIGIN") or "").strip().rstrip("/")
        self.bridge_key = (os.getenv("INGEST_KEY") or "").strip()

    @property
    def is_bridge_mode(self) -> bool:
        return bool(self.bridge_origin and self.bridge_key)

    async def start(self) -> None:
        await self.storage.init()
        migrate_src = (os.getenv("MIGRATE_FROM_DATABASE_URL") or "").strip()
        if migrate_src:
            await self.storage.migrate_from(migrate_src)
        warm_placeholder_pngs()
        self.http = httpx.AsyncClient(
            timeout=20.0,
            limits=httpx.Limits(max_keepalive_connections=20, max_connections=40),
        )
        # Preload hot keys into memory cache on startup
        await asyncio.gather(
            self.storage.get_json("rules", []),
            self.storage.get_json("config", {}),
            self.storage.get_json("seen", {}),
            self.storage.get_json("alerts", []),
            self.storage.get_json("live_catalog", []),
            return_exceptions=True,
        )
        # Warm up Telegram Bot API TLS connection so first real alert fires with zero handshake delay
        cfg_warm = await get_runtime_config(self.storage)
        if cfg_warm["botToken"] and not self.is_bridge_mode:
            try:
                await self.http.get(f"https://api.telegram.org/bot{cfg_warm['botToken']}/getMe", timeout=5.0)
            except Exception:
                pass

        # Optional initial Star limit from env on fresh database
        def_stars = (os.getenv("DEFAULT_MAX_STARS") or "").strip()
        if def_stars.isdigit() and int(def_stars) > 0:
            existing_rules = await self.storage.get_json("rules", [])
            if not existing_rules:
                await self.storage.put_json("rules", [{
                    "id": f"r_{int(time.time() * 1000)}",
                    "slug": "all",
                    "label": "Any Telegram Gift",
                    "maxPrice": int(def_stars),
                    "currency": "stars",
                    "enabled": True,
                    "createdAt": datetime.datetime.now(datetime.timezone.utc).isoformat(),
                }])

        async def _get_creds() -> dict[str, Any]:
            cfg = await get_runtime_config(self.storage)
            return {
                "api_id": cfg["apiId"],
                "api_hash": cfg["apiHash"],
                "string_session": cfg["stringSession"],
            }

        async def _get_target() -> dict[str, Any]:
            assert self.http is not None
            if self.is_bridge_mode:
                try:
                    r = await self.http.get(
                        f"{self.bridge_origin}/api/scanner-config",
                        headers={"X-Ingest-Key": self.bridge_key},
                        timeout=15.0,
                    )
                    if r.is_success:
                        return r.json()
                except Exception:
                    return {}
            cols, rules = await asyncio.gather(
                fetch_telegram_gift_catalog(self.storage, self.http),
                self.storage.get_json("rules", []),
            )
            return {"collections": cols, "rules": rules or []}

        async def _on_items(items: list[dict[str, Any]], skipped_ton: int) -> None:
            assert self.http is not None
            if self.is_bridge_mode:
                await self.http.post(
                    f"{self.bridge_origin}/api/ingest-stars",
                    json={"items": items},
                    headers={"X-Ingest-Key": self.bridge_key},
                    timeout=25.0,
                )
                return

            normalized = normalize_items(items)
            # Alert delivery runs FIRST before touching live_catalog/lastScan DB persistence
            await evaluate_and_notify(normalized, self.storage, self.http)

            existing = await self.storage.get_json("live_catalog", [])
            if not isinstance(existing, list):
                existing = []
            merged = merge_live_catalog(normalized, existing)
            now_ts = time.time()
            self.storage.put_json_bg("live_catalog", merged, min_interval_sec=8.0)
            self.storage.put_json_bg(
                "lastScan",
                {
                    "at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
                    "ts": now_ts,
                    "count": len(normalized),
                    "skippedTon": skipped_ton,
                },
                min_interval_sec=8.0,
            )

        self.scanner = ResaleScanner(_get_creds, _get_target, _on_items)
        self.tasks.append(asyncio.create_task(self.scanner.run_forever()))

        if not self.is_bridge_mode:
            self.tasks.append(
                asyncio.create_task(
                    run_bot_polling_forever(
                        self.storage,
                        self.http,
                        lambda: self.scanner.status() if self.scanner else {},
                        lambda: _get_public_url(),
                        self.stop_event,
                    )
                )
            )

    async def stop(self) -> None:
        self.stop_event.set()
        if self.scanner is not None:
            self.scanner.stop()
        for t in self.tasks:
            t.cancel()
        if self.tasks:
            await asyncio.gather(*self.tasks, return_exceptions=True)
        for info in list(PENDING_LOGINS.values()):
            cl = info.get("client")
            if cl is not None:
                try:
                    await cl.disconnect()
                except Exception:
                    pass
        PENDING_LOGINS.clear()
        await drain_bg_media_tasks()
        if self.http is not None:
            await self.http.aclose()
        await self.storage.close()


runtime = AppRuntime()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    await runtime.start()
    try:
        yield
    finally:
        await runtime.stop()


app = FastAPI(title="Telegram NFT Alert Bot (24/7 Cloud)", lifespan=lifespan)


@app.get("/", response_class=HTMLResponse)
async def home() -> HTMLResponse:
    return HTMLResponse(
        content=PORTAL_HTML,
        headers={"Cache-Control": "no-cache, no-store, must-revalidate"},
    )


@app.api_route("/health", methods=["GET", "HEAD"])
async def health() -> JSONResponse:
    st = runtime.scanner.status() if runtime.scanner else {}
    cfg = await get_runtime_config(runtime.storage)
    return JSONResponse({
        "ok": True,
        "mode": "bridge" if runtime.is_bridge_mode else "standalone",
        "storage": runtime.storage.backend,
        "scanner_running": bool(st.get("running")),
        "scanner_connected": bool(st.get("connected")),
        "tg_user": st.get("tg_user") or "",
        "bot_configured": bool(cfg["botToken"] and cfg["chatId"]),
        "last_scan_at": st.get("last_scan_at"),
        "last_error": st.get("last_error") or "",
    })


@app.get("/api/state")
async def api_state() -> JSONResponse:
    cfg = await get_runtime_config(runtime.storage)
    rules, alerts, last_scan = await asyncio.gather(
        runtime.storage.get_json("rules", []),
        runtime.storage.get_json("alerts", []),
        runtime.storage.get_json("lastScan", None),
    )
    st = runtime.scanner.status() if runtime.scanner else {}
    return JSONResponse({
        "rules": rules or [],
        "alerts": alerts or [],
        "botConfigured": bool(cfg["botToken"] and cfg["chatId"]),
        "botTokenMasked": mask_token(cfg["botToken"]),
        "chatId": cfg["chatId"],
        "lastScannerAt": last_scan.get("at") if isinstance(last_scan, dict) else None,
        "scanner": st,
        "storageBackend": runtime.storage.backend,
        "mode": "bridge" if runtime.is_bridge_mode else "standalone",
    })


@app.get("/api/market")
async def api_market() -> JSONResponse:
    assert runtime.http is not None
    cols, live = await asyncio.gather(
        fetch_telegram_gift_catalog(runtime.storage, runtime.http),
        runtime.storage.get_json("live_catalog", []),
    )
    return JSONResponse({"collections": cols, "items": live or []})


@app.post("/api/rules")
async def api_rules(request: Request) -> JSONResponse:
    try:
        body = await request.json()
    except Exception:
        return JSONResponse({"error": "Invalid JSON"}, status_code=400)

    rules = await runtime.storage.get_json("rules", [])
    if not isinstance(rules, list):
        rules = []

    act = str(body.get("action") or "")
    if act == "add":
        slug = to_slug(body.get("slug") or "all") or "all"
        try:
            max_stars = int(body.get("maxPrice") or 0)
        except Exception:
            max_stars = 0
        if max_stars <= 0:
            return JSONResponse({"error": "Invalid Star amount"}, status_code=400)
        rules.append({
            "id": f"r_{int(time.time() * 1000)}",
            "slug": slug,
            "label": str(body.get("label") or slug)[:60],
            "maxPrice": max_stars,
            "currency": "stars",
            "enabled": True,
            "createdAt": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        })
        await runtime.storage.put_json("rules", rules)
        live = await runtime.storage.get_json("live_catalog", [])
        if isinstance(live, list) and live and runtime.http is not None:
            await evaluate_and_notify(live, runtime.storage, runtime.http)
        return JSONResponse({"ok": True, "rules": rules})

    if act == "toggle":
        rid = str(body.get("id") or "")
        for r in rules:
            if isinstance(r, dict) and r.get("id") == rid:
                r["enabled"] = not bool(r.get("enabled"))
        await runtime.storage.put_json("rules", rules)
        return JSONResponse({"ok": True, "rules": rules})

    if act == "delete":
        rid = str(body.get("id") or "")
        filtered = [r for r in rules if isinstance(r, dict) and r.get("id") != rid]
        await runtime.storage.put_json("rules", filtered)
        return JSONResponse({"ok": True, "rules": filtered})

    return JSONResponse({"ok": True, "rules": rules})


@app.post("/api/bot-config")
async def api_bot_config(request: Request) -> JSONResponse:
    try:
        body = await request.json()
    except Exception:
        return JSONResponse({"error": "Invalid JSON"}, status_code=400)

    cur = await runtime.storage.get_json("config", {})
    if not isinstance(cur, dict):
        cur = {}
    cfg = await get_runtime_config(runtime.storage)

    next_token = str(body.get("botToken") or "").strip() or cfg["botToken"]
    next_chat = str(body.get("chatId") or "").strip() or cfg["chatId"]

    if next_token and runtime.http is not None:
        try:
            r = await runtime.http.get(f"https://api.telegram.org/bot{next_token}/getMe", timeout=10.0)
            j = r.json()
            if not j.get("ok"):
                return JSONResponse({"ok": False, "error": j.get("description") or "Invalid Bot Token"}, status_code=400)
        except Exception as exc:
            return JSONResponse({"ok": False, "error": str(exc)[:140]}, status_code=400)

    cur["ingestSecret"] = cfg["ingestSecret"]
    cur["botToken"] = next_token
    cur["chatId"] = next_chat
    await runtime.storage.put_json("config", cur)
    return JSONResponse({"ok": True})


@app.post("/api/bot-test")
async def api_bot_test(request: Request) -> JSONResponse:
    assert runtime.http is not None
    cfg = await get_runtime_config(runtime.storage)
    if not cfg["botToken"] or not cfg["chatId"]:
        return JSONResponse({"ok": False, "error": "Bot Token and Chat ID are required first"}, status_code=400)

    pub = _get_public_url(str(request.base_url).rstrip("/"))
    markup = {"inline_keyboard": [[{"text": "🌐 Open NFT Alert Portal", "url": pub}]]} if pub.startswith("http") else None
    tg = await send_telegram_message(
        runtime.http,
        cfg["botToken"],
        cfg["chatId"],
        "✅ <b>Telegram App NFT Sniper (24/7 Cloud) Connected!</b>\n"
        "Star price alerts with direct <code>t.me/nft/...</code> links will arrive here immediately.\n\n"
        "Try <code>/stars 300</code> or <code>/floor</code>.",
        "",
        markup,
    )
    if not tg.get("ok"):
        return JSONResponse({"ok": False, "error": tg.get("description") or tg.get("error") or "Delivery failed"}, status_code=400)
    return JSONResponse({"ok": True})


@app.post("/api/tg/send-code")
async def api_tg_send_code(request: Request) -> JSONResponse:
    try:
        body = await request.json()
    except Exception:
        return JSONResponse({"ok": False, "error": "Invalid JSON"}, status_code=400)

    api_id_raw = str(body.get("apiId") or "").strip()
    api_hash = str(body.get("apiHash") or "").strip()
    phone = str(body.get("phone") or "").strip()

    if not is_valid_creds(api_id_raw, api_hash):
        return JSONResponse({"ok": False, "error": "Invalid API_ID or 32-char API_HASH from my.telegram.org"}, status_code=400)
    if not phone.startswith("+") or len(phone) < 7:
        return JSONResponse({"ok": False, "error": "Include country code, e.g. +8801XXXXXXXXX"}, status_code=400)

    # Clean old stale login attempts (>10 min)
    now = time.time()
    for k in [k for k, v in PENDING_LOGINS.items() if (now - float(v.get("at") or 0)) > 600.0]:
        old = PENDING_LOGINS.pop(k, None)
        if old and old.get("client"):
            try:
                await old["client"].disconnect()
            except Exception:
                pass

    client = TelegramClient(StringSession(), int(api_id_raw), api_hash)
    try:
        await client.connect()
        sent = await client.send_code_request(phone)
        tok = secrets.token_urlsafe(16)
        PENDING_LOGINS[tok] = {
            "client": client,
            "api_id": api_id_raw,
            "api_hash": api_hash,
            "phone": phone,
            "phone_code_hash": sent.phone_code_hash,
            "at": now,
        }
        return JSONResponse({"ok": True, "loginToken": tok})
    except Exception as exc:
        try:
            await client.disconnect()
        except Exception:
            pass
        return JSONResponse({"ok": False, "error": str(exc)[:180]}, status_code=400)


@app.post("/api/tg/verify-code")
async def api_tg_verify_code(request: Request) -> JSONResponse:
    try:
        body = await request.json()
    except Exception:
        return JSONResponse({"ok": False, "error": "Invalid JSON"}, status_code=400)

    tok = str(body.get("loginToken") or "").strip()
    code = str(body.get("code") or "").strip()
    password = str(body.get("password") or "")
    entry = PENDING_LOGINS.get(tok)
    if not entry:
        return JSONResponse({"ok": False, "error": "Login session expired — request a new OTP."}, status_code=400)

    client: TelegramClient = entry["client"]
    try:
        try:
            await client.sign_in(
                phone=entry["phone"],
                code=code,
                phone_code_hash=entry["phone_code_hash"],
            )
        except SessionPasswordNeededError:
            if not password:
                return JSONResponse({"ok": False, "error": "2FA Password required — enter your Telegram 2FA password."}, status_code=400)
            await client.sign_in(password=password)

        me = await client.get_me()
        if getattr(me, "bot", False):
            return JSONResponse({"ok": False, "error": "Bot accounts cannot scan Star Resale marketplace."}, status_code=400)

        session_str = client.session.save()
        cur = await runtime.storage.get_json("config", {})
        if not isinstance(cur, dict):
            cur = {}
        cur["apiId"] = entry["api_id"]
        cur["apiHash"] = entry["api_hash"]
        cur["stringSession"] = session_str
        cur["tgUser"] = getattr(me, "username", None) or getattr(me, "first_name", "User")
        await runtime.storage.put_json("config", cur)

        PENDING_LOGINS.pop(tok, None)
        await client.disconnect()
        return JSONResponse({"ok": True, "stringSession": session_str, "tgUser": cur["tgUser"]})
    except Exception as exc:
        return JSONResponse({"ok": False, "error": str(exc)[:180]}, status_code=400)


@app.get("/api/scanner-config")
async def api_scanner_config(x_ingest_key: str = Header(default="")) -> JSONResponse:
    cfg = await get_runtime_config(runtime.storage)
    if not x_ingest_key or x_ingest_key != cfg["ingestSecret"]:
        return JSONResponse({"error": "Unauthorized"}, status_code=401)
    assert runtime.http is not None
    cols, rules = await asyncio.gather(
        fetch_telegram_gift_catalog(runtime.storage, runtime.http),
        runtime.storage.get_json("rules", []),
    )
    return JSONResponse({"collections": cols, "rules": rules or []})


@app.post("/api/ingest-stars")
async def api_ingest_stars(request: Request, x_ingest_key: str = Header(default="")) -> JSONResponse:
    cfg = await get_runtime_config(runtime.storage)
    if not x_ingest_key or x_ingest_key != cfg["ingestSecret"]:
        return JSONResponse({"error": "Unauthorized"}, status_code=401)
    try:
        body = await request.json()
    except Exception:
        return JSONResponse({"error": "Invalid payload"}, status_code=400)

    raw_items = body.get("items") if isinstance(body, dict) else []
    if not isinstance(raw_items, list):
        raw_items = []
    normalized = normalize_items(raw_items)
    assert runtime.http is not None
    matched = await evaluate_and_notify(normalized, runtime.storage, runtime.http)
    existing = await runtime.storage.get_json("live_catalog", [])
    if not isinstance(existing, list):
        existing = []
    merged = merge_live_catalog(normalized, existing)
    runtime.storage.put_json_bg("live_catalog", merged, min_interval_sec=8.0)
    runtime.storage.put_json_bg(
        "lastScan",
        {
            "at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "ts": time.time(),
            "count": len(normalized),
        },
        min_interval_sec=8.0,
    )
    return JSONResponse({"ok": True, "received": len(normalized), "matched": matched})


if __name__ == "__main__":
    port = int(os.getenv("PORT", "8000"))
    uvicorn.run(app, host="0.0.0.0", port=port, log_level="info")
