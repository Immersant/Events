"""Curated events adapter — reads curated.json, returns Event objects.

Edit curated.json directly to add events manually. Format:
[
  {
    "title": "Event name",           -- required
    "date": "YYYY-MM-DD",           -- required
    "time": "HH:MM",                -- optional
    "end_date": "YYYY-MM-DD",       -- optional
    "venue": "Venue name, area",    -- optional
    "url": "https://...",           -- optional
    "tags": ["jazz", "live"],       -- optional, overrides auto-tagging
    "notes": "private reminder"     -- optional, not shown in viewer
  }
]
"""
import json
from pathlib import Path
from models import Event
import config
from .base import Scraper

CURATED_PATH = Path(__file__).parent.parent / "curated.json"


class CuratedScraper(Scraper):
    name = "curated"

    def fetch(self):
        if not CURATED_PATH.exists():
            return []
        try:
            entries = json.loads(CURATED_PATH.read_text(encoding="utf-8"))
        except Exception as e:
            print(f"  [curated] failed to parse curated.json: {e}")
            return []

        events = []
        for i, entry in enumerate(entries):
            date = entry.get("date", "")
            if not date:
                continue
            if not (config.DATE_FROM.isoformat() <= date <= config.DATE_TO.isoformat()):
                continue
            ev = Event(
                source="curated",
                source_id=f"curated-{i}-{date}",
                title=entry.get("title", "(untitled)").strip(),
                start_date=date,
                start_time=entry.get("time"),
                end_date=entry.get("end_date"),
                venue=entry.get("venue"),
                url=entry.get("url"),
                category="Curated",
                price="Free" if not entry.get("price") else entry.get("price"),
            )
            # If tags explicitly provided, use them (skip auto-tagging)
            if entry.get("tags"):
                ev.tags = entry["tags"]
                ev.dedup_key = __import__('models').compute_dedup_key(ev)
                ev.scraped_at = __import__('datetime').datetime.now().isoformat(timespec="seconds")
            events.append(ev)
        return events
