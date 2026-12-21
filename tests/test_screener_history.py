"""Pass-count history: same rules as the live screen, plus the page chart."""

from __future__ import annotations

import datetime as dt
import unittest

import numpy as np

import screener_history as history
import us_daily_screen as screen
from screener_page import render_screener


def _bars(closes: list[float], volume: float = 1_000_000) -> list[list]:
    bars = []
    day = dt.date(2024, 1, 2)
    for close in closes:
        while day.weekday() >= 5:
            day += dt.timedelta(days=1)
        bars.append([day.isoformat(), close * 1.01, close * 0.99, close, volume])
        day += dt.timedelta(days=1)
    return bars


def _assert_close(actual, expected, label: str) -> None:
    assert np.isfinite(actual) and np.isfinite(expected), label
    assert abs(actual - expected) <= 1e-6 + 1e-8 * abs(expected), f"{label}: {actual} != {expected}"


def test_features_match_the_live_metrics():
    closes = [40 + i * 0.35 for i in range(280)]
    bars = _bars(closes)
    features = history.features_from_ohlcv(
        [bar[1] for bar in bars],
        [bar[2] for bar in bars],
        [bar[3] for bar in bars],
        [bar[4] for bar in bars],
    )
    for index in (126, 189, 220, 252, len(bars) - 1):
        prefix = bars[: index + 1]
        row = screen.metrics(prefix, prefix[-1][0])
        assert row is not None
        for key in ("ma50", "ma150", "ma200", "ma200_21ago", "hi52", "lo52", "dv20", "rs_raw"):
            expected = row[key]
            actual = features[key][index]
            if expected is None:
                assert not np.isfinite(actual), f"{key} @{index} should be missing"
            else:
                _assert_close(actual, expected, f"{key} @{index}")
        assert bool(features["trend"][index]) is screen.passes_trend(row)


def test_downtrend_fails_on_the_same_bar_as_the_live_screen():
    closes = [400 - i * 0.7 for i in range(260)]
    bars = _bars(closes)
    features = history.features_from_ohlcv(
        [bar[1] for bar in bars],
        [bar[2] for bar in bars],
        [bar[3] for bar in bars],
        [bar[4] for bar in bars],
    )
    row = screen.metrics(bars, bars[-1][0])
    assert row is not None
    assert bool(features["trend"][-1]) is False
    assert screen.passes_trend(row) is False


def test_rank_matches_the_live_percentile_including_ties():
    rng = np.random.default_rng(21)
    for _ in range(30):
        values = rng.normal(size=40)
        if rng.random() < 0.7:
            values[rng.integers(0, 40, size=6)] = values[0]
        got = history.percentile_ranks(values)
        assert got == screen.pct_rank(values.tolist())
    assert history.percentile_ranks([1.0]) == [1]
    assert history.percentile_ranks([]) == []


def test_session_count_uses_the_default_screen_and_the_toggles():
    # Three names in one cross-section. Only the leader clears RS >= 80 and $20M.
    closes = [50 + i * 0.5 for i in range(260)]
    leader = _bars(closes, volume=200_000)
    middle = _bars([50 + i * 0.05 for i in range(260)], volume=200_000)
    quiet = _bars([90 - i * 0.02 for i in range(260)], volume=100)
    rows = []
    for bars in (leader, middle, quiet):
        features = history.features_from_ohlcv(
            [bar[1] for bar in bars],
            [bar[2] for bar in bars],
            [bar[3] for bar in bars],
            [bar[4] for bar in bars],
        )
        rows.append(features)
    counts = history.session_counts(
        [row["rs_raw"][-1] for row in rows],
        [True, True, True],
        [True, True, True],
        [bool(row["trend"][-1]) for row in rows],
        [row["dv20"][-1] for row in rows],
    )
    assert counts["rs80"] == 1
    assert counts["rs70"] == 1
    assert counts["dv50"] == 0
    assert counts["rs70_dv100"] == 0
    assert leader[-1][3] * 200_000 >= 20e6


def test_truncated_listings_wait_for_a_full_year_inside_the_download():
    assert history.truncated_history("1997-01-02")
    assert history.truncated_history("1997-01-14")
    assert not history.truncated_history("1998-06-01")
    assert history.min_rs_index(True) == 252
    assert history.min_pass_index(True) == 252
    assert history.min_rs_index(False) == 126
    assert history.min_pass_index(False) == 220


def test_live_count_replaces_a_backfill_and_a_backfill_does_not_replace_live():
    store = history.empty_history()
    assert history.upsert_count(store, {"date": "2026-12-18", "source": "backfill", "rs80": 10, "rs70": 12})
    assert history.upsert_count(store, {"date": "2026-12-18", "source": "live", "rs80": 296, "rs70": 306})
    assert store["series"][0]["rs80"] == 296
    assert store["series"][0]["source"] == "live"
    assert not history.upsert_count(store, {"date": "2026-12-18", "source": "backfill", "rs80": 10, "rs70": 12})
    assert store["series"][0]["rs80"] == 296
    assert history.upsert_count(store, {"date": "2026-12-17", "source": "backfill", "rs80": 280, "rs70": 290})
    assert [row["date"] for row in store["series"]] == ["2026-12-17", "2026-12-18"]


def test_live_point_reads_the_sensitivity_the_screen_already_computed():
    point = history.live_point_from_snapshot({
        "session": "2026-12-18",
        "dollar_volume_sensitivity": {
            "20": {"rs80": 296, "rs70": 306},
            "50": {"rs80": 211, "rs70": 221},
            "100": {"rs80": 160, "rs70": 165},
        },
    })
    assert point["source"] == "live"
    assert point["rs80"] == 296
    assert point["dv50"] == 211
    assert point["rs70_dv100"] == 165


def test_moving_averages_are_ten_and_twenty_one_sessions():
    values = list(range(1, 31))
    ma10 = history.session_sma(values, 10)
    ma21 = history.session_sma(values, 21)
    assert ma10[8] is None and ma10[9] == sum(range(1, 11)) / 10
    assert ma21[19] is None
    assert abs(ma21[-1] - sum(range(10, 31)) / 21) < 1e-9
    assert history.MA_WINDOWS == (10, 21)


def test_screener_page_charts_the_count_and_both_averages():
    rows = []
    day = dt.date(2026, 11, 2)
    while len(rows) < 30:
        if day.weekday() < 5:
            offset = len(rows)
            rows.append({
                "date": day.isoformat(),
                "source": "backfill",
                "rs80": 100 + offset,
                "rs70": 120 + offset,
                "dv50": 70 + offset,
                "dv100": 40 + offset,
                "rs70_dv50": 80 + offset,
                "rs70_dv100": 50 + offset,
            })
        day += dt.timedelta(days=1)
    columnar = history.history_for_page({"series": rows, "ma_windows": [10, 21], "note": history.NOTE})
    page = render_screener({
        "session": rows[-1]["date"],
        "names": [{
            "ticker": "NVDA", "name": "NVIDIA", "price": 180, "rs": 99, "dv": 80_000_000,
            "mcap": 3e12, "mcap_unknown": False, "from_high": -3.2, "above_low": 90,
            "vs_ema21": 1.2, "ema21": "pullback", "luk": "Leading", "new80": True, "new70": True,
        }],
        "counts": {"after_rs80_final": rows[-1]["rs80"]},
        "count_history": columnar,
    })
    now, sub = history.default_readout(columnar)
    assert "Passing each day" in page
    assert now in page
    assert "10-day average" in sub and "21-day average" in sub
    assert sub in page
    assert "id=\"history-chart\"" in page
    assert "RS ≥ 70" in page and "$50M+" in page and "$100M+" in page
    assert "Delisted stocks are not in the history" in page
    assert "10-day and 21-day" in page
    assert str(rows[-1]["rs80"]) in page
    assert 'id="history" hidden' not in page


def test_page_without_history_keeps_the_list():
    page = render_screener({
        "session": "2026-12-18",
        "names": [{
            "ticker": "NVDA", "name": "NVIDIA", "price": 180, "rs": 99, "dv": 80_000_000,
            "mcap": 3e12, "mcap_unknown": False, "from_high": -1, "above_low": 10,
            "vs_ema21": 1, "ema21": "above", "luk": "Leading", "new80": False, "new70": False,
        }],
    })
    assert 'id="history" hidden' in page
    assert "NVDA" in page
    assert "RS ≥ 80" in page


def test_daily_workflow_commits_the_count_history():
    workflow = (history.ROOT / ".github" / "workflows" / "update.yml").read_text(encoding="utf-8")
    assert "data/screener/count_history.json" in workflow
    assert "us_daily_screen.py" in workflow


def load_tests(loader, tests, pattern):
    suite = unittest.TestSuite()
    module = globals()
    for name in sorted(module):
        if name.startswith("test_"):
            suite.addTest(unittest.FunctionTestCase(module[name], description=name))
    return suite
