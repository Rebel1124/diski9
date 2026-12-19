"""The accepted football recognition vocabulary (CP9.8 Stage B).

``football-v2`` from the CP9.1(b) spike (``spikes/lucy/lucy_spike/terms.py``), accepted at
55/58 = 94.83 % with Nova-3 (P9-CP91B-T4-ACCEPT), copied here as data so production never
imports the spike. A test keeps the two identical. Deepgram accepts at most 100 keyterms;
CP9.8 WP-E (the approved correction plan places dynamic keyterms here, superseding the
earlier "Stage D" note): ``keyterms_for`` builds the session's prioritised list.
"""

import re

KEYTERM_LIST = "football-v2"
FOOTBALL_KEYTERMS = (
    "AC Milan",
    "AFCON",
    "AmaZulu",
    "Arsenal",
    "Asian handicap",
    "Aston Villa",
    "Atlético Madrid",
    "Bafana Bafana",
    "Barcelona",
    "Bayer Leverkusen",
    "Bayern",
    "Betway Premiership",
    "Bologna",
    "Borussia Dortmund",
    "Bundesliga",
    "CAF Champions League",
    "Cape Town City",
    "Carling Knockout",
    "Celta Vigo",
    "Champions League",
    "Chelsea",
    "Chippa United",
    "Diski 9",
    "Europa League",
    "Form Score",
    "Golden Arrows",
    "Juventus",
    "Kaizer Chiefs",
    "La Liga",
    "Ligue 1",
    "Liverpool",
    "Lucy",
    "MTN8",
    "Mamelodi Sundowns",
    "Manchester City",
    "Manchester United",
    "Marseille",
    "Marumo Gallants",
    "Match Lab",
    "Motsepe Foundation Championship",
    "Napoli",
    "Nedbank Cup",
    "Newcastle",
    "Odegaard",
    "Orlando Pirates",
    "PSG",
    "PSL",
    "Paderborn",
    "Paris Saint-Germain",
    "Polokwane City",
    "Premier League",
    "Real Madrid",
    "Richards Bay",
    "Roma",
    "Ronwen Williams",
    "Saka",
    "Screener",
    "Sekhukhune United",
    "Serie A",
    "Stamford Bridge",
    "Stellenbosch",
    "SuperSport United",
    "TS Galaxy",
    "Teboho Mokoena",
    "Tottenham",
    "Toulouse",
    "Training Ground",
    "Weekly Challenge",
    "Your View",
    "back three",
    "both teams to score",
    "clean sheet",
    "derby",
    "draw no bet",
    "expected goals",
    "expected value",
    "fixture congestion",
    "goal difference",
    "head-to-head",
    "high press",
    "league position",
    "low block",
    "margin-removed",
    "market probability",
    "odds",
    "over 2.5",
    "over two point five",
    "portfolio",
    "probability",
    "red card",
    "set piece",
    "squad rotation",
    "suspensions",
    "under 2.5",
    "virtual credits",
    "wing-backs",
    "xG",
    "yellow card",
)


# ------------------------------------------------------------------ CP9.8 WP-E: dynamic
# The recognition context for one Talk session, rebuilt when the selected match changes.
# Sources are the application's own stored data only (the selected match's teams and
# competition, the app's fixed vocabulary): no API-Football call, no private owner profile
# value (the profile's favourite teams are never sent to the recognition provider).
# Priority: the selected match, then the analytical and portfolio vocabulary Lucy uses,
# then the accepted football-v2 base. Deepgram accepts at most 100, so base entries are
# displaced from DISPLACEABLE (players, a venue, then clubs least likely to come up), in that
# order, never the accepted competitions or analytical terms.
ANALYTICAL_KEYTERMS = (
    "Power", "Tempo", "Power edge", "estimated goals", "Foundation", "Balanced", "Challenger",
    "The Diski 9", "nine-fold", "accumulator", "reassessment",
)  # fmt: skip
DISPLACEABLE = (
    "Odegaard", "Saka", "Ronwen Williams", "Teboho Mokoena", "Stamford Bridge", "Paderborn",
    "Toulouse", "Celta Vigo", "Bologna", "Marseille", "Roma", "Napoli", "Bayer Leverkusen",
    "Atlético Madrid", "AC Milan", "Juventus", "Borussia Dortmund", "Paris Saint-Germain",
    "PSG", "Real Madrid", "Barcelona", "Bayern",
)  # fmt: skip
LIMIT = 100
_TERM = re.compile(r"^[^\W\d_][\w .'&-]{0,47}$")


def _clean(term) -> str | None:
    """A stored name usable as a keyterm (short, a name; anything else is left out)."""
    if not isinstance(term, str) or any(not ch.isprintable() for ch in term):
        return None  # control characters: not a name (rejected, never cleaned up)
    t = " ".join(term.split())
    return t if _TERM.match(t) else None


def keyterms_for(match=None) -> list[str]:
    """The prioritised keyterm list (at most 100, no duplicates, deterministic).
    ``match``: the selected match's ``MatchContext`` (``home``, ``away``,
    ``competition``), or None."""
    first: list[str] = []
    if match is not None:
        for t in (getattr(match, "home", None), getattr(match, "away", None),
                  getattr(match, "competition", None)):  # fmt: skip
            c = _clean(t)
            if c:
                first.append(c)
    first += list(ANALYTICAL_KEYTERMS)
    out = list(dict.fromkeys(first))
    seen = {t.casefold() for t in out}
    base = [t for t in FOOTBALL_KEYTERMS if t.casefold() not in seen]
    room = LIMIT - len(out)
    drop = [t for t in DISPLACEABLE if t in base]
    while len(base) > room and drop:
        base.remove(drop.pop(0))
    return (out + base)[:LIMIT]


__all__ = ["ANALYTICAL_KEYTERMS", "DISPLACEABLE", "FOOTBALL_KEYTERMS", "KEYTERM_LIST", "LIMIT",
           "keyterms_for"]  # fmt: skip
