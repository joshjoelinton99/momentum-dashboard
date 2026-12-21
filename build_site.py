"""Build the phone site: momentum books, the daily US screen, and research.

Breadth here is the Yahoo advance/decline, moving-average, new-high, and
volatility charts. The daily US screen is published as site/screener.html
from data/screener/latest.json.
"""

from __future__ import annotations

import html
import json
import math
import re
import shutil
import struct
import zlib
from datetime import datetime
from pathlib import Path

from screener_history import history_for_page, load_count_history
from screener_page import render_screener

ROOT = Path(__file__).resolve().parent
SITE = ROOT / "site"
LOCAL_OUTPUT = ROOT.parent / "output"
SCREENER_LATEST = ROOT / "data" / "screener" / "latest.json"

# Private Grok Bot page. Linked only — the notes themselves stay off this repo.
KNOWLEDGE_BASE_URL = (
    "https://cursor.com/canvas/store-2586cc42-4e12-4205-901e-0a60cc1e5adf/"
    "d63eac9c-84af-4f2c-9f01-c7839e6028ca"
)

MOMENTUM_LINKS = {
    "market_breadth_dashboard.html": "breadth.html",
    "momentum_long.html": "long.html",
    "momentum_pullback.html": "short.html",
    "analysis_library.html": "library.html",
}

NAV_ITEMS = (
    ("index.html", "Home"),
    ("screener.html", "Screen"),
    ("breadth.html", "Breadth"),
    ("long.html", "Long"),
    ("short.html", "Short"),
    ("library.html", "Research"),
)

FEATURED = (
    (
        "Crash path",
        (
            ("reports/crash-then-rebound.html", "Crash then huge rebound", "A one-day crash and the next-day rip"),
            ("reports/crash-rebound-fade.html", "Crash → rebound → fade", "Crash, rip, then a down day"),
            ("reports/crash-rebound-double-fade.html", "Crash → rebound → double fade", "Crash, rip, then two down days"),
        ),
    ),
    (
        "Market structure",
        (
            ("reports/ma-extension.html", "MA extension", "How far below the moving averages, and what followed"),
        ),
    ),
)

NAV_RE = re.compile(r'<div class="topnav">.*?</div>', re.DOTALL)


def rewrite_names(text: str) -> str:
    for old, new in MOMENTUM_LINKS.items():
        text = text.replace(old, new)
    return text


def drop_local_files(text: str) -> str:
    return re.sub(
        r'<a href="file://[^"]*"([^>]*)>(.*?)</a>',
        r"<span\1>\2</span>",
        text,
        flags=re.DOTALL,
    )


def as_of(page: str) -> str:
    match = re.search(r"As of ([0-9]{4}-[0-9]{2}-[0-9]{2})", page)
    return match.group(1) if match else ""


def phone_nav(active: str) -> str:
    links = []
    for href, label in NAV_ITEMS:
        current = ' class="active"' if href == active else ""
        links.append(f'<a{current} href="{href}">{label}</a>')
    return '<div class="topnav">' + "".join(links) + "</div>"


def install_nav(text: str, active: str) -> str:
    if '<div class="topnav">' not in text:
        return text
    return NAV_RE.sub(phone_nav(active), text, count=1)


def breadth_for_phone(text: str) -> str:
    text = rewrite_names(text)
    text = install_nav(text, "breadth.html")
    text = re.sub(
        r"Weekly screener: \d+ runs\. Strongest Screener Stocks \(as of [^)]+\)\.",
        "",
        text,
    )
    text = text.replace(" The Futu screener is not on this page.", "")
    text = text.replace(
        "Long and short books, and the rest of the research, are on the home page. The Futu screener stays on the computer.",
        "Long and short books, the daily US screener, and the research library are on the home page.",
    )
    return text


def load_screener() -> dict | None:
    if not SCREENER_LATEST.exists():
        return None
    try:
        payload = json.loads(SCREENER_LATEST.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return None
    return payload if isinstance(payload, dict) else None


def momentum_as_of() -> str:
    if (LOCAL_OUTPUT / "momentum_long.html").exists():
        output = LOCAL_OUTPUT
    else:
        output = ROOT / "output"
    page = output / "momentum_long.html"
    if page.exists():
        found = as_of(page.read_text(encoding="utf-8"))
        if found:
            return found
    existing = SITE / "long.html"
    if existing.exists():
        return as_of(existing.read_text(encoding="utf-8"))
    return ""


def pretty_day(iso: str) -> str:
    try:
        day = datetime.strptime(iso, "%Y-%m-%d")
    except ValueError:
        return iso
    return f"{day.day} {day.strftime('%b %Y')}"


def pretty_hkt(iso: str) -> str:
    try:
        stamp = datetime.fromisoformat(iso)
    except ValueError:
        return iso
    hour = stamp.hour % 12 or 12
    ampm = "am" if stamp.hour < 12 else "pm"
    return f"{stamp.day} {stamp.strftime('%b')} {stamp.year}, {hour}:{stamp.minute:02d}{ampm} HKT"


def shortlist_count(payload: dict | None) -> int | None:
    if not payload:
        return None
    counts = payload.get("counts") or {}
    if counts.get("after_rs80_final") is not None:
        return int(counts["after_rs80_final"])
    names = payload.get("names") or []
    return sum(1 for row in names if (row.get("rs") or 0) >= 80 and (row.get("dv") or 0) >= 20_000_000)


def new_names(payload: dict | None) -> int:
    if not payload or not payload.get("previous_session"):
        return 0
    return sum(1 for row in payload.get("names") or [] if row.get("new80") and (row.get("rs") or 0) >= 80)


def phone_head(title: str, app_title: str) -> str:
    return f"""  <meta charset="utf-8"/>
  <meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover"/>
  <meta name="apple-mobile-web-app-capable" content="yes"/>
  <meta name="mobile-web-app-capable" content="yes"/>
  <meta name="apple-mobile-web-app-status-bar-style" content="default"/>
  <meta name="apple-mobile-web-app-title" content="{html.escape(app_title)}"/>
  <meta name="theme-color" content="#12382c"/>
  <title>{html.escape(title)}</title>
  <link rel="icon" href="favicon.svg" type="image/svg+xml"/>
  <link rel="apple-touch-icon" href="icon-180.png"/>
  <link rel="manifest" href="manifest.webmanifest"/>"""


def index_html(momentum_date: str, payload: dict | None) -> str:
    session = (payload or {}).get("session") or ""
    generated = (payload or {}).get("generated_at_hkt") or ""
    count = shortlist_count(payload)
    fresh = new_names(payload)
    session_line = f"US session {pretty_day(session)}" if session else ""
    if generated:
        updated = f"Updated {pretty_hkt(generated)}"
    elif session_line:
        updated = session_line
        session_line = ""
    elif momentum_date:
        updated = f"Momentum books through {pretty_day(momentum_date)}"
    else:
        updated = "Waiting for the next refresh"

    if session and count is not None:
        badges = f'<span class="badge">{html.escape(pretty_day(session))}</span><span class="badge">{count} names</span>'
        if fresh:
            badges += f'<span class="badge">{fresh} new</span>'
        screen_note = "Minervini trend template, relative strength, and 21 EMA state"
    else:
        badges = '<span class="badge">Not run yet</span>'
        screen_note = "Weekday US common stocks and ADRs. The first run fills this in."

    long_note = "Equity curve, monthly map, and candidates"
    if momentum_date:
        long_note += f" · through {pretty_day(momentum_date)}"

    daily = (
        ("long.html", "Long momentum rally", long_note, "long"),
        ("short.html", "Short momentum rally", "Equity curve, monthly map, and candidates", "short"),
        ("breadth.html", "Market breadth", "Advance/decline, moving averages, new highs, and volatility", "breadth"),
        ("breakout_dashboard.html", "Tight breakout journal", "Logged breakouts and how they followed through", "breakout"),
    )
    daily_html = []
    for href, title, note, kind in daily:
        daily_html.append(
            f'<a class="row {kind}" href="{href}"><span><strong>{html.escape(title)}</strong>'
            f'<em>{html.escape(note)}</em></span><i aria-hidden="true">›</i></a>'
        )

    groups = []
    for heading, links in FEATURED:
        items = []
        for href, title, note in links:
            items.append(
                f'<a href="{href}"><strong>{html.escape(title)}</strong><em>{html.escape(note)}</em></a>'
            )
        groups.append(f'<div class="group"><h3>{html.escape(heading)}</h3>{"".join(items)}</div>')

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
{phone_head("Momentum", "Momentum")}
  <style>
    :root {{
      --bg: #f3f6f4;
      --card: #ffffff;
      --ink: #14211c;
      --muted: #5c6b64;
      --line: #e1e7e3;
      --accent: #0f6e56;
      --good: #0c6b52;
      --bad: #9f2d2d;
      --blue: #1d4e89;
      --ink-soft: #24312c;
    }}
    @media (prefers-color-scheme: dark) {{
      :root {{
        --bg: #101614;
        --card: #1a2420;
        --ink: #e7f0eb;
        --muted: #a3b5ac;
        --line: #2c3b35;
        --accent: #3dbe8b;
        --good: #3dbe8b;
        --bad: #ff8d84;
        --blue: #8eb6ef;
        --ink-soft: #d5e4dc;
      }}
    }}
    * {{ box-sizing: border-box; }}
    html {{ -webkit-text-size-adjust: 100%; }}
    body {{
      margin: 0;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif;
      background: var(--bg);
      color: var(--ink);
    }}
    .page {{
      max-width: 720px;
      margin: 0 auto;
      padding: calc(22px + env(safe-area-inset-top)) 16px calc(40px + env(safe-area-inset-bottom));
    }}
    .kicker {{
      margin: 0;
      font-size: 0.72rem;
      letter-spacing: 0.08em;
      text-transform: uppercase;
      font-weight: 700;
      color: var(--accent);
    }}
    h1 {{ margin: 2px 0 0; font-size: 1.85rem; letter-spacing: -0.03em; }}
    .updated {{ margin: 6px 0 0; color: var(--muted); font-size: 0.92rem; line-height: 1.4; }}
    h2 {{
      margin: 28px 0 10px;
      font-size: 0.74rem;
      letter-spacing: 0.08em;
      text-transform: uppercase;
      color: var(--muted);
    }}
    a {{ color: inherit; }}
    a.hero {{
      display: flex;
      justify-content: space-between;
      gap: 12px;
      text-decoration: none;
      background: #12382c;
      color: #f4faf7;
      border-radius: 18px;
      padding: 16px 16px 15px;
      min-height: 96px;
    }}
    @media (prefers-color-scheme: dark) {{
      a.hero {{ background: #1c4d3c; }}
    }}
    a.hero strong {{ display: block; font-size: 1.2rem; margin-bottom: 4px; }}
    a.hero em {{ display: block; font-style: normal; color: rgba(244, 250, 247, 0.78); font-size: 0.9rem; line-height: 1.35; }}
    .badges {{ display: flex; flex-direction: column; align-items: flex-end; gap: 6px; flex: none; }}
    .badge {{
      background: rgba(255, 255, 255, 0.14);
      border-radius: 999px;
      padding: 4px 8px;
      font-size: 0.78rem;
      font-weight: 700;
      white-space: nowrap;
    }}
    a.row {{
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 12px;
      text-decoration: none;
      background: var(--card);
      border: 1px solid var(--line);
      border-radius: 14px;
      padding: 13px 14px;
      margin-top: 8px;
      min-height: 64px;
    }}
    a.row strong {{ display: block; font-size: 1.02rem; }}
    a.row em {{ display: block; margin-top: 2px; color: var(--muted); font-style: normal; font-size: 0.86rem; line-height: 1.35; }}
    a.row i {{ color: var(--muted); font-style: normal; font-size: 1.3rem; }}
    a.long {{ box-shadow: inset 3px 0 0 var(--good); }}
    a.short {{ box-shadow: inset 3px 0 0 var(--bad); }}
    a.breadth {{ box-shadow: inset 3px 0 0 var(--blue); }}
    a.breakout {{ box-shadow: inset 3px 0 0 var(--ink-soft); }}
    .pair {{ display: grid; gap: 8px; }}
    @media (min-width: 640px) {{
      .pair {{ grid-template-columns: 1fr 1fr; }}
    }}
    a.entry {{
      display: block;
      text-decoration: none;
      background: var(--card);
      border: 1px solid var(--line);
      border-radius: 14px;
      padding: 14px;
      min-height: 96px;
    }}
    a.entry strong {{ display: block; font-size: 1.05rem; margin: 6px 0 4px; }}
    a.entry em {{ display: block; color: var(--muted); font-style: normal; font-size: 0.86rem; line-height: 1.4; }}
    .private {{
      display: inline-block;
      font-size: 0.68rem;
      letter-spacing: 0.06em;
      text-transform: uppercase;
      font-weight: 700;
      color: #6a5420;
      background: #f4ead2;
      border-radius: 999px;
      padding: 3px 7px;
    }}
    @media (prefers-color-scheme: dark) {{
      .private {{ color: #f0e2bc; background: #3a3220; }}
    }}
    .studies {{
      margin-top: 12px;
      background: var(--card);
      border: 1px solid var(--line);
      border-radius: 14px;
      padding: 6px 14px 12px;
    }}
    .group + .group {{ border-top: 1px solid var(--line); margin-top: 4px; }}
    .group h3 {{
      margin: 12px 0 4px;
      font-size: 0.72rem;
      letter-spacing: 0.06em;
      text-transform: uppercase;
      color: var(--muted);
    }}
    .group a {{
      display: block;
      text-decoration: none;
      padding: 8px 0;
      min-height: 44px;
    }}
    .group a strong {{ display: block; font-size: 0.98rem; }}
    .group a em {{ display: block; color: var(--muted); font-style: normal; font-size: 0.82rem; margin-top: 1px; }}
  </style>
</head>
<body>
  <div class="page">
    <p class="kicker">Market pulse</p>
    <h1>Momentum</h1>
    <p class="updated">{html.escape(updated)}{("<br/>" + html.escape(session_line)) if session_line else ""}</p>

    <h2>Daily workflow</h2>
    <a class="hero" href="screener.html">
      <span><strong>Daily US screener</strong><em>{html.escape(screen_note)}</em></span>
      <span class="badges">{badges}</span>
    </a>
    {"".join(daily_html)}

    <h2>Research &amp; studies</h2>
    <div class="pair">
      <a class="entry" href="library.html"><strong>Research library</strong><em>Studies and the Hong Kong dividend pages</em></a>
      <a class="entry" href="{html.escape(KNOWLEDGE_BASE_URL)}" target="_blank" rel="noopener"><span class="private">Private</span><strong>Momentum Trading Knowledge Base</strong><em>Private playbook — Minervini, O'Neil, Livermore, J Law &amp; Martin Luk notes</em></a>
    </div>
    <div class="studies">
      {"".join(groups)}
    </div>
  </div>
</body>
</html>
"""


def _png(size: int) -> bytes:
    """Opaque green mark with a white sparkline. Safe to pin on an iPhone home screen."""

    def blend(distance: float, thick: float) -> tuple[int, int, int]:
        background = (18, 56, 44)
        ink = (244, 250, 247)
        if distance <= thick:
            return ink
        if distance >= thick + 1.15:
            return background
        mix = (distance - thick) / 1.15
        return tuple(int(ink[i] * (1 - mix) + background[i] * mix) for i in range(3))

    points = [(0.22, 0.70), (0.40, 0.56), (0.52, 0.62), (0.78, 0.30)]
    thick = max(3.2, size * 0.045)

    def dist_to_spark(x: float, y: float) -> float:
        best = min(math.hypot(x - px, y - py) for px, py in points)
        for (ax, ay), (bx, by) in zip(points, points[1:]):
            dx, dy = bx - ax, by - ay
            length = dx * dx + dy * dy
            if length == 0:
                continue
            t = max(0.0, min(1.0, ((x - ax) * dx + (y - ay) * dy) / length))
            best = min(best, math.hypot(x - (ax + t * dx), y - (ay + t * dy)))
        return best

    raw = bytearray()
    for y in range(size):
        raw.append(0)
        ny = (y + 0.5) / size
        for x in range(size):
            nx = (x + 0.5) / size
            raw.extend(blend(dist_to_spark(nx, ny) * size, thick))

    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(bytes(raw), 9)) + chunk(b"IEND", b"")


def write_brand_assets() -> None:
    SITE.mkdir(parents=True, exist_ok=True)
    (SITE / "favicon.svg").write_text(
        """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32">
  <rect width="32" height="32" rx="7" fill="#12382c"/>
  <path d="M7 22 L12 17 L16 20 L25 10" fill="none" stroke="#f4faf7" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/>
</svg>
""",
        encoding="utf-8",
    )
    (SITE / "icon-180.png").write_bytes(_png(180))
    (SITE / "icon-512.png").write_bytes(_png(512))
    manifest = {
        "name": "Momentum",
        "short_name": "Momentum",
        "start_url": "./index.html",
        "scope": "./",
        "display": "standalone",
        "background_color": "#f3f6f4",
        "theme_color": "#12382c",
        "icons": [
            {"src": "icon-180.png", "sizes": "180x180", "type": "image/png", "purpose": "any"},
            {"src": "icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any"},
        ],
    }
    (SITE / "manifest.webmanifest").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")


def write_momentum(output: Path) -> str:
    long_page = install_nav(rewrite_names((output / "momentum_long.html").read_text(encoding="utf-8")), "long.html")
    short_page = install_nav(rewrite_names((output / "momentum_pullback.html").read_text(encoding="utf-8")), "short.html")
    (SITE / "long.html").write_text(long_page, encoding="utf-8")
    (SITE / "short.html").write_text(short_page, encoding="utf-8")
    return as_of(long_page)


def patch_existing_nav() -> None:
    for name in ("long.html", "short.html", "breadth.html"):
        path = SITE / name
        if not path.exists():
            continue
        text = path.read_text(encoding="utf-8")
        updated = install_nav(text, name)
        if name == "breadth.html":
            updated = updated.replace(" The Futu screener is not on this page.", "")
            updated = updated.replace(
                "Long and short books, and the rest of the research, are on the home page. The Futu screener stays on the computer.",
                "Long and short books, the daily US screener, and the research library are on the home page.",
            )
        if updated != text:
            path.write_text(updated, encoding="utf-8")


def copy_static() -> None:
    if not LOCAL_OUTPUT.is_dir():
        return
    library = LOCAL_OUTPUT / "analysis_library.html"
    if library.exists():
        text = drop_local_files(library.read_text(encoding="utf-8"))
        text = text.replace("market_breadth_dashboard.html", "breadth.html")
        text = text.replace("momentum_pullback.html", "short.html")
        text = text.replace("momentum_long.html", "long.html")
        (SITE / "library.html").write_text(text, encoding="utf-8")
    breadth = LOCAL_OUTPUT / "market_breadth_dashboard.html"
    if breadth.exists():
        (SITE / "breadth.html").write_text(
            breadth_for_phone(breadth.read_text(encoding="utf-8")),
            encoding="utf-8",
        )
    breakout = LOCAL_OUTPUT / "breakout_dashboard.html"
    if breakout.exists():
        (SITE / "breakout_dashboard.html").write_text(
            breakout.read_text(encoding="utf-8"),
            encoding="utf-8",
        )
    reports = LOCAL_OUTPUT / "reports"
    if reports.is_dir():
        dest = SITE / "reports"
        if dest.exists():
            shutil.rmtree(dest)
        shutil.copytree(reports, dest)
        for page in dest.glob("*.html"):
            text = page.read_text(encoding="utf-8")
            text = text.replace("../analysis_library.html", "../library.html")
            page.write_text(text, encoding="utf-8")


def main() -> None:
    SITE.mkdir(parents=True, exist_ok=True)
    if (LOCAL_OUTPUT / "momentum_long.html").exists():
        output = LOCAL_OUTPUT
    else:
        output = ROOT / "output"
    if (output / "momentum_long.html").exists():
        write_momentum(output)
    copy_static()
    patch_existing_nav()
    payload = load_screener()
    (SITE / "index.html").write_text(index_html(momentum_as_of(), payload), encoding="utf-8")
    page_payload = dict(payload or {})
    history = history_for_page(load_count_history())
    if history:
        page_payload["count_history"] = history
    (SITE / "screener.html").write_text(render_screener(page_payload or None), encoding="utf-8")
    write_brand_assets()
    print(f"Wrote {SITE / 'index.html'} and {SITE / 'screener.html'}")


if __name__ == "__main__":
    main()
