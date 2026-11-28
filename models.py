"""Normalized Event model, genre tagging, dedup key, and SQLite storage."""
import re
import json
import sqlite3
import unicodedata
from dataclasses import dataclass, field, asdict
from datetime import datetime
from typing import Optional

import config


@dataclass
class Event:
    source: str                      # "ra" | "viralagenda" | ...
    source_id: str                   # stable id within the source
    title: str
    start_date: str                  # ISO "YYYY-MM-DD"
    start_time: Optional[str] = None # "HH:MM" or None
    end_date: Optional[str] = None
    venue: Optional[str] = None
    city: str = config.CITY
    category: Optional[str] = None    # raw source category/genre string
    artists: str = ""                 # comma-joined
    url: Optional[str] = None
    image: Optional[str] = None
    price: Optional[str] = None
    attending: Optional[int] = None
    tags: list = field(default_factory=list)
    # Rank-1 music links the promoter supplied at the source, captured at
    # scrape time. [{"name":..., "url":..., "via":..., "where":...}]
    music: list = field(default_factory=list)
    dedup_key: str = ""
    scraped_at: str = ""

    def finalize(self):
        """Compute tags + dedup_key + scraped_at. Call before storing."""
        self.tags = compute_tags(self)
        self.dedup_key = compute_dedup_key(self)
        if not self.scraped_at:
            self.scraped_at = datetime.now().isoformat(timespec="seconds")
        return self


# ---------------------------------------------------------------------------
# Tagging + dedup helpers
# ---------------------------------------------------------------------------
def _norm(s: str) -> str:
    """Normalise for the dedup key. Folds accents to their base letter rather
    than deleting them -- stripping turned 'Rumu' with a macron into 'rmu' and
    'Pensao Amor' into 'pensoamor', so the same venue spelled with and without
    accents produced two different dedup keys and the event failed to collapse.
    Must stay in step with findmusic._norm, which does the same job for name
    matching."""
    # Normalise BEFORE lowercasing. Mathematical-bold capitals have no
    # lowercase form, so .lower() leaves them alone, NFKD then folds them to
    # ASCII *capitals*, and [^a-z0-9] deletes them -- which is how
    # "COLLECT (bold) - Lx Factory" became "lxfactory" and refused to collapse
    # against RA's "Collect LX Factory".
    d = unicodedata.normalize("NFKD", unicodedata.normalize("NFKC", s or ""))
    d = "".join(c for c in d if not unicodedata.combining(c)).lower()
    return re.sub(r"[^a-z0-9]+", "", d)


def _hit(needle: str, haystack: str) -> bool:
    """Plain substring match, unless the needle is prefixed "re:" -- then it is
    treated as a regex. Lets us match a bare word like "dub" without also
    matching "Dublin" or "double"."""
    if needle.startswith("re:"):
        return re.search(needle[3:], haystack) is not None
    return needle in haystack


def compute_tags(ev: Event) -> list:
    haystack = " ".join([
        ev.title or "", ev.category or "", ev.artists or "",
        ev.venue or "",
    ]).lower()
    tags = []
    for tag, needles in config.GENRE_KEYWORDS.items():
        if any(_hit(n, haystack) for n in needles):
            tags.append(tag)
    # RA events are inherently DJ/electronic culture even if genres are blank.
    if ev.source == "ra" and not tags:
        tags.append("electronic")
    return sorted(set(tags), key=lambda t: config.PRIMARY_TAGS.index(t)
                  if t in config.PRIMARY_TAGS else 999)


def compute_dedup_key(ev: Event) -> str:
    """Cross-source dedup: same gig on RA + Viral Agenda should collapse.
    Key on date + venue + a short title fingerprint."""
    return "|".join([ev.start_date or "", _norm(ev.venue)[:18],
                     _norm(ev.title)[:22]])


# ---------------------------------------------------------------------------
# SQLite
# ---------------------------------------------------------------------------
SCHEMA = """
CREATE TABLE IF NOT EXISTS events (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    source      TEXT NOT NULL,
    source_id   TEXT NOT NULL,
    title       TEXT NOT NULL,
    start_date  TEXT NOT NULL,
    start_time  TEXT,
    end_date    TEXT,
    venue       TEXT,
    city        TEXT,
    category    TEXT,
    artists     TEXT,
    url         TEXT,
    image       TEXT,
    price       TEXT,
    attending   INTEGER,
    tags        TEXT,         -- JSON array
    music       TEXT,         -- JSON array of rank-1 links from the source
    dedup_key   TEXT,
    scraped_at  TEXT,
    UNIQUE(source, source_id)
);
CREATE INDEX IF NOT EXISTS idx_date ON events(start_date);
CREATE INDEX IF NOT EXISTS idx_dedup ON events(dedup_key);
"""


def connect(path=None):
    conn = sqlite3.connect(path or config.DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db(conn):
    conn.executescript(SCHEMA)
    # Existing databases predate the music column; add it in place rather than
    # forcing a rebuild of the archive.
    cols = {r[1] for r in conn.execute("PRAGMA table_info(events)")}
    if "music" not in cols:
        conn.execute("ALTER TABLE events ADD COLUMN music TEXT")
    conn.commit()


def upsert_events(conn, events):
    """Insert or replace by (source, source_id). Returns count written."""
    rows = 0
    for ev in events:
        ev.finalize()
        conn.execute("""
            INSERT INTO events
              (source, source_id, title, start_date, start_time, end_date,
               venue, city, category, artists, url, image, price, attending,
               tags, music, dedup_key, scraped_at)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            ON CONFLICT(source, source_id) DO UPDATE SET
              title=excluded.title, start_date=excluded.start_date,
              start_time=excluded.start_time, end_date=excluded.end_date,
              venue=excluded.venue, category=excluded.category,
              artists=excluded.artists, url=excluded.url, image=excluded.image,
              price=excluded.price, attending=excluded.attending,
              tags=excluded.tags, music=excluded.music,
              dedup_key=excluded.dedup_key, scraped_at=excluded.scraped_at
        """, (ev.source, ev.source_id, ev.title, ev.start_date, ev.start_time,
              ev.end_date, ev.venue, ev.city, ev.category, ev.artists, ev.url,
              ev.image, ev.price, ev.attending, json.dumps(ev.tags),
              json.dumps(ev.music), ev.dedup_key, ev.scraped_at))
        rows += 1
    conn.commit()
    return rows


def fetch_all(conn):
    cur = conn.execute("SELECT * FROM events ORDER BY start_date, start_time")
    out = []
    for r in cur.fetchall():
        d = dict(r)
        d["tags"] = json.loads(d.get("tags") or "[]")
        d["music"] = json.loads(d.get("music") or "[]")
        out.append(d)
    return out
