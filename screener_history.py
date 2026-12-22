"""Daily pass-count history for the US momentum screen.

The live screen in us_daily_screen.py appends one session each weekday.
backfill_screen_counts.py fills earlier sessions by replaying the same
price, dollar-volume, trend-template, and relative-strength rules.

Two limits are structural and are stored with the series:

* Market cap is today's Yahoo cap scaled by the split-adjusted close.
  Issuance and buybacks are not in that ratio, and there is no point-in-time cap.
* The universe is today's listed common stocks and ADRs. Delisted names are
  absent, and relative strength is ranked inside that surviving universe.
"""

from __future__ import annotations

import datetime as dt
import json
import math
import os
from pathlib import Path

import numpy as np

import us_daily_screen as screen

ROOT = Path(__file__).resolve().parent
COUNT_HISTORY_PATH = ROOT / "data" / "screener" / "count_history.json"

MA_WINDOWS = (10, 21)
COUNT_KEYS = ("rs80", "rs70", "dv50", "dv100", "rs70_dv50", "rs70_dv100")
# rs80 / rs70 are the $20M dollar-volume screen. The other keys keep RS and the
# higher dollar-volume floors the page already offers as toggles.
COUNT_SPEC = (
    ("rs80", 80, 20e6),
    ("rs70", 70, 20e6),
    ("dv50", 80, 50e6),
    ("dv100", 80, 100e6),
    ("rs70_dv50", 70, 50e6),
    ("rs70_dv100", 70, 100e6),
)

# Downloaded history is cut off at this day. A name whose first bar falls inside
# the next two weeks is treated as truncated, and it is not scored until the
# full 12-month RS window sits inside the download. An IPO after that is scored
# with the same shorter-history fallback the live screen uses.
PRICE_START = "1997-01-01"
FULL_WINDOW = 252
TRUNCATION_GAP_DAYS = 14

NOTE = (
    "Same price, dollar-volume, trend-template, and relative-strength rules as the live screen. "
    "Market cap is today's cap scaled by the split-adjusted price, so share-count changes are missed. "
    "Delisted stocks are not in the history, and relative strength is ranked among names that are still listed. "
    "The 10-day and 21-day lines are averages of the daily count. "
    "Each new session from the daily run replaces that day with the live count."
)


def truncated_history(first_day: str, price_start: str = PRICE_START) -> bool:
    """True when the first bar is the start of the download rather than a listing."""
    first = dt.date.fromisoformat(first_day)
    start = dt.date.fromisoformat(price_start)
    return first <= start + dt.timedelta(days=TRUNCATION_GAP_DAYS)


def min_rs_index(truncated: bool) -> int:
    """First bar index that may enter the relative-strength pool."""
    return FULL_WINDOW if truncated else 126


def min_pass_index(truncated: bool) -> int:
    """First bar index that may pass the trend template."""
    return FULL_WINDOW if truncated else 220


def _rolling_mean(values: np.ndarray, window: int) -> np.ndarray:
    out = np.full(len(values), np.nan, dtype=np.float64)
    if len(values) < window:
        return out
    cumulative = np.cumsum(values, dtype=np.float64)
    out[window - 1] = cumulative[window - 1] / window
    if len(values) > window:
        out[window:] = (cumulative[window:] - cumulative[:-window]) / window
    return out


def _rolling_min(values: np.ndarray, window: int) -> np.ndarray:
    """Min of the last `window` bars, or of every bar so far when fewer exist.

    Matches metrics(): the 52-week low uses min(252, n) bars ending today.
    """
    out = np.full(len(values), np.nan, dtype=np.float64)
    if len(values) == 0:
        return out
    from collections import deque

    index: deque[int] = deque()
    for i, value in enumerate(values):
        while index and index[0] <= i - window:
            index.popleft()
        while index and values[index[-1]] >= value:
            index.pop()
        index.append(i)
        out[i] = values[index[0]]
    return out


def _rolling_max(values: np.ndarray, window: int) -> np.ndarray:
    out = np.full(len(values), np.nan, dtype=np.float64)
    if len(values) == 0:
        return out
    from collections import deque

    index: deque[int] = deque()
    for i, value in enumerate(values):
        while index and index[0] <= i - window:
            index.popleft()
        while index and values[index[-1]] <= value:
            index.pop()
        index.append(i)
        out[i] = values[index[0]]
    return out


def _rs_raw(close: np.ndarray) -> np.ndarray:
    """Same weighted 3/6/9/12-month score as metrics(), including the short-history fallback."""
    out = np.full(len(close), np.nan, dtype=np.float64)

    def perf(k: int) -> np.ndarray:
        result = np.full(len(close), np.nan, dtype=np.float64)
        if len(close) <= k:
            return result
        previous = close[:-k]
        with np.errstate(divide="ignore", invalid="ignore"):
            change = close[k:] / previous - 1
        change[~np.isfinite(previous) | (previous <= 0)] = np.nan
        result[k:] = change
        return result

    p3, p6, p9, p12 = perf(63), perf(126), perf(189), perf(252)
    full = np.isfinite(p12)
    nine = ~full & np.isfinite(p9)
    six = ~full & ~nine & np.isfinite(p6)
    out[full] = 0.4 * p3[full] + 0.2 * p6[full] + 0.2 * p9[full] + 0.2 * p12[full]
    out[nine] = (0.4 * p3[nine] + 0.2 * p6[nine] + 0.2 * p9[nine]) / 0.8
    out[six] = (0.4 * p3[six] + 0.2 * p6[six]) / 0.6
    return out


def features_from_ohlcv(high, low, close, volume) -> dict[str, np.ndarray]:
    """Per-bar inputs to the screen. Index i uses only bars 0..i, same as metrics()."""
    high = np.asarray(high, dtype=np.float64)
    low = np.asarray(low, dtype=np.float64)
    close = np.asarray(close, dtype=np.float64)
    volume = np.asarray(volume, dtype=np.float64)
    ma50 = _rolling_mean(close, 50)
    ma150 = _rolling_mean(close, 150)
    ma200 = _rolling_mean(close, 200)
    ma200_21ago = np.full(len(close), np.nan, dtype=np.float64)
    if len(close) > 21:
        ma200_21ago[21:] = ma200[:-21]
    hi52 = _rolling_max(high, 252)
    lo52 = _rolling_min(low, 252)
    dv20 = _rolling_mean(close * volume, 20)
    trend = np.isfinite(ma50) & np.isfinite(ma150) & np.isfinite(ma200) & np.isfinite(ma200_21ago)
    trend &= np.isfinite(hi52) & np.isfinite(lo52)
    trend &= close > ma50
    trend &= close > ma150
    trend &= close > ma200
    trend &= ma50 > ma150
    trend &= ma50 > ma200
    trend &= ma150 > ma200
    trend &= ma200 > ma200_21ago
    trend &= close >= 0.75 * hi52
    trend &= close >= 1.30 * lo52
    return {
        "ma50": ma50,
        "ma150": ma150,
        "ma200": ma200,
        "ma200_21ago": ma200_21ago,
        "hi52": hi52,
        "lo52": lo52,
        "dv20": dv20,
        "rs_raw": _rs_raw(close),
        "trend": trend,
        "price_ok": close >= screen.PRICE_MIN,
    }


def percentile_ranks(values: list[float] | np.ndarray) -> list[int]:
    """Percentile rank 1..99. Same result as us_daily_screen.pct_rank."""
    array = np.asarray(values, dtype=np.float64)
    n = int(array.size)
    if n == 0:
        return []
    order = np.argsort(array, kind="mergesort")
    ordered = array[order]
    average = np.empty(n, dtype=np.float64)
    start = 0
    while start < n:
        stop = start + 1
        while stop < n and ordered[stop] == ordered[start]:
            stop += 1
        # 1-based average rank of this tie group. Positions start..stop-1.
        average[order[start:stop]] = (start + (stop - 1)) / 2 + 1
        start = stop
    scaled = 1 + 98 * (average - 1) / max(1, n - 1)
    rounded = np.rint(scaled).astype(int)
    np.clip(rounded, 1, 99, out=rounded)
    return rounded.tolist()


def session_counts(rs_raw, price_ok, mcap_ok, trend_ok, dv20) -> dict[str, int]:
    """Pass counts for one session. rs_raw may be nan when a name is not in the pool."""
    rs_raw = np.asarray(rs_raw, dtype=np.float64)
    price_ok = np.asarray(price_ok, dtype=bool)
    mcap_ok = np.asarray(mcap_ok, dtype=bool)
    trend_ok = np.asarray(trend_ok, dtype=bool)
    dv20 = np.asarray(dv20, dtype=np.float64)
    pool = np.isfinite(rs_raw)
    ranks = np.zeros(rs_raw.shape, dtype=int)
    if pool.any():
        ranked = percentile_ranks(rs_raw[pool])
        ranks[pool] = ranked
    liquid_trend = price_ok & mcap_ok & trend_ok & np.isfinite(dv20) & pool
    counts = {}
    for key, rs_min, floor in COUNT_SPEC:
        counts[key] = int((liquid_trend & (dv20 >= floor) & (ranks >= rs_min)).sum())
    return counts


def session_sma(values: list[float] | list[int], window: int) -> list[float | None]:
    """Simple average of the last `window` sessions. Earlier points are None."""
    out: list[float | None] = []
    total = 0.0
    for i, value in enumerate(values):
        total += float(value)
        if i >= window:
            total -= float(values[i - window])
        out.append(total / window if i >= window - 1 else None)
    return out


def format_average(value: float | None) -> str | None:
    """One decimal, half away from zero, matching Math.round on the page."""
    if value is None:
        return None
    scaled = math.floor(float(value) * 10 + 0.5 + 1e-8)
    if scaled % 10 == 0:
        return str(scaled // 10)
    return f"{scaled // 10}.{abs(scaled) % 10}"


def pretty_day(iso: str) -> str:
    try:
        day = dt.date.fromisoformat(iso)
    except ValueError:
        return iso
    return f"{day.day} {day.strftime('%b %Y')}"


def empty_history() -> dict:
    return {
        "version": 1,
        "ma_windows": list(MA_WINDOWS),
        "price_start": PRICE_START,
        "note": NOTE,
        "first_date": None,
        "last_date": None,
        "anchor_check": None,
        "coverage": None,
        "series": [],
    }


def _write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, indent=1) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def load_count_history(path: Path | None = None) -> dict | None:
    path = path or COUNT_HISTORY_PATH
    if not path.exists():
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return None
    if not isinstance(payload, dict) or not isinstance(payload.get("series"), list):
        return None
    return payload


def save_count_history(payload: dict, path: Path | None = None) -> None:
    path = path or COUNT_HISTORY_PATH
    series = payload.get("series") or []
    payload["first_date"] = series[0]["date"] if series else None
    payload["last_date"] = series[-1]["date"] if series else None
    payload["sessions"] = len(series)
    _write_json(path, payload)


def _point_values(point: dict) -> dict:
    values = {}
    for key in COUNT_KEYS:
        if point.get(key) is None:
            continue
        values[key] = int(point[key])
    return values


def upsert_count(history: dict, point: dict) -> bool:
    """Insert or replace one session.

    A live point replaces a backfill. A backfill does not replace a live point.
    Returns True when the stored series changed.
    """
    date = point.get("date")
    source = point.get("source") or "backfill"
    if not date:
        return False
    incoming = {"date": date, "source": source, **_point_values(point)}
    series = history.setdefault("series", [])
    for index, existing in enumerate(series):
        if existing.get("date") != date:
            continue
        if existing.get("source") == "live" and source != "live":
            return False
        if existing == incoming:
            return False
        series[index] = incoming
        return True
    series.append(incoming)
    series.sort(key=lambda row: row["date"])
    return True


def live_point_from_snapshot(latest: dict) -> dict | None:
    """The pass counts the live screen already computed for this session."""
    session = latest.get("session")
    sensitivity = latest.get("dollar_volume_sensitivity") or {}
    if not session or "20" not in sensitivity:
        counts = latest.get("counts") or {}
        if not session or counts.get("after_rs80_final") is None:
            return None
        return {
            "date": session,
            "source": "live",
            "rs80": int(counts["after_rs80_final"]),
            "rs70": int(counts["rs70_variant"]) if counts.get("rs70_variant") is not None else None,
        }
    point = {"date": session, "source": "live"}
    floors = (("20", "rs80", "rs70"), ("50", "dv50", "rs70_dv50"), ("100", "dv100", "rs70_dv100"))
    for floor, rs80_key, rs70_key in floors:
        block = sensitivity.get(floor) or {}
        if block.get("rs80") is not None:
            point[rs80_key] = int(block["rs80"])
        if block.get("rs70") is not None:
            point[rs70_key] = int(block["rs70"])
    return point


def append_live_snapshot(latest: dict, path: Path | None = None) -> bool:
    """Record the live session. Backfilled days already in the file stay put."""
    point = live_point_from_snapshot(latest)
    if point is None:
        return False
    path = path or COUNT_HISTORY_PATH
    history = load_count_history(path) or empty_history()
    changed = upsert_count(history, point)
    anchor = history.get("anchor_check") or {}
    if anchor.get("date") == point["date"]:
        live_values = _point_values(point)
        if anchor.get("live") != live_values:
            anchor["live"] = live_values
            history["anchor_check"] = anchor
            changed = True
    if changed:
        save_count_history(history, path)
    return changed


def history_for_page(history: dict | None) -> dict | None:
    """Columnar series embedded in the screener page."""
    if not history or not history.get("series"):
        return None
    rows = [row for row in history["series"] if row.get("date")]
    if not rows:
        return None
    columns = {key: [] for key in COUNT_KEYS}
    dates = []
    for row in rows:
        dates.append(row["date"])
        for key in COUNT_KEYS:
            columns[key].append(int(row[key]) if row.get(key) is not None else None)
    windows = [int(value) for value in (history.get("ma_windows") or MA_WINDOWS)]
    averages = {f"ma{window}": session_sma(columns["rs80"], window) for window in windows}
    last_averages = {}
    for window in windows:
        last_averages[str(window)] = format_average(averages[f"ma{window}"][-1])
    first = dates[0]
    return {
        "ma": windows,
        "dates": dates,
        "note": history.get("note") or NOTE,
        "first": first,
        "last": dates[-1],
        "last_label": pretty_day(dates[-1]),
        "first_label": pretty_day(first),
        "last_rs80": columns["rs80"][-1],
        "last_averages": last_averages,
        **columns,
    }


def default_readout(columnar: dict) -> tuple[str, str]:
    """Headline and moving-average line for the default RS ≥ 80, $20M series."""
    count = columnar.get("last_rs80")
    label = columnar.get("last_label") or ""
    headline = f"{label} · {count} passing" if label else f"{count} passing"
    parts = []
    averages = columnar.get("last_averages") or {}
    for window in columnar.get("ma") or MA_WINDOWS:
        text = averages.get(str(window))
        if text is not None:
            parts.append(f"{window}-day average {text}")
    return headline, " · ".join(parts)
