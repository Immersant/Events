"""Songkick adapter — parses JSON-LD MusicEvent blocks from the Lisbon metro page.

Songkick embeds ~50 MusicEvent schema.org objects per page as <script type="application/ld+json">.
No API key needed. 259 upcoming events across ~5 pages (as of June 2026).
Covers: concerts, festivals, indie/rock/pop/jazz/world that RA misses entirely.
"""
import json
import time
import requests
from bs4 import BeautifulSoup

from models import Event
import config
from .base import Scraper

BASE_URL = "https://www.songkick.com"
METRO_PATH = "/metro-areas/31802-portugal-lisbon"
SK_MAX_PAGES = 6


class SongkickScraper(Scraper):
    name = "songkick"

    def fetch(self):
        events, seen = [], set()
        for page in range(1, SK_MAX_PAGES + 1):
            url = BASE_URL + METRO_PATH
            params = {} if page == 1 else {"page": page}
            params["#"] = "metro-area-calendar"
            r = self.get(url, params={"page": page} if page > 1 else {})
            if r is None or r.status_code != 200:
                print(f"  [songkick] page {page} HTTP {getattr(r,'status_code','?')}")
                break
            r.encoding = "utf-8"
            soup = BeautifulSoup(r.text, "lxml")
            lds = soup.find_all("script", type="application/ld+json")
            new = 0
            for ld in lds:
                try:
                    d = json.loads(ld.string)
                    items = d if isinstance(d, list) else [d]
                    for it in items:
                        if it.get("@type") != "MusicEvent":
                            continue
                        ev_url = it.get("url", "")
                        uid = ev_url or it.get("name", "") + str(it.get("startDate", ""))
                        if uid in seen:
                            continue
                        seen.add(uid)
                        ev = self._to_event(it)
                        if ev and self._in_window(ev.start_date):
                            events.append(ev)
                            new += 1
                except Exception:
                    continue
            if new == 0:
                break
            time.sleep(0.5)
        return events

    @staticmethod
    def _in_window(date_str):
        if not date_str:
            return False
        return config.DATE_FROM.isoformat() <= date_str <= config.DATE_TO.isoformat()

    @staticmethod
    def _to_event(it):
        name = (it.get("name") or "").strip()
        if not name:
            return None

        start_raw = it.get("startDate") or ""
        start_date = start_raw[:10] if start_raw else ""
        start_time = start_raw[11:16] if len(start_raw) > 10 else None
        end_date = (it.get("endDate") or "")[:10] or None

        loc = it.get("location") or {}
        if isinstance(loc, list):
            loc = loc[0] if loc else {}
        venue = loc.get("name") or ""
        addr = loc.get("address") or {}
        city = (addr.get("addressLocality") if isinstance(addr, dict) else "") or "Lisbon"

        performers = [p.get("name") for p in (it.get("performer") or []) if p.get("name")]
        artists = ", ".join(performers[:6])

        # Price hint from offers
        price = None
        offers = it.get("offers")
        if offers:
            if isinstance(offers, list):
                offers = offers[0]
            if isinstance(offers, dict):
                low = offers.get("lowPrice") or offers.get("price")
                currency = offers.get("priceCurrency", "")
                avail = offers.get("availability", "")
                if low is not None:
                    price = f"{low} {currency}".strip() if float(str(low)) > 0 else "Free"
                elif "SoldOut" in avail:
                    price = "Sold Out"

        url = it.get("url") or ""
        image = it.get("image")
        if isinstance(image, list):
            image = image[0] if image else None

        # Genre from event name heuristic — Songkick doesn't provide genre in LD
        # (tagging handled by compute_tags in models.py via title/artists)

        return Event(
            source="songkick",
            source_id=url.split("?")[0].split("/")[-1] or name[:30],
            title=name,
            start_date=start_date,
            start_time=start_time,
            end_date=end_date if end_date and end_date != start_date else None,
            venue=venue or None,
            city=city,
            artists=artists,
            url=url,
            image=image,
            price=price,
        )
