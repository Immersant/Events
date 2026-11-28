# Events — Lisbon gig guide

Scrapes Lisbon event listings into one page, built in the cloud so it can be
read from a phone without a laptop being switched on.

**Light build: the next 7 days, Lisbon only.**

## What it does

A GitHub Action runs daily at 06:00 UTC. It pulls listings from Resident
Advisor, Shotgun, Songkick, Viral Agenda and Arroz Estúdios, collapses the same
gig appearing on more than one of them, tags everything by genre and mood, and
writes a single self-contained `events.html`.

That page filters client-side: date range, free-text search, source toggles,
time of day, and mood chips — `balearic`, `slow-deep`, `dub`, `midtempo`
alongside the usual genres. Where a source hands over an artist's own SoundCloud
or Bandcamp, it appears as a ♪ link on the card.

## Running it

- **Automatically:** daily, on the schedule above.
- **On demand:** Actions tab → *Build gig guide* → *Run workflow*.
- **Locally:** `pip install -r requirements.txt` then `python run.py`.
  Set `GIG_DAYS` to change the window (default 45 locally, 7 in CI).

The built page is attached to each run as the `gig-guide` artifact.

## Why it is shaped this way

One adapter per site, because the sites have nothing in common. RA's HTML is
403 to bots so it uses the public GraphQL endpoint, which also carries each
artist's own SoundCloud and Bandcamp. Shotgun's listing fields are empty and the
real lineup lives in embedded JSON-LD. Songkick fills the artist field reliably
but rate-limits without warning.

Every fetch checks its status code and says so when it fails, because a
rate-limit page parsed as an event page looks exactly like "no events" and is
the most expensive kind of wrong.

## Layout

```
run.py            orchestrates the adapters, writes events.db
config.py         date window, source toggles, genre and mood keywords
models.py         Event model, SQLite schema, tagging, cross-source dedup
build_viewer.py   events.db -> self-contained events.html
scrapers/         one adapter per site, sharing only an HTTP session
```
