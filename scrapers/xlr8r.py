"""XLR8R adapter — DISABLED.

xlr8r.com/events is a global editorial blog archive (festival reviews,
ticket giveaways, label features), not a city event listing. Recon confirmed
the page contains zero references to "Lisbon"/"Lisboa" and no per-event
structured data — top entries are years old. Scraping it would inject
global, stale, non-Lisbon noise into the dataset.

Kept as a documented placeholder. If XLR8R ever ships a city-filtered feed,
implement fetch() here and flip SOURCES_ENABLED["xlr8r"] in config.py.
"""
from .base import Scraper


class XLR8RScraper(Scraper):
    name = "xlr8r"

    def fetch(self):
        print("  [xlr8r] skipped — global editorial archive, not a Lisbon feed")
        return []
