"""Arroz Estúdios adapter — non-profit warehouse/community space in Beato.

Their homepage lists events as plain "DD/MM Title" text lines with no year
marker and no per-event URLs. We try the current year, then next year, and
keep whichever falls inside our date window — this also naturally drops the
site's long-stale past entries (their listing isn't kept tidy).
"""
import re
from datetime import date

from models import Event
import config
from .base import Scraper

URL = "https://www.arrozestudios.pt/"
LINE_RE = re.compile(r'^(\d{2})/(\d{2})\s+(.+)$')


class ArrozScraper(Scraper):
    name = "arroz"

    def fetch(self):
        r = self.get(URL)
        if r is None or r.status_code != 200:
            print(f"  [arroz] HTTP {getattr(r, 'status_code', '?')}")
            return []

        from bs4 import BeautifulSoup
        r.encoding = "utf-8"
        soup = BeautifulSoup(r.text, "lxml")
        for tag in soup(["script", "style", "noscript"]):
            tag.decompose()
        lines = [l.strip() for l in soup.get_text("\n", strip=True).split("\n") if l.strip()]

        events = []
        for line in lines:
            m = LINE_RE.match(line)
            if not m:
                continue
            day, month, title = int(m.group(1)), int(m.group(2)), m.group(3).strip()
            start_date = self._resolve_year(day, month)
            if not start_date:
                continue
            events.append(Event(
                source="arroz",
                source_id=f"{start_date}-{title[:30]}",
                title=title,
                start_date=start_date,
                venue="Arroz Estúdios",
                city="Lisbon",
                category="Warehouse / Community",
                url=URL,
            ))

        print(f"  [arroz] {len(events)} events")
        return events

    @staticmethod
    def _resolve_year(day, month):
        for year in (date.today().year, date.today().year + 1):
            try:
                d = date(year, month, day)
            except ValueError:
                continue
            if config.DATE_FROM <= d <= config.DATE_TO:
                return d.isoformat()
        return None
