"""Shotgun.live adapter — server-rendered event listing for Lisbon (no JS needed).

The page groups event cards under shared <h2> date headings ("Fri 7 Aug") —
the date is NOT repeated inside each card, only the time is ("| 8:00 PM"). We
walk <h2>/<a> tags in document order, tracking the active heading date, and
stop once we hit the "Artists to see" / "Popular organizers" / "Cities near"
sections that follow the event list (irrelevant recommendation content).

Within each card, the innermost ("leaf") divs — those with no nested <div> of
their own — hold the atomic fields in a fixed order: venue, "| H:MM AM/PM",
price, then one div per genre chip (a trailing "+ N" leaf means N more hidden
genres, not a real tag).

Pagination is cumulative: ?page=N re-renders more days server-side each step
up. We stop once a page's headings run past DATE_TO or two pages add nothing new.
"""
import re
from datetime import date

from bs4 import BeautifulSoup

from models import Event
import config
from .base import Scraper

BASE_URL = "https://shotgun.live"
LISBON_PATH = "/en/cities/lisbon"
PAGE_STEP = 4
MAX_PAGE = 24

STOP_HEADINGS = {"Artists to see in Lisbon", "Popular organizers in Lisbon", "Cities near Lisbon"}

MONTHS = {m: i + 1 for i, m in enumerate(
    ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
     "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"])}

HEADING_RE = re.compile(r'^[A-Za-z]{3}\s+(\d{1,2})\s+([A-Za-z]{3})$')
TIME_RE = re.compile(r'^\|\s*(\d{1,2}):(\d{2})\s*([AP]M)$')
PRICE_RE = re.compile(r'^(€[\d.,]+|Free)$', re.IGNORECASE)
SOLD_OUT_CHIPS = {"waiting list", "sold out"}


class ShotgunScraper(Scraper):
    name = "shotgun"

    def fetch(self):
        events, seen_ids = [], set()
        prev_card_count = 0

        for page in range(1, MAX_PAGE + 1, PAGE_STEP):
            url = f"{BASE_URL}{LISBON_PATH}?page={page}"
            r = self.get(url)
            if r is None or r.status_code != 200:
                print(f"  [shotgun] page {page} HTTP {getattr(r, 'status_code', '?')}")
                break

            soup = BeautifulSoup(r.text, "lxml")
            page_events, card_count = self._walk_page(soup)
            if card_count <= prev_card_count:
                break
            prev_card_count = card_count

            newest_date = None
            for ev in page_events:
                if ev.source_id in seen_ids:
                    continue
                seen_ids.add(ev.source_id)
                if newest_date is None or ev.start_date > newest_date:
                    newest_date = ev.start_date
                if config.DATE_FROM.isoformat() <= ev.start_date <= config.DATE_TO.isoformat():
                    events.append(ev)

            if newest_date and newest_date > config.DATE_TO.isoformat():
                break

        print(f"  [shotgun] {len(events)} events in window ({len(seen_ids)} cards seen)")
        return events

    @classmethod
    def _walk_page(cls, soup):
        items = soup.find_all(["h2", "a"])
        current_date = None
        events = []
        card_count = 0

        for it in items:
            if it.name == "h2":
                heading = it.get_text(" ", strip=True)
                if heading in STOP_HEADINGS:
                    break
                m = HEADING_RE.match(heading)
                current_date = cls._resolve_heading_date(m) if m else None
                continue

            href = it.get("href", "")
            if "/events/" not in href:
                continue
            card_count += 1
            if current_date is None:
                continue
            ev = cls._parse_card(it, current_date)
            if ev:
                events.append(ev)

        return events, card_count

    @staticmethod
    def _resolve_heading_date(m):
        day, mon_abbr = int(m.group(1)), m.group(2)
        month = MONTHS.get(mon_abbr)
        if not month:
            return None
        today = date.today()
        try:
            d = date(today.year, month, day)
        except ValueError:
            return None
        if d < today:
            d = date(today.year + 1, month, day)
        return d.isoformat()

    @staticmethod
    def _parse_card(a, event_date):
        href = a.get("href", "")
        slug = href.rstrip("/").split("/events/")[-1]
        if not slug:
            return None

        img = a.find("img")
        title = ((img.get("alt") if img else "") or "").strip()
        if not title:
            return None

        leaves = [d for d in a.find_all("div")
                  if d.find("div") is None and d.get_text(strip=True)]
        leaf_texts = [d.get_text(" ", strip=True) for d in leaves]
        if leaf_texts and leaf_texts[0] == title:
            leaf_texts = leaf_texts[1:]

        venue = leaf_texts[0] if leaf_texts else None

        time_str = next((t for t in leaf_texts if TIME_RE.match(t)), None)
        start_time = None
        if time_str:
            tm = TIME_RE.match(time_str)
            hour, minute, ampm = int(tm.group(1)), tm.group(2), tm.group(3)
            if ampm.upper() == "PM" and hour != 12:
                hour += 12
            elif ampm.upper() == "AM" and hour == 12:
                hour = 0
            start_time = f"{hour:02d}:{minute}"

        price = next((t for t in leaf_texts if PRICE_RE.match(t)), None)

        # "Waiting list" / "Sold out" is availability, not a genre: sold-out cards
        # show it in the chip row and carry no price.
        sold_out = any(t.lower() in SOLD_OUT_CHIPS for t in leaf_texts)
        genre_chips = [t for t in leaf_texts
                       if t not in (venue, time_str, price) and not t.startswith("+")
                       and t.lower() not in SOLD_OUT_CHIPS]
        if sold_out and not price:
            price = "Sold out"

        return Event(
            source="shotgun",
            source_id=slug,
            title=title,
            start_date=event_date,
            start_time=start_time,
            venue=venue,
            city="Lisbon",
            category=", ".join(genre_chips) if genre_chips else None,
            url=f"{BASE_URL}/en/events/{slug}",
            price=price,
        )
