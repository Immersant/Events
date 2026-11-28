"""Viral Agenda adapter — parses the Lisbon agenda HTML.

Each event is an <li class="viral-event"> carrying ISO datetimes in
data-date-start / data-date-end plus data-id / data-url. Nested elements
give title, venue (place), category, hour, image.
"""
from bs4 import BeautifulSoup

from models import Event
import config
from .base import Scraper

BASE = "https://www.viralagenda.com"


class ViralAgendaScraper(Scraper):
    name = "viralagenda"

    def fetch(self):
        events, seen_ids = [], set()
        for cat in config.VA_CATEGORIES:
            for page in range(1, config.VA_MAX_PAGES + 1):
                url = f"{config.VA_BASE}/{cat}"
                if page > 1:
                    url += f"?page={page}"
                r = self.get(url)
                if r is None or r.status_code != 200:
                    break
                r.encoding = "utf-8"
                soup = BeautifulSoup(r.text, "lxml")
                cards = soup.select("li.viral-event")
                new = 0
                for li in cards:
                    eid = li.get("data-id")
                    if not eid or eid in seen_ids:
                        continue
                    seen_ids.add(eid)
                    ev = self._to_event(li)
                    if ev and self._in_window(ev.start_date):
                        ev.category = (ev.category or cat.replace("-", " ").title())
                        events.append(ev)
                        new += 1
                if new == 0:
                    break
        return events

    @staticmethod
    def _in_window(date_str):
        if not date_str:
            return False
        return config.DATE_FROM.isoformat() <= date_str <= config.DATE_TO.isoformat()

    @classmethod
    def _to_event(cls, li):
        eid = li.get("data-id")
        start_raw = li.get("data-date-start") or ""
        end_raw = li.get("data-date-end") or ""
        start_date = start_raw[:10]
        start_time = start_raw[11:16] if len(start_raw) >= 16 else None
        end_date = end_raw[:10] or None
        if not start_date:
            return None

        url_path = li.get("data-url") or ""
        url = BASE + url_path if url_path.startswith("/") else (url_path or None)

        title = cls._text(li, ".viral-event-title")
        if not title:
            a = li.select_one("a.viral-linked[title]")
            title = (a.get("title").strip() if a and a.get("title") else "")

        venue = cls._text(li, ".viral-event-place")
        category = cls._text(li, ".viral-event-box-cat")
        hour = cls._text(li, ".viral-event-hour")
        if hour and not start_time:
            start_time = hour[:5]

        image = None
        img = li.select_one(".viral-event-image")
        if img and img.get("data-img"):
            image = img.get("data-img")

        return Event(
            source="viralagenda",
            source_id=str(eid),
            title=title or "(untitled)",
            start_date=start_date,
            start_time=start_time,
            end_date=end_date if end_date and end_date != start_date else None,
            venue=venue or None,
            category=category or None,
            url=url,
            image=image,
            price=None,
        )

    @staticmethod
    def _text(node, selector):
        el = node.select_one(selector)
        return el.get_text(" ", strip=True) if el else ""
