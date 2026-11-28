"""Instagram adapter — scrapes @sound_of_lisbon posts for event announcements.

Uses session cookies (no password). Cookies live in instagram_cookies.json.
When the scraper returns 401 or 0 results after previously working, the session
has expired — log into the burner account in Chrome, re-export the cookies, and
update instagram_cookies.json.

Parse strategy: each post caption is scanned for a date pattern, then a time,
venue, and title are extracted heuristically. Posts with no parseable date are
skipped — they're usually general aesthetic posts, not event announcements.
"""
import json
import re
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import unquote

import requests

from models import Event
import config
from .base import Scraper

COOKIES_PATH = Path(__file__).parent.parent / "instagram_cookies.json"
IG_ACCOUNT = "sound_of_lisbon"
IG_APP_ID = "936619743392459"
MAX_POSTS = 50

# Known Lisbon venues — used to extract venue from caption text
VENUES = [
    "Lux Frágil", "Lux Fragil", "Musicbox", "Music Box",
    "ZDB", "Galeria Zé dos Bois", "Crew Hassan", "Bairro Alto Hotel",
    "Hot Clube", "Hot Club", "B.Leza", "Titanic Sur Mer",
    "Ministerium Club", "Ministerium", "Silk Club", "Silk",
    "Sabotage Club", "Sabotage", "Europa Club", "Europa",
    "Template", "Damas", "Village Underground", "VU Lisboa",
    "CCB", "Culturgest", "Rio Maravilha", "Jardim das Cerejas",
    "Enclave", "Lounge", "Foxtrot", "Bar da Máfia", "Musa",
    "Arroz Estudios", "Arroz Estúdios", "LX Factory", "LxFactory",
    "Solar dos Presuntos", "Fado em Nós", "A Tasca do Chico",
    "Brotérias", "Casa do Alentejo", "Lisboa ao Vivo",
    "Hard Club Lisboa", "Forum Lisboa", "Sala Tejo",
]

MONTHS_MAP = {
    "january": 1, "february": 2, "march": 3, "april": 4,
    "may": 5, "june": 6, "july": 7, "august": 8,
    "september": 9, "october": 10, "november": 11, "december": 12,
    "janeiro": 1, "fevereiro": 2, "março": 3, "abril": 4,
    "maio": 5, "junho": 6, "julho": 7, "agosto": 8,
    "setembro": 9, "outubro": 10, "novembro": 11, "dezembro": 12,
    "jan": 1, "feb": 2, "mar": 3, "apr": 4,
    "jun": 6, "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12,
    "set": 9, "out": 10, "dez": 12,
}


class InstagramScraper(Scraper):
    name = "instagram"

    def fetch(self):
        cookies = _load_cookies()
        if not cookies:
            print("  [instagram] no cookies — add sessionid/csrftoken to instagram_cookies.json")
            return []

        session = requests.Session()
        session.cookies.set("sessionid", cookies["sessionid"], domain=".instagram.com")
        session.cookies.set("csrftoken", cookies["csrftoken"], domain=".instagram.com")
        session.headers.update({
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/124.0.0.0 Safari/537.36"
            ),
            "X-IG-App-ID": IG_APP_ID,
            "X-CSRFToken": cookies["csrftoken"],
            "Referer": "https://www.instagram.com/",
            "Accept": "application/json",
            "Accept-Language": "en-GB,en;q=0.9,pt;q=0.8",
        })

        # Strategy 1: JSON API (fast, but rate-limited for new accounts)
        nodes = _fetch_via_api(session)
        # Strategy 2: HTML page parse (slower, more reliable)
        if nodes is None:
            nodes = _fetch_via_html(session)
        if nodes is None:
            return []

        events, skipped = [], 0
        for node in nodes[:MAX_POSTS]:
            ev = _parse_post(node)
            if ev:
                events.append(ev)
            else:
                skipped += 1

        print(f"  [instagram] {len(events)} events from {len(nodes)} posts ({skipped} no date/OOW)")
        return events


# ---------------------------------------------------------------------------
# Helpers (module-level so they're easy to unit-test)
# ---------------------------------------------------------------------------

def _fetch_via_api(session):
    """Try the JSON API endpoint. Returns list of nodes or None on failure."""
    url = f"https://www.instagram.com/api/v1/users/web_profile_info/?username={IG_ACCOUNT}"
    try:
        r = session.get(url, timeout=20)
    except Exception as e:
        print(f"  [instagram] api request failed: {e}")
        return None
    if r.status_code == 401:
        print("  [instagram] 401 — session expired; re-export cookies from Chrome")
        return None
    if r.status_code != 200:
        print(f"  [instagram] api HTTP {r.status_code}, trying HTML fallback…")
        return None
    try:
        data = r.json()
        edges = (data.get("data", {}).get("user", {})
                     .get("edge_owner_to_timeline_media", {})
                     .get("edges", []))
        nodes = [e.get("node", {}) for e in edges]
        print(f"  [instagram] api: {len(nodes)} posts")
        return nodes if nodes else None
    except Exception:
        return None


def _fetch_via_html(session):
    """Fetch profile HTML page and extract post nodes from embedded JSON blobs."""
    from bs4 import BeautifulSoup
    url = f"https://www.instagram.com/{IG_ACCOUNT}/"
    try:
        r = session.get(url, timeout=25)
    except Exception as e:
        print(f"  [instagram] html request failed: {e}")
        return None
    if r.status_code != 200:
        print(f"  [instagram] html HTTP {r.status_code}")
        return None

    r.encoding = "utf-8"
    soup = BeautifulSoup(r.text, "lxml")

    # Instagram embeds data in <script type="application/json" data-sjs> tags
    # Search all script text for shortcode patterns
    nodes = []
    seen = set()
    for script in soup.find_all("script"):
        text = script.string or ""
        if '"shortcode"' not in text:
            continue
        # Find all shortcode-bearing JSON objects
        for m in re.finditer(r'\{"shortcode"\s*:\s*"([A-Za-z0-9_-]+)"', text):
            sc = m.group(1)
            if sc in seen:
                continue
            seen.add(sc)
            # Extract the surrounding object (best-effort: grab up to 2000 chars)
            start = m.start()
            chunk = text[max(0, start - 200):start + 1800]
            node = _extract_node_from_chunk(chunk, sc)
            if node:
                nodes.append(node)

    print(f"  [instagram] html: {len(nodes)} posts found")
    return nodes if nodes else None


def _extract_node_from_chunk(chunk, shortcode):
    """Best-effort extraction of a post node dict from a JSON fragment."""
    # Extract timestamp
    ts_m = re.search(r'"taken_at_timestamp"\s*:\s*(\d+)', chunk)
    ts = int(ts_m.group(1)) if ts_m else None

    # Extract caption
    cap_m = re.search(r'"text"\s*:\s*"((?:[^"\\]|\\.)*)"', chunk)
    caption = cap_m.group(1).replace("\\n", "\n").replace('\\"', '"') if cap_m else ""

    # Extract display url
    img_m = re.search(r'"display_url"\s*:\s*"(https?://[^"]+)"', chunk)
    image = img_m.group(1) if img_m else None

    return {
        "shortcode": shortcode,
        "taken_at_timestamp": ts,
        "edge_media_to_caption": {"edges": [{"node": {"text": caption}}]} if caption else {"edges": []},
        "display_url": image,
    }


def _load_cookies():
    if not COOKIES_PATH.exists():
        return None
    try:
        raw = json.loads(COOKIES_PATH.read_text(encoding="utf-8"))
        # URL-decode values in case they were pasted URL-encoded
        return {k: unquote(v) for k, v in raw.items()}
    except Exception as e:
        print(f"  [instagram] failed to read cookies: {e}")
        return None


def _parse_post(node):
    shortcode = node.get("shortcode", "")
    url = f"https://www.instagram.com/p/{shortcode}/" if shortcode else ""
    ts = node.get("taken_at_timestamp")
    post_date = datetime.utcfromtimestamp(ts).strftime("%Y-%m-%d") if ts else None

    caption_edges = node.get("edge_media_to_caption", {}).get("edges", [])
    caption = caption_edges[0]["node"]["text"] if caption_edges else ""
    if not caption:
        return None

    event_date = _extract_date(caption, post_date)
    if not event_date:
        return None
    if not (config.DATE_FROM.isoformat() <= event_date <= config.DATE_TO.isoformat()):
        return None

    event_time = _extract_time(caption)

    # Title: first meaningful line, stripped of hashtags/mentions
    title = _extract_title(caption)

    venue = _extract_venue(caption)

    image = node.get("thumbnail_src") or node.get("display_url") or None

    return Event(
        source="instagram",
        source_id=shortcode or url,
        title=title,
        start_date=event_date,
        start_time=event_time,
        venue=venue,
        city="Lisbon",
        url=url,
        image=image,
        category="Instagram",
    )


def _extract_date(text, fallback=None):
    # ISO: 2026-07-12
    m = re.search(r'\b(202[5-9]-\d{2}-\d{2})\b', text)
    if m:
        return m.group(1)

    # DD/MM/YYYY or DD.MM.YYYY
    m = re.search(r'\b(\d{1,2})[./](\d{1,2})[./](202[5-9])\b', text)
    if m:
        try:
            return datetime.strptime(f"{m.group(1)}/{m.group(2)}/{m.group(3)}", "%d/%m/%Y").strftime("%Y-%m-%d")
        except ValueError:
            pass

    # "12 July 2026" / "12 de Julho"
    pattern = r'\b(\d{1,2})\s+(?:de\s+)?(' + '|'.join(MONTHS_MAP.keys()) + r')\b(?:\s+(202[5-9]))?'
    m = re.search(pattern, text, re.IGNORECASE)
    if m:
        day, month_str, year_str = int(m.group(1)), m.group(2).lower(), m.group(3)
        num = MONTHS_MAP.get(month_str)
        if num:
            year = int(year_str) if year_str else datetime.now().year
            try:
                d = datetime(year, num, day)
                ds = d.strftime("%Y-%m-%d")
                if ds >= config.DATE_FROM.isoformat():
                    return ds
                # Try next year if the computed date is already past
                d = datetime(year + 1, num, day)
                return d.strftime("%Y-%m-%d")
            except ValueError:
                pass

    return fallback


def _extract_time(text):
    m = re.search(r'\b(\d{1,2})[h:](\d{2})?\b', text, re.IGNORECASE)
    if m:
        h = int(m.group(1))
        mins = m.group(2) or "00"
        if 0 <= h <= 23:
            return f"{h:02d}:{mins}"
    return None


def _extract_title(caption):
    # Take first non-empty, non-hashtag-only line
    for line in caption.splitlines():
        line = line.strip()
        if not line:
            continue
        cleaned = re.sub(r'[#@]\S+', '', line).strip()
        if len(cleaned) > 4:
            return cleaned[:80]
    return caption[:60]


def _extract_venue(text):
    text_lower = text.lower()
    for v in VENUES:
        if v.lower() in text_lower:
            return v
    return None
