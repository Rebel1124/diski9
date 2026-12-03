"""Best-effort market-leakage controls for research (promoted from the accepted spike,
``spikes/lucy/lucy_spike/leakage.py`` at a48a1e1, unchanged apart from this docstring).

* ``BLOCKED_DOMAINS`` is passed to web search where the API supports domain
  exclusion (design record 6.2); otherwise it is used to flag cited URLs.
* ``scan()`` flags text or citations that look price-bearing. A flag marks the run
  "possible market exposure"; it does not prove independence either way.
"""

from __future__ import annotations

import re
from urllib.parse import urlparse

BLOCKED_DOMAINS = (
    "oddschecker.com",
    "oddsportal.com",
    "bet365.com",
    "williamhill.com",
    "paddypower.com",
    "skybet.com",
    "betfair.com",
    "betway.com",
    "betway.co.za",
    "ladbrokes.com",
    "coral.co.uk",
    "unibet.com",
    "888sport.com",
    "betfred.com",
    "boylesports.com",
    "bwin.com",
    "pinnacle.com",
    "draftkings.com",
    "fanduel.com",
    "hollywoodbets.net",
    "sportingbet.co.za",
    "supabets.co.za",
    "betmgm.com",
    "bovada.lv",
    "covers.com",
    "actionnetwork.com",
    "oddsshark.com",
    "betting.betfair.com",
    "sportsgambler.com",
    "freesupertips.com",
    "footballwhispers.com",
    "forebet.com",
    "predictz.com",
    "windrawwin.com",
)
_PATTERNS = [
    r"\b\d{1,2}\.\d{2}\b\s*(?:odds|to win|for (?:a|the) (?:home|away) win)",
    r"\b\d{1,3}/\d{1,3}\b\s*(?:odds|to win|favourites?|shot)",
    r"\b(?:odds[- ]on|evens|short[- ]priced|price(?:s|d)? (?:shortened|drifted|in|out))\b",
    r"\b(?:implied probability|bookmakers?|bookies|sportsbooks?|betting market|"
    r"market price|best price|tips?ters?|accumulator|acca)\b",
    r"\b(?:favourites?|underdogs?) (?:at|with the bookmakers)\b",
]
_RX = re.compile("|".join(_PATTERNS), re.IGNORECASE)


def domain(url: str) -> str:
    host = (urlparse(url).hostname or "").lower()
    return host[4:] if host.startswith("www.") else host


def blocked(url: str) -> bool:
    h = domain(url)
    return any(h == d or h.endswith("." + d) for d in BLOCKED_DOMAINS)


def scan(text: str, urls: list[str] = ()) -> dict:
    hits = sorted({m.group(0).lower() for m in _RX.finditer(text or "")})
    bad_urls = sorted({domain(u) for u in urls if blocked(u)})
    return {
        "possible_market_exposure": bool(hits or bad_urls),
        "phrases": hits[:20],
        "blocked_domains_cited": bad_urls,
    }
