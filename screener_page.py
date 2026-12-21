"""Static, phone-friendly HTML for the daily US momentum screen.

The page embeds the latest snapshot and filters it in the browser, so
publishing stays a plain file with no model calls and no extra hosting.
"""

from __future__ import annotations

import json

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
    .pills { display: flex; flex-wrap: wrap; gap: 6px; }
    .pills button {
      min-height: 40px;
      border-radius: 999px;
      border: 1px solid var(--line);
      background: var(--card);
      padding: 8px 12px;
    }
    .pills button[aria-pressed="true"] {
      background: var(--accent);
      border-color: var(--accent);
      color: var(--accent-ink);
      font-weight: 700;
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
      method.textContent = bits.join(" ");
      renderMarket();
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
    return TEMPLATE.replace("__TITLE__", title).replace("__DATA__", data)
