#!/usr/bin/env python3
"""Daily US momentum screen for the phone dashboard.

Universe: Nasdaq Trader symbol directory, common stocks and ADRs only.
Market cap: Yahoo Finance screener (listed US exchanges, at least $1bn).
Prices: Yahoo Finance chart API, split-adjusted daily bars.

The screen itself is deterministic and does not call a model. It writes a
lightweight snapshot under data/screener/ so the next weekday run can mark
names that are new or have dropped off, and so build_site.py can publish
site/screener.html.

Outputs:
  data/screener/latest.json          page payload and the prior-run snapshot
  data/screener/shortlist.csv        default shortlist (RS >= 80, $20M+)
  data/screener/history/<session>.json
  data/screener/count_history.json   daily pass counts (one new live session appended)
  data/screener/cache/               prices and the full symbol dump (not committed)
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import http.cookiejar
import io
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data" / "screener"
CACHE = DATA / "cache"
HISTORY = DATA / "history"
LATEST_PATH = DATA / "latest.json"
SHORTLIST_PATH = DATA / "shortlist.csv"

UA = "Mozilla/5.0"
NY = ZoneInfo("America/New_York")
HKT = ZoneInfo("Asia/Hong_Kong")

PRICE_MIN = 5.0
MCAP_MIN = 1e9
DV_MIN = 20e6
RS_MIN = 80
RS_WIDE = 70
HISTORY_KEEP = 60

EXCL = re.compile(
    r"warrant|\brights?\b|preferred|preference|notes?\b|debenture|%|subordinated|\bbonds?\b|trust preferred",
    re.I,
)
ETN = re.compile(r"\bETNs?\b|exchange[- ]traded note", re.I)
UNIT = re.compile(r"\bunits?\b", re.I)
LP_UNIT = re.compile(r"limited partner|common units|partnership units|beneficial unit", re.I)
SPAC = re.compile(r"acquisition (corp|company|co\b)|blank check", re.I)
OTC = {"PNK", "OQX", "OID", "OQB"}
ADR = re.compile(r"american depositary", re.I)
NAME_NOISE = re.compile(
    r"\s+-\s+(Common Stock|Ordinary Shares|American Depositary Shares|American Depositary Receipts).*$",
    re.I,
)

_opener = None
_crumb = None


def opener():
    global _opener
    if _opener is None:
        jar = http.cookiejar.CookieJar()
        _opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
        _opener.addheaders = [("User-Agent", UA)]
    return _opener


def get(url: str, data: bytes | None = None, headers: dict | None = None, tries: int = 5, timeout: int = 30) -> bytes:
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, data=data, headers=headers or {})
            with opener().open(req, timeout=timeout) as response:
                return response.read()
        except urllib.error.HTTPError as exc:
            last = exc
            if exc.code == 404:
                raise
            time.sleep(2 * (i + 1) ** 2 if exc.code == 429 else 1.5 * (i + 1))
        except Exception as exc:  # network hiccup
            last = exc
            time.sleep(1.5 * (i + 1))
    raise RuntimeError(f"failed {url}: {last}")


def crumb() -> str:
    global _crumb
    if _crumb is None:
        try:
            opener().open("https://fc.yahoo.com", timeout=20)
        except Exception:
            pass
        _crumb = get("https://query2.finance.yahoo.com/v1/test/getcrumb").decode().strip()
    return _crumb


def is_cef(name: str) -> bool:
    if re.search(r"closed[- ]end", name, re.I):
        return True
    # "X Fund" names are closed-end funds. REITs ("Common Shares of Beneficial Interest") stay.
    if re.search(r"\bfund\b", name, re.I) and not re.search(r"beneficial interest", name, re.I):
        return True
    return False


def yahoo_symbol(symbol: str) -> str:
    return symbol.replace(".", "-")


def display_name(name: str) -> str:
    name = re.sub(r"\s+", " ", name).strip()
    name = NAME_NOISE.sub("", name)
    name = re.sub(r"\s+(Common Stock|Ordinary Shares)$", "", name, flags=re.I)
    return name.strip(" -")


def load_universe() -> tuple[list[dict], dict[str, int], int]:
    path = CACHE / "nasdaqtraded.txt"
    url = "https://www.nasdaqtrader.com/dynamic/SymDir/nasdaqtraded.txt"
    try:
        raw = get(url).decode("utf-8", "replace")
        CACHE.mkdir(parents=True, exist_ok=True)
        path.write_text(raw, encoding="utf-8")
    except Exception as exc:
        if not path.exists():
            raise
        print(f"universe download failed ({exc}); using cached copy", file=sys.stderr)
        raw = path.read_text(encoding="utf-8")
    rows = list(csv.DictReader(io.StringIO(raw), delimiter="|"))
    universe: list[dict] = []
    dropped: dict[str, int] = {}
    for row in rows:
        if row.get("Nasdaq Traded") != "Y" or row.get("ETF") != "N" or row.get("Test Issue") != "N":
            continue
        symbol = row.get("Symbol") or ""
        name = (row.get("Security Name") or "").strip()
        if not symbol or not name:
            continue
        why = None
        if "$" in symbol:
            why = "preferred"
        elif EXCL.search(name) and not (ADR.search(name) and not re.search(r"warrant|notes", name, re.I)):
            why = "non-common"
        elif UNIT.search(name) and not LP_UNIT.search(name):
            why = "unit"
        elif ETN.search(name):
            why = "etn"
        elif SPAC.search(name):
            why = "spac"
        elif is_cef(name):
            why = "closed-end fund"
        if why:
            dropped[why] = dropped.get(why, 0) + 1
            continue
        universe.append(
            {
                "symbol": symbol,
                "yahoo": yahoo_symbol(symbol),
                "name": display_name(name),
                "exchange": row.get("Listing Exchange") or "",
            }
        )
    return universe, dropped, len(rows)


def load_marketcaps() -> tuple[dict[str, dict], int]:
    token = crumb()
    found: dict[str, dict] = {}
    offset = 0
    total = 0
    while True:
        body = {
            "size": 250,
            "offset": offset,
            "sortField": "intradaymarketcap",
            "sortType": "DESC",
            "quoteType": "EQUITY",
            "query": {
                "operator": "AND",
                "operands": [
                    {"operator": "EQ", "operands": ["region", "us"]},
                    {"operator": "GTE", "operands": ["intradaymarketcap", MCAP_MIN]},
                ],
            },
        }
        url = (
            "https://query2.finance.yahoo.com/v1/finance/screener"
            f"?crumb={urllib.parse.quote(token)}&lang=en-US&region=US"
        )
        payload = json.loads(
            get(url, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
        )
        result = payload["finance"]["result"][0]
        total = result["total"]
        for quote in result["quotes"]:
            if quote.get("exchange") in OTC:
                continue
            found[quote["symbol"]] = {
                "marketCap": quote.get("marketCap"),
                "name": quote.get("longName") or quote.get("shortName"),
            }
        offset += 250
        if offset >= total or offset >= 10000 or not result["quotes"]:
            break
        time.sleep(0.3)
    return found, total


def lookup_marketcaps(symbols: list[str]) -> dict[str, float]:
    """Individual market-cap lookup for liquid names missing from the screener list."""
    token = crumb()
    found: dict[str, float] = {}
    for start in range(0, len(symbols), 50):
        chunk = symbols[start : start + 50]
        url = (
            "https://query1.finance.yahoo.com/v7/finance/quote?symbols="
            + urllib.parse.quote(",".join(chunk))
            + f"&crumb={urllib.parse.quote(token)}"
        )
        try:
            payload = json.loads(get(url))
        except Exception:
            continue
        for quote in payload.get("quoteResponse", {}).get("result", []) or []:
            if quote.get("marketCap"):
                found[quote["symbol"]] = quote["marketCap"]
        time.sleep(0.3)
    return found


def get_public(url: str, tries: int = 5, timeout: int = 30) -> bytes:
    """Chart downloads do not need the crumb cookie, and they run in parallel."""
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=timeout) as response:
                return response.read()
        except urllib.error.HTTPError as exc:
            last = exc
            if exc.code == 404:
                raise
            time.sleep(2 * (i + 1) ** 2 if exc.code == 429 else 1.5 * (i + 1))
        except Exception as exc:
            last = exc
            time.sleep(1.5 * (i + 1))
    raise RuntimeError(f"failed {url}: {last}")


def fetch_chart(ysym: str):
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(ysym)}?range=2y&interval=1d"
    try:
        payload = json.loads(get_public(url))
    except Exception as exc:
        return ysym, None, str(exc)
    result = (payload.get("chart") or {}).get("result")
    if not result:
        return ysym, None, "no result"
    chart = result[0]
    timestamps = chart.get("timestamp") or []
    quote = chart["indicators"]["quote"][0]
    bars = []
    for i, stamp in enumerate(timestamps):
        close = quote["close"][i]
        if close is None:
            continue
        day = dt.datetime.fromtimestamp(stamp, NY).date().isoformat()
        high = quote["high"][i] if quote["high"][i] is not None else close
        low = quote["low"][i] if quote["low"][i] is not None else close
        bars.append([day, high, low, close, quote["volume"][i] or 0])
    return ysym, {"bars": bars}, None


def completed_session_cutoff(now: dt.datetime | None = None) -> str:
    """Latest date whose US session is complete (16:00 New York, plus 30 minutes).

    Weekends roll back to Friday. The session actually published is still the
    newest SPY bar on or before this date, so a holiday does not invent a bar.
    """
    now = now or dt.datetime.now(NY)
    day = now.date()
    if now.hour < 16 or (now.hour == 16 and now.minute < 30):
        day = day - dt.timedelta(days=1)
    while day.weekday() >= 5:
        day = day - dt.timedelta(days=1)
    return day.isoformat()


def _write_json(path: Path, payload, indent: int | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, indent=indent) + ("\n" if indent else ""), encoding="utf-8")
    os.replace(tmp, path)


def load_prices(symbols: list[str], refresh: bool = True, workers: int = 6, force: bool = False):
    CACHE.mkdir(parents=True, exist_ok=True)
    path = CACHE / "prices.json"
    cache: dict = {}
    if path.exists():
        try:
            cache = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            cache = {}
    cutoff = completed_session_cutoff()

    def stale(symbol: str) -> bool:
        cached = cache.get(symbol) or {}
        bars = cached.get("bars") or []
        return not bars or bars[-1][0] < cutoff

    # A cached symbol is enough once its last bar reaches the completed session.
    # `refresh` stays in the signature for older callers and does not discard that cache.
    del refresh
    need = list(symbols) if force else [symbol for symbol in symbols if stale(symbol)]
    errors: dict[str, str] = {}
    fetched = 0
    for attempt in range(3):
        if not need:
            break
        print(f"prices: attempt {attempt + 1}, {len(need)} symbols, {workers if attempt == 0 else 2} workers", flush=True)
        failed: list[str] = []
        done = 0
        with ThreadPoolExecutor(workers if attempt == 0 else 2) as pool:
            for ysym, data, err in pool.map(fetch_chart, need):
                done += 1
                if data is None:
                    errors[ysym] = err
                    if "404" not in err:
                        failed.append(ysym)
                else:
                    cache[ysym] = data
                    errors.pop(ysym, None)
                    fetched += 1
                if done % 500 == 0:
                    print(f"  {done}/{len(need)}", flush=True)
                    _write_json(path, cache)
        need = failed
        _write_json(path, cache)
        if need:
            time.sleep(20 * (attempt + 1))
    return cache, errors, fetched, len(need)


def sma(values: list[float], n: int, end: int | None = None) -> float | None:
    end = len(values) if end is None else end
    if end < n:
        return None
    return sum(values[end - n : end]) / n


def ema_series(values: list[float], n: int) -> list[float | None]:
    k = 2 / (n + 1)
    out: list[float | None] = []
    ema = None
    for i, value in enumerate(values):
        if ema is None:
            if i + 1 < n:
                out.append(None)
                continue
            ema = sum(values[:n]) / n
        else:
            ema = value * k + ema * (1 - k)
        out.append(ema)
    return out


def pct_rank(values: list[float]) -> list[int]:
    """Percentile rank 1..99 (higher = stronger). Ties share an average rank."""
    order = sorted(range(len(values)), key=lambda i: values[i])
    ranks = [0.0] * len(values)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
            j += 1
        avg = (i + j) / 2 + 1  # 1-based average rank
        for k in range(i, j + 1):
            ranks[order[k]] = avg
        i = j + 1
    n = len(values)
    return [max(1, min(99, int(round(1 + 98 * (rank - 1) / max(1, n - 1))))) for rank in ranks]


def metrics(bars: list, session: str) -> dict | None:
    bars = [bar for bar in bars if bar[0] <= session]
    if len(bars) < 60:
        return None
    dates = [bar[0] for bar in bars]
    high = [bar[1] for bar in bars]
    low = [bar[2] for bar in bars]
    close = [bar[3] for bar in bars]
    volume = [bar[4] for bar in bars]
    n = len(close)
    row = {"last_bar": dates[-1], "bars": n, "price": close[-1]}
    row["ma50"] = sma(close, 50)
    row["ma150"] = sma(close, 150)
    row["ma200"] = sma(close, 200)
    row["ma200_21ago"] = sma(close, 200, n - 21) if n >= 221 else None
    ema21 = ema_series(close, 21)
    ema50 = ema_series(close, 50)
    ema150 = ema_series(close, 150)
    row["ema21"] = ema21[-1]
    row["ema50"] = ema50[-1]
    row["ema150"] = ema150[-1]
    window = min(252, n)
    row["hi52"] = max(high[-window:])
    row["lo52"] = min(low[-window:])
    row["full_year"] = n >= 252
    dollar = [close[i] * volume[i] for i in range(n)]
    row["dv20"] = sum(dollar[-20:]) / min(20, n)
    row["pct_from_high"] = (close[-1] / row["hi52"] - 1) * 100
    row["pct_above_low"] = (close[-1] / row["lo52"] - 1) * 100 if row["lo52"] else None
    row["pct_vs_ema21"] = (close[-1] / row["ema21"] - 1) * 100 if row["ema21"] else None

    def perf(k: int) -> float | None:
        return close[-1] / close[-1 - k] - 1 if n > k else None

    p3, p6, p9, p12 = perf(63), perf(126), perf(189), perf(252)
    if p12 is not None:
        row["rs_raw"] = 0.4 * p3 + 0.2 * p6 + 0.2 * p9 + 0.2 * p12
    elif p9 is not None:
        row["rs_raw"] = (0.4 * p3 + 0.2 * p6 + 0.2 * p9) / 0.8
    elif p6 is not None:
        row["rs_raw"] = (0.4 * p3 + 0.2 * p6) / 0.6
    else:
        row["rs_raw"] = None
    row["perf_12m"] = p12
    return row


def luk_tier(row: dict) -> str:
    price, ema50, ema150 = row["price"], row["ema50"], row["ema150"]
    if ema50 is None or ema150 is None:
        return ""
    if price > ema50 and price > ema150:
        return "Leading"
    if price < ema50 and price < ema150:
        return "Lagging"
    return "Mediocre"


def ema21_code(row: dict) -> str:
    distance = row["pct_vs_ema21"]
    if distance is None:
        return ""
    if distance < 0:
        return "below"
    if distance <= 3.0:
        return "pullback"
    return "above"


def ema21_label(code: str) -> str:
    return {"above": "Above", "pullback": "Pulling back", "below": "Below"}.get(code, "")


def passes_price(row: dict) -> bool:
    return row["price"] >= PRICE_MIN


def passes_mcap(row: dict) -> bool:
    if row["market_cap"] is not None:
        return row["market_cap"] >= MCAP_MIN
    if row["in_mcap_list"]:
        return True  # screener already lists it as >= $1bn
    # Not in the >= $1bn screener. Treat as below $1bn unless a liquid name's
    # individual lookup came back empty, which stays in and is flagged unknown.
    return str(row.get("mcap_status", "")).startswith("unknown")


def passes_dv(row: dict, floor: float = DV_MIN) -> bool:
    return row["dv20"] >= floor


def passes_trend(row: dict) -> bool:
    needed = ("ma50", "ma150", "ma200", "ma200_21ago")
    if any(row.get(key) is None for key in needed):
        return False
    price = row["price"]
    return (
        price > row["ma50"]
        and row["ma50"] > row["ma200"]
        and price > row["ma150"]
        and price > row["ma200"]
        and row["ma150"] > row["ma200"]
        and row["ma200"] > row["ma200_21ago"]
        and row["ma50"] > row["ma150"]
        and row["ma50"] > row["ma200"]
        and price >= 0.75 * row["hi52"]
        and price >= 1.30 * row["lo52"]
    )


def _load_json(path: Path) -> dict | None:
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return None


def _slim(rows: list[dict]) -> list[dict]:
    return [
        {"ticker": row["ticker"], "name": row["name"], "rs": row["rs"], "price": row["price"]}
        for row in rows
    ]


def previous_snapshot(session: str) -> tuple[str | None, dict | None]:
    """Snapshot to diff against. A rerun of the same session uses the prior session."""
    latest = _load_json(LATEST_PATH)
    if not latest:
        return None, None
    if latest.get("session") != session:
        return latest.get("session"), latest
    older = sorted(path for path in HISTORY.glob("*.json") if path.stem < session)
    if not older:
        return None, None
    prior = _load_json(older[-1])
    if not prior:
        return None, None
    return prior.get("session"), prior


def _index_rows(snapshot: dict | None, key: str) -> dict[str, dict]:
    if not snapshot:
        return {}
    rows = snapshot.get(key) or []
    return {row["ticker"]: row for row in rows if row.get("ticker")}


def dropped_rows(previous: dict[str, dict], current: set[str]) -> list[dict]:
    gone = []
    for ticker in sorted(previous):
        if ticker in current:
            continue
        row = previous[ticker]
        gone.append(
            {
                "ticker": ticker,
                "name": row.get("name") or ticker,
                "rs": row.get("rs"),
                "price": row.get("price"),
            }
        )
    return gone


def page_row(row: dict, prev80: set[str], prev70: set[str], have_prev: bool) -> dict:
    code = row["ema21_code"]
    return {
        "ticker": row["symbol"],
        "name": row["name"],
        "price": round(row["price"], 2),
        "rs": row.get("rs"),
        "dv": round(row["dv20"]),
        "mcap": row["market_cap"],
        "mcap_unknown": row["market_cap"] is None,
        "from_high": round(row["pct_from_high"], 1),
        "above_low": round(row["pct_above_low"], 1) if row["pct_above_low"] is not None else None,
        "vs_ema21": round(row["pct_vs_ema21"], 1) if row["pct_vs_ema21"] is not None else None,
        "ema21": code,
        "luk": row["luk_tier"],
        "new80": bool(have_prev and row["symbol"] not in prev80),
        "new70": bool(have_prev and row["symbol"] not in prev70),
    }


def shortlist_csv_row(row: dict, rank: int, change: str) -> dict:
    return {
        "rank": rank,
        "ticker": row["symbol"],
        "name": row["name"],
        "price": round(row["price"], 2),
        "pct_from_52w_high": round(row["pct_from_high"], 1),
        "pct_above_52w_low": round(row["pct_above_low"], 1) if row["pct_above_low"] is not None else "",
        "rs": row.get("rs"),
        "avg_dollar_volume_20d": round(row["dv20"]),
        "market_cap": row["market_cap"] if row["market_cap"] is not None else "",
        "luk_tier": row["luk_tier"],
        "pct_vs_ema21": round(row["pct_vs_ema21"], 1) if row["pct_vs_ema21"] is not None else "",
        "ema21_state": ema21_label(row["ema21_code"]),
        "change": change,
    }


def write_screen_csv(path: Path, rows: list[dict], short_symbols: set[str]) -> None:
    columns = [
        "symbol", "name", "exchange", "status", "last_bar", "bars", "price", "market_cap", "mcap_status", "dv20",
        "ma50", "ma150", "ma200", "ma200_21ago", "ema21", "ema50", "ema150", "hi52", "lo52", "pct_from_high",
        "pct_above_low", "pct_vs_ema21", "rs_raw", "rs", "luk_tier", "ema21_state",
        "pass_price", "pass_mcap", "pass_dv20", "pass_liquidity", "pass_trend",
    ]
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(columns + ["pass_rs80", "in_short_list"])
        ordered = sorted(rows, key=lambda row: (-(row.get("rs") or 0), row["symbol"]))
        for row in ordered:
            values = []
            for column in columns:
                value = row.get(column)
                if isinstance(value, float):
                    value = round(value, 4)
                values.append(value)
            passed = (
                bool(row.get("pass_trend") and row.get("pass_liquidity") and (row.get("rs") or 0) >= RS_MIN)
                if row.get("status") == "ok"
                else ""
            )
            values += [passed, row["symbol"] in short_symbols]
            writer.writerow(values)


def prune_history() -> None:
    files = sorted(HISTORY.glob("*.json"))
    for old in files[:-HISTORY_KEEP]:
        old.unlink()


def run(session: str | None, refresh: bool, workers: int, force: bool = False) -> dict:
    DATA.mkdir(parents=True, exist_ok=True)
    started = time.time()
    universe, dropped, directory_rows = load_universe()
    print(f"universe: {len(universe)} common stocks/ADRs from {directory_rows} directory rows; excluded {dropped}", flush=True)
    caps, cap_total = load_marketcaps()
    print(f"market caps: screener listed {cap_total} US equities >= $1bn incl. OTC; {len(caps)} on listed exchanges", flush=True)

    symbols = [row["yahoo"] for row in universe] + ["SPY", "QQQ", "IWM"]
    prices, errors, fetched, still_failing = load_prices(symbols, refresh=refresh, workers=workers, force=force)
    print(f"prices: fetched {fetched}, errors {len(errors)}, still failing {still_failing}", flush=True)

    cutoff = completed_session_cutoff()
    spy = prices.get("SPY")
    if not spy or not spy.get("bars"):
        raise RuntimeError("SPY price history is missing; cannot choose a session")
    session = session or max(bar[0] for bar in spy["bars"] if bar[0] <= cutoff)
    print(f"session: {session} (cutoff {cutoff})", flush=True)

    rows = []
    for stock in universe:
        price = prices.get(stock["yahoo"])
        row = dict(stock)
        if not price or not price.get("bars"):
            row["status"] = "no price data"
            rows.append(row)
            continue
        measured = metrics(price["bars"], session)
        if measured is None:
            row["status"] = "insufficient history"
            rows.append(row)
            continue
        row.update(measured)
        row["status"] = "ok" if measured["last_bar"] == session else f"stale (last bar {measured['last_bar']})"
        cap = caps.get(stock["yahoo"], {})
        row["market_cap"] = cap.get("marketCap")
        row["in_mcap_list"] = stock["yahoo"] in caps
        if cap.get("name"):
            row["name"] = display_name(cap["name"])
        rows.append(row)

    ok = [row for row in rows if row["status"] == "ok"]
    missing = [row for row in ok if not row["in_mcap_list"] and row["price"] >= PRICE_MIN and row["dv20"] >= DV_MIN]
    if missing:
        print(f"market caps: looking up {len(missing)} liquid names missing from the screener", flush=True)
        found = lookup_marketcaps([row["yahoo"] for row in missing])
        for row in missing:
            if row["yahoo"] in found:
                row["market_cap"] = found[row["yahoo"]]
    for row in ok:
        listed_value = caps.get(row["yahoo"], {}).get("marketCap")
        if row["market_cap"] is not None:
            row["mcap_status"] = "known" if listed_value else "known (lookup)"
        elif row["in_mcap_list"]:
            row["mcap_status"] = "listed by screener as >=1bn, value missing"
        elif row["price"] >= PRICE_MIN and row["dv20"] >= DV_MIN:
            row["mcap_status"] = "unknown (not in >=1bn screener, lookup empty)"
        else:
            row["mcap_status"] = "below 1bn or unknown (not in >=1bn screener)"

    rs_pool = [row for row in ok if row.get("rs_raw") is not None]
    for row, rank in zip(rs_pool, pct_rank([row["rs_raw"] for row in rs_pool])):
        row["rs"] = rank

    for row in ok:
        row["pass_price"] = passes_price(row)
        row["pass_mcap"] = passes_mcap(row)
        row["pass_dv20"] = passes_dv(row)
        row["pass_liquidity"] = row["pass_price"] and row["pass_mcap"] and row["pass_dv20"]
        row["pass_trend"] = passes_trend(row)
        row["luk_tier"] = luk_tier(row)
        row["ema21_code"] = ema21_code(row)
        row["ema21_state"] = ema21_label(row["ema21_code"])

    liquid = [row for row in ok if row["pass_liquidity"]]
    trend = [row for row in liquid if row["pass_trend"]]
    final = [row for row in trend if (row.get("rs") or 0) >= RS_MIN]
    wide = [row for row in trend if (row.get("rs") or 0) >= RS_WIDE]
    order = lambda row: (-(row.get("rs") or 0), -row["dv20"])
    final.sort(key=order)
    wide.sort(key=order)

    sensitivity = {}
    for floor in (20e6, 50e6, 100e6, 500e6):
        liquid_n = [row for row in ok if passes_price(row) and passes_mcap(row) and passes_dv(row, floor)]
        trend_n = [row for row in liquid_n if row["pass_trend"]]
        sensitivity[str(int(floor / 1e6))] = {
            "liquid": len(liquid_n),
            "trend": len(trend_n),
            "rs80": sum(1 for row in trend_n if (row.get("rs") or 0) >= RS_MIN),
            "rs70": sum(1 for row in trend_n if (row.get("rs") or 0) >= RS_WIDE),
        }

    counts = {
        "directory_rows": directory_rows,
        "universe_common": len(universe),
        "universe_excluded": dropped,
        "with_session_bar": len(ok),
        "no_price_or_stale": len(rows) - len(ok),
        "price_ge_5": sum(1 for row in ok if passes_price(row)),
        "after_liquidity": len(liquid),
        "after_trend_template": len(trend),
        "after_rs80_final": len(final),
        "rs70_variant": len(wide),
        "rs_pool": len(rs_pool),
        "mcap_unknown_in_liquid": sum(1 for row in liquid if row["market_cap"] is None and not row["in_mcap_list"]),
        "mcap_unknown_in_trend": sum(1 for row in trend if row["market_cap"] is None and not row["in_mcap_list"]),
        "price_errors": len(errors),
    }

    context = {}
    for symbol in ("SPY", "QQQ", "IWM"):
        price = prices.get(symbol)
        if not price:
            continue
        measured = metrics(price["bars"], session)
        if not measured or measured["ma50"] is None or measured["ma200"] is None:
            continue
        context[symbol] = {
            "price": round(measured["price"], 2),
            "ma50": round(measured["ma50"], 2),
            "ma200": round(measured["ma200"], 2),
            "above_ma50": measured["price"] > measured["ma50"],
            "above_ma200": measured["price"] > measured["ma200"],
            "pct_from_high": round(measured["pct_from_high"], 1),
            "last_bar": measured["last_bar"],
        }
    breadth_pool = [row for row in ok if row["price"] >= PRICE_MIN and row["dv20"] >= DV_MIN and row.get("ma50")]
    context["breadth"] = {
        "pool": len(breadth_pool),
        "pct_above_ma50": round(
            100 * sum(1 for row in breadth_pool if row["price"] > row["ma50"]) / max(1, len(breadth_pool)),
            1,
        ),
        "pct_above_ma200": round(
            100
            * sum(1 for row in breadth_pool if row.get("ma200") and row["price"] > row["ma200"])
            / max(1, len(breadth_pool)),
            1,
        ),
    }

    prev_session, prev_snapshot = previous_snapshot(session)
    prev80 = _index_rows(prev_snapshot, "short_list")
    prev70 = _index_rows(prev_snapshot, "rs70_list")
    have_prev = bool(prev_session)
    names = [page_row(row, set(prev80), set(prev70), have_prev) for row in wide]
    short_symbols = {row["symbol"] for row in final}
    wide_symbols = {row["symbol"] for row in wide}
    dropped80 = dropped_rows(prev80, short_symbols) if have_prev else []
    dropped70 = dropped_rows(prev70, wide_symbols) if have_prev else []

    def change_for(row: dict) -> str:
        if not have_prev:
            return ""
        return "kept" if row["symbol"] in prev80 else "new"

    short_csv = [shortlist_csv_row(row, i + 1, change_for(row)) for i, row in enumerate(final)]
    with SHORTLIST_PATH.open("w", newline="", encoding="utf-8") as handle:
        fields = list(short_csv[0].keys()) if short_csv else [
            "rank", "ticker", "name", "price", "pct_from_52w_high", "pct_above_52w_low", "rs",
            "avg_dollar_volume_20d", "market_cap", "luk_tier", "pct_vs_ema21", "ema21_state", "change",
        ]
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(short_csv)

    screen_csv = CACHE / f"screen_{session}.csv"
    write_screen_csv(screen_csv, rows, short_symbols)

    short_list = _slim(
        [{"ticker": row["symbol"], "name": row["name"], "rs": row.get("rs"), "price": round(row["price"], 2)} for row in final]
    )
    rs70_list = _slim(
        [{"ticker": row["symbol"], "name": row["name"], "rs": row.get("rs"), "price": round(row["price"], 2)} for row in wide]
    )
    latest = {
        "session": session,
        "generated_at_hkt": dt.datetime.now(HKT).isoformat(timespec="seconds"),
        "criteria": {
            "price_min": PRICE_MIN,
            "market_cap_min": MCAP_MIN,
            "dollar_volume_20d_min": DV_MIN,
            "rs_min": RS_MIN,
            "rs_wide": RS_WIDE,
            "trend_template": (
                "Minervini: price > 50/150/200 SMA, 50 SMA > 150 and 200 SMA, "
                "150 SMA > 200 SMA, 200 SMA rising versus 21 sessions ago, "
                "price within 25% of the 52-week high and at least 30% above the 52-week low"
            ),
            "rs_definition": (
                "Percentile 1-99 across universe common stocks with a bar on the session. "
                "Score = 0.4*3m + 0.2*6m + 0.2*9m + 0.2*12m (63/126/189/252 sessions)."
            ),
        },
        "counts": counts,
        "dollar_volume_sensitivity": sensitivity,
        "market_context": context,
        "previous_session": prev_session,
        "dropped80": dropped80,
        "dropped70": dropped70,
        "names": names,
        "short_list": short_list,
        "rs70_list": rs70_list,
    }
    _write_json(LATEST_PATH, latest, indent=1)
    HISTORY.mkdir(parents=True, exist_ok=True)
    _write_json(
        HISTORY / f"{session}.json",
        {"session": session, "short_list": short_list, "rs70_list": rs70_list},
        indent=1,
    )
    prune_history()

    print(
        json.dumps(
            {
                "session": session,
                "counts": counts,
                "sensitivity": sensitivity,
                "dropped80": [row["ticker"] for row in dropped80],
                "previous_session": prev_session,
                "elapsed_s": round(time.time() - started),
            },
            indent=1,
        ),
        flush=True,
    )
    print(f"short list ({len(final)}). files: {SHORTLIST_PATH}, {LATEST_PATH}", flush=True)
    from screener_history import append_live_snapshot

    if append_live_snapshot(latest):
        print(f"count history: recorded {session}", flush=True)
    return latest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--session", help="session date YYYY-MM-DD (default: latest completed US session)")
    parser.add_argument("--no-refresh", action="store_true", help="accepted for compatibility; a current cache is always reused")
    parser.add_argument("--force", action="store_true", help="redownload every price history")
    parser.add_argument("--workers", type=int, default=6)
    args = parser.parse_args()
    run(args.session, refresh=not args.no_refresh, workers=args.workers, force=args.force)


if __name__ == "__main__":
    main()
