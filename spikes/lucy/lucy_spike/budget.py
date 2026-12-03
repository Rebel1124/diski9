"""Conservative local spending guard for the spike (US$25 aggregate cap).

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

# Owner-authorised revision (P9-CP91B-BUDGET-25, 3 Dec 2026): hard spike cap $25, local
# operational stop $20, protected billing buffer $5 (was $15 / $10 / $5). Historical
# spend and reservations are kept; the ledger is never reset. The extra headroom is not
# an authorisation for unrestricted paid testing: each paid run still needs approval.
SPIKE_CAP_USD = 25.00
STOP_CEILING_USD = 20.00
# The variable can only LOWER the stop; values above the ceiling are ignored.
STOP_AT_USD = min(
    float(os.environ.get("LUCY_SPIKE_STOP_USD", str(STOP_CEILING_USD))), STOP_CEILING_USD
)
BILLING_BUFFER_USD = 5.00  # protected headroom between the local stop and the cap
assert STOP_CEILING_USD + BILLING_BUFFER_USD <= SPIKE_CAP_USD
# Test 5: streamed TTS was undercounted by about 10.8 % (1,230 of about 11,400 credits).
# Credits are now counted as text is sent to synthesis; a 15 % margin is applied to the
# remaining-credit estimate until a reconciliation confirms the new counting.
CARTESIA_CREDIT_MARGIN = float(os.environ.get("LUCY_CARTESIA_MARGIN", "1.15"))
# Providers whose spike usage is covered by credits already paid for in a plan with
# overages disabled: no extra cash exposure, protected by the credit reserve instead.
PLAN_COVERED = {"cartesia"}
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
    "livekit_minute": 0.0,  # session (room) minutes
    "livekit_participant_minute": 0.0,  # WebRTC participant minutes (browser + local agent)
}
LIMITS = {
    "web_searches_per_investigation": 12,
    "max_output_tokens_research": 6000,
    "max_output_tokens_chat": 600,
    # Hard stop for one investigation. Test 5 run 2: 120 s most probably cut off a run in
    # progress (finding 21), wasting its spend. Cost is bounded by the token and search
    # caps, not by this timeout, so a longer limit wastes less. The < 90 s acceptance
    # target is unchanged. 180 s approved by the owner (P9-T5R2-D3, not a latency change);
    # LUCY_RESEARCH_TIMEOUT_S=120 restores the run 2 value.
    "research_timeout_s": float(os.environ.get("LUCY_RESEARCH_TIMEOUT_S", "180")),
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
        self._base_stop = stop_at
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
    def commitments_usd(self) -> float:
        return round(sum(c["usd"] for c in self.data.get("commitments", [])), 2)

    @property
    def stop_at(self) -> float:
        return self._base_stop

    @stop_at.setter
    def stop_at(self, value: float) -> None:
        self._base_stop = value

    @property
    def enforced(self) -> bool:
        return bool(self.data.get("commitments_enforced"))

    @property
    def cap_relevant_usd(self) -> float:
        """Cash commitments + estimated variable usage NOT already paid for by plan credits
        (Cartesia Pro credits, overages disabled). Avoids counting Cartesia twice."""
        by = self.data["by_provider"]
        variable = sum(v for k, v in by.items() if k not in PLAN_COVERED)
        return round(self.commitments_usd + variable, 6)

    @property
    def basis_name(self) -> str:
        return "cap_relevant" if self.enforced else "all_variable_estimates"

    def basis_usd(self) -> float:
        """What the local stop is compared with: all variable estimates (default), or
        the cap-relevant total once the owner approves commitment enforcement."""
        return self.cap_relevant_usd if self.enforced else self.committed

    def basis_cost(self, usage: dict) -> float:
        if not self.enforced:
            return cost(usage)
        return cost({k: q for k, q in usage.items() if k.split("_", 1)[0] not in PLAN_COVERED})

    @property
    def committed(self) -> float:
        return float(self.data["committed_usd"])

    @property
    def outstanding(self) -> float:
        return sum(r.usd for r in self._reserved.values())

    def headroom(self) -> float:
        return round(self.stop_at - self.basis_usd() - self.outstanding, 6)

    def reserve(self, usage: dict, label: str) -> Reservation:
        self.refresh()
        usd = self.basis_cost(usage)
        with self._lock:
            if self.basis_usd() + self.outstanding + usd > self.stop_at:
                raise BudgetExceeded(
                    f"refused '{label}': estimated ${usd:.2f} would pass the local stop "
                    f"${self.stop_at:.2f} (basis ${self.basis_usd():.2f}, "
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

    def settle(self, r: Reservation | None, usage: dict, label: str | None = None) -> float:
        """Commit measured usage. Cumulative across processes and restarts: the file is
        re-read under an exclusive lock before the increment is applied and saved.
        Spend is also kept per label (research, lookup, chat, chat-unmetered, stt, tts,
        livekit) so targeted fact-checks are tracked separately from full research."""
        usd = cost(usage)
        label = label or (r.label if r is not None else "other")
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
            bl = self.data.setdefault("by_label", {}).setdefault(label, {"usd": 0.0, "n": 0})
            bl["usd"] = round(bl["usd"] + usd, 6)
            bl["n"] += 1
            self.data["events"] += 1
            self._save()
        return usd

    def record(self, usage: dict, label: str) -> float:
        """Reserve-and-settle in one step (for metered streams after the fact)."""
        return self.settle(None, usage, label)

    def check_open(self) -> None:
        """Called before starting a session or investigation."""
        self.refresh()
        if self.headroom() <= 0:
            raise BudgetExceeded(
                f"local stop reached: ${self.basis_usd():.2f} of ${self.stop_at:.2f}"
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
        used = self.cartesia_used() - b["used_at_baseline"]
        return int(b["remaining"] - used * CARTESIA_CREDIT_MARGIN)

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
            # the enforced stop basis (cap-relevant once commitments are enforced) and the
            # headroom it leaves: what the browser footer shows (Run 2 review)
            "stop_basis_usd": round(self.basis_usd(), 6),
            "headroom_usd": round(self.stop_at - self.basis_usd(), 2),
            "local_stop_usd": self.stop_at,
            "committed_usd_estimate": self.committed,  # resource-consumption estimate
            "spike_cap_usd": SPIKE_CAP_USD,
            "by_provider_usd": self.data["by_provider"],
            "cartesia_credits_used_locally": int(q.get("cartesia_char", 0)),
            "cartesia_remaining_estimate": self.cartesia_remaining(),
            "cartesia_baseline": self.data.get("cartesia_baseline"),
            "deepgram_minutes": round(q.get("deepgram_second", 0) / 60, 2),
            "openai_web_search_calls": int(q.get("openai_web_search_call", 0)),
            "livekit_minutes": round(q.get("livekit_minute", 0), 1),
            "livekit": livekit_minutes(q),
            "commitments": self.data.get("commitments", []),
            "stop_basis": self.basis_name,
            "commitments_enforced": self.enforced,
            "by_label": self.data.get("by_label", {}),
        }


VENDOR_KEYS = {
    # key: (unit, description)
    "openai-usd": ("usd", "OpenAI project cost to date (Usage page, project Diski9-Lucy)"),
    "deepgram-usd": ("usd", "Deepgram usage cost to date (Console > Usage/Billing)"),
    "cartesia-remaining": ("credits", "Cartesia remaining credits (dashboard)"),
    "livekit-minutes": ("minutes", "deprecated alias of livekit-participant-minutes"),
    "livekit-participant-minutes": ("minutes", "LiveKit 'WebRTC participant minutes' (dashboard)"),
    "livekit-agent-minutes": ("minutes", "LiveKit agent session minutes (cloud-hosted agents)"),
}


def record_vendor(led: Ledger, key: str, value: float) -> None:
    """Store a figure read from a provider dashboard. A Cartesia balance also becomes the
    new baseline, so the actual balance always overrides the local estimate."""
    if key not in VENDOR_KEYS:
        raise ValueError(f"unknown vendor key {key!r}; use one of {sorted(VENDOR_KEYS)}")
    if value < 0:
        raise ValueError("value must be >= 0")
    prev_remaining = led.cartesia_remaining()
    stale = False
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
            # Run 4 review: re-entering an un-refreshed dashboard balance re-based the
            # estimate on "used now" and silently dropped the session's counted usage.
            # The same figure again after new local usage is treated as stale: recorded,
            # flagged, and NOT used as the new baseline.
            base = led.data.get("cartesia_baseline") or {}
            stale = base.get("remaining") == int(value) and led.cartesia_used() > base.get(
                "used_at_baseline", led.cartesia_used()
            )
            entry["stale_suspected"] = stale
        vr[key] = entry
        # full history: a later figure (e.g. after a plan top-up) never hides an earlier
        # discrepancy
        led.data.setdefault("vendor_history", []).append({"key": key, **entry})
        led._save()
    if key == "cartesia-remaining" and not stale:
        led.set_cartesia_remaining(int(value))
    elif stale:
        print(
            "Cartesia balance unchanged since the last entry although usage was counted "
            "since: the dashboard has probably not refreshed. Recorded as stale; the local "
            "estimate (with its margin) is kept. Re-enter once the dashboard updates.",
            file=sys.stderr,
        )


def livekit_minutes(q: dict) -> dict:
    """Participant minutes: measured (tracked since the Test 5 review) and derived for
    earlier sessions (session minutes x 2 participants: browser + local agent)."""
    session_min = q.get("livekit_minute", 0)
    measured = q.get("livekit_participant_minute", 0)
    legacy_session = max(session_min - measured / 2, 0) if measured else session_min
    derived = 2 * legacy_session
    return {
        "session_minutes": round(session_min, 1),
        "participant_minutes_measured": round(measured, 1),
        "participant_minutes_derived_historical": round(derived, 1),
        "participant_minutes_total": round(measured + derived, 1),
    }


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
    lkm = livekit_minutes(led.data["quantities"])
    session_min = lkm["session_minutes"]
    local_part = lkm["participant_minutes_total"]
    lk = vr.get("livekit-participant-minutes") or vr.get("livekit-minutes")
    ag = vr.get("livekit-agent-minutes")
    row = {
        "provider": "livekit",
        "unit": "minutes",
        "local_session_minutes": round(session_min, 1),
        "local_participant_minutes": local_part,
        "local_participant_minutes_measured": lkm["participant_minutes_measured"],
        "local_participant_minutes_derived_historical": lkm[
            "participant_minutes_derived_historical"
        ],
        "dashboard_participant_minutes": lk["value"] if lk else None,
        "dashboard_agent_minutes": ag["value"] if ag else "not displayed (not a measured zero)",
        "note": "participant minutes = room minutes x participants (browser + local "
        "agent); agent session minutes apply only to LiveKit-hosted agents",
    }
    if lk:
        diff = lk["value"] - local_part
        row["difference_minutes"] = round(diff, 1)
        row["verdict"] = (
            "ok: within 10 % of the dashboard"
            if abs(diff) <= 0.1 * max(lk["value"], 1)
            else "REVIEW: participant minutes differ by more than 10 %"
        )
    rows.append(row)
    return rows


def record_commitment(led: Ledger, name: str, usd: float, period: str, renews: str) -> None:
    """A recurring subscription approved by the owner (cash), kept apart from estimated
    resource consumption."""
    with led._lock, led._file_lock():
        led.data = led._load()
        cs = [c for c in led.data.setdefault("commitments", []) if c["name"] != name]
        cs.append(
            {
                "name": name,
                "usd": float(usd),
                "period": period,
                "renews": renews,
                "recorded": time.strftime("%Y-%m-%dT%H:%M:%S"),
            }
        )
        led.data["commitments"] = cs
        led._save()


def set_commitments_enforced(led: Ledger, on: bool) -> None:
    with led._lock, led._file_lock():
        led.data = led._load()
        led.data["commitments_enforced"] = bool(on)
        led._save()


FUNDING = {  # how each provider's usage is paid for during the spike
    "openai": "prepaid account credit (bought before the spike; not new cash)",
    "deepgram": "free promotional credit ($200)",
    "cartesia": "plan credits (Free, then Pro allocation)",
    "livekit": "Build plan allowance (free)",
}


def report(led: Ledger) -> dict:
    """Owner budget view: cash, credit consumption, estimates, commitments, remaining."""
    led.refresh()
    vr = led.data.get("vendor_reported", {})
    by = led.data["by_provider"]
    est = round(led.committed, 6)
    alt = est if led.enforced else led.cap_relevant_usd
    commitments = led.data.get("commitments", [])
    cash = round(sum(c["usd"] for c in commitments), 2)
    return {
        "actual_cash_expenditure_usd": {
            "subscriptions": cash,
            "items": commitments,
            "note": "provider usage is drawn from prepaid or free credit (below), not new cash",
        },
        "credit_consumption_dashboard": {
            "openai_usd": vr.get("openai-usd", {}).get("value"),
            "deepgram_usd": vr.get("deepgram-usd", {}).get("value"),
            "cartesia_remaining_credits": vr.get("cartesia-remaining", {}).get("value"),
            "livekit_participant_minutes": (
                vr.get("livekit-participant-minutes") or vr.get("livekit-minutes") or {}
            ).get("value"),
            "livekit_agent_minutes": (vr.get("livekit-agent-minutes") or {}).get(
                "value", "not displayed (not a measured zero)"
            ),
            "funding": FUNDING,
        },
        "estimated_resource_consumption_usd": {
            "total": est,
            "by_provider": by,
            "note": "local, x1.25 safety factor",
        },
        "recurring_commitments": commitments,
        "spike_budget": {
            "cap_usd": SPIKE_CAP_USD,
            "local_stop_usd": led.stop_at,
            "billing_buffer_usd": BILLING_BUFFER_USD,
            "cap_relevant_usd": round(led.cap_relevant_usd, 6),
            "cap_relevant_note": "subscriptions (cash) + variable estimates for usage not "
            "covered by plan credits; Cartesia credits are paid by the "
            "subscription and protected by the credit reserve",
            "remaining_under_cap_usd": round(SPIKE_CAP_USD - led.cap_relevant_usd, 2),
            "all_variable_estimates_usd": est,
            "commitments_enforced": led.enforced,
            # the ENFORCED basis and headroom (what actually stops the spike); the other
            # basis is shown only for comparison and is labelled as not enforced
            "stop_basis": led.basis_name,
            "stop_basis_usd": round(led.basis_usd(), 6),
            "headroom_to_local_stop_usd": round(led.stop_at - led.basis_usd(), 2),
            "not_enforced_comparison": {
                "basis": "all_variable_estimates" if led.enforced else "cap_relevant",
                "basis_usd": round(alt, 6),
                "headroom_usd": round(led.stop_at - alt, 2),
                "note": "for comparison only; this basis does NOT stop the spike",
            },
        },
    }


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
    elif argv == ["report"]:
        print(json.dumps(report(led), indent=2))
        return 0
    elif argv[:1] == ["record-commitment"] and len(argv) == 5:
        record_commitment(led, argv[1], float(argv[2]), argv[3], argv[4])
    elif argv[:1] == ["enforce-commitments"] and len(argv) == 2 and argv[1] in ("on", "off"):
        set_commitments_enforced(led, argv[1] == "on")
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
