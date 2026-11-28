"""Site adapters. Each exposes a Scraper subclass with .fetch() -> list[Event]."""
from .ra import RAScraper
from .viralagenda import ViralAgendaScraper
from .xlr8r import XLR8RScraper
from .curated import CuratedScraper
from .songkick import SongkickScraper
from .instagram import InstagramScraper
from .shotgun import ShotgunScraper
from .arroz import ArrozScraper

REGISTRY = {
    "ra": RAScraper,
    "viralagenda": ViralAgendaScraper,
    "xlr8r": XLR8RScraper,
    "curated": CuratedScraper,
    "songkick": SongkickScraper,
    "instagram": InstagramScraper,
    "shotgun": ShotgunScraper,
    "arroz": ArrozScraper,
}
