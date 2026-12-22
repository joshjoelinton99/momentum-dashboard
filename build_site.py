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

CATALOG_PATH = ROOT / "data" / "research_catalog.json"
HOME_PAGE_NOTE = "Long and short books, the daily US screener, and the research pages are on the home page."
PUBLISHED_PAGES = {
    "breakout_dashboard.html",
    "breadth.html",
    "short.html",
    "long.html",
    "screener.html",
}

MOMENTUM_LINKS = {
    "market_breadth_dashboard.html": "breadth.html",
    "momentum_long.html": "long.html",
    "momentum_pullback.html": "short.html",
    "analysis_library.html": "index.html#research",
}

NAV_ITEMS = (
    ("index.html", "Home"),
    ("screener.html", "Screen"),
    ("breadth.html", "Breadth"),
    ("long.html", "Long"),
    ("short.html", "Short"),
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
        HOME_PAGE_NOTE,
    )
    text = text.replace(
        "Long and short books, the daily US screener, and the research library are on the home page.",
        HOME_PAGE_NOTE,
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


def _plain(fragment: str) -> str:
    text = re.sub(r"<[^>]+>", "", fragment)
    for _ in range(3):
        unescaped = html.unescape(text)
        if unescaped == text:
            break
        text = unescaped
    return re.sub(r"\s+", " ", text).strip()


def normalize_href(href: str) -> str:
    href = html.unescape(href).strip()
    if href.startswith("./"):
        href = href[2:]
    if href.startswith("output/reports/"):
        href = "reports/" + href[len("output/reports/") :]
    elif href.startswith("output/"):
        href = href[len("output/") :]
    swaps = {
        "market_breadth_dashboard.html": "breadth.html",
        "momentum_pullback.html": "short.html",
        "momentum_long.html": "long.html",
    }
    return swaps.get(href, href)


def published_href(href: str) -> str | None:
    href = normalize_href(href).split("#", 1)[0].split("?", 1)[0]
    if href.startswith("reports/") and href.endswith(".html") and ".." not in href:
        return href
    if href in PUBLISHED_PAGES:
        return href
    return None


def parse_library(text: str) -> dict:
    """Turn the Futu analysis library into folder groups for the home page."""
    text = drop_local_files(text)
    updated = ""
    stamp = re.search(r"Updated ([0-9]{4}-[0-9]{2}-[0-9]{2})", text)
    if stamp:
        updated = stamp.group(1)
    meta: dict = {}
    meta_match = re.search(r"const folderMeta = (\{.*?\});", text)
    if meta_match:
        try:
            loaded = json.loads(meta_match.group(1))
        except json.JSONDecodeError:
            loaded = {}
        if isinstance(loaded, dict):
            meta = loaded
    names = {
        fid: _plain(name)
        for fid, name in re.findall(r'data-folder="([^"]+)"><span class="folder-name">([^<]*)</span>', text)
    }
    order: list[str] = []
    for fid in re.findall(r'<button[^>]*data-folder="([^"]+)"', text):
        if fid.startswith("__") or fid in order:
            continue
        order.append(fid)
    grouped: dict[str, list[dict]] = {fid: [] for fid in order}
    article_re = re.compile(
        r'<article class="card" data-folder="(?P<folder>[^"]+)" data-id="(?P<id>[^"]+)"(?P<body>[\s\S]*?)</article>'
    )
    for match in article_re.finditer(text):
        body = match.group("body")
        title_match = re.search(r"<h2>([\s\S]*?)</h2>", body)
        summary_match = re.search(r'<p class="summary">([\s\S]*?)</p>', body)
        title = _plain(title_match.group(1)) if title_match else match.group("id")
        summary = _plain(summary_match.group(1)) if summary_match else ""
        tags = [_plain(tag) for tag in re.findall(r'<span class="tag">([\s\S]*?)</span>', body)]
        href = None
        for raw in re.findall(r'<a[^>]+href="([^"]+)"', body):
            href = published_href(raw)
            if href:
                break
        item = {"id": match.group("id"), "title": title, "summary": summary, "tags": tags, "href": href}
        grouped.setdefault(match.group("folder"), []).append(item)
        if match.group("folder") not in order:
            order.append(match.group("folder"))
    folders = []
    for fid in order:
        items = grouped.get(fid) or []
        if not items:
            continue
        info = meta.get(fid) if isinstance(meta.get(fid), dict) else {}
        folders.append(
            {
                "id": fid,
                "name": (info or {}).get("name") or names.get(fid) or fid,
                "description": (info or {}).get("description") or "",
                "items": items,
            }
        )
    return {"updated": updated, "folders": folders}


def load_catalog() -> dict:
    if not CATALOG_PATH.exists():
        return {"updated": "", "folders": []}
    try:
        payload = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {"updated": "", "folders": []}
    return payload if isinstance(payload, dict) else {"updated": "", "folders": []}


def refresh_catalog(source: str | None) -> dict:
    if source and '<article class="card"' in source:
        catalog = parse_library(source)
        if any(folder.get("items") for folder in catalog.get("folders") or []):
            CATALOG_PATH.parent.mkdir(parents=True, exist_ok=True)
            CATALOG_PATH.write_text(json.dumps(catalog, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            return catalog
    return load_catalog()


def library_source() -> str | None:
    fresh = LOCAL_OUTPUT / "analysis_library.html"
    if fresh.exists():
        text = drop_local_files(fresh.read_text(encoding="utf-8"))
        text = text.replace("market_breadth_dashboard.html", "breadth.html")
        text = text.replace("momentum_pullback.html", "short.html")
        text = text.replace("momentum_long.html", "long.html")
        return text
    current = SITE / "library.html"
    if not current.exists():
        return None
    text = current.read_text(encoding="utf-8")
    if '<article class="card"' in text:
        return text
    return None


def _search_blob(item: dict) -> str:
    parts = [item.get("title") or "", item.get("summary") or "", " ".join(item.get("tags") or [])]
    return html.escape(" ".join(parts).lower())


def study_row(item: dict) -> str:
    title = html.escape(item.get("title") or "Study")
    summary = html.escape(item.get("summary") or "")
    blob = _search_blob(item)
    href = item.get("href") or ""
    if href:
        return (
            f'<a class="study" href="{html.escape(href)}" data-search="{blob}">'
            f"<strong>{title}</strong><em>{summary}</em></a>"
        )
    return (
        f'<div class="study note" data-search="{blob}">'
        f"<strong>{title}</strong><em>{summary}</em>"
        f'<span class="desk">No phone page — the files stay on the computer.</span></div>'
    )


def catalog_html(catalog: dict) -> str:
    blocks = []
    for folder in catalog.get("folders") or []:
        items = folder.get("items") or []
        if not items:
            continue
        description = folder.get("description") or ""
        blurb = f'<p class="blurb">{html.escape(description)}</p>' if description else ""
        rows = "".join(study_row(item) for item in items)
        blocks.append(
            f'<details class="folder" id="research-{html.escape(str(folder.get("id") or ""))}">'
            f'<summary><span>{html.escape(folder.get("name") or "Studies")}<em>{len(items)}</em></span>'
            f'<i aria-hidden="true">›</i></summary>{blurb}{rows}</details>'
        )
    updated = catalog.get("updated") or ""
    when = f'<p class="catalog-when">Catalog updated {html.escape(pretty_day(updated))}</p>' if updated else ""
    return f"""{when}
    <input id="study-search" class="study-search" type="search" placeholder="Search studies and dividend notes" aria-label="Search studies and dividend notes" autocomplete="off"/>
    <div class="shelf" id="study-shelf">
      {"".join(blocks)}
    </div>
    <p class="empty" id="study-empty" hidden>Nothing matches that search.</p>
    <script>
    (function () {{
      var input = document.getElementById("study-search");
      var shelf = document.getElementById("study-shelf");
      var empty = document.getElementById("study-empty");
      if (!input || !shelf) return;
      input.addEventListener("input", function () {{
        var q = input.value.trim().toLowerCase();
        var any = false;
        shelf.querySelectorAll("details.folder").forEach(function (folder) {{
          var shown = 0;
          folder.querySelectorAll("[data-search]").forEach(function (row) {{
            var ok = !q || (row.getAttribute("data-search") || "").indexOf(q) !== -1;
            row.hidden = !ok;
            if (ok) shown += 1;
          }});
          folder.hidden = shown === 0;
          folder.open = !!q && shown > 0;
          if (shown) any = true;
        }});
        if (empty) empty.hidden = any;
      }});
    }})();
    </script>"""


def featured_html() -> str:
    groups = []
    for heading, links in FEATURED:
        items = []
        for href, title, note in links:
            items.append(f'<a href="{href}"><strong>{html.escape(title)}</strong><em>{html.escape(note)}</em></a>')
        groups.append(f'<div class="group"><h3>{html.escape(heading)}</h3>{"".join(items)}</div>')
    return f'<div class="studies">{"".join(groups)}</div>'


def research_html(catalog: dict | None) -> str:
    folders = (catalog or {}).get("folders") or []
    if any(folder.get("items") for folder in folders):
        return catalog_html(catalog or {})
    return featured_html()


def library_redirect_html() -> str:
    return """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8"/>
  <meta name="viewport" content="width=device-width, initial-scale=1"/>
  <meta http-equiv="refresh" content="0; url=./"/>
  <link rel="canonical" href="./"/>
  <title>Research library</title>
  <script>location.replace("./");</script>
</head>
<body>
  <p><a href="./">Open the dashboard</a></p>
</body>
</html>
"""


def retarget_library_links(text: str) -> str:
    text = text.replace('href="../analysis_library.html"', 'href="../index.html#research"')
    text = text.replace('href="analysis_library.html"', 'href="index.html#research"')
    text = text.replace('href="../library.html"', 'href="../index.html#research"')
    text = text.replace('href="library.html"', 'href="index.html#research"')
    text = text.replace("← Analysis library", "← Home")
    text = text.replace("← Research library", "← Home")
    return text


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


def index_html(momentum_date: str, payload: dict | None, catalog: dict | None = None) -> str:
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

    if catalog is None:
        catalog = load_catalog()
    studies = research_html(catalog)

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
    a.entry {{
      display: block;
      text-decoration: none;
      background: var(--card);
      border: 1px solid var(--line);
      border-radius: 14px;
      padding: 14px;
      margin-top: 8px;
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
    .catalog-when {{ margin: 0; color: var(--muted); font-size: 0.82rem; }}
    .study-search {{
      width: 100%;
      margin-top: 10px;
      border: 1px solid var(--line);
      background: var(--card);
      color: var(--ink);
      border-radius: 12px;
      padding: 12px 14px;
      font-size: 16px;
      min-height: 48px;
    }}
    .study-search::placeholder {{ color: var(--muted); }}
    .shelf {{ display: grid; gap: 8px; margin-top: 10px; }}
    details.folder {{
      background: var(--card);
      border: 1px solid var(--line);
      border-radius: 14px;
      padding: 0 14px 2px;
    }}
    details.folder summary {{
      list-style: none;
      cursor: pointer;
      min-height: 52px;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      font-weight: 700;
    }}
    details.folder summary::-webkit-details-marker {{ display: none; }}
    details.folder summary span em {{
      margin-left: 8px;
      color: var(--muted);
      font-style: normal;
      font-weight: 650;
      font-size: 0.82rem;
    }}
    details.folder summary i {{
      display: inline-block;
      color: var(--muted);
      font-style: normal;
      font-size: 1.3rem;
      line-height: 1;
    }}
    details.folder[open] summary i {{ transform: rotate(90deg); }}
    .blurb {{ margin: 0 0 8px; color: var(--muted); font-size: 0.86rem; line-height: 1.4; }}
    .study {{
      display: block;
      text-decoration: none;
      padding: 10px 0;
      border-top: 1px solid var(--line);
      min-height: 44px;
    }}
    .study strong {{ display: block; font-size: 0.98rem; }}
    .study em {{ display: block; margin-top: 2px; color: var(--muted); font-style: normal; font-size: 0.82rem; line-height: 1.35; }}
    .study .desk {{ display: block; margin-top: 4px; color: var(--muted); font-size: 0.75rem; }}
    .empty {{ margin: 10px 0 0; color: var(--muted); font-size: 0.9rem; }}
    [hidden] {{ display: none !important; }}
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

    <h2 id="research">Research &amp; studies</h2>
    <a class="entry" href="{html.escape(KNOWLEDGE_BASE_URL)}" target="_blank" rel="noopener"><span class="private">Private</span><strong>Momentum Trading Knowledge Base</strong><em>Private playbook — Minervini, O'Neil, Livermore, J Law &amp; Martin Luk notes</em></a>
    {studies}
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


def patch_existing_pages() -> None:
    for name in ("long.html", "short.html", "breadth.html"):
        path = SITE / name
        if not path.exists():
            continue
        text = path.read_text(encoding="utf-8")
        updated = install_nav(retarget_library_links(text), name)
        if name == "breadth.html":
            updated = updated.replace(" The Futu screener is not on this page.", "")
            updated = updated.replace(
                "Long and short books, and the rest of the research, are on the home page. The Futu screener stays on the computer.",
                HOME_PAGE_NOTE,
            )
            updated = updated.replace(
                "Long and short books, the daily US screener, and the research library are on the home page.",
                HOME_PAGE_NOTE,
            )
        if updated != text:
            path.write_text(updated, encoding="utf-8")
    reports = SITE / "reports"
    if not reports.is_dir():
        return
    for page in reports.glob("*.html"):
        text = page.read_text(encoding="utf-8")
        updated = retarget_library_links(text)
        if updated != text:
            page.write_text(updated, encoding="utf-8")


def copy_static() -> None:
    if not LOCAL_OUTPUT.is_dir():
        return
    breadth = LOCAL_OUTPUT / "market_breadth_dashboard.html"
    if breadth.exists():
        (SITE / "breadth.html").write_text(
            breadth_for_phone(breadth.read_text(encoding="utf-8")),
            encoding="utf-8",
        )
    breakout = LOCAL_OUTPUT / "breakout_dashboard.html"
    if breakout.exists():
        (SITE / "breakout_dashboard.html").write_text(
            retarget_library_links(breakout.read_text(encoding="utf-8")),
            encoding="utf-8",
        )
    reports = LOCAL_OUTPUT / "reports"
    if reports.is_dir():
        dest = SITE / "reports"
        if dest.exists():
            shutil.rmtree(dest)
        shutil.copytree(reports, dest)
        for page in dest.glob("*.html"):
            text = retarget_library_links(page.read_text(encoding="utf-8"))
            page.write_text(text, encoding="utf-8")


def main() -> None:
    SITE.mkdir(parents=True, exist_ok=True)
    if (LOCAL_OUTPUT / "momentum_long.html").exists():
        output = LOCAL_OUTPUT
    else:
        output = ROOT / "output"
    if (output / "momentum_long.html").exists():
        write_momentum(output)
    source = library_source()
    copy_static()
    catalog = refresh_catalog(source)
    patch_existing_pages()
    payload = load_screener()
    (SITE / "index.html").write_text(index_html(momentum_as_of(), payload, catalog), encoding="utf-8")
    page_payload = dict(payload or {})
    history = history_for_page(load_count_history())
    if history:
        page_payload["count_history"] = history
    (SITE / "screener.html").write_text(render_screener(page_payload or None), encoding="utf-8")
    if any(folder.get("items") for folder in catalog.get("folders") or []):
        (SITE / "library.html").write_text(library_redirect_html(), encoding="utf-8")
    write_brand_assets()
    print(f"Wrote {SITE / 'index.html'}, {SITE / 'screener.html'}, and {SITE / 'library.html'}")


if __name__ == "__main__":
    main()
