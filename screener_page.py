"""Static, phone-friendly HTML for the daily US momentum screen.

The page embeds the latest snapshot and filters it in the browser, so
publishing stays a plain file with no model calls and no extra hosting.
"""

from __future__ import annotations

import html
import json

from screener_history import default_readout

TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8"/>
  <meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover"/>
  <meta name="apple-mobile-web-app-capable" content="yes"/>
  <meta name="mobile-web-app-capable" content="yes"/>
  <meta name="apple-mobile-web-app-status-bar-style" content="default"/>
  <meta name="apple-mobile-web-app-title" content="US Screen"/>
  <meta name="theme-color" content="#12382c"/>
  <title>__TITLE__</title>
  <link rel="icon" href="favicon.svg" type="image/svg+xml"/>
  <link rel="apple-touch-icon" href="icon-180.png"/>
  <link rel="manifest" href="manifest.webmanifest"/>
  <style>
    :root {
      --bg: #f3f6f4;
      --card: #ffffff;
      --ink: #14211c;
      --muted: #5c6b64;
      --line: #e1e7e3;
      --accent: #0f6e56;
      --accent-ink: #ffffff;
      --good: #0c6b52;
      --bad: #a33b32;
      --warn: #8a5a10;
      --soft: #e7f3ee;
      --new: #1d4e89;
      --shadow: 0 1px 2px rgba(20, 33, 28, 0.04);
    }
    @media (prefers-color-scheme: dark) {
      :root {
        --bg: #101614;
        --card: #1a2420;
        --ink: #e7f0eb;
        --muted: #a3b5ac;
        --line: #2c3b35;
        --accent: #3dbe8b;
        --accent-ink: #06281c;
        --good: #3dbe8b;
        --bad: #ff8d84;
        --warn: #f0c36a;
        --soft: #163028;
        --new: #8eb6ef;
        --shadow: none;
      }
    }
    * { box-sizing: border-box; }
    html { -webkit-text-size-adjust: 100%; }
    body {
      margin: 0;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif;
      background: var(--bg);
      color: var(--ink);
      line-height: 1.35;
    }
    a { color: inherit; }
    button, input, select { font: inherit; color: inherit; }
    .page {
      max-width: 1100px;
      margin: 0 auto;
      padding: calc(16px + env(safe-area-inset-top)) 16px calc(28px + env(safe-area-inset-bottom));
    }
    header.top {
      display: flex;
      justify-content: space-between;
      align-items: flex-end;
      gap: 12px;
      margin-bottom: 14px;
    }
    .kicker {
      margin: 0;
      font-size: 0.72rem;
      letter-spacing: 0.08em;
      text-transform: uppercase;
      font-weight: 700;
      color: var(--accent);
    }
    h1 { margin: 2px 0 0; font-size: 1.55rem; letter-spacing: -0.02em; }
    .when { margin: 4px 0 0; color: var(--muted); font-size: 0.88rem; }
    a.home {
      display: inline-flex;
      align-items: center;
      min-height: 40px;
      padding: 8px 12px;
      border: 1px solid var(--line);
      border-radius: 999px;
      text-decoration: none;
      background: var(--card);
      font-weight: 650;
      font-size: 0.92rem;
    }
    .indexes {
      display: grid;
      grid-template-columns: repeat(3, minmax(0, 1fr));
      gap: 8px;
    }
    .index {
      background: var(--card);
      border: 1px solid var(--line);
      border-radius: 14px;
      padding: 10px 10px 9px;
      box-shadow: var(--shadow);
      min-width: 0;
    }
    .index .sym { font-size: 0.75rem; font-weight: 700; letter-spacing: 0.04em; color: var(--muted); }
    .index .px { font-size: 1.05rem; font-weight: 750; font-variant-numeric: tabular-nums; margin-top: 2px; }
    .tags { display: flex; flex-wrap: wrap; gap: 4px; margin-top: 6px; }
    .tag {
      font-size: 0.68rem;
      font-weight: 700;
      border-radius: 999px;
      padding: 2px 6px;
      background: var(--soft);
      color: var(--good);
    }
    .tag.off { background: rgba(163, 59, 50, 0.12); color: var(--bad); }
    .index .offhigh { margin-top: 6px; color: var(--muted); font-size: 0.68rem; line-height: 1.15; }
    .index .offhigh b { display: block; color: var(--ink); font-size: 0.78rem; font-variant-numeric: tabular-nums; }
    .breadth {
      margin: 8px 0 0;
      color: var(--muted);
      font-size: 0.84rem;
    }
    .controls {
      position: sticky;
      top: 0;
      z-index: 5;
      background: var(--bg);
      padding: 10px 0 8px;
      margin-top: 8px;
      border-bottom: 1px solid var(--line);
    }
    .search {
      width: 100%;
      min-height: 44px;
      border: 1px solid var(--line);
      background: var(--card);
      border-radius: 12px;
      padding: 10px 12px;
      font-size: 16px;
    }
    .search:focus { outline: 2px solid var(--soft); border-color: var(--accent); }
    .meta-row {
      display: flex;
      justify-content: space-between;
      gap: 8px;
      align-items: center;
      margin-top: 8px;
      color: var(--muted);
      font-size: 0.84rem;
    }
    .meta-row strong { color: var(--ink); }
    select.sort {
      min-height: 36px;
      border-radius: 10px;
      border: 1px solid var(--line);
      background: var(--card);
      padding: 6px 8px;
      font-size: 16px;
    }
    details.filters { margin-top: 8px; }
    details.filters summary {
      cursor: pointer;
      font-weight: 700;
      font-size: 0.92rem;
      min-height: 36px;
      display: flex;
      align-items: center;
    }
    .group { margin: 8px 0 4px; }
    .group p {
      margin: 0 0 6px;
      font-size: 0.68rem;
      letter-spacing: 0.06em;
      text-transform: uppercase;
      color: var(--muted);
      font-weight: 700;
    }
    .pills, .seg { display: flex; flex-wrap: wrap; gap: 6px; }
    .pills button, .seg button {
      min-height: 40px;
      border-radius: 999px;
      border: 1px solid var(--line);
      background: var(--card);
      padding: 8px 12px;
    }
    .pills button[aria-pressed="true"], .seg button[aria-pressed="true"] {
      background: var(--accent);
      border-color: var(--accent);
      color: var(--accent-ink);
      font-weight: 700;
    }
    .history {
      margin: 12px 0 4px;
      background: var(--card);
      border: 1px solid var(--line);
      border-radius: 16px;
      padding: 12px 12px 10px;
      box-shadow: var(--shadow);
    }
    .history[hidden] { display: none !important; }
    .history-now {
      margin: 2px 0 0;
      font-size: 1.05rem;
      font-weight: 750;
      letter-spacing: -0.02em;
      font-variant-numeric: tabular-nums;
    }
    .history-sub {
      margin: 3px 0 0;
      color: var(--muted);
      font-size: 0.84rem;
      font-variant-numeric: tabular-nums;
    }
    .history .seg { margin-top: 8px; }
    .history-chart {
      width: 100%;
      height: 212px;
      display: block;
      margin-top: 6px;
      touch-action: pan-y;
      user-select: none;
    }
    .legend {
      display: flex;
      flex-wrap: wrap;
      gap: 8px 14px;
      margin-top: 2px;
      color: var(--muted);
      font-size: 0.75rem;
      font-weight: 650;
    }
    .legend i {
      display: inline-block;
      width: 14px;
      height: 3px;
      border-radius: 999px;
      margin-right: 5px;
      vertical-align: middle;
    }
    .history-note {
      margin: 8px 0 0;
      color: var(--muted);
      font-size: 0.75rem;
      line-height: 1.4;
    }
    .dropped {
      margin: 12px 0;
      background: var(--card);
      border: 1px solid var(--line);
      border-radius: 14px;
      padding: 10px 12px;
    }
    .dropped summary { cursor: pointer; font-weight: 700; }
    .chips { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 8px; }
    .chip {
      border-radius: 999px;
      background: var(--bg);
      border: 1px solid var(--line);
      padding: 4px 8px;
      font-size: 0.82rem;
    }
    .chip b { font-weight: 750; }
    .cards { display: none; }
    .card {
      background: var(--card);
      border: 1px solid var(--line);
      border-radius: 16px;
      padding: 12px 12px 10px;
      margin: 0 0 8px;
      box-shadow: var(--shadow);
    }
    .card-top, .stat, .sub { display: flex; justify-content: space-between; gap: 8px; align-items: baseline; }
    .ticker { font-size: 1.15rem; font-weight: 800; letter-spacing: -0.02em; }
    .rs { font-weight: 800; font-variant-numeric: tabular-nums; }
    .name { color: var(--muted); font-size: 0.86rem; margin: 2px 0 8px; }
    .stat { font-variant-numeric: tabular-nums; font-weight: 650; }
    .sub { color: var(--muted); font-size: 0.8rem; margin-top: 6px; font-variant-numeric: tabular-nums; }
    .pill {
      display: inline-block;
      font-size: 0.68rem;
      font-weight: 800;
      letter-spacing: 0.04em;
      text-transform: uppercase;
      border-radius: 999px;
      padding: 2px 6px;
      margin-left: 6px;
      vertical-align: 2px;
    }
    .pill.new { color: var(--new); background: rgba(29, 78, 137, 0.12); }
    .up { color: var(--good); }
    .down { color: var(--bad); }
    .mid { color: var(--warn); }
    .table-wrap {
      overflow-x: auto;
      background: var(--card);
      border: 1px solid var(--line);
      border-radius: 16px;
    }
    table { width: 100%; border-collapse: collapse; font-size: 0.92rem; }
    th, td { padding: 10px 10px; text-align: right; white-space: nowrap; border-bottom: 1px solid var(--line); }
    th {
      font-size: 0.72rem;
      letter-spacing: 0.04em;
      text-transform: uppercase;
      color: var(--muted);
      cursor: pointer;
      position: sticky;
      top: 0;
      background: var(--card);
    }
    th.left, td.left { text-align: left; }
    td.sym { font-weight: 800; }
    td.sym small { display: block; font-weight: 500; color: var(--muted); }
    tr:last-child td { border-bottom: 0; }
    .empty {
      padding: 28px 12px;
      text-align: center;
      color: var(--muted);
    }
    .notes { margin-top: 18px; color: var(--muted); font-size: 0.82rem; }
    .notes summary { cursor: pointer; font-weight: 700; color: var(--ink); }
    @media (max-width: 800px) {
      .cards { display: block; }
      .table-wrap { display: none; }
      select.sort { display: inline-block; }
    }
    @media (min-width: 801px) {
      select.sort { display: none; }
    }
  </style>
</head>
<body>
  <div class="page">
    <header class="top">
      <div>
        <p class="kicker">Daily US screen</p>
        <h1 id="title">US momentum</h1>
        <p class="when" id="when"></p>
      </div>
      <a class="home" href="index.html">Home</a>
    </header>
    <section class="history" id="history" __HISTORY_HIDDEN__>
      <p class="kicker">Passing each day</p>
      <p class="history-now" id="history-now">__HISTORY_NOW__</p>
      <p class="history-sub" id="history-sub">__HISTORY_SUB__</p>
      <div class="seg" data-history="rs" role="group" aria-label="Relative strength on the chart">
        <button type="button" data-value="80" aria-pressed="true">RS ≥ 80</button>
        <button type="button" data-value="70" aria-pressed="false">RS ≥ 70</button>
      </div>
      <div class="seg" data-history="dv" role="group" aria-label="Dollar volume on the chart">
        <button type="button" data-value="20" aria-pressed="true">$20M+</button>
        <button type="button" data-value="50" aria-pressed="false">$50M+</button>
        <button type="button" data-value="100" aria-pressed="false">$100M+</button>
      </div>
      <div class="seg" data-history="span" role="group" aria-label="How far back the chart goes">
        <button type="button" data-value="2y" aria-pressed="false">2Y</button>
        <button type="button" data-value="5y" aria-pressed="false">5Y</button>
        <button type="button" data-value="all" aria-pressed="true">All</button>
      </div>
      <svg id="history-chart" class="history-chart" role="img" aria-label="Daily count of stocks passing the screen"></svg>
      <div class="legend" id="history-legend"></div>
      <p class="history-note" id="history-note">__HISTORY_NOTE__</p>
    </section>
    <div id="market"></div>
    <div class="controls">
      <input class="search" id="q" type="search" placeholder="Search ticker or name" autocomplete="off" enterkeyhint="search" aria-label="Search ticker or name"/>
      <div class="meta-row">
        <div id="count"></div>
        <select class="sort" id="sort" aria-label="Sort"></select>
      </div>
    </div>
    <details class="filters" id="filters" open>
        <summary id="filter-summary">Filters</summary>
        <div class="group">
          <p>Relative strength</p>
          <div class="pills" data-key="rs">
            <button type="button" data-value="80" aria-pressed="true">RS ≥ 80</button>
            <button type="button" data-value="70" aria-pressed="false">RS ≥ 70</button>
          </div>
        </div>
        <div class="group">
          <p>20-day dollar volume</p>
          <div class="pills" data-key="dv">
            <button type="button" data-value="20000000" aria-pressed="true">$20M+</button>
            <button type="button" data-value="50000000" aria-pressed="false">$50M+</button>
            <button type="button" data-value="100000000" aria-pressed="false">$100M+</button>
          </div>
        </div>
        <div class="group">
          <p>21 EMA</p>
          <div class="pills" data-key="ema">
            <button type="button" data-value="" aria-pressed="true">All</button>
            <button type="button" data-value="above" aria-pressed="false">Above</button>
            <button type="button" data-value="pullback" aria-pressed="false">Pulling back</button>
            <button type="button" data-value="below" aria-pressed="false">Below</button>
          </div>
        </div>
        <div class="group">
          <p>Luk tier</p>
          <div class="pills" data-key="luk">
            <button type="button" data-value="" aria-pressed="true">All</button>
            <button type="button" data-value="Leading" aria-pressed="false">Leading</button>
            <button type="button" data-value="Mediocre" aria-pressed="false">Mediocre</button>
            <button type="button" data-value="Lagging" aria-pressed="false">Lagging</button>
          </div>
        </div>
        <div class="group">
          <p>Changes</p>
          <div class="pills" data-key="new">
            <button type="button" data-value="new" aria-pressed="false">New only</button>
          </div>
        </div>
    </details>
    <div id="dropped"></div>
    <div class="cards" id="cards"></div>
    <div class="table-wrap" id="table"></div>
    <details class="notes">
      <summary>How this list is built</summary>
      <p id="method"></p>
    </details>
  </div>
  <script id="payload" type="application/json">__DATA__</script>
  <script>
    const payload = JSON.parse(document.getElementById("payload").textContent || "{}");
    const names = payload.names || [];
    const state = { rs: 80, dv: 20000000, ema: "", luk: "", onlyNew: false, q: "", sort: "rs", dir: "desc" };
    const SORTS = [
      ["rs", "Relative strength"],
      ["dv", "Dollar volume"],
      ["from_high", "Distance from high"],
      ["vs_ema21", "Distance from 21 EMA"],
      ["above_low", "Above 52-week low"],
      ["mcap", "Market cap"],
      ["price", "Price"],
      ["ticker", "Ticker"]
    ];

    function money(n) {
      if (n == null || !isFinite(n)) return "—";
      const a = Math.abs(n);
      if (a >= 1e12) return "$" + (n / 1e12).toFixed(2) + "T";
      if (a >= 1e9) return "$" + (n / 1e9).toFixed(1) + "B";
      if (a >= 1e6) return "$" + (n / 1e6).toFixed(1) + "M";
      return "$" + Math.round(n).toLocaleString("en-US");
    }
    function px(n) { return n == null ? "—" : "$" + Number(n).toFixed(2); }
    function pct(n) {
      if (n == null || !isFinite(n)) return "—";
      const sign = n > 0 ? "+" : "";
      return sign + Number(n).toFixed(1) + "%";
    }
    function emaClass(code) {
      if (code === "above") return "up";
      if (code === "below") return "down";
      return "mid";
    }
    function emaText(code) {
      if (code === "above") return "Above";
      if (code === "pullback") return "Pulling back";
      if (code === "below") return "Below";
      return "—";
    }
    function sessionLabel(iso) {
      if (!iso) return "";
      const [y, m, d] = iso.split("-").map(Number);
      const date = new Date(Date.UTC(y, m - 1, d));
      return date.toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" });
    }
    function stampLabel(iso) {
      if (!iso) return "";
      const match = String(iso).match(/^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})/);
      if (!match) return iso;
      const months = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"];
      let hour = Number(match[4]);
      const ampm = hour < 12 ? "am" : "pm";
      hour = hour % 12 || 12;
      return Number(match[3]) + " " + months[Number(match[2]) - 1] + " " + match[1] + ", " + hour + ":" + match[5] + ampm + " HKT";
    }

    function passes(row) {
      if ((row.rs || 0) < state.rs) return false;
      if ((row.dv || 0) < state.dv) return false;
      if (state.ema && row.ema21 !== state.ema) return false;
      if (state.luk && row.luk !== state.luk) return false;
      if (state.onlyNew && !(state.rs >= 80 ? row.new80 : row.new70)) return false;
      if (state.q) {
        const hay = (row.ticker + " " + row.name).toLowerCase();
        if (!hay.includes(state.q)) return false;
      }
      return true;
    }
    function compare(a, b) {
      const key = state.sort;
      let av = a[key];
      let bv = b[key];
      if (av == null) av = state.dir === "asc" ? Infinity : -Infinity;
      if (bv == null) bv = state.dir === "asc" ? Infinity : -Infinity;
      if (typeof av === "string") {
        const cmp = av.localeCompare(bv);
        return state.dir === "asc" ? cmp : -cmp;
      }
      if (av === bv) return (b.dv || 0) - (a.dv || 0);
      return state.dir === "asc" ? av - bv : bv - av;
    }
    function isNew(row) { return state.rs >= 80 ? row.new80 : row.new70; }

    function renderMarket() {
      const ctx = payload.market_context || {};
      const box = document.getElementById("market");
      box.replaceChildren();
      const grid = document.createElement("div");
      grid.className = "indexes";
      ["SPY", "QQQ", "IWM"].forEach(symbol => {
        const row = ctx[symbol];
        const card = document.createElement("article");
        card.className = "index";
        if (!row) {
          card.textContent = symbol + " unavailable";
          grid.appendChild(card);
          return;
        }
        const sym = document.createElement("div");
        sym.className = "sym";
        sym.textContent = symbol;
        const price = document.createElement("div");
        price.className = "px";
        price.textContent = px(row.price);
        const tags = document.createElement("div");
        tags.className = "tags";
        [["50", row.above_ma50], ["200", row.above_ma200]].forEach(([label, on]) => {
          const tag = document.createElement("span");
          tag.className = "tag" + (on ? "" : " off");
          tag.textContent = (on ? "Above " : "Below ") + label;
          tags.appendChild(tag);
        });
        const off = document.createElement("div");
        off.className = "offhigh";
        const offNum = document.createElement("b");
        offNum.textContent = pct(row.pct_from_high);
        off.append(offNum, "off high");
        card.append(sym, price, tags, off);
        grid.appendChild(card);
      });
      box.appendChild(grid);
      const breadth = ctx.breadth;
      if (breadth) {
        const line = document.createElement("p");
        line.className = "breadth";
        line.textContent = "Liquid names (" + breadth.pool.toLocaleString("en-US") + "): " +
          breadth.pct_above_ma50 + "% above the 50-day, " + breadth.pct_above_ma200 + "% above the 200-day.";
        box.appendChild(line);
      }
    }

    function renderDropped() {
      const host = document.getElementById("dropped");
      host.replaceChildren();
      const rows = (state.rs >= 80 ? payload.dropped80 : payload.dropped70) || [];
      if (!payload.previous_session) {
        const note = document.createElement("p");
        note.className = "breadth";
        note.textContent = names.length ? "First saved run. New and dropped names show up from the next weekday." : "";
        host.appendChild(note);
        return;
      }
      if (!rows.length) return;
      const details = document.createElement("details");
      details.className = "dropped";
      if (rows.length <= 8) details.open = true;
      const summary = document.createElement("summary");
      summary.textContent = "Dropped since " + sessionLabel(payload.previous_session) + " · " + rows.length;
      const chips = document.createElement("div");
      chips.className = "chips";
      rows.forEach(row => {
        const chip = document.createElement("span");
        chip.className = "chip";
        const b = document.createElement("b");
        b.textContent = row.ticker;
        chip.appendChild(b);
        chip.append(" RS " + (row.rs == null ? "—" : row.rs));
        chips.appendChild(chip);
      });
      details.append(summary, chips);
      host.appendChild(details);
    }

    function renderRows(rows) {
      const cards = document.getElementById("cards");
      const tableHost = document.getElementById("table");
      cards.replaceChildren();
      tableHost.replaceChildren();
      if (!names.length && !payload.session) {
        const empty = document.createElement("p");
        empty.className = "empty";
        empty.textContent = "The daily screen has not been run yet.";
        cards.appendChild(empty);
        tableHost.appendChild(empty.cloneNode(true));
        return;
      }
      if (!rows.length) {
        const empty = document.createElement("p");
        empty.className = "empty";
        empty.textContent = "No names match these filters.";
        cards.appendChild(empty);
        tableHost.appendChild(empty.cloneNode(true));
        return;
      }
      rows.forEach((row, i) => {
        const card = document.createElement("article");
        card.className = "card";
        const top = document.createElement("div");
        top.className = "card-top";
        const left = document.createElement("div");
        const ticker = document.createElement("span");
        ticker.className = "ticker";
        ticker.textContent = row.ticker;
        left.appendChild(ticker);
        if (isNew(row)) {
          const badge = document.createElement("span");
          badge.className = "pill new";
          badge.textContent = "New";
          left.appendChild(badge);
        }
        const rs = document.createElement("span");
        rs.className = "rs";
        rs.textContent = "RS " + (row.rs == null ? "—" : row.rs);
        top.append(left, rs);
        const name = document.createElement("div");
        name.className = "name";
        name.textContent = row.name || "";
        const stat = document.createElement("div");
        stat.className = "stat";
        const price = document.createElement("span");
        price.textContent = px(row.price);
        const ema = document.createElement("span");
        ema.className = emaClass(row.ema21);
        ema.textContent = pct(row.vs_ema21) + " · " + emaText(row.ema21);
        const luk = document.createElement("span");
        luk.textContent = row.luk || "—";
        stat.append(price, ema, luk);
        const sub = document.createElement("div");
        sub.className = "sub";
        [pct(row.from_high) + " from high", money(row.dv) + " vol", (row.mcap_unknown ? "Mkt cap n/a" : money(row.mcap))].forEach(text => {
          const span = document.createElement("span");
          span.textContent = text;
          sub.appendChild(span);
        });
        card.append(top, name, stat, sub);
        cards.appendChild(card);
      });

      const table = document.createElement("table");
      const thead = document.createElement("thead");
      const hr = document.createElement("tr");
      const columns = [
        ["#", ""],
        ["Ticker", "ticker"],
        ["Price", "price"],
        ["RS", "rs"],
        ["From high", "from_high"],
        ["Above low", "above_low"],
        ["$ volume", "dv"],
        ["Mkt cap", "mcap"],
        ["Luk", "luk"],
        ["21 EMA", "vs_ema21"]
      ];
      columns.forEach(([label, key], index) => {
        const th = document.createElement("th");
        if (index < 2) th.className = "left";
        let text = label;
        if (key && state.sort === key) text += state.dir === "asc" ? " ↑" : " ↓";
        th.textContent = text;
        if (key) {
          th.addEventListener("click", () => {
            if (state.sort === key) state.dir = state.dir === "asc" ? "desc" : "asc";
            else { state.sort = key; state.dir = key === "ticker" ? "asc" : "desc"; }
            syncSort();
            draw();
          });
        }
        hr.appendChild(th);
      });
      thead.appendChild(hr);
      const tbody = document.createElement("tbody");
      rows.forEach((row, i) => {
        const tr = document.createElement("tr");
        const cells = [
          String(i + 1),
          row.ticker,
          px(row.price),
          row.rs == null ? "—" : String(row.rs),
          pct(row.from_high),
          pct(row.above_low),
          money(row.dv),
          row.mcap_unknown ? "n/a" : money(row.mcap),
          row.luk || "—",
          pct(row.vs_ema21) + " " + emaText(row.ema21)
        ];
        cells.forEach((value, index) => {
          const td = document.createElement("td");
          if (index < 2) td.className = "left";
          if (index === 1) {
            td.className = "left sym";
            const strong = document.createElement("span");
            strong.textContent = row.ticker;
            td.appendChild(strong);
            if (isNew(row)) {
              const badge = document.createElement("span");
              badge.className = "pill new";
              badge.textContent = "New";
              td.appendChild(badge);
            }
            const small = document.createElement("small");
            small.textContent = row.name || "";
            td.appendChild(small);
          } else if (index === 9) {
            td.className = emaClass(row.ema21);
            td.textContent = value;
          } else {
            td.textContent = value;
          }
          tr.appendChild(td);
        });
        tbody.appendChild(tr);
      });
      table.append(thead, tbody);
      tableHost.appendChild(table);
    }

    function summaryText() {
      const ema = { "": "any 21 EMA", above: "above 21 EMA", pullback: "pulling back", below: "below 21 EMA" }[state.ema];
      const bits = ["RS ≥ " + state.rs, "$" + Math.round(state.dv / 1e6) + "M+", ema];
      if (state.luk) bits.push(state.luk);
      if (state.onlyNew) bits.push("new only");
      return bits.join(" · ");
    }

    function draw() {
      const rows = names.filter(passes).sort(compare);
      const count = document.getElementById("count");
      count.replaceChildren();
      const strong = document.createElement("strong");
      strong.textContent = String(rows.length);
      count.appendChild(strong);
      count.append(" shown");
      const fresh = rows.filter(isNew).length;
      if (payload.previous_session && fresh) count.append(" · " + fresh + " new");
      document.getElementById("filter-summary").textContent = "Filters · " + summaryText();
      renderDropped();
      renderRows(rows);
      const url = new URL(location.href);
      url.searchParams.set("rs", String(state.rs));
      url.searchParams.set("dv", String(state.dv));
      if (state.ema) url.searchParams.set("ema", state.ema); else url.searchParams.delete("ema");
      if (state.luk) url.searchParams.set("luk", state.luk); else url.searchParams.delete("luk");
      if (state.onlyNew) url.searchParams.set("new", "1"); else url.searchParams.delete("new");
      if (state.q) url.searchParams.set("q", state.q); else url.searchParams.delete("q");
      url.searchParams.set("sort", state.sort);
      url.searchParams.set("dir", state.dir);
      history.replaceState(null, "", url);
    }

    function syncPills() {
      document.querySelectorAll(".pills").forEach(group => {
        const key = group.dataset.key;
        group.querySelectorAll("button").forEach(button => {
          const value = button.dataset.value;
          let on = false;
          if (key === "rs") on = Number(value) === state.rs;
          else if (key === "dv") on = Number(value) === state.dv;
          else if (key === "new") on = state.onlyNew;
          else on = value === state[key];
          button.setAttribute("aria-pressed", on ? "true" : "false");
        });
      });
    }
    function syncSort() {
      const select = document.getElementById("sort");
      select.value = state.sort + ":" + state.dir;
    }

    const historyState = { rs: 80, dv: 20, span: "all" };
    let historyLayout = null;
    let historyPointer = null;

    function historyData() {
      const data = payload.count_history;
      if (!data || !data.dates || !data.dates.length) return null;
      return data;
    }
    function historySeriesKey() {
      if (historyState.dv === 20) return historyState.rs >= 80 ? "rs80" : "rs70";
      if (historyState.dv === 50) return historyState.rs >= 80 ? "dv50" : "rs70_dv50";
      return historyState.rs >= 80 ? "dv100" : "rs70_dv100";
    }
    function movingAverage(values, window) {
      const out = new Array(values.length).fill(null);
      let total = 0;
      for (let i = 0; i < values.length; i++) {
        total += values[i];
        if (i >= window) total -= values[i - window];
        if (i >= window - 1) out[i] = total / window;
      }
      return out;
    }
    function formatAverage(value) {
      if (value == null || !isFinite(value)) return null;
      const scaled = Math.round(value * 10);
      if (scaled % 10 === 0) return String(scaled / 10);
      return (scaled / 10).toFixed(1);
    }
    function formatCount(value) {
      if (value == null || !isFinite(value)) return "—";
      return Math.round(value).toLocaleString("en-US");
    }
    function historyReadout(index) {
      const data = historyData();
      const values = data[historySeriesKey()] || [];
      const windows = data.ma || [10, 21];
      const averages = windows.map(window => movingAverage(values, window));
      const i = index == null ? values.length - 1 : index;
      const parts = [];
      windows.forEach((window, n) => {
        const text = formatAverage(averages[n][i]);
        if (text != null) parts.push(window + "-day average " + text);
      });
      return {
        now: sessionLabel(data.dates[i]) + " · " + formatCount(values[i]) + " passing",
        sub: parts.join(" · ")
      };
    }
    function svgEl(name, attrs) {
      const node = document.createElementNS("http://www.w3.org/2000/svg", name);
      Object.keys(attrs).forEach(key => node.setAttribute(key, String(attrs[key])));
      return node;
    }
    function niceMax(peak) {
      if (!(peak > 0)) return 4;
      const padded = peak * 1.12;
      const rough = padded / 4;
      const pow = Math.pow(10, Math.floor(Math.log10(rough)));
      const steps = [1, 2, 2.5, 5, 10];
      for (let s = 0; s < steps.length; s++) {
        const size = steps[s] * pow;
        if (size * 4 >= padded) return size * 4;
      }
      return steps[steps.length - 1] * pow * 4;
    }
    function axisDate(iso, span) {
      const parts = iso.split("-");
      if (span === "all") return parts[0];
      const months = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"];
      return months[Number(parts[1]) - 1] + " " + parts[0];
    }
    function drawHistory() {
      const data = historyData();
      const svg = document.getElementById("history-chart");
      if (!data || !svg) return;
      const readoutIndex = historyPointer;
      const readout = historyReadout(readoutIndex);
      document.getElementById("history-now").textContent = readout.now;
      document.getElementById("history-sub").textContent = readout.sub;
      svg.setAttribute("aria-label", readout.now + ". " + readout.sub);
      const rect = svg.getBoundingClientRect();
      const width = Math.max(280, Math.round(rect.width || 0));
      const height = 212;
      if (rect.width < 40) {
        if (!svg.dataset.redraw) {
          svg.dataset.redraw = "1";
          requestAnimationFrame(drawHistory);
        }
        return;
      }
      svg.dataset.redraw = "";
      const key = historySeriesKey();
      const values = data[key] || [];
      const dates = data.dates;
      const windows = data.ma || [10, 21];
      const averages = windows.map(window => movingAverage(values, window));
      const last = dates[dates.length - 1];
      let start = 0;
      if (historyState.span !== "all") {
        const years = historyState.span === "2y" ? 2 : 5;
        const [y, m, d] = last.split("-").map(Number);
        const from = new Date(Date.UTC(y - years, m - 1, d)).toISOString().slice(0, 10);
        while (start < dates.length && dates[start] < from) start += 1;
      }
      const end = dates.length - 1;
      if (start > end) start = end;
      const left = 44;
      const right = 8;
      const top = 12;
      const bottom = 22;
      const plotW = Math.max(10, width - left - right);
      const plotH = height - top - bottom;
      let peak = 0;
      for (let i = start; i <= end; i++) {
        peak = Math.max(peak, values[i] || 0);
        windows.forEach((window, n) => {
          if (averages[n][i] != null) peak = Math.max(peak, averages[n][i]);
        });
      }
      const yMax = niceMax(peak);
      function xAt(i) {
        if (end === start) return left + plotW / 2;
        return left + (i - start) / (end - start) * plotW;
      }
      function yAt(value) {
        return top + (1 - value / yMax) * plotH;
      }
      historyLayout = { start, end, left, plotW, width, xAt };
      svg.setAttribute("viewBox", "0 0 " + width + " " + height);
      svg.replaceChildren();
      const rootStyle = getComputedStyle(document.documentElement);
      function paint(name, fallback) {
        return rootStyle.getPropertyValue(name).trim() || fallback;
      }
      const muted = paint("--muted", "#5c6b64");
      const line = paint("--line", "#e1e7e3");
      const accent = paint("--accent", "#0f6e56");
      const maColor = [paint("--new", "#1d4e89"), paint("--warn", "#8a5a10")];
      const ink = paint("--ink", "#14211c");
      for (let tick = 0; tick <= 4; tick++) {
        const value = yMax * tick / 4;
        const y = yAt(value);
        svg.appendChild(svgEl("line", { x1: left, x2: left + plotW, y1: y, y2: y, stroke: line, "stroke-width": 1 }));
        const label = svgEl("text", { x: left - 6, y: y + 3, "text-anchor": "end", fill: muted, "font-size": 10 });
        label.textContent = formatCount(value);
        svg.appendChild(label);
      }
      [start, Math.round((start + end) / 2), end].forEach((i, n) => {
        if (n === 1 && end - start < 4) return;
        const label = svgEl("text", {
          x: n === 0 ? left : n === 2 ? left + plotW : xAt(i),
          y: height - 4,
          "text-anchor": n === 0 ? "start" : n === 2 ? "end" : "middle",
          fill: muted,
          "font-size": 10
        });
        label.textContent = axisDate(dates[i], historyState.span);
        svg.appendChild(label);
      });
      const grouped = new Map();
      for (let i = start; i <= end; i++) {
        const x = Math.round(xAt(i));
        let bucket = grouped.get(x);
        if (!bucket) grouped.set(x, { x, min: values[i], max: values[i], last: i });
        else {
          bucket.min = Math.min(bucket.min, values[i]);
          bucket.max = Math.max(bucket.max, values[i]);
          bucket.last = i;
        }
      }
      const cols = [...grouped.values()].sort((a, b) => a.x - b.x);
      if (cols.length) {
        const band = cols.map(col => col.x + "," + yAt(col.max)).concat(cols.slice().reverse().map(col => col.x + "," + yAt(col.min)));
        svg.appendChild(svgEl("polygon", { points: band.join(" "), fill: accent, opacity: "0.14" }));
        svg.appendChild(svgEl("polyline", {
          points: cols.map(col => col.x + "," + yAt(values[col.last])).join(" "),
          fill: "none", stroke: accent, "stroke-width": 1.7, "stroke-linejoin": "round", "stroke-linecap": "round"
        }));
      }
      windows.forEach((window, n) => {
        const points = [];
        cols.forEach(col => {
          const value = averages[n][col.last];
          if (value == null) return;
          points.push(col.x + "," + yAt(value));
        });
        if (!points.length) return;
        const attrs = {
          points: points.join(" "),
          fill: "none",
          stroke: maColor[n] || maColor[1],
          "stroke-width": n === 0 ? 1.5 : 1.7,
          "stroke-linejoin": "round",
          "stroke-linecap": "round"
        };
        if (n === 1) attrs["stroke-dasharray"] = "4 3";
        svg.appendChild(svgEl("polyline", attrs));
      });
      if (historyPointer != null && historyPointer >= start && historyPointer <= end) {
        const x = xAt(historyPointer);
        svg.appendChild(svgEl("line", { x1: x, x2: x, y1: top, y2: top + plotH, stroke: ink, "stroke-width": 1, opacity: "0.45" }));
        const value = values[historyPointer];
        if (value != null) {
          svg.appendChild(svgEl("circle", { cx: x, cy: yAt(value), r: 3.5, fill: accent }));
        }
      }
      const legend = document.getElementById("history-legend");
      if (!legend.childElementCount) {
        [[ "Count", accent ], [ windows[0] + "-day", maColor[0] ], [ windows[1] + "-day", maColor[1] ]].forEach(([text, color]) => {
          const span = document.createElement("span");
          const swatch = document.createElement("i");
          swatch.style.background = color;
          span.appendChild(swatch);
          span.append(" " + text);
          legend.appendChild(span);
        });
      }
    }
    function historyIndex(event) {
      if (!historyLayout) return null;
      const svg = document.getElementById("history-chart");
      const rect = svg.getBoundingClientRect();
      if (!rect.width) return historyLayout.end;
      const x = (event.clientX - rect.left) * (historyLayout.width / rect.width);
      let best = historyLayout.start;
      let bestDist = Infinity;
      for (let i = historyLayout.start; i <= historyLayout.end; i++) {
        const dist = Math.abs(historyLayout.xAt(i) - x);
        if (dist < bestDist) {
          bestDist = dist;
          best = i;
        }
      }
      return best;
    }
    function setupHistory() {
      const data = historyData();
      const section = document.getElementById("history");
      if (!data) return;
      section.hidden = false;
      const note = document.getElementById("history-note");
      if (data.note) note.textContent = data.note;
      document.querySelectorAll(".seg button").forEach(button => {
        button.addEventListener("click", () => {
          const kind = button.parentElement.dataset.history;
          if (kind === "rs") historyState.rs = Number(button.dataset.value);
          else if (kind === "dv") historyState.dv = Number(button.dataset.value);
          else historyState.span = button.dataset.value;
          historyPointer = null;
          document.querySelectorAll(".seg").forEach(group => {
            const groupKind = group.dataset.history;
            group.querySelectorAll("button").forEach(item => {
              let on = false;
              if (groupKind === "rs") on = Number(item.dataset.value) === historyState.rs;
              else if (groupKind === "dv") on = Number(item.dataset.value) === historyState.dv;
              else on = item.dataset.value === historyState.span;
              item.setAttribute("aria-pressed", on ? "true" : "false");
            });
          });
          const legend = document.getElementById("history-legend");
          legend.replaceChildren();
          drawHistory();
        });
      });
      const svg = document.getElementById("history-chart");
      function pointAt(event) {
        historyPointer = historyIndex(event);
        drawHistory();
      }
      svg.addEventListener("pointermove", pointAt);
      svg.addEventListener("pointerdown", pointAt);
      svg.addEventListener("pointerleave", () => { historyPointer = null; drawHistory(); });
      svg.addEventListener("pointerup", () => { historyPointer = null; drawHistory(); });
      window.addEventListener("resize", () => drawHistory());
      drawHistory();
    }

    function boot() {
      const params = new URLSearchParams(location.search);
      if (params.get("rs") === "70") state.rs = 70;
      const dv = Number(params.get("dv"));
      if ([20000000, 50000000, 100000000].includes(dv)) state.dv = dv;
      if (["above", "pullback", "below"].includes(params.get("ema"))) state.ema = params.get("ema");
      if (["Leading", "Mediocre", "Lagging"].includes(params.get("luk"))) state.luk = params.get("luk");
      state.onlyNew = params.get("new") === "1";
      state.q = params.get("q") || "";
      const sort = params.get("sort");
      if (SORTS.some(([key]) => key === sort)) state.sort = sort;
      if (params.get("dir") === "asc" || params.get("dir") === "desc") state.dir = params.get("dir");

      const title = document.getElementById("title");
      title.textContent = payload.session ? "US momentum" : "US momentum";
      const when = document.getElementById("when");
      if (payload.session) {
        when.textContent = "US session " + sessionLabel(payload.session) +
          (payload.generated_at_hkt ? " · Updated " + stampLabel(payload.generated_at_hkt) : "");
      } else {
        when.textContent = "Waiting for the first weekday run.";
      }
      document.title = payload.session ? "US screen " + payload.session : "US screen";

      const select = document.getElementById("sort");
      SORTS.forEach(([key, label]) => {
        [["desc", "high to low"], ["asc", "low to high"]].forEach(([dir, word]) => {
          const option = document.createElement("option");
          option.value = key + ":" + dir;
          option.textContent = key === "ticker"
            ? (dir === "asc" ? "Ticker, A to Z" : "Ticker, Z to A")
            : label + ", " + word;
          select.appendChild(option);
        });
      });
      select.addEventListener("change", () => {
        const [key, dir] = select.value.split(":");
        state.sort = key;
        state.dir = dir;
        draw();
      });
      document.getElementById("q").value = state.q;
      document.getElementById("q").addEventListener("input", (event) => {
        state.q = event.target.value.trim().toLowerCase();
        draw();
      });
      document.querySelectorAll(".pills button").forEach(button => {
        button.addEventListener("click", () => {
          const key = button.parentElement.dataset.key;
          if (key === "new") state.onlyNew = !state.onlyNew;
          else if (key === "rs") state.rs = Number(button.dataset.value);
          else if (key === "dv") state.dv = Number(button.dataset.value);
          else state[key] = button.dataset.value;
          syncPills();
          draw();
        });
      });
      const counts = payload.counts || {};
      const method = document.getElementById("method");
      const bits = [];
      if (counts.universe_common) {
        bits.push(counts.universe_common.toLocaleString("en-US") + " common stocks and ADRs, " +
          (counts.after_liquidity || 0).toLocaleString("en-US") + " passed the liquidity floor, " +
          (counts.after_trend_template || 0).toLocaleString("en-US") + " passed the trend template, " +
          (counts.after_rs80_final || 0).toLocaleString("en-US") + " have RS ≥ 80.");
      }
      bits.push("US common stocks and ADRs only. Price at least $5, market cap at least $1bn, 20-day average dollar volume at least $20M. Full Minervini trend template, including a 200-day average that is rising over about a month. Relative strength is a 1–99 rank of the 3/6/9/12-month return, weighted 40/20/20/20. Names pulling back to the 21-day EMA stay on the list. Luk tier is Leading, Mediocre, or Lagging and is not a filter by default.");
      if (payload.count_history && payload.count_history.note) bits.push(payload.count_history.note);
      method.textContent = bits.join(" ");
      renderMarket();
      setupHistory();
      syncPills();
      syncSort();
      draw();
    }
    boot();
  </script>
</body>
</html>
"""


def render_screener(payload: dict | None) -> str:
    data = json.dumps(payload or {}, ensure_ascii=False, separators=(",", ":"))
    data = data.replace("<", "\\u003c")
    session = (payload or {}).get("session")
    title = f"US screen {session}" if session else "US screen"
    history = (payload or {}).get("count_history") or {}
    if history.get("dates"):
        now, sub = default_readout(history)
        hidden = ""
        note = history.get("note") or ""
    else:
        now, sub, hidden, note = "", "", "hidden", ""
    return (
        TEMPLATE.replace("__TITLE__", title)
        .replace("__HISTORY_HIDDEN__", hidden)
        .replace("__HISTORY_NOW__", html.escape(now))
        .replace("__HISTORY_SUB__", html.escape(sub))
        .replace("__HISTORY_NOTE__", html.escape(note))
        .replace("__DATA__", data)
    )
