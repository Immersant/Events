"""Shared HTTP session + base Scraper class."""
import time
import requests

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")


class Scraper:
    name = "base"

    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": UA,
            "Accept-Language": "en,pt;q=0.8",
        })

    def get(self, url, **kw):
        kw.setdefault("timeout", 30)
        for attempt in range(3):
            try:
                r = self.session.get(url, **kw)
                if r.status_code == 200:
                    return r
                if r.status_code in (403, 429, 503) and attempt < 2:
                    time.sleep(1.5 * (attempt + 1))
                    continue
                return r
            except requests.RequestException:
                if attempt == 2:
                    raise
                time.sleep(1.0 * (attempt + 1))

    def post(self, url, **kw):
        kw.setdefault("timeout", 30)
        for attempt in range(3):
            try:
                r = self.session.post(url, **kw)
                if r.status_code == 200:
                    return r
                if r.status_code in (429, 503) and attempt < 2:
                    time.sleep(1.5 * (attempt + 1))
                    continue
                return r
            except requests.RequestException:
                if attempt == 2:
                    raise
                time.sleep(1.0 * (attempt + 1))

    def fetch(self):
        raise NotImplementedError
