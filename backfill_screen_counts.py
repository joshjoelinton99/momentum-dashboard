#!/usr/bin/env python3
"""Backfill daily US-screen pass counts from Yahoo price history.

Run once (and again only if the rules change). The weekday job does not call
this. It appends that day's live count in us_daily_screen.py, which overwrites
the same date here when both exist.

Prices are Yahoo daily chart bars, split-adjusted quote OHLC, from 1997 so the
chart can start once a full 12-month window sits inside the download (early
1998). See screener_history.py for the market-cap and survivorship limits.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
import time
import urllib.parse
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np

import screener_history as history
import us_daily_screen as screen

NY = ZoneInfo("America/New_York")
CACHE = screen.CACHE / "long"
UNIVERSE_PATH = screen.CACHE / "long_universe.json"


def _period_bounds(price_start: str) -> tuple[int, int]:
    start = dt.datetime.fromisoformat(price_start).replace(tzinfo=NY)
    end = dt.datetime.now(NY) + dt.timedelta(days=2)
    return int(start.timestamp()), int(end.timestamp())


def _ymd(stamp: int) -> str:
    return dt.datetime.fromtimestamp(stamp, NY).date().isoformat()


def fetch_bars(ysym: str, period1: int, period2: int) -> tuple[dict | None, str | None]:
    url = (
        "https://query1.finance.yahoo.com/v8/finance/chart/"
        f"{urllib.parse.quote(ysym)}?period1={period1}&period2={period2}&interval=1d"
    )
    try:
        payload = json.loads(screen.get_public(url, timeout=45))
    except Exception as exc:
        return None, str(exc)
    result = (payload.get("chart") or {}).get("result")
    if not result:
        error = (payload.get("chart") or {}).get("error") or {}
        return None, error.get("description") or "no result"
    chart = result[0]
    timestamps = chart.get("timestamp") or []
    quote = (chart.get("indicators") or {}).get("quote") or [{}]
    quote = quote[0]
    highs = quote.get("high") or []
    lows = quote.get("low") or []
    closes = quote.get("close") or []
    volumes = quote.get("volume") or []
    by_day: dict[str, tuple] = {}
    for i, stamp in enumerate(timestamps):
        close = closes[i] if i < len(closes) else None
        if close is None:
            continue
        high = highs[i] if i < len(highs) and highs[i] is not None else close
        low = lows[i] if i < len(lows) and lows[i] is not None else close
        volume = volumes[i] if i < len(volumes) and volumes[i] is not None else 0
        by_day[_ymd(int(stamp))] = (float(high), float(low), float(close), float(volume))
    days = sorted(by_day)
    if not days:
        return {"ymd": np.array([], dtype="U10")}, None
    rows = [by_day[day] for day in days]
    return {
        "ymd": np.array(days, dtype="U10"),
        "high": np.array([row[0] for row in rows], dtype=np.float64),
        "low": np.array([row[1] for row in rows], dtype=np.float64),
        "close": np.array([row[2] for row in rows], dtype=np.float64),
        "volume": np.array([row[3] for row in rows], dtype=np.float64),
    }, None


def _cache_path(ysym: str) -> Path:
    safe = ysym.replace("/", "_")
    return CACHE / f"{safe}.npz"


def _cache_is_current(path: Path, price_start: str, cutoff: str) -> bool:
    if not path.exists():
        return False
    try:
        with np.load(path, allow_pickle=False) as cached:
            start = str(cached["price_start"][0]) if "price_start" in cached.files else ""
            days = cached["ymd"]
    except Exception:
        return False
    if start != price_start:
        return False
    if len(days) == 0:
        return True
    return str(days[-1]) >= cutoff


def _save_bars(path: Path, bars: dict, price_start: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.parent / f".{path.stem}.tmp.npz"
    np.savez_compressed(
        tmp,
        price_start=np.array([price_start]),
        ymd=bars["ymd"],
        high=bars.get("high", np.array([], dtype=np.float64)),
        low=bars.get("low", np.array([], dtype=np.float64)),
        close=bars.get("close", np.array([], dtype=np.float64)),
        volume=bars.get("volume", np.array([], dtype=np.float64)),
    )
    os.replace(tmp, path)


def download_prices(symbols: list[str], price_start: str, cutoff: str, workers: int) -> tuple[int, int]:
    period1, period2 = _period_bounds(price_start)
    pending = [symbol for symbol in symbols if not _cache_is_current(_cache_path(symbol), price_start, cutoff)]
    print(f"prices: {len(symbols) - len(pending)} cached, {len(pending)} to fetch", flush=True)
    errors = 0
    fetched = 0

    def one(symbol: str) -> tuple[str, str | None]:
        bars, err = fetch_bars(symbol, period1, period2)
        if bars is None:
            return symbol, err or "no bars"
        _save_bars(_cache_path(symbol), bars, price_start)
        return symbol, None

    for attempt in range(3):
        if not pending:
            break
        print(f"prices: attempt {attempt + 1}, {len(pending)} symbols, {workers if attempt == 0 else 2} workers", flush=True)
        failed: list[str] = []
        done = 0
        with ThreadPoolExecutor(workers if attempt == 0 else 2) as pool:
            futures = [pool.submit(one, symbol) for symbol in pending]
            for future in as_completed(futures):
                symbol, err = future.result()
                done += 1
                if err:
                    failed.append(symbol)
                    errors += 1
                else:
                    fetched += 1
                if done % 250 == 0 or done == len(pending):
                    print(f"  {done}/{len(pending)}", flush=True)
        pending = failed
        if pending:
            time.sleep(15 * (attempt + 1))
    if pending:
        print(f"prices: {len(pending)} symbols still failing", flush=True)
    return fetched, len(pending)


def load_cached_bars(ysym: str) -> dict | None:
    path = _cache_path(ysym)
    if not path.exists():
        return None
    try:
        with np.load(path, allow_pickle=False) as cached:
            days = [str(day) for day in cached["ymd"]]
            if not days:
                return None
            return {
                "ymd": days,
                "high": np.array(cached["high"], dtype=np.float64),
                "low": np.array(cached["low"], dtype=np.float64),
                "close": np.array(cached["close"], dtype=np.float64),
                "volume": np.array(cached["volume"], dtype=np.float64),
            }
    except Exception as exc:
        print(f"cache unreadable {ysym}: {exc}", file=sys.stderr)
        return None


def _load_universe_rows() -> list[dict]:
    universe, dropped, directory_rows = screen.load_universe()
    print(
        f"universe: {len(universe)} common stocks/ADRs from {directory_rows} directory rows; excluded {dropped}",
        flush=True,
    )
    caps, cap_total = screen.load_marketcaps()
    print(f"market caps: screener listed {cap_total}; {len(caps)} on listed exchanges", flush=True)
    rows = []
    for stock in universe:
        cap = caps.get(stock["yahoo"], {})
        rows.append(
            {
                "ticker": stock["symbol"],
                "yahoo": stock["yahoo"],
                "market_cap": cap.get("marketCap"),
                "in_mcap_list": stock["yahoo"] in caps,
                "unknown": False,
            }
        )
    return rows


def _anchor_close(bars: dict, anchor: str) -> float | None:
    days = bars["ymd"]
    close = bars["close"]
    chosen = None
    for day, price in zip(days, close):
        if day <= anchor and np.isfinite(price) and price > 0:
            chosen = float(price)
        elif day > anchor:
            break
    return chosen


def _fill_unknown_marketcaps(rows: list[dict], anchor: str) -> None:
    """Match the live screen: look up liquid names missing from the >= $1bn list."""
    missing = []
    for row in rows:
        if row["in_mcap_list"] or row["market_cap"] is not None:
            continue
        bars = load_cached_bars(row["yahoo"])
        if not bars:
            continue
        try:
            anchor_index = bars["ymd"].index(anchor)
        except ValueError:
            continue
        if anchor_index < 19:
            continue
        close = bars["close"][anchor_index - 19 : anchor_index + 1]
        volume = bars["volume"][anchor_index - 19 : anchor_index + 1]
        if float(bars["close"][anchor_index]) < screen.PRICE_MIN:
            continue
        dv = float(np.mean(close * volume))
        if dv >= screen.DV_MIN:
            missing.append(row)
    print(f"market caps: looking up {len(missing)} liquid names missing from the screener", flush=True)
    if not missing:
        return
    found = screen.lookup_marketcaps([row["yahoo"] for row in missing])
    for row in missing:
        if row["yahoo"] in found:
            row["market_cap"] = found[row["yahoo"]]
        else:
            row["unknown"] = True


def _save_universe(rows: list[dict], price_start: str, cutoff: str) -> None:
    UNIVERSE_PATH.parent.mkdir(parents=True, exist_ok=True)
    payload = {"price_start": price_start, "cutoff": cutoff, "rows": rows}
    screen._write_json(UNIVERSE_PATH, payload)


def _load_saved_universe() -> dict | None:
    if not UNIVERSE_PATH.exists():
        return None
    try:
        return json.loads(UNIVERSE_PATH.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return None


def _scaled_mcap_ok(row: dict, close: np.ndarray, anchor_close: float | None) -> np.ndarray:
    ok = np.zeros(len(close), dtype=bool)
    if row.get("market_cap") is not None and anchor_close:
        scaled = float(row["market_cap"]) * close / anchor_close
        ok = np.isfinite(scaled) & (scaled >= screen.MCAP_MIN)
    elif row.get("in_mcap_list") or row.get("unknown"):
        ok[:] = True
    return ok


def compute_series(rows: list[dict], price_start: str, cutoff: str) -> tuple[list[dict], dict]:
    spy = load_cached_bars("SPY")
    if not spy:
        raise RuntimeError("SPY history is missing; cannot build the session calendar")
    spy_days = [day for day in spy["ymd"] if day <= cutoff]
    if len(spy_days) <= history.FULL_WINDOW:
        raise RuntimeError("SPY history is shorter than the 12-month window")
    # Index 252 is the first session whose 12-month window lies inside the download.
    calendar = spy_days[history.FULL_WINDOW :]
    index_of = {day: i for i, day in enumerate(calendar)}
    n_days = len(calendar)
    n_stocks = len(rows)
    print(f"compute: {n_stocks} symbols, {n_days} sessions {calendar[0]} .. {calendar[-1]}", flush=True)
    rs = np.full((n_days, n_stocks), np.nan, dtype=np.float64)
    dv = np.full((n_days, n_stocks), np.nan, dtype=np.float64)
    price_ok = np.zeros((n_days, n_stocks), dtype=bool)
    mcap_ok = np.zeros((n_days, n_stocks), dtype=bool)
    trend_ok = np.zeros((n_days, n_stocks), dtype=bool)
    anchor = calendar[-1]
    used = 0
    for col, row in enumerate(rows):
        bars = load_cached_bars(row["yahoo"])
        if not bars:
            continue
        first = bars["ymd"][0]
        truncated = history.truncated_history(first, price_start)
        rs_from = history.min_rs_index(truncated)
        pass_from = history.min_pass_index(truncated)
        features = history.features_from_ohlcv(bars["high"], bars["low"], bars["close"], bars["volume"])
        anchor_close = _anchor_close(bars, anchor)
        mcap = _scaled_mcap_ok(row, bars["close"], anchor_close)
        for i, day in enumerate(bars["ymd"]):
            slot = index_of.get(day)
            if slot is None:
                continue
            if i >= rs_from and np.isfinite(features["rs_raw"][i]):
                rs[slot, col] = features["rs_raw"][i]
            if i >= pass_from:
                price_ok[slot, col] = bool(features["price_ok"][i])
                mcap_ok[slot, col] = bool(mcap[i])
                trend_ok[slot, col] = bool(features["trend"][i])
                dv[slot, col] = features["dv20"][i]
        used += 1
        if used % 500 == 0:
            print(f"  features {used}/{n_stocks}", flush=True)
    print(f"  features {used}/{n_stocks}, ranking sessions", flush=True)
    series = []
    anchor_counts = None
    for slot, day in enumerate(calendar):
        counts = history.session_counts(rs[slot], price_ok[slot], mcap_ok[slot], trend_ok[slot], dv[slot])
        series.append({"date": day, "source": "backfill", **counts})
        if day == anchor:
            anchor_counts = counts
        if (slot + 1) % 1000 == 0:
            print(f"  ranked {slot + 1}/{n_days}", flush=True)
    _write_anchor_passers(rows, rs, price_ok, mcap_ok, trend_ok, dv, n_days - 1, anchor)
    coverage = {
        "universe": n_stocks,
        "with_prices": used,
        "anchor_session": anchor,
        "first_session": calendar[0],
        "last_session": calendar[-1],
        "price_start": price_start,
    }
    if anchor_counts is not None:
        coverage["anchor_backfill"] = anchor_counts
    return series, coverage


def _write_anchor_passers(rows, rs, price_ok, mcap_ok, trend_ok, dv, slot: int, anchor: str) -> None:
    """Tickers passing the default screen on the anchor day, for a diff against the live list."""
    finite = np.isfinite(rs[slot])
    order = np.flatnonzero(finite)
    ranks = np.zeros(len(rows), dtype=int)
    if len(order):
        ranks[order] = history.percentile_ranks(rs[slot, order])
    mask = (
        price_ok[slot]
        & mcap_ok[slot]
        & trend_ok[slot]
        & np.isfinite(dv[slot])
        & (dv[slot] >= screen.DV_MIN)
        & (ranks >= screen.RS_MIN)
        & finite
    )
    tickers = sorted(rows[i]["ticker"] for i in np.flatnonzero(mask))
    screen._write_json(screen.CACHE / "anchor_passers.json", {"date": anchor, "tickers": tickers, "count": len(tickers)})


def _overlay_live(series: list[dict], latest: dict | None) -> tuple[list[dict], dict | None]:
    by_date = {row["date"]: row for row in series}
    anchor_check = None
    if latest and latest.get("session") in by_date:
        backfill = {key: by_date[latest["session"]].get(key) for key in history.COUNT_KEYS}
        anchor_check = {
            "date": latest["session"],
            "backfill": backfill,
            "note": (
                "Backfill count on the newest saved live session, using the same rules. "
                "The chart shows the live count for that day."
            ),
        }
    payload = history.empty_history()
    payload["series"] = series
    existing = history.load_count_history()
    if existing:
        for row in existing.get("series") or []:
            if row.get("source") == "live":
                history.upsert_count(payload, row)
    if latest:
        point = history.live_point_from_snapshot(latest)
        if point:
            history.upsert_count(payload, point)
            if anchor_check and anchor_check["date"] == point["date"]:
                anchor_check["live"] = {key: point.get(key) for key in history.COUNT_KEYS if point.get(key) is not None}
    if anchor_check:
        payload["anchor_check"] = anchor_check
    return payload["series"], anchor_check


def _anchor_session(cutoff: str) -> str:
    spy = load_cached_bars("SPY")
    if not spy:
        return cutoff
    eligible = [day for day in spy["ymd"] if day <= cutoff]
    return eligible[-1] if eligible else cutoff


def run(price_start: str, workers: int, download_only: bool, compute_only: bool) -> None:
    cutoff = screen.completed_session_cutoff()
    print(f"cutoff session {cutoff}; price start {price_start}", flush=True)
    if compute_only:
        saved = _load_saved_universe()
        if not saved or not saved.get("rows"):
            raise RuntimeError("No saved universe at data/screener/cache/long_universe.json")
        rows = saved["rows"]
        price_start = saved.get("price_start") or price_start
        print(f"universe: reusing {len(rows)} saved symbols", flush=True)
    else:
        rows = _load_universe_rows()
        symbols = [row["yahoo"] for row in rows] + ["SPY"]
        download_prices(symbols, price_start, cutoff, workers)
        anchor = _anchor_session(cutoff)
        print(f"market-cap anchor session {anchor}", flush=True)
        _fill_unknown_marketcaps(rows, anchor)
        _save_universe(rows, price_start, cutoff)
        if download_only:
            print("download complete", flush=True)
            return
    series, coverage = compute_series(rows, price_start, cutoff)
    latest = screen._load_json(screen.LATEST_PATH)
    merged, anchor = _overlay_live(series, latest)
    payload = history.empty_history()
    payload["price_start"] = price_start
    payload["series"] = []
    for row in merged:
        history.upsert_count(payload, row)
    payload["coverage"] = coverage
    payload["anchor_check"] = anchor
    history.save_count_history(payload)
    last = payload["series"][-1]
    averages = {
        window: history.format_average(history.session_sma([row["rs80"] for row in payload["series"]], window)[-1])
        for window in history.MA_WINDOWS
    }
    print(
        json.dumps(
            {
                "sessions": len(payload["series"]),
                "first": payload["series"][0]["date"],
                "last": last["date"],
                "last_source": last["source"],
                "last_rs80": last["rs80"],
                "averages": averages,
                "anchor_check": anchor,
                "coverage": {key: coverage[key] for key in coverage if key != "anchor_backfill"},
            },
            indent=1,
        ),
        flush=True,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--price-start", default=history.PRICE_START)
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--download-only", action="store_true")
    parser.add_argument("--compute-only", action="store_true")
    args = parser.parse_args()
    started = time.time()
    run(args.price_start, args.workers, args.download_only, args.compute_only)
    print(f"elapsed_s {round(time.time() - started)}", flush=True)


if __name__ == "__main__":
    main()
