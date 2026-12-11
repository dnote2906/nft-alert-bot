"""HTML Portal UI for the 24/7 Telegram NFT & Star Gift Sniper."""

PORTAL_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Telegram App NFT & Star Gift Sniper (24/7 Cloud)</title>
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link href="https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&family=JetBrains+Mono:wght@500;700&display=swap" rel="stylesheet">
  <style>
    :root {
      --bg: #070b14;
      --surface: rgba(15, 23, 42, 0.88);
      --border: rgba(255, 255, 255, 0.09);
      --primary: #3b82f6;
      --primary-hover: #2563eb;
      --accent: #10b981;
      --gold: #f59e0b;
      --danger: #ef4444;
      --text: #f8fafc;
      --muted: #94a3b8;
    }
    * { box-sizing: border-box; margin: 0; padding: 0; font-family: 'Plus Jakarta Sans', -apple-system, BlinkMacSystemFont, sans-serif; }
    body {
      background: radial-gradient(circle at top right, #1e1b4b 0%, #091020 45%, #050810 100%);
      color: var(--text);
      min-height: 100vh;
      padding: 18px 14px 28px;
      display: flex;
      flex-direction: column;
      align-items: center;
    }
    .container { width: 100%; max-width: 960px; flex: 1; }
    .card {
      background: var(--surface);
      backdrop-filter: blur(14px);
      border: 1px solid var(--border);
      border-radius: 20px;
      padding: 18px;
      box-shadow: 0 14px 36px rgba(0, 0, 0, 0.45);
    }
    header.card { margin-bottom: 16px; }
    .header-top { display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 12px; margin-bottom: 14px; }
    .brand { display: flex; align-items: center; gap: 12px; }
    .brand-logo {
      width: 42px; height: 42px; border-radius: 13px;
      background: linear-gradient(135deg, #fbbf24, #f59e0b);
      display: grid; place-items: center; font-size: 21px;
      box-shadow: 0 4px 16px rgba(245, 158, 11, 0.35);
    }
    .brand h1 { font-size: 19px; font-weight: 800; color: #fff; }
    .brand p { font-size: 12.5px; color: var(--muted); }
    .stats-strip { display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: 10px; margin-bottom: 14px; }
    .stat-box { background: rgba(0, 0, 0, 0.28); border: 1px solid rgba(255, 255, 255, 0.06); border-radius: 14px; padding: 11px 14px; }
    .stat-label { font-size: 11.5px; color: var(--muted); margin-bottom: 3px; }
    .stat-val { font-family: 'JetBrains Mono', monospace; font-size: 15px; font-weight: 700; color: #fff; }
    .stat-val.gold { color: #fbbf24; }
    .stat-val.green { color: #34d399; }
    .status-row { display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 10px; }
    .status-pill {
      display: inline-flex; align-items: center; gap: 8px; padding: 6px 12px;
      border-radius: 999px; font-size: 12.5px; font-weight: 600;
      background: rgba(16, 185, 129, 0.14); color: #34d399; border: 1px solid rgba(16, 185, 129, 0.28);
    }
    .status-pill.warn { background: rgba(245, 158, 11, 0.14); color: #fbbf24; border-color: rgba(245, 158, 11, 0.28); }
    .status-pill.error { background: rgba(239, 68, 68, 0.14); color: #f87171; border-color: rgba(239, 68, 68, 0.28); }
    .dot { width: 8px; height: 8px; border-radius: 50%; background: currentColor; }
    .tabs-bar { display: flex; gap: 8px; flex-wrap: wrap; margin-bottom: 16px; }
    .tab-btn {
      background: rgba(15, 23, 42, 0.72); border: 1px solid var(--border); color: var(--muted);
      padding: 10px 15px; border-radius: 12px; font-size: 13.5px; font-weight: 700; cursor: pointer;
      display: inline-flex; align-items: center; gap: 7px; transition: 0.18s;
    }
    .tab-btn:hover { color: #fff; border-color: rgba(255, 255, 255, 0.22); }
    .tab-btn.active { background: var(--primary); color: #fff; border-color: transparent; box-shadow: 0 4px 16px rgba(59, 130, 246, 0.35); }
    .tab-badge { background: rgba(0, 0, 0, 0.3); padding: 2px 7px; border-radius: 999px; font-size: 11px; }
    .star-bar {
      background: rgba(245, 158, 11, 0.08); border: 1px solid rgba(245, 158, 11, 0.25);
      border-radius: 16px; padding: 14px; margin-bottom: 16px;
    }
    .star-bar-top { display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 10px; margin-bottom: 10px; }
    .chip-btn {
      background: rgba(2, 6, 23, 0.65); border: 1px solid rgba(255, 255, 255, 0.12); color: #e2e8f0;
      padding: 6px 12px; border-radius: 999px; font-size: 12.5px; font-weight: 700; cursor: pointer;
    }
    .chip-btn.active, .chip-btn:hover { background: rgba(245, 158, 11, 0.22); border-color: #fbbf24; color: #fde68a; }
    .toolbar { display: flex; gap: 10px; flex-wrap: wrap; margin-bottom: 16px; align-items: center; }
    input[type="text"], input[type="number"], input[type="password"], select {
      background: rgba(2, 6, 23, 0.72); border: 1px solid rgba(255, 255, 255, 0.14); color: var(--text);
      padding: 10px 12px; border-radius: 12px; font-size: 13.5px; outline: none;
    }
    input:focus, select:focus { border-color: var(--primary); box-shadow: 0 0 0 3px rgba(59, 130, 246, 0.18); }
    button { border: none; border-radius: 11px; padding: 9px 14px; font-size: 13px; font-weight: 700; cursor: pointer; transition: 0.18s; }
    .btn-primary { background: var(--primary); color: #fff; }
    .btn-primary:hover { background: var(--primary-hover); }
    .btn-gold { background: linear-gradient(135deg, #f59e0b, #d97706); color: #0b0f19; }
    .btn-outline { background: rgba(255, 255, 255, 0.06); color: var(--text); border: 1px solid var(--border); }
    .btn-outline:hover { background: rgba(255, 255, 255, 0.12); }
    .btn-danger { background: rgba(239, 68, 68, 0.16); color: #fca5a5; border: 1px solid rgba(239, 68, 68, 0.3); }
    .market-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(220px, 1fr)); gap: 14px; }
    .gift-card {
      background: rgba(15, 23, 42, 0.92); border: 1px solid var(--border); border-radius: 18px;
      padding: 13px; display: flex; flex-direction: column; gap: 9px;
    }
    .gift-thumb-wrap {
      position: relative; background: radial-gradient(circle at center, rgba(245, 158, 11, 0.16), rgba(2, 6, 23, 0.85));
      border-radius: 14px; height: 146px; display: grid; place-items: center; overflow: hidden;
    }
    .gift-thumb { max-width: 118px; max-height: 118px; object-fit: contain; }
    .gift-num-pill {
      position: absolute; top: 8px; right: 8px; background: rgba(0, 0, 0, 0.68);
      padding: 3px 8px; border-radius: 999px; font-size: 11px; font-family: 'JetBrains Mono', monospace; color: #e2e8f0;
    }
    .gift-title { font-size: 15px; font-weight: 800; color: #fff; }
    .gift-attrs { font-size: 11.5px; color: var(--muted); min-height: 16px; }
    .star-price-pill {
      display: inline-flex; align-items: center; gap: 5px;
      background: rgba(245, 158, 11, 0.16); border: 1px solid rgba(245, 158, 11, 0.32);
      color: #fde68a; font-family: 'JetBrains Mono', monospace; font-weight: 800; font-size: 15px;
      padding: 6px 10px; border-radius: 10px; width: fit-content;
    }
    .gift-actions { display: flex; gap: 7px; margin-top: auto; }
    .gift-actions a { flex: 1; text-decoration: none; }
    .section-title { font-size: 15.5px; font-weight: 800; margin-bottom: 12px; display: flex; align-items: center; gap: 8px; }
    .form-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr)); gap: 12px; align-items: end; }
    .field-col { display: flex; flex-direction: column; gap: 6px; }
    label { font-size: 12px; font-weight: 600; color: var(--muted); }
    .list-stack { display: flex; flex-direction: column; gap: 10px; }
    .row-card {
      background: rgba(2, 6, 23, 0.55); border: 1px solid rgba(255, 255, 255, 0.08);
      border-radius: 14px; padding: 12px 14px; display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 10px;
    }
    .alert-card {
      background: linear-gradient(135deg, rgba(16, 185, 129, 0.12), rgba(245, 158, 11, 0.12));
      border: 1px solid rgba(16, 185, 129, 0.32); border-radius: 15px; padding: 12px 14px;
      display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 12px;
    }
    .alert-left { display: flex; align-items: center; gap: 12px; }
    .alert-img { width: 46px; height: 46px; border-radius: 10px; object-fit: contain; background: rgba(0,0,0,0.4); }
    .info-banner {
      background: rgba(59, 130, 246, 0.1); border: 1px solid rgba(59, 130, 246, 0.25);
      border-radius: 14px; padding: 13px 15px; font-size: 13px; color: #dbeafe; line-height: 1.55; margin-bottom: 14px;
    }
    .ok-banner {
      background: rgba(16, 185, 129, 0.11); border: 1px solid rgba(16, 185, 129, 0.28);
      border-radius: 14px; padding: 13px 15px; font-size: 13px; color: #d1fae5; line-height: 1.55; margin-bottom: 14px;
    }
    .code-block {
      background: #020617; border: 1px solid rgba(255, 255, 255, 0.1); border-radius: 12px; padding: 12px;
      font-family: 'JetBrains Mono', monospace; font-size: 12px; color: #93c5fd;
      white-space: pre-wrap; word-break: break-all; margin-top: 8px; max-height: 280px; overflow-y: auto;
    }
    .empty-state {
      text-align: center; padding: 34px 16px; color: var(--muted); font-size: 13.5px;
      border: 1px dashed rgba(255, 255, 255, 0.12); border-radius: 16px;
    }
    .hidden { display: none !important; }
    .toast {
      position: fixed; bottom: 22px; right: 22px; background: #0f172a; border: 1px solid rgba(16, 185, 129, 0.45);
      color: #fff; padding: 12px 16px; border-radius: 12px; font-size: 13px; font-weight: 600; display: none; z-index: 99;
    }
    .site-footer { margin-top: 22px; text-align: center; }
    .tg-link {
      display: inline-flex; align-items: center; gap: 7px; color: #94a3b8; text-decoration: none;
      font-size: 13px; font-weight: 600; padding: 8px 14px; border-radius: 999px;
      background: rgba(15, 23, 42, 0.72); border: 1px solid rgba(255, 255, 255, 0.08);
    }
    .tg-icon { width: 15px; height: 15px; fill: #38bdf8; }
  </style>
</head>
<body>
<div class="container">
  <header class="card">
    <div class="header-top">
      <div class="brand">
        <div class="brand-logo">⭐</div>
        <div>
          <h1>Telegram App NFT Sniper (24/7 Cloud)</h1>
          <p>Continuous Stars-Only NFT Tracker &amp; Instant Telegram Bot Alerts</p>
        </div>
      </div>
      <div style="display:flex; gap:8px; align-items:center; flex-wrap:wrap;">
        <label style="display:flex; align-items:center; gap:5px; cursor:pointer; font-size:12.5px;">
          <input type="checkbox" id="soundAlertCheck" checked> Sound
        </label>
        <button class="btn-outline" id="refreshBtn" onclick="refreshAll(true)">🔄 Refresh</button>
      </div>
    </div>

    <div class="stats-strip">
      <div class="stat-box">
        <div class="stat-label">Preferred Max Stars</div>
        <div class="stat-val gold" id="statStarLimit">300 ★</div>
      </div>
      <div class="stat-box">
        <div class="stat-label">Telegram Collections</div>
        <div class="stat-val" id="statCollections">0</div>
      </div>
      <div class="stat-box">
        <div class="stat-label">Scanned Live NFTs</div>
        <div class="stat-val" id="statItems">0</div>
      </div>
      <div class="stat-box">
        <div class="stat-label">Telegram Bot</div>
        <div class="stat-val" id="statBot">Not Connected</div>
      </div>
    </div>

    <div class="status-row">
      <div class="status-pill warn" id="statusPill">
        <span class="dot"></span>
        <span id="statusText">Checking 24/7 scanner...</span>
      </div>
      <div style="font-size:12px; color:var(--muted);" id="lastCheckText">Waiting for feed...</div>
    </div>
  </header>

  <div class="tabs-bar">
    <button class="tab-btn active" id="tabBtnMarket" onclick="switchTab('market')">
      ⭐ App Marketplace <span class="tab-badge" id="marketCountBadge">0</span>
    </button>
    <button class="tab-btn" id="tabBtnAlerts" onclick="switchTab('alerts')">
      🎯 Star Rules &amp; Alerts <span class="tab-badge" id="alertsCountBadge">0</span>
    </button>
    <button class="tab-btn" id="tabBtnBot" onclick="switchTab('bot')">
      🤖 Telegram Bot
    </button>
    <button class="tab-btn" id="tabBtnScanner" onclick="switchTab('scanner')">
      🔑 Connect Telegram &amp; 24/7 Setup
    </button>
  </div>

  <section id="panelMarket">
    <div class="star-bar">
      <div class="star-bar-top">
        <div>
          <div style="font-size:14px; font-weight:800; color:#fff;">⭐ Set Your Preferred Max Stars</div>
          <div style="font-size:12px; color:var(--muted);">Filter visible Telegram App NFTs and sync your notification limit</div>
        </div>
        <div style="display:flex; gap:8px; align-items:center; flex-wrap:wrap;">
          <input type="number" id="customStarInput" value="300" min="1" step="1" style="width:120px;" oninput="onStarLimitInput()">
          <button class="btn-gold" onclick="applyStarLimitAsRule()">🔔 Alert at ≤ <span id="applyStarBtnVal">300</span> ★</button>
        </div>
      </div>
      <div style="display:flex; gap:7px; flex-wrap:wrap; align-items:center;">
        <button class="chip-btn" onclick="setQuickStars(150)">≤ 150 ★</button>
        <button class="chip-btn active" onclick="setQuickStars(300)">≤ 300 ★</button>
        <button class="chip-btn" onclick="setQuickStars(500)">≤ 500 ★</button>
        <button class="chip-btn" onclick="setQuickStars(1000)">≤ 1,000 ★</button>
        <button class="chip-btn" onclick="setQuickStars(2500)">≤ 2,500 ★</button>
        <button class="chip-btn" onclick="setQuickStars(0)">Show All</button>
      </div>
    </div>

    <div class="toolbar">
      <select id="collectionSelect" onchange="renderMarket()" style="flex:1; min-width:210px;">
        <option value="all">🌐 All Telegram App Gifts</option>
      </select>
      <input type="text" id="marketSearchInput" placeholder="Search gift, model, or #id..." style="min-width:200px; flex:1;" oninput="renderMarket()">
    </div>

    <div class="market-grid" id="marketGrid">
      <div class="empty-state" style="grid-column:1/-1;">Loading Telegram App marketplace...</div>
    </div>
  </section>

  <section id="panelAlerts" class="hidden">
    <div class="card" style="margin-bottom:16px;">
      <div class="section-title">➕ Add Preferred Star Price Rule</div>
      <div class="form-grid">
        <div class="field-col">
          <label for="ruleCollectionSelect">Telegram Gift Collection</label>
          <select id="ruleCollectionSelect"><option value="all">🌐 Any Telegram Gift</option></select>
        </div>
        <div class="field-col">
          <label for="ruleMaxStars">Notify When Price ≤ (Stars ★)</label>
          <input type="number" id="ruleMaxStars" value="300" min="1" step="1">
        </div>
        <div><button class="btn-gold" style="width:100%;" onclick="addRule()">🔔 Save Star Rule</button></div>
      </div>
    </div>

    <div class="card" style="margin-bottom:16px;">
      <div class="section-title">📋 Active Star Watchlist Rules</div>
      <div class="list-stack" id="rulesList"><div class="empty-state">No rules yet.</div></div>
    </div>

    <div class="card">
      <div class="section-title">🚨 Matched Telegram App NFT Alerts</div>
      <div class="list-stack" id="alertsList"><div class="empty-state">No alerts triggered yet.</div></div>
    </div>
  </section>

  <section id="panelBot" class="hidden">
    <div class="card" style="margin-bottom:16px;">
      <div class="section-title">🤖 Connect Your Notification Telegram Bot</div>
      <div class="info-banner">
        1. Message <b>@BotFather</b> → <code>/newbot</code> → copy Bot Token.<br>
        2. Send <code>/start</code> to your new bot (or message <b>@userinfobot</b> for Chat ID).<br>
        3. Save below — the bot polls 24/7 automatically and sends instant NFT buy alerts!
      </div>
      <div class="form-grid" style="margin-bottom:12px;">
        <div class="field-col">
          <label for="botTokenInput">Telegram Bot Token <span id="botTokenStatus" style="color:#34d399;"></span></label>
          <input type="password" id="botTokenInput" placeholder="1234567890:AAH...">
        </div>
        <div class="field-col">
          <label for="chatIdInput">Your Telegram Chat ID</label>
          <input type="text" id="chatIdInput" placeholder="e.g. 6123456789">
        </div>
      </div>
      <div style="display:flex; gap:10px; flex-wrap:wrap;">
        <button class="btn-primary" onclick="saveBotConfig()">💾 Save Bot Settings</button>
        <button class="btn-outline" onclick="sendTestAlert()">📨 Send Test Telegram Alert</button>
      </div>
    </div>

    <div class="card">
      <div class="section-title">💬 Bot Commands Inside Telegram</div>
      <div class="list-stack">
        <div class="row-card"><span><code>/stars 300</code></span><span style="color:var(--muted); font-size:13px;">Set global alert limit to ≤ 300 Stars</span></div>
        <div class="row-card"><span><code>/watch plushpepe 2500</code></span><span style="color:var(--muted); font-size:13px;">Watch a specific gift ≤ 2500 Stars</span></div>
        <div class="row-card"><span><code>/floor</code></span><span style="color:var(--muted); font-size:13px;">Show cheapest live in-app Telegram NFTs</span></div>
        <div class="row-card"><span><code>/rules</code> &amp; <code>/remove 1</code></span><span style="color:var(--muted); font-size:13px;">Manage your Star price rules</span></div>
      </div>
    </div>
  </section>

  <section id="panelScanner" class="hidden">
    <div class="card" style="margin-bottom:16px;">
      <div class="section-title">🔑 Connect Telegram User Session Directly (24/7 Cloud Scanner)</div>
      <div id="tgSessionBanner" class="info-banner">
        Log in once with your Telegram user account (get <code>API_ID</code> &amp; <code>API_HASH</code> from <a href="https://my.telegram.org" target="_blank" rel="noopener noreferrer" style="color:#93c5fd;">my.telegram.org</a>). Once connected, the scanner runs 24/7 on this server automatically!
      </div>

      <div id="tgStepPhone">
        <div class="form-grid" style="margin-bottom:12px;">
          <div class="field-col">
            <label for="tgApiIdInput">API ID (my.telegram.org)</label>
            <input type="text" id="tgApiIdInput" placeholder="e.g. 24567890">
          </div>
          <div class="field-col">
            <label for="tgApiHashInput">API Hash (32 hex chars)</label>
            <input type="password" id="tgApiHashInput" placeholder="32-char api_hash">
          </div>
          <div class="field-col">
            <label for="tgPhoneInput">Phone Number (with country code)</label>
            <input type="text" id="tgPhoneInput" placeholder="+8801XXXXXXXXX">
          </div>
        </div>
        <button class="btn-primary" id="tgSendCodeBtn" onclick="sendTgCode()">📲 Send Login OTP</button>
      </div>

      <div id="tgStepCode" class="hidden" style="margin-top:12px;">
        <div class="form-grid" style="margin-bottom:12px;">
          <div class="field-col">
            <label for="tgOtpInput">Telegram OTP Code</label>
            <input type="text" id="tgOtpInput" placeholder="e.g. 12345">
          </div>
          <div class="field-col">
            <label for="tgPasswordInput">2FA Password (if enabled)</label>
            <input type="password" id="tgPasswordInput" placeholder="Leave blank if none">
          </div>
        </div>
        <div style="display:flex; gap:10px; flex-wrap:wrap;">
          <button class="btn-gold" id="tgVerifyBtn" onclick="verifyTgCode()">✅ Verify &amp; Start 24/7 Scanner</button>
          <button class="btn-outline" onclick="resetTgLogin()">↩ Back</button>
        </div>
      </div>

      <div id="tgSessionResultBox" class="hidden" style="margin-top:14px;">
        <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px;">
          <span style="font-size:12.5px; font-weight:700; color:#34d399;">🔐 Generated TG_STRING_SESSION (save in Render Env Vars so restarts never log out):</span>
          <button class="btn-outline" onclick="copyText(document.getElementById('tgSessionOutput').textContent, this)">📋 Copy Session</button>
        </div>
        <pre class="code-block" id="tgSessionOutput"></pre>
      </div>
    </div>

    <div class="card">
      <div class="section-title">☁️ Keep Render Free Running 24/7 (Uptime Ping URL)</div>
      <div class="ok-banner">
        Add this <b>/health</b> URL in <a href="https://uptimerobot.com" target="_blank" rel="noopener noreferrer" style="color:#6ee7b7;">UptimeRobot</a> or <a href="https://cron-job.org" target="_blank" rel="noopener noreferrer" style="color:#6ee7b7;">cron-job.org</a> with a <b>5-minute interval</b> so Render Free never goes to sleep, and connect PostgreSQL (<code>DATABASE_URL</code>) or set <code>TG_STRING_SESSION</code> in Render Environment Variables!
      </div>
      <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px;">
        <code id="healthUrlCode" style="color:#93c5fd; font-family:'JetBrains Mono', monospace; font-size:13px;">Loading...</code>
        <button class="btn-outline" onclick="copyText(document.getElementById('healthUrlCode').textContent, this)">📋 Copy Health URL</button>
      </div>
    </div>
  </section>
</div>

<footer class="site-footer">
  <a class="tg-link" href="https://t.me/Owner_Of_DN" target="_blank" rel="noopener noreferrer">
    <svg class="tg-icon" viewBox="0 0 24 24" aria-hidden="true">
      <path d="M9.78 18.65l.28-4.23 7.68-6.92c.34-.31-.07-.46-.52-.19L7.74 13.3 3.64 12c-.88-.25-.89-.86.2-1.3l15.97-6.16c.73-.33 1.43.18 1.15 1.3l-2.72 12.81c-.19.91-.74 1.13-1.5.71L12.6 16.3l-1.99 1.93c-.23.23-.42.42-.83.42z"/>
    </svg>
    <span>@Owner_Of_DN</span>
  </a>
</footer>

<div class="toast" id="toastBox">Done!</div>

<script>
  var state = {
    collections: [],
    items: [],
    rules: [],
    alerts: [],
    maxStarsFilter: 300,
    lastScannerAt: null,
    knownAlertIds: null,
    autoRefreshTimer: null,
    tgLoginToken: null
  };

  function escapeHtml(str) {
    if (str === null || str === undefined) return '';
    return String(str).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  }

  function showToast(msg) {
    var el = document.getElementById('toastBox');
    el.textContent = msg;
    el.style.display = 'block';
    clearTimeout(window.__toastTimer);
    window.__toastTimer = setTimeout(function() { el.style.display = 'none'; }, 2800);
  }

  function copyText(text, btn) {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).catch(function() {});
    }
    if (btn) {
      var prev = btn.textContent;
      btn.textContent = '✓ Copied!';
      setTimeout(function() { btn.textContent = prev; }, 1400);
    }
    showToast('Copied to clipboard');
  }

  function playAlertBeep() {
    if (!document.getElementById('soundAlertCheck').checked) return;
    try {
      var AudioCtx = window.AudioContext || window.webkitAudioContext;
      var ctx = new AudioCtx();
      var osc = ctx.createOscillator();
      var gain = ctx.createGain();
      osc.type = 'triangle';
      osc.frequency.setValueAtTime(784, ctx.currentTime);
      osc.frequency.exponentialRampToValueAtTime(1318, ctx.currentTime + 0.16);
      gain.gain.setValueAtTime(0.09, ctx.currentTime);
      gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 0.3);
      osc.connect(gain); gain.connect(ctx.destination);
      osc.start(); osc.stop(ctx.currentTime + 0.32);
    } catch (e) {}
  }

  function switchTab(tab) {
    ['market', 'alerts', 'bot', 'scanner'].forEach(function(t) {
      var cap = t.charAt(0).toUpperCase() + t.slice(1);
      document.getElementById('panel' + cap).classList.toggle('hidden', t !== tab);
      document.getElementById('tabBtn' + cap).classList.toggle('active', t === tab);
    });
  }

  function setQuickStars(val) {
    state.maxStarsFilter = val;
    document.getElementById('customStarInput').value = val || '';
    document.getElementById('applyStarBtnVal').textContent = val || 300;
    document.querySelectorAll('.chip-btn').forEach(function(b) {
      var txt = b.textContent;
      var isAll = val === 0 && txt.indexOf('All') !== -1;
      var isMatch = val > 0 && txt.replace(/,/g, '').indexOf(String(val)) !== -1;
      b.classList.toggle('active', isAll || isMatch);
    });
    renderMarket();
  }

  function onStarLimitInput() {
    var v = parseInt(document.getElementById('customStarInput').value, 10);
    state.maxStarsFilter = (!isNaN(v) && v > 0) ? v : 0;
    document.getElementById('applyStarBtnVal').textContent = state.maxStarsFilter || 300;
    document.querySelectorAll('.chip-btn').forEach(function(b) { b.classList.remove('active'); });
    renderMarket();
  }

  async function applyStarLimitAsRule() {
    var val = parseInt(document.getElementById('customStarInput').value, 10) || 300;
    var sel = document.getElementById('collectionSelect');
    var slug = sel.value || 'all';
    var label = sel.options[sel.selectedIndex] ? sel.options[sel.selectedIndex].text.replace(/^🌐\\s*/, '').replace(/\\s*\\(\\d+ Collections\\)/, '') : slug;
    var res = await fetch('/api/rules', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ action: 'add', slug: slug, label: label, maxPrice: val, currency: 'stars' })
    });
    if (res.ok) { showToast('🔔 Alert set: ' + label + ' ≤ ' + val + ' ★'); await fetchState(); }
  }

  function populateCollections() {
    if (!state.collections.length) return;
    var marketSel = document.getElementById('collectionSelect');
    var ruleSel = document.getElementById('ruleCollectionSelect');
    var curMarket = marketSel.value || 'all';
    var curRule = ruleSel.value || 'all';
    marketSel.innerHTML = '<option value="all">🌐 All Telegram App Gifts (' + state.collections.length + ' Collections)</option>' +
      state.collections.map(function(c) { return '<option value="' + escapeHtml(c.slug) + '">' + escapeHtml(c.name) + '</option>'; }).join('');
    marketSel.value = curMarket;
    ruleSel.innerHTML = '<option value="all">🌐 Any Telegram Gift</option>' +
      state.collections.map(function(c) { return '<option value="' + escapeHtml(c.slug) + '">' + escapeHtml(c.name) + '</option>'; }).join('');
    ruleSel.value = curRule;
  }

  function quickWatch(slug, name) {
    switchTab('alerts');
    document.getElementById('ruleCollectionSelect').value = slug || 'all';
    document.getElementById('ruleMaxStars').focus();
    showToast('Prefilled rule for ' + (name || slug));
  }

  function renderMarket() {
    var grid = document.getElementById('marketGrid');
    var col = document.getElementById('collectionSelect').value || 'all';
    var q = (document.getElementById('marketSearchInput').value || '').trim().toLowerCase();
    var maxStars = state.maxStarsFilter || 0;
    var list = state.items.filter(function(item) {
      if (col !== 'all' && item.slug !== col) return false;
      if (maxStars > 0 && Number(item.priceStars) > maxStars) return false;
      if (q) {
        var hay = (item.name + ' ' + item.number + ' ' + item.slug + ' ' + (item.model || '') + ' ' + (item.backdrop || '')).toLowerCase();
        if (hay.indexOf(q) === -1) return false;
      }
      return true;
    });
    document.getElementById('marketCountBadge').textContent = list.length;
    document.getElementById('statItems').textContent = state.items.length;
    if (!state.items.length) {
      grid.innerHTML = '<div class="empty-state" style="grid-column:1/-1;"><div style="font-size:30px; margin-bottom:8px;">⭐</div><div style="font-weight:800; color:#fff; font-size:15px; margin-bottom:6px;">Waiting for 24/7 Telegram Scanner Feed</div><div>Connect your Telegram account in the <b>🔑 Connect Telegram &amp; 24/7 Setup</b> tab to start continuous scanning.</div><div style="margin-top:12px;"><button class="btn-primary" onclick="switchTab(\\'scanner\\')">🔑 Connect Telegram Now</button></div></div>';
      return;
    }
    if (!list.length) {
      grid.innerHTML = '<div class="empty-state" style="grid-column:1/-1;">No scanned NFTs at ≤ <b>' + escapeHtml(maxStars) + ' ★</b> right now. Click <b>Show All</b> to view higher-priced items.</div>';
      return;
    }
    grid.innerHTML = list.map(function(item) {
      var attrs = [item.model, item.backdrop].filter(Boolean).join(' • ');
      return '<div class="gift-card"><div class="gift-thumb-wrap"><img class="gift-thumb" loading="lazy" src="' + escapeHtml(item.imageUrl) + '" alt="' + escapeHtml(item.name) + '" onerror="this.style.display=\\'none\\'"><span class="gift-num-pill">#' + escapeHtml(item.number) + '</span></div><div class="gift-title">' + escapeHtml(item.name) + '</div><div class="gift-attrs">' + escapeHtml(attrs || 'Telegram Collectible') + '</div><div class="star-price-pill">⭐ ' + escapeHtml(item.priceStars) + ' ★</div><div class="gift-actions"><a href="' + escapeHtml(item.link) + '" target="_blank" rel="noopener noreferrer"><button class="btn-primary" style="width:100%;" type="button">⚡ Open in Telegram</button></a><button class="btn-outline" type="button" title="Set Star Alert" onclick="quickWatch(\\'' + escapeHtml(item.slug) + '\\', \\'' + escapeHtml(item.name) + '\\')">🔔</button></div></div>';
    }).join('');
  }

  function renderRulesAndAlerts() {
    var active = state.rules.filter(function(r) { return r.enabled; });
    document.getElementById('alertsCountBadge').textContent = state.alerts.length;
    if (active.length) {
      var minLimit = Math.min.apply(null, active.map(function(r) { return Number(r.maxPrice) || 999999; }));
      document.getElementById('statStarLimit').textContent = minLimit + ' ★ (' + active.length + ' rule' + (active.length > 1 ? 's' : '') + ')';
    } else {
      document.getElementById('statStarLimit').textContent = (state.maxStarsFilter || 300) + ' ★ (Preview)';
    }
    var rBox = document.getElementById('rulesList');
    rBox.innerHTML = !state.rules.length ? '<div class="empty-state">No Star alert rules saved yet.</div>' : state.rules.map(function(r) {
      return '<div class="row-card"><div><div style="font-weight:700; font-size:14px;">' + escapeHtml(r.label || r.slug) + '</div><div style="font-size:12.5px; color:var(--muted);">Alert when price ≤ <b style="color:#fbbf24;">' + escapeHtml(r.maxPrice) + ' ★ Stars</b></div></div><div style="display:flex; gap:8px; align-items:center;"><button class="btn-outline" onclick="toggleRule(\\'' + escapeHtml(r.id) + '\\')">' + (r.enabled ? '✅ Active' : '⏸ Paused') + '</button><button class="btn-danger" onclick="deleteRule(\\'' + escapeHtml(r.id) + '\\')">🗑️</button></div></div>';
    }).join('');
    var aBox = document.getElementById('alertsList');
    aBox.innerHTML = !state.alerts.length ? '<div class="empty-state">No price matches triggered yet.</div>' : state.alerts.map(function(a) {
      return '<div class="alert-card"><div class="alert-left">' + (a.imageUrl ? '<img class="alert-img" src="' + escapeHtml(a.imageUrl) + '" alt="">' : '') + '<div><div style="font-weight:800; font-size:14.5px;">' + escapeHtml(a.name) + ' #' + escapeHtml(a.number) + '</div><div style="font-size:13px; color:#fcd34d;">⭐ <b>' + escapeHtml(a.priceStars) + ' Stars</b></div><div style="font-size:11.5px; color:var(--muted);">Rule: ' + escapeHtml(a.ruleLabel) + ' • ' + new Date(a.matchedAt).toLocaleString() + '</div></div></div><a href="' + escapeHtml(a.link) + '" target="_blank" rel="noopener noreferrer" style="text-decoration:none;"><button class="btn-gold" type="button">⚡ Buy in Telegram</button></a></div>';
    }).join('');
  }

  async function fetchState() {
    var res = await fetch('/api/state?t=' + Date.now());
    if (!res.ok) throw new Error('state err');
    var data = await res.json();
    state.rules = data.rules || [];
    state.alerts = data.alerts || [];
    state.lastScannerAt = data.lastScannerAt || null;

    var curAlertIds = new Set(state.alerts.map(function(a) { return a.id; }));
    if (state.knownAlertIds !== null && Array.from(curAlertIds).some(function(id) { return !state.knownAlertIds.has(id); })) {
      playAlertBeep();
      showToast('⭐ New Telegram App NFT match!');
    }
    state.knownAlertIds = curAlertIds;

    document.getElementById('statBot').textContent = data.botConfigured ? ('Connected (' + (data.chatId || 'OK') + ')') : 'Not Connected';
    document.getElementById('statBot').className = 'stat-val ' + (data.botConfigured ? 'green' : '');
    if (data.botTokenMasked) document.getElementById('botTokenStatus').textContent = '(Saved: ' + data.botTokenMasked + ')';
    if (data.chatId && !document.getElementById('chatIdInput').value) document.getElementById('chatIdInput').value = data.chatId;
    document.getElementById('healthUrlCode').textContent = window.location.origin + '/health';

    var sc = data.scanner || {};
    var pill = document.getElementById('statusPill');
    var stTxt = document.getElementById('statusText');
    var tgBanner = document.getElementById('tgSessionBanner');
    if (sc.connected) {
      pill.className = 'status-pill';
      stTxt.textContent = '24/7 Cloud Scanner Live (' + (sc.tg_user || 'Connected') + ')';
      tgBanner.className = 'ok-banner';
      tgBanner.innerHTML = '✅ <b>Telegram Connected (' + escapeHtml(sc.tg_user || 'User') + ')</b> — 24/7 Cloud Scanner is running automatically! (Storage: <b>' + escapeHtml(data.storageBackend || 'sqlite') + '</b>)';
    } else if (sc.last_error) {
      pill.className = 'status-pill error';
      stTxt.textContent = 'Scanner Error';
      tgBanner.className = 'info-banner';
      tgBanner.innerHTML = '⚠️ <b>Status:</b> ' + escapeHtml(sc.last_error);
    } else {
      pill.className = 'status-pill warn';
      stTxt.textContent = 'Connect Telegram to Start 24/7 Scan';
    }
    renderRulesAndAlerts();
  }

  async function fetchMarket() {
    var res = await fetch('/api/market?t=' + Date.now());
    if (!res.ok) throw new Error('market err');
    var data = await res.json();
    state.collections = data.collections || [];
    state.items = data.items || [];
    document.getElementById('statCollections').textContent = state.collections.length;
    populateCollections();
    renderMarket();
  }

  async function refreshAll(isManual) {
    var btn = document.getElementById('refreshBtn');
    if (isManual) btn.textContent = '⏳ Loading...';
    try {
      await Promise.all([fetchState(), fetchMarket()]);
      document.getElementById('lastCheckText').textContent = 'Updated: ' + new Date().toLocaleTimeString();
    } catch (e) {
      document.getElementById('statusPill').className = 'status-pill error';
      document.getElementById('statusText').textContent = 'Connection Error';
    } finally {
      if (isManual) btn.textContent = '🔄 Refresh';
    }
  }

  async function addRule() {
    var sel = document.getElementById('ruleCollectionSelect');
    var slug = sel.value || 'all';
    var label = sel.options[sel.selectedIndex] ? sel.options[sel.selectedIndex].text.replace(/^🌐\\s*/, '') : slug;
    var maxStars = parseInt(document.getElementById('ruleMaxStars').value, 10);
    if (!maxStars || maxStars <= 0) { showToast('Enter a valid Star price'); return; }
    var res = await fetch('/api/rules', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ action: 'add', slug: slug, label: label, maxPrice: maxStars, currency: 'stars' })
    });
    if (res.ok) { showToast('✅ Star rule saved!'); await fetchState(); }
  }

  async function toggleRule(id) {
    await fetch('/api/rules', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ action: 'toggle', id: id }) });
    await fetchState();
  }

  async function deleteRule(id) {
    await fetch('/api/rules', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ action: 'delete', id: id }) });
    showToast('Rule deleted'); await fetchState();
  }

  async function saveBotConfig() {
    var botToken = (document.getElementById('botTokenInput').value || '').trim();
    var chatId = (document.getElementById('chatIdInput').value || '').trim();
    var res = await fetch('/api/bot-config', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ botToken: botToken, chatId: chatId })
    });
    var data = await res.json();
    if (res.ok && data.ok) {
      document.getElementById('botTokenInput').value = '';
      showToast('🤖 Bot connected & 24/7 polling active!');
      await fetchState();
    } else { showToast(data.error || 'Could not save bot config'); }
  }

  async function sendTestAlert() {
    var res = await fetch('/api/bot-test', { method: 'POST' });
    var data = await res.json();
    showToast((res.ok && data.ok) ? '📨 Test alert sent!' : (data.error || 'Check Bot Token & Chat ID'));
  }

  async function sendTgCode() {
    var apiId = document.getElementById('tgApiIdInput').value.trim();
    var apiHash = document.getElementById('tgApiHashInput').value.trim();
    var phone = document.getElementById('tgPhoneInput').value.trim();
    var btn = document.getElementById('tgSendCodeBtn');
    btn.disabled = true; btn.textContent = '⏳ Sending OTP...';
    try {
      var res = await fetch('/api/tg/send-code', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ apiId: apiId, apiHash: apiHash, phone: phone })
      });
      var data = await res.json();
      if (res.ok && data.ok) {
        state.tgLoginToken = data.loginToken;
        document.getElementById('tgStepPhone').classList.add('hidden');
        document.getElementById('tgStepCode').classList.remove('hidden');
        showToast('📲 OTP sent to your Telegram!');
      } else {
        showToast('❌ ' + (data.error || 'Failed to send OTP'));
      }
    } finally {
      btn.disabled = false; btn.textContent = '📲 Send Login OTP';
    }
  }

  async function verifyTgCode() {
    var code = document.getElementById('tgOtpInput').value.trim();
    var password = document.getElementById('tgPasswordInput').value;
    var btn = document.getElementById('tgVerifyBtn');
    btn.disabled = true; btn.textContent = '⏳ Verifying...';
    try {
      var res = await fetch('/api/tg/verify-code', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ loginToken: state.tgLoginToken, code: code, password: password })
      });
      var data = await res.json();
      if (res.ok && data.ok) {
        document.getElementById('tgStepCode').classList.add('hidden');
        document.getElementById('tgStepPhone').classList.remove('hidden');
        document.getElementById('tgSessionResultBox').classList.remove('hidden');
        document.getElementById('tgSessionOutput').textContent = data.stringSession || '';
        showToast('✅ Connected! 24/7 Scanner Started!');
        await fetchState();
      } else {
        showToast('❌ ' + (data.error || 'Verification failed'));
      }
    } finally {
      btn.disabled = false; btn.textContent = '✅ Verify & Start 24/7 Scanner';
    }
  }

  function resetTgLogin() {
    state.tgLoginToken = null;
    document.getElementById('tgStepCode').classList.add('hidden');
    document.getElementById('tgStepPhone').classList.remove('hidden');
  }

  refreshAll(false);
  state.autoRefreshTimer = setInterval(function() { refreshAll(false); }, 8000);
</script>
</body>
</html>
"""
