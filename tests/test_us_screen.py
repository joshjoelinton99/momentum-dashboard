"""Criteria and page checks for the daily US screen. No network."""

from __future__ import annotations

import datetime as dt
import unittest
from zoneinfo import ZoneInfo

import build_site
import us_daily_screen as screen
from screener_page import render_screener

NY = ZoneInfo("America/New_York")


def _bars(closes: list[float]) -> list[list]:
    bars = []
    day = dt.date(2024, 1, 2)
    for close in closes:
        while day.weekday() >= 5:
            day += dt.timedelta(days=1)
        bars.append([day.isoformat(), close * 1.01, close * 0.99, close, 1_000_000])
        day += dt.timedelta(days=1)
    return bars


def test_rank_is_1_to_99_and_respects_order():
    ranks = screen.pct_rank([1.0, 5.0, 3.0, 5.0])
    assert ranks[1] == ranks[3]
    assert ranks[1] > ranks[2] > ranks[0]
    assert min(ranks) >= 1 and max(ranks) <= 99
    ends = screen.pct_rank(list(range(50)))
    assert ends[0] == 1
    assert ends[-1] == 99


def test_rising_stock_passes_the_trend_template():
    closes = [50 + i * 0.8 for i in range(260)]
    row = screen.metrics(_bars(closes), _bars(closes)[-1][0])
    assert row is not None
    row["market_cap"] = 2e9
    row["in_mcap_list"] = True
    row["mcap_status"] = "known"
    assert screen.passes_price(row)
    assert screen.passes_mcap(row)
    assert screen.passes_dv(row)
    assert screen.passes_trend(row)
    assert screen.luk_tier(row) == "Leading"
    assert screen.ema21_code(row) == "above"


def test_downtrend_fails_the_trend_template():
    closes = [400 - i * 0.7 for i in range(260)]
    row = screen.metrics(_bars(closes), _bars(closes)[-1][0])
    assert row is not None
    assert not screen.passes_trend(row)
    assert screen.ema21_code(row) == "below"
    assert screen.luk_tier(row) == "Lagging"


def test_pullback_stays_within_3_percent_of_the_21_ema():
    closes = [100 + i * 0.4 for i in range(240)]
    last = screen.metrics(_bars(closes), _bars(closes)[-1][0])
    assert last is not None
    # Park the last close 1% above the 21 EMA without rebuilding the whole average.
    last["pct_vs_ema21"] = 1.0
    assert screen.ema21_code(last) == "pullback"
    last["pct_vs_ema21"] = 4.0
    assert screen.ema21_code(last) == "above"
    last["ema50"] = last["price"] + 1
    last["ema150"] = last["price"] - 1
    assert screen.luk_tier(last) == "Mediocre"


def test_unknown_market_cap_keeps_a_liquid_name():
    row = {"market_cap": None, "in_mcap_list": False, "mcap_status": "unknown (not in >=1bn screener, lookup empty)"}
    assert screen.passes_mcap(row)
    row["mcap_status"] = "below 1bn or unknown (not in >=1bn screener)"
    assert not screen.passes_mcap(row)
    row = {"market_cap": 5e8, "in_mcap_list": False, "mcap_status": "known (lookup)"}
    assert not screen.passes_mcap(row)


def test_session_cutoff_waits_for_the_close():
    before = dt.datetime(2026, 12, 21, 15, 59, tzinfo=NY)  # Monday, before the close
    after = dt.datetime(2026, 12, 21, 16, 30, tzinfo=NY)
    saturday = dt.datetime(2026, 12, 19, 12, 0, tzinfo=NY)
    assert screen.completed_session_cutoff(before) == "2026-12-18"
    assert screen.completed_session_cutoff(after) == "2026-12-21"
    assert screen.completed_session_cutoff(saturday) == "2026-12-18"


def test_dropped_names_are_the_ones_missing_today():
    previous = {"AAA": {"ticker": "AAA", "name": "Aaa", "rs": 91, "price": 10}, "BBB": {"ticker": "BBB", "name": "Bbb", "rs": 88, "price": 12}}
    gone = screen.dropped_rows(previous, {"BBB"})
    assert [row["ticker"] for row in gone] == ["AAA"]


def test_home_page_groups_studies_and_links_the_private_playbook():
    catalog = {
        "updated": "2026-11-25",
        "folders": [
            {
                "id": "event-studies",
                "name": "Event Studies",
                "description": "Forward-return studies.",
                "items": [
                    {
                        "id": "crash-rebound-double-fade",
                        "title": "Crash → rebound → double fade",
                        "summary": "Crash, rip, then two down days",
                        "tags": ["crash"],
                        "href": "reports/crash-rebound-double-fade.html",
                    }
                ],
            },
            {
                "id": "hk-dividend",
                "name": "HK Dividend Equity",
                "description": "High-yield Hong Kong names.",
                "items": [
                    {
                        "id": "ndx-rally-below-ma50",
                        "title": "NDX +3% Rally Below MA50",
                        "summary": "Forward returns after that rally.",
                        "tags": ["NDX"],
                        "href": None,
                    }
                ],
            },
        ],
    }
    page = build_site.index_html("2026-11-20", {
        "session": "2026-12-19",
        "generated_at_hkt": "2026-12-20T06:42:00+08:00",
        "previous_session": "2026-12-18",
        "counts": {"after_rs80_final": 42},
        "names": [{"rs": 90, "dv": 30_000_000, "new80": True}, {"rs": 70, "dv": 30_000_000, "new80": True}],
    }, catalog)
    assert page.count("crash-rebound-double-fade.html") == 1
    assert "The Futu screener is not here" not in page
    assert 'href="library.html"' not in page
    assert "Daily workflow" in page
    assert "Daily US screener" in page
    assert "42 names" in page
    assert "1 new" in page
    assert "Momentum Trading Knowledge Base" in page
    assert build_site.KNOWLEDGE_BASE_URL in page
    assert 'target="_blank"' in page
    assert 'rel="noopener"' in page
    assert "Private" in page
    assert "apple-mobile-web-app-capable" in page
    assert "apple-mobile-web-app-title" in page
    assert 'rel="manifest"' in page
    assert "Tight breakout journal" in page
    assert "HK Dividend Equity" in page
    assert "<details" in page
    assert "No phone page" in page
    assert page.index("Daily US screener") < page.index("Momentum Trading Knowledge Base")
    assert page.index("Momentum Trading Knowledge Base") < page.index("crash-rebound-double-fade.html")
    assert page.index("Daily workflow") < page.index('id="research"')


def test_home_page_without_a_catalog_still_lists_featured_studies():
    page = build_site.index_html("2026-11-20", None, {"folders": []})
    assert "Daily workflow" in page
    assert "crash-rebound-double-fade.html" in page
    assert 'href="library.html"' not in page
    assert "Momentum Trading Knowledge Base" in page


def test_library_parse_keeps_report_links_and_desk_notes():
    sample = """
    <button type="button" class="folder" data-folder="soxx"><span class="folder-name">SOXX / Semiconductors</span></button>
    <article class="card" data-folder="soxx" data-id="soxx-gap-fill">
      <h2><a href="output/reports/soxx-gap-fill.html">SOXX Range Gap Fill</a></h2>
      <p class="summary">Gap fills over the last 100 sessions.</p>
      <span class="tag">SOXX</span>
      <a href="soxx_gap_fill.csv">CSV</a>
    </article>
    <article class="card" data-folder="macros" data-id="jpy-carry">
      <h2>JPY Carry / JGB Yields vs Equities</h2>
      <p class="summary">Carry shocks versus equity returns.</p>
      <a href="jpy_carry_equity_summary.csv">Summary CSV</a>
    </article>
    <script>const folderMeta = {"soxx": {"name": "SOXX / Semiconductors", "description": "Gap studies."}, "macros": {"name": "Macro Overlays", "description": "Cross-asset studies."}};</script>
    """
    catalog = build_site.parse_library(sample)
    by_id = {item["id"]: item for folder in catalog["folders"] for item in folder["items"]}
    assert by_id["soxx-gap-fill"]["href"] == "reports/soxx-gap-fill.html"
    assert by_id["soxx-gap-fill"]["tags"] == ["SOXX"]
    assert by_id["jpy-carry"]["href"] is None
    assert [folder["id"] for folder in catalog["folders"]] == ["soxx", "macros"]


def test_saved_catalog_covers_the_phone_reports():
    catalog = build_site.load_catalog()
    items = [item for folder in catalog["folders"] for item in folder["items"]]
    assert len(items) >= 61
    hrefs = {item["href"] for item in items if item.get("href")}
    reports = {f"reports/{path.name}" for path in (build_site.SITE / "reports").glob("*.html")}
    assert reports <= hrefs
    assert any(item["id"] == "hk-dividend-pack" for item in items)
    assert any(item["id"] == "0941-china-mobile-dividend" for item in items)
    assert any(item["href"] is None and item["summary"] for item in items)


def test_library_redirect_and_report_back_links():
    page = build_site.library_redirect_html()
    assert 'url=./' in page
    assert 'href="./"' in page
    retargeted = build_site.retarget_library_links('<a href="../library.html">← Analysis library</a>')
    assert 'href="../index.html#research"' in retargeted
    assert "← Home" in retargeted
    assert "library.html" not in retargeted


def test_screener_page_embeds_filters_and_market_context():
    page = render_screener({
        "session": "2026-12-19",
        "generated_at_hkt": "2026-12-20T06:42:00+08:00",
        "market_context": {"SPY": {"price": 500, "above_ma50": True, "above_ma200": False, "pct_from_high": -2.5}},
        "names": [{
            "ticker": "NVDA", "name": "NVIDIA", "price": 180, "rs": 99, "dv": 80_000_000,
            "mcap": 3e12, "mcap_unknown": False, "from_high": -3.2, "above_low": 90,
            "vs_ema21": 1.2, "ema21": "pullback", "luk": "Leading", "new80": True, "new70": True,
        }],
        "short_list": [{"ticker": "NVDA"}],
        "counts": {"after_rs80_final": 1},
    })
    assert "NVDA" in page
    assert "RS ≥ 80" in page and "RS ≥ 70" in page
    assert "$20M+" in page and "$50M+" in page and "$100M+" in page
    assert "Pulling back" in page
    assert "New only" in page
    assert "apple-mobile-web-app-title" in page
    assert "US Screen" in page
    assert "<script id=\"payload\"" in page


def load_tests(loader, tests, pattern):
    suite = unittest.TestSuite()
    module = globals()
    for name in sorted(module):
        if name.startswith("test_"):
            suite.addTest(unittest.FunctionTestCase(module[name]))
    return suite
