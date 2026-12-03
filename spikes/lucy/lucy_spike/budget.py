"""Conservative local spending guard for the spike (US$15 aggregate cap).

Vendor dashboards lag, so the spike keeps its own ledger of ESTIMATED cost and stops
well before the cap:

* every billable operation first ``reserve()``s a pessimistic maximum; it is refused
  if committed + reserved + the reservation would pass the internal stop limit;
* afterwards ``settle()`` records the measured usage (tokens, search calls, STT
  seconds, TTS characters) priced from ``PRICES`` with a safety factor;
* free allowances (Deepgram credit, Cartesia Free credits, LiveKit Build) are priced
  at their list rates anyway, so the ledger also tracks how fast they are consumed.

The ledger is a small local JSON file (counts and dollars only; no content) in
``spikes/lucy/local/`` (git-ignored). Prices are list prices verified 2 Dec 2026;
update them if the providers' pages change.
"""

from __future__ import annotations

import json
import os
import threading
import time
import uuid
from dataclasses import dataclass
from pathlib import Path

SPIKE_CAP_USD = 15.00
STOP_AT_USD = float(os.environ.get("LUCY_SPIKE_STOP_USD", "10.00"))  # headroom for lag
SAFETY_FACTOR = 1.25  # applied to every estimate

PRICES = {
    # OpenAI gpt-6.2-sol, Standard tier, per token
    "openai_input": 2.00 / 1e6,
    "openai_cached_input": 0.10 / 1e6,
    "openai_output": 10.00 / 1e6,
    # Hosted web search, per call (content tokens are billed as input tokens)
    "openai_web_search_call": 10.00 / 1000,
    # Deepgram Nova-3 streaming + keyterm add-on, per second of audio
    "deepgram_second": 0.0048 / 60,
    "deepgram_keyterm_second": 0.0013 / 60,
    # Cartesia: 1 credit per character; Pro overage rate used as a $ proxy
    "cartesia_char": 65.00 / 1e6,
    # LiveKit Build: free within allowance; tracked in minutes, priced 0
    "livekit_minute": 0.0,
}
LIMITS = {
    "web_searches_per_investigation": 12,
    "max_output_tokens_research": 6000,
    "max_output_tokens_chat": 600,
    "research_timeout_s": 120,
    "cartesia_chars_monthly_free": 20_000,
    # Voice output pauses (Chat continues) once this many credits are used locally.
    "cartesia_voice_stop": int(os.environ.get("LUCY_CARTESIA_STOP", "18000")),
}

DEFAULT_LEDGER = Path(__file__).resolve().parents[1] / "local" / "usage.json"


class BudgetExceeded(RuntimeError):
    pass


@dataclass
class Reservation:
    id: str
    usd: float
    label: str


def cost(usage: dict) -> float:
    """Estimated USD for a usage dict of PRICES keys -> quantities."""
    return round(sum(PRICES[k] * float(q) for k, q in usage.items()) * SAFETY_FACTOR, 6)


def research_reservation() -> dict:
    """Pessimistic usage for one structured investigation."""
    return {
        "openai_input": 150_000,  # incl. search content tokens
        "openai_output": LIMITS["max_output_tokens_research"],
        "openai_web_search_call": LIMITS["web_searches_per_investigation"],
    }


class Ledger:
    def __init__(self, path: Path = DEFAULT_LEDGER, stop_at: float = STOP_AT_USD):
        self.path = Path(path)
        self.stop_at = stop_at
        self._lock = threading.Lock()
        self._reserved: dict[str, Reservation] = {}
        self.data = self._load()

    def _load(self) -> dict:
        if self.path.is_file():
            return json.loads(self.path.read_text())
        return {
            "committed_usd": 0.0,
            "by_provider": {},
            "quantities": {},
            "events": 0,
            "created": time.strftime("%Y-%m-%dT%H:%M:%S"),
        }

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.data, indent=2, sort_keys=True))
        os.replace(tmp, self.path)

    @property
    def committed(self) -> float:
        return float(self.data["committed_usd"])

    @property
    def outstanding(self) -> float:
        return sum(r.usd for r in self._reserved.values())

    def headroom(self) -> float:
        return round(self.stop_at - self.committed - self.outstanding, 6)

    def reserve(self, usage: dict, label: str) -> Reservation:
        usd = cost(usage)
        with self._lock:
            if self.committed + self.outstanding + usd > self.stop_at:
                raise BudgetExceeded(
                    f"refused '{label}': estimated ${usd:.2f} would pass the local stop "
                    f"${self.stop_at:.2f} (committed ${self.committed:.2f}, "
                    f"reserved ${self.outstanding:.2f}; spike cap ${SPIKE_CAP_USD:.2f})"
                )
            r = Reservation(uuid.uuid4().hex, usd, label)
            self._reserved[r.id] = r
            return r

    def settle(self, r: Reservation | None, usage: dict) -> float:
        usd = cost(usage)
        with self._lock:
            if r is not None:
                self._reserved.pop(r.id, None)
            self.data["committed_usd"] = round(self.committed + usd, 6)
            for k, q in usage.items():
                self.data["quantities"][k] = round(self.data["quantities"].get(k, 0) + q, 3)
                prov = k.split("_", 1)[0]
                self.data["by_provider"][prov] = round(
                    self.data["by_provider"].get(prov, 0.0) + PRICES[k] * q * SAFETY_FACTOR, 6
                )
            self.data["events"] += 1
            self._save()
        return usd

    def record(self, usage: dict, label: str) -> float:
        """Reserve-and-settle in one step (for metered streams after the fact)."""
        return self.settle(None, usage)

    def check_open(self) -> None:
        """Called before starting a session or investigation."""
        if self.headroom() <= 0:
            raise BudgetExceeded(
                f"local stop reached: committed ${self.committed:.2f} of ${self.stop_at:.2f}"
            )

    def cartesia_used(self) -> int:
        return int(self.data["quantities"].get("cartesia_char", 0))

    def voice_allowed(self) -> bool:
        return self.cartesia_used() < LIMITS["cartesia_voice_stop"]

    def summary(self) -> dict:
        q = self.data["quantities"]
        return {
            "committed_usd_estimate": self.committed,
            "local_stop_usd": self.stop_at,
            "spike_cap_usd": SPIKE_CAP_USD,
            "by_provider_usd": self.data["by_provider"],
            "cartesia_free_credits_used": int(q.get("cartesia_char", 0)),
            "cartesia_free_credits_left": LIMITS["cartesia_chars_monthly_free"]
            - int(q.get("cartesia_char", 0)),
            "deepgram_minutes": round(q.get("deepgram_second", 0) / 60, 2),
            "openai_web_search_calls": int(q.get("openai_web_search_call", 0)),
            "livekit_minutes": round(q.get("livekit_minute", 0), 1),
        }


def main() -> None:
    print(json.dumps(Ledger().summary(), indent=2))


if __name__ == "__main__":
    main()
