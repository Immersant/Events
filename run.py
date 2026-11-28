"""Orchestrator: run enabled scrapers -> store in SQLite -> print summary.

Usage:
    python run.py            # scrape + store + build viewer
    python run.py --no-view  # scrape + store only
"""
import sys
from collections import Counter

import config
import models
from scrapers import REGISTRY


def run():
    conn = models.connect()
    models.init_db(conn)

    all_events = []
    for key, enabled in config.SOURCES_ENABLED.items():
        if not enabled:
            print(f"- {key}: disabled")
            continue
        scraper = REGISTRY[key]()
        print(f"- {key}: fetching {config.DATE_FROM} -> {config.DATE_TO} ...")
        try:
            evs = scraper.fetch()
        except Exception as e:
            print(f"  [{key}] ERROR: {e}")
            evs = []
        print(f"  [{key}] {len(evs)} events")
        all_events.extend(evs)

    written = models.upsert_events(conn, all_events)

    # Cross-source dedup report (storage keeps all; viewer collapses).
    keys = Counter(ev.dedup_key for ev in all_events)
    dupes = sum(c - 1 for c in keys.values() if c > 1)

    print(f"\nStored/updated {written} rows in {config.DB_PATH}")
    print(f"Cross-source duplicate groups collapsed in viewer: {dupes}")

    # Tag distribution
    tagc = Counter()
    for ev in all_events:
        for t in ev.tags:
            tagc[t] += 1
    if tagc:
        top = ", ".join(f"{t}:{n}" for t, n in tagc.most_common(12))
        print("Top tags:", top)

    conn.close()

    if "--no-view" not in sys.argv:
        import build_viewer
        build_viewer.build()


if __name__ == "__main__":
    run()
