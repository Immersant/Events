"""Central config for the Lisbon underground events POC.

Edit the toggles, date window, and genre keywords here — everything else
reads from this module.
"""
from datetime import date, timedelta

# ---------------------------------------------------------------------------
# Scope
# ---------------------------------------------------------------------------
CITY = "Lisbon"

# How far ahead to pull. Default: today -> +45 days locally; the cloud build
# sets GIG_DAYS=7 for a lighter run.
import os
DAYS_AHEAD = int(os.environ.get("GIG_DAYS", "45"))
DATE_FROM = date.today()
DATE_TO = date.today() + timedelta(days=DAYS_AHEAD)

# Resident Advisor numeric area id for Lisbon (discovered via probe: 53).
RA_AREA_ID = 53
RA_PAGE_SIZE = 50
RA_MAX_PAGES = 8  # safety cap (8 * 50 = 400 events)

# Viral Agenda Lisbon. The homepage is dominated by exhibitions / workshops /
# kids events, so we target the music-relevant category slices instead. Add
# slugs from: concerts, festivals, performing-arts, markets-fairs, literature,
# cinema-video, tradition, exhibitions, kids, education, conferences, meetings.
VA_BASE = "https://www.viralagenda.com/pt/lisboa"
VA_CATEGORIES = ["concerts", "festivals"]
VA_MAX_PAGES = 3  # ?page= pages to attempt per category

# ---------------------------------------------------------------------------
# Which sources to run. xlr8r is OFF: its /events/ page is a GLOBAL editorial
# blog archive (festival reviews, ticket giveaways), not a Lisbon listing —
# the words "Lisbon"/"Lisboa" do not even appear on it. Left here so the
# framework documents the decision; flip to True only if you repurpose it.
# ---------------------------------------------------------------------------
SOURCES_ENABLED = {
    "ra": True,
    "viralagenda": True,
    "songkick": True,
    "xlr8r": False,      # global editorial archive, not Lisbon-specific
    "curated": True,     # reads curated.json — edit that file to add events manually
    "instagram": False,  # @sound_of_lisbon — moved to Stories (ephemeral, 24h); last grid post Oct 2025
    "shotgun": True,     # server-rendered event cards, genre-tagged by Shotgun itself
    "arroz": True,       # Arroz Estúdios warehouse/community space, own site listing
}

# ---------------------------------------------------------------------------
# Genre / type tagging. Each tag maps to substrings (lowercase) searched
# against title + category + artists + source-genres + venue.
# Tuned for the 30+ alternative/underground lens (vinyl, jazz, indie,
# electronic, DJ culture, festivals). Edit freely.
# ---------------------------------------------------------------------------
GENRE_KEYWORDS = {
    # --- mood / tempo tags (added 2026-09-04) -------------------------------
    "balearic":     ["balearic", "baleares", "ibiza", "sunset", "sundown",
                     "golden hour", "cosmic", "beach", "praia", "terrace",
                     "esplanada", "seaside", "rooftop"],
    "slow-deep":    ["deep house", "slow house", "slow burn", "slow burning",
                     "slo-mo", "slo mo", "sunset session", "dusk", "lounge",
                     "re:(?<![a-z])deep(?![a-z])"],
    "dub":          ["dub techno", "dubtechno", "dubby", "dubwise", "dubplate",
                     "sound system", "soundsystem", "steppers", "reggae",
                     "roots", "re:(?<![a-z])dub(?![a-z])"],
    "midtempo":     ["midtempo", "mid-tempo", "mid tempo", "downtempo",
                     "down tempo", "broken beat", "brokenbeat", "trip-hop",
                     "trip hop", "slow motion", "re:1[012][0-9] ?bpm"],
    # --- genre tags ---------------------------------------------------------
    "vinyl":        ["vinyl", "vinil", "all-vinyl", "all vinyl", "wax", "records only", "só vinil"],
    "electronic":   ["electronic", "electrónica", "electronica", "eletrónica"],
    "techno":       ["techno", "tekno"],
    "house":        ["house", "deep house", "tech house", "acid house"],
    "dnb":          ["drum & bass", "drum and bass", "dnb", "d&b", "jungle", "breakbeat"],
    "disco":        ["disco", "nu-disco", "italo", "boogie"],
    "ambient":      ["ambient", "downtempo", "drone"],
    "experimental": ["experimental", "leftfield", "avant", "noise", "idm"],
    "dj":           ["dj ", " dj", "b2b", "set", "selectors", "rooftop", "sunset", "boat party"],
    "live":         ["live", "ao vivo", "concerto", "concert", "gig", "banda", " band", "showcase"],
    "jazz":         ["jazz", "improv", "bossa", "be-bop", "bebop"],
    "indie":        ["indie", "alternativo", "alt-rock", "shoegaze", "post-punk", "dream pop"],
    "rock":         ["rock", "punk", "metal", "garage", "hardcore"],
    "hiphop":       ["hip-hop", "hip hop", "rap", "trap", "beats"],
    "soul-funk":    ["soul", "funk", "afrobeat", "groove", "r&b", "neo-soul"],
    "festival":     ["festival", "open air", "open-air", " fest", "all-dayer"],
    "world":        ["fado", "world music", "folk", "tradição", "tradicional", "afro"],
    "classical":    ["classical", "clássica", "orquestra", "orchestra", "ópera", "opera", "recital"],
    "market":       ["market", "mercado", "feira", "flea"],
    "arts":         ["teatro", "theatre", "dança", "dance", "exposição", "exhibition", "cinema"],
}

# Tags worth surfacing as primary filter chips in the viewer (order matters).
PRIMARY_TAGS = ["vinyl", "balearic", "slow-deep", "dub", "midtempo",
                "techno", "house", "electronic", "dj", "live", "jazz",
                "indie", "rock", "disco", "soul-funk", "hiphop", "festival",
                "experimental", "ambient", "world", "classical", "market", "arts"]

DB_PATH = "events.db"
VIEWER_PATH = "events.html"
