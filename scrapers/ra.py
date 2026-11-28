"""Resident Advisor adapter — uses the public GraphQL endpoint.

RA's HTML pages are bot-blocked (403), but https://ra.co/graphql answers
unauthenticated. We page through eventListings filtered to the Lisbon area.
"""
import re

from models import Event
import config
from .base import Scraper

GRAPHQL = "https://ra.co/graphql"

QUERY = """
query GET_EVENT_LISTINGS($filters: FilterInputDtoInput, $pageSize: Int, $page: Int) {
  eventListings(filters: $filters, pageSize: $pageSize, page: $page) {
    data {
      event {
        id title date startTime endTime contentUrl flyerFront isTicketed attending
        images { filename type }
        venue { name contentUrl }
        artists { name soundcloud bandcamp contentUrl area{name} country{name} }
        playerLinks { sourceId }
        lineup
        genres { name }
      }
    }
    totalResults
  }
}
"""


MUSIC_HOSTS = ("soundcloud.com", "bandcamp.com", "mixcloud.com")


def _music(ev):
    """Rank-1 links: the artist's own soundcloud/bandcamp as RA holds it, plus
    whatever media the promoter attached to the event. Direct from source, so
    no name-searching and no ambiguity about which account is which."""
    out, seen = [], set()

    def add(name, url, via, where="", allow_any=False):
        u = (url or "").split("?")[0].rstrip("/")
        # RA stores www-prefixed SoundCloud URLs and those 404:
        # www.soundcloud.com/c3deee is dead, soundcloud.com/c3deee is not.
        u = re.sub(r"^https?://www\.(soundcloud\.com|mixcloud\.com)",
                   r"https://\1", u)
        # RA stores some bandcamp URLs with the domain doubled; it 404s.
        u = re.sub(r"(\.bandcamp\.com)(\.bandcamp\.com)+", r"\1", u)
        if not u or u in seen:
            return
        # The three-platform rule governs SEARCHING for an artist. Media the
        # promoter posted on their own event page is kept whatever the host --
        # Off Topic put a YouTube video on theirs and it was being binned.
        if not allow_any and not any(h in u for h in MUSIC_HOSTS):
            return
        seen.add(u)
        out.append({"name": name, "url": u, "via": via, "where": where})

    for a in ev.get("artists") or []:
        where = " / ".join(x["name"] for x in (a.get("area"), a.get("country"))
                           if x and x.get("name"))
        add(a.get("name"), a.get("soundcloud"), "RA artist", where)
        add(a.get("name"), a.get("bandcamp"), "RA artist", where)

    for p in ev.get("playerLinks") or []:
        u = (p.get("sourceId") or "").split("?")[0].rstrip("/")
        handle = u.rstrip("/").split("/")[-1] if u else ""
        # attribute it to a billed artist where the handle matches
        who = next((a.get("name") for a in ev.get("artists") or []
                    if handle and a.get("name") and
                    re.sub(r"[^a-z0-9]", "", handle.lower()).startswith(
                        re.sub(r"[^a-z0-9]", "", a["name"].lower())[:6])),
                   handle)
        host = re.sub(r"^www\.", "", re.sub(r"^https?://", "", u).split("/")[0])
        if not any(h in u for h in MUSIC_HOSTS):
            who = "video" if ("youtu" in host or "vimeo" in host) else host
        add(who, u, "RA event media", allow_any=True)
    return out


def _flyer(ev):
    """RA has deprecated the top-level flyerFront field -- it now returns null
    on every event. The flyer is still there under images[], typed FLYERFRONT.
    Prefer that, fall back to the old field in case it ever comes back."""
    for img in ev.get("images") or []:
        if (img.get("type") or "").upper() == "FLYERFRONT" and img.get("filename"):
            return img["filename"]
    for img in ev.get("images") or []:
        if img.get("filename"):
            return img["filename"]
    return ev.get("flyerFront")


class RAScraper(Scraper):
    name = "ra"

    def fetch(self):
        events, page = [], 1
        headers = {
            "Content-Type": "application/json",
            "Referer": "https://ra.co/events/pt/lisbon",
            "ra-content-language": "en",
        }
        while page <= config.RA_MAX_PAGES:
            variables = {
                "filters": {
                    "areas": {"eq": config.RA_AREA_ID},
                    "listingDate": {
                        "gte": config.DATE_FROM.isoformat(),
                        "lte": config.DATE_TO.isoformat(),
                    },
                },
                "pageSize": config.RA_PAGE_SIZE,
                "page": page,
            }
            payload = {"operationName": "GET_EVENT_LISTINGS",
                       "query": QUERY, "variables": variables}
            r = self.post(GRAPHQL, json=payload, headers=headers)
            if r is None or r.status_code != 200:
                print(f"  [ra] page {page} HTTP {getattr(r, 'status_code', '?')}, stopping")
                break
            data = r.json()
            if data.get("errors"):
                print(f"  [ra] GraphQL errors: {data['errors'][:1]}")
                break
            listing = (data.get("data") or {}).get("eventListings") or {}
            rows = listing.get("data") or []
            if not rows:
                break
            for row in rows:
                ev = row.get("event") or {}
                events.append(self._to_event(ev))
            if len(rows) < config.RA_PAGE_SIZE:
                break
            page += 1
        return events

    @staticmethod
    def _to_event(ev):
        date_str = (ev.get("date") or "")[:10]
        start_time = None
        st = ev.get("startTime")
        if st and "T" in st:
            start_time = st.split("T", 1)[1][:5]
        end_date = (ev.get("endTime") or "")[:10] or None
        venue = (ev.get("venue") or {}).get("name")
        artists = ", ".join(a.get("name", "") for a in (ev.get("artists") or []) if a.get("name"))
        # RA populates a separate `lineup` string precisely when `artists` is
        # empty -- "TEJA VU: Yaima, Halloween Night" has artists:[] and
        # lineup:'Yaima'. Without this the viewer shows no act at all.
        if not artists:
            # RA separates lineup names with NEWLINES, not commas:
            # 'Denives\nVicente\nSnupi' is three DJs. Collapsing whitespace
            # destroyed the only delimiter and made them one fake artist.
            parts = [p.strip(" -–—·|")
                     for p in re.split(r"[\r\n]+", ev.get("lineup") or "")]
            artists = ", ".join(p for p in parts if p)[:300]
        genres = ", ".join(g.get("name", "") for g in (ev.get("genres") or []) if g.get("name"))
        url = ev.get("contentUrl")
        if url and url.startswith("/"):
            url = "https://ra.co" + url
        return Event(
            source="ra",
            source_id=str(ev.get("id")),
            title=(ev.get("title") or "").strip(),
            start_date=date_str,
            start_time=start_time,
            end_date=end_date if end_date != date_str else None,
            venue=venue,
            category=genres or "Electronic",
            artists=artists,
            url=url,
            image=_flyer(ev),
            price="Ticketed" if ev.get("isTicketed") else "Free/RSVP",
            attending=ev.get("attending"),
            music=_music(ev),
        )
