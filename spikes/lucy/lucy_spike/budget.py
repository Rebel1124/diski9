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

import contextlib
import fcntl
import json
import os
import sys
import threading
import time
import uuid
from dataclasses import dataclass
from pathlib import Path

SPIKE_CAP_USD = 15.00
# Owner-approved local cutoff: $10, leaving a $5 buffer for billing lag. The variable
# can only LOWER it; values above $10 are ignored.
STOP_AT_USD = min(float(os.environ.get("LUCY_SPIKE_STOP_USD", "10.00")), 10.00)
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
    # Voice output pauses (Chat continues) when the estimated REMAINING Cartesia credits
    # (owner-recorded actual balance minus local use since) fall below this reserve.
    "cartesia_reserve": int(os.environ.get("LUCY_CARTESIA_RESERVE", "2000")),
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
        self.refresh()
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

    @contextlib.contextmanager
    def _file_lock(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.path.with_suffix(".lock"), "w") as fh:
            fcntl.flock(fh, fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(fh, fcntl.LOCK_UN)

    def refresh(self) -> None:
        """Re-read the shared ledger (other processes: worker jobs, scripts)."""
        with self._lock, self._file_lock():
            self.data = self._load()

    def settle(self, r: Reservation | None, usage: dict) -> float:
        """Commit measured usage. Cumulative across processes and restarts: the file is
        re-read under an exclusive lock before the increment is applied and saved."""
        usd = cost(usage)
        with self._lock, self._file_lock():
            if r is not None:
                self._reserved.pop(r.id, None)
            self.data = self._load()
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
        self.refresh()
        if self.headroom() <= 0:
            raise BudgetExceeded(
                f"local stop reached: committed ${self.committed:.2f} of ${self.stop_at:.2f}"
            )

    def cartesia_used(self) -> int:
        return int(self.data["quantities"].get("cartesia_char", 0))

    def set_cartesia_remaining(self, remaining: int) -> None:
        """Record the ACTUAL remaining credits shown in the Cartesia dashboard."""
        if remaining < 0 or remaining > 1_000_000:
            raise ValueError("remaining credits must be between 0 and 1,000,000")
        with self._lock, self._file_lock():
            self.data = self._load()
            self.data["cartesia_baseline"] = {
                "remaining": int(remaining),
                "used_at_baseline": self.cartesia_used(),
                "recorded": time.strftime("%Y-%m-%dT%H:%M:%S"),
            }
            self._save()

    def cartesia_remaining(self) -> int | None:
        """Estimated remaining credits, or None until the owner records the balance."""
        b = self.data.get("cartesia_baseline")
        if not b:
            return None
        return int(b["remaining"] - (self.cartesia_used() - b["used_at_baseline"]))

    def voice_allowed(self, chars: int = 0) -> bool:
        rem = self.cartesia_remaining()
        return rem is not None and rem - chars >= LIMITS["cartesia_reserve"]

    def require_voice(self, chars: int = 0) -> None:
        self.refresh()
        rem = self.cartesia_remaining()
        if rem is None:
            raise BudgetExceeded(
                "Cartesia balance not recorded: run "
                "'python -m lucy_spike.budget set-cartesia-remaining <credits>' first"
            )
        if not self.voice_allowed(chars):
            raise BudgetExceeded(
                f"Cartesia: about {rem} credits left; reserve is {LIMITS['cartesia_reserve']}"
            )

    def summary(self) -> dict:
        q = self.data["quantities"]
        return {
            "committed_usd_estimate": self.committed,
            "local_stop_usd": self.stop_at,
            "spike_cap_usd": SPIKE_CAP_USD,
            "by_provider_usd": self.data["by_provider"],
            "cartesia_credits_used_locally": int(q.get("cartesia_char", 0)),
            "cartesia_remaining_estimate": self.cartesia_remaining(),
            "cartesia_baseline": self.data.get("cartesia_baseline"),
            "deepgram_minutes": round(q.get("deepgram_second", 0) / 60, 2),
            "openai_web_search_calls": int(q.get("openai_web_search_call", 0)),
            "livekit_minutes": round(q.get("livekit_minute", 0), 1),
        }


VENDOR_KEYS = {
    # key: (unit, description)
    "openai-usd": ("usd", "OpenAI project cost to date (Usage page, project Diski9-Lucy)"),
    "deepgram-usd": ("usd", "Deepgram usage cost to date (Console > Usage/Billing)"),
    "cartesia-remaining": ("credits", "Cartesia remaining credits (dashboard)"),
    "livekit-minutes": ("minutes", "LiveKit WebRTC/participant minutes this month (dashboard)"),
}


def record_vendor(led: Ledger, key: str, value: float) -> None:
    """Store a figure read from a provider dashboard. A Cartesia balance also becomes the
    new baseline, so the actual balance always overrides the local estimate."""
    if key not in VENDOR_KEYS:
        raise ValueError(f"unknown vendor key {key!r}; use one of {sorted(VENDOR_KEYS)}")
    if value < 0:
        raise ValueError("value must be >= 0")
    prev_remaining = led.cartesia_remaining()
    with led._lock, led._file_lock():
        led.data = led._load()
        vr = led.data.setdefault("vendor_reported", {})
        entry = {
            "value": value,
            "unit": VENDOR_KEYS[key][0],
            "recorded": time.strftime("%Y-%m-%dT%H:%M:%S"),
        }
        if key == "cartesia-remaining":
            entry["local_estimate_before"] = prev_remaining
        vr[key] = entry
        led._save()
    if key == "cartesia-remaining":
        led.set_cartesia_remaining(int(value))


def reconcile(led: Ledger) -> list[dict]:
    """Local estimates (raw list-price and with the safety factor) against dashboards.
    A provider is flagged when the dashboard exceeds the safety-factored estimate."""
    led.refresh()
    vr = led.data.get("vendor_reported", {})
    by = led.data["by_provider"]
    rows = []
    for prov, key in (("openai", "openai-usd"), ("deepgram", "deepgram-usd")):
        local = float(by.get(prov, 0.0))
        v = vr.get(key)
        row = {
            "provider": prov,
            "unit": "usd",
            "local_with_factor": round(local, 6),
            "local_list_price": round(local / SAFETY_FACTOR, 6),
            "dashboard": v["value"] if v else None,
        }
        if v:
            row["verdict"] = (
                "ok: estimate covers dashboard"
                if v["value"] <= local + 1e-9
                else "UNDERESTIMATE: review the price table"
            )
        rows.append(row)
    c = vr.get("cartesia-remaining")
    row = {
        "provider": "cartesia",
        "unit": "credits",
        "local_used_total": led.cartesia_used(),
        "dashboard_remaining": None,
    }
    if c:
        row["dashboard_remaining"] = c["value"]
        est = c.get("local_estimate_before")
        if est is not None:
            row["local_estimate_remaining"] = est
            row["difference_credits"] = int(c["value"] - est)
            row["verdict"] = (
                "ok: dashboard at or above estimate"
                if c["value"] >= est
                else "UNDERESTIMATE: Cartesia used more than counted locally"
            )
    rows.append(row)
    lk = vr.get("livekit-minutes")
    rows.append(
        {
            "provider": "livekit",
            "unit": "minutes",
            "local_minutes": round(led.data["quantities"].get("livekit_minute", 0), 1),
            "dashboard": lk["value"] if lk else None,
        }
    )
    return rows


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    led = Ledger()
    if argv[:1] == ["set-cartesia-remaining"] and len(argv) == 2:
        led.set_cartesia_remaining(int(argv[1].replace(",", "")))
    elif argv[:1] == ["record-vendor"] and len(argv) == 3:
        record_vendor(led, argv[1], float(argv[2].replace(",", "")))
    elif argv == ["reconcile"]:
        print(json.dumps(reconcile(led), indent=2))
        return 0
    elif argv:
        print(
            "usage: python -m lucy_spike.budget [set-cartesia-remaining <credits> | "
            "record-vendor <" + "|".join(VENDOR_KEYS) + "> <value> | reconcile]"
        )
        return 2
    print(json.dumps(led.summary(), indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
