"""Per-owner research budget: reservations, settlement and limits (Phase 9 CP9.5-B).

Approved architecture (D-5B-1 to D-5B-3, D-5B-7), migration-free:

* **Investigations.** The ``running`` research row *is* the reservation: it is inserted
  with its ``provider.reserved_usd`` in one transaction that first takes a per-owner
  PostgreSQL advisory lock, reconciles abandoned runs, and checks the limits and the
  monthly ceiling. Finalisation and the single settlement ledger row are written
  together in one transaction under the same lock; the ``WHERE status = 'running'``
  guard makes them exactly-once (a late or duplicate finalisation rolls back with its
  settlement).
* **Fact-checks.** No run row exists, so a fact-check is **pre-charged**: a ledger
  reservation row (``units.kind = "reservation"``, a unique ``lookup_id``) carrying the
  worst-case cap-relevant amount is inserted under the lock before any request. Its
  settlement row (``kind = "settlement"``) is inserted at most once per ``lookup_id``,
  under the lock, only when the reservation exists; it is cap-relevant only for usage
  above the pre-charge. This is the historical ``precharge`` policy.
* **Lookups, usage-based (C3-M, P9-C3M-SETTLE, prospective).** New lookup reservations
  carry ``charge_model = "usage_v2"`` and a cap-relevant amount of 0; while unsettled,
  their sealed ``reserved_usd`` counts against the ceiling as an open reservation (as a
  running investigation does). The single settlement carries the whole charge: reported
  usage x safety factor (the unused reservation is released), the full reservation when
  usage is unreported or the call was abandoned, 0 when nothing was sent. An unsettled
  ``usage_v2`` reservation older than ``lookup_abandon_after_s`` is settled ``abandoned``
  at its full reservation under the lock; a late settlement then finds it settled and
  adds nothing. Rows without the marker keep their ``precharge`` meaning exactly; no
  historical row is rewritten and no counter changes (the daily count still counts
  reservation rows).
* **Abandoned runs.** A run still ``running`` ``abandon_after_s`` after it was requested
  is finalised as ``failed`` / ``research_failed`` (reason ``abandoned``) and charged its
  full **sealed** reservation, without any provider call. ``abandon_after_s`` is derived
  from the single limits authority as the investigation deadline plus a 120 s grace
  (CP9.5-C2a Candidate D: 600 + 120 = 720 s). The grace is an engineering assumption for
  the controlled owner-only environment, not a universal guarantee.
* **Sealed reservations (CP9.5-C2a U4).** A run's reservation is read from its sealed
  provider metadata (``reservation_metadata``), never from the current configuration, so
  a configuration change never revalues a record. Only recognised offline
  (``FakeProvider``) rows with no sealing metadata are legacy and use the historical
  ``LEGACY_INVESTIGATION_RESERVED_USD`` (0.60). Missing, unrecognised, partial or
  malformed metadata cannot be classified: ``ReservationUnknown`` (a ``BudgetRefused``)
  fails closed instead of guessing (``reservation_record``).
* **Scope.** Per authenticated owner (row-level security makes other owners' rows
  invisible). App-wide limits for a multi-user deployment need a separate review.

Amounts are application **estimates** priced from a versioned table with the 1.25
safety factor; they are not provider invoices, and the application cannot guarantee a
hard provider billing ceiling (hosted search can add input tokens beyond its control).
The monthly ceiling is a runtime limit, not a spending authorisation.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from decimal import ROUND_HALF_EVEN, Decimal, localcontext
from zoneinfo import ZoneInfo

from .limits import INVESTIGATION_LIMITS

CENTS6 = Decimal("0.000001")
CHARGE_BASES = ("reported", "unreported_reservation", "abandoned", "not_sent")
PRECHARGE, USAGE_V2 = "precharge", "usage_v2"  # lookup charge models (rows without: precharge)
ACTIVITIES = ("fact_check", "conversation")  # lookup activity types (C3-M)
# CP9.8 Stage B (P9-CP98-D6): voice usage. Speech recognition and synthesis are reserved
# and settled exactly like a usage_v2 lookup (a reservation row and at most one settlement
# row sharing an identifier in ``units.lookup_id``), under the ledger's existing ``stt`` and
# ``tts`` operations (allowed by ``app_0013`` since CP9.2; no migration). They count against
# the one monthly ceiling while open and when settled, but never against the daily lookup
# count, the in-flight lookup limit or the conversation runaway guard, which count text
# turns and fact-checks (``operation = 'lookup'`` only). Their own guard is the number of
# open voice reservations per owner.
VOICE = "voice"
VOICE_OPERATIONS = ("stt", "tts")
RESERVED_OPERATIONS = ("lookup", *VOICE_OPERATIONS)  # reservation/settlement row pairs
# Lookup deadlines are at most 120 s (assessment); an unsettled usage_v2 reservation this
# old is treated as abandoned and charged in full.
LOOKUP_ABANDON_AFTER_S = 300

# CP9.6 (P9-CEILING-20, owner, 10 Dec 2026): the single authority for the approved monthly
# application ceiling. Lucy runtimes must set ``LUCY_MONTHLY_BUDGET_USD`` explicitly to a
# value no higher than this (``require_authorised_ceiling``); the ``BudgetConfig`` default
# (US$50, P9-D7) can therefore never apply silently. Raising it needs a reviewed commit.
# CP9.8 K6 (P9-CP98-K6, owner): US$20 -> US$30. Scope: the authority every Lucy runtime is
# checked against. Lucy is owner-only (``lucy.research`` entitlement) and runs only under the
# owner's evaluation launcher, which sets month-to-date + the session's own allowance (never
# the authority itself); no deployment sets the variable. No public or beta exposure.
# CP9.8 (P9-CP98-AUTH-25-35, owner, 17 Dec 2026): US$30 -> US$35, same scope and checks.
APPLICATION_CEILING_USD = Decimal("35")
# earlier authorities, for the records only (never enforced again)
PREVIOUS_APPLICATION_CEILINGS_USD = (
    Decimal("20"),  # 10 Dec 2026 - 17 Dec 2026 (P9-CEILING-20)
    Decimal("30"),  # 17 Dec 2026, K6 (P9-CP98-K6) until P9-CP98-AUTH-25-35
)
# the US$10 ceiling that applied to C2a, C2b, C3-L and the final C3 calibration (records)
HISTORICAL_APPLICATION_CEILING_USD = Decimal("10")
# informational monthly review point: a notice, never a cutoff or gate (K6: US$16 -> US$24
# with the US$30 ceiling; retained at US$24 by the owner when the ceiling became US$35)
MONTHLY_REVIEW_POINT_USD = Decimal("24")


class CeilingNotAuthorised(TypeError):
    """The configured monthly ceiling is missing, invalid or above the approved value."""


def require_authorised_ceiling(raw: str | None) -> Decimal:
    """Fail closed (P9-CEILING-20): the ceiling must be set explicitly, positive and no
    higher than ``APPLICATION_CEILING_USD``. Returns the parsed value."""
    try:
        value = Decimal(str(raw).strip()) if raw not in (None, "") else None
    except Exception:  # noqa: BLE001 - any unparsable value is refused
        value = None
    if value is None or not value.is_finite() or value <= 0:
        raise CeilingNotAuthorised("LUCY_MONTHLY_BUDGET_USD must be set explicitly (no "
                                   "implicit US$50 default)")  # fmt: skip
    if value > APPLICATION_CEILING_USD:
        raise CeilingNotAuthorised(f"LUCY_MONTHLY_BUDGET_USD {value} exceeds the authorised "
                                   f"US${APPLICATION_CEILING_USD} application ceiling")  # fmt: skip
    return value


def review_point_reached(month_committed_usd: Decimal) -> bool:
    """Informational only: whether month-to-date commitments reached the review point."""
    return Decimal(month_committed_usd) >= MONTHLY_REVIEW_POINT_USD


class BudgetRefused(RuntimeError):
    """A request refused before any provider call (reason code only)."""

    def __init__(self, reason: str, detail: str = "", *, resume_at: datetime | None = None):
        self.reason, self.detail = reason, detail
        self.resume_at = resume_at  # C3: runaway guard only - when admission is possible again
        super().__init__(f"research refused: {reason}" + (f" ({detail})" if detail else ""))


class ReservationUnknown(BudgetRefused):
    """A running research row whose reservation cannot be established (partial or
    malformed reservation metadata). Fails closed: nothing is reserved, reconciled or
    summarised on a guessed amount."""

    def __init__(self, detail: str):
        super().__init__("reservation_unknown", detail)


# The reservation that applied to every investigation before reservation metadata was
# sealed with runs (historical semantics; never the current configuration's value).
LEGACY_INVESTIGATION_RESERVED_USD = Decimal("0.60")
RESERVATION_KEYS = ("reserved_usd", "reserved_estimated_usd", "reserved_units")
# every key ``reservation_metadata`` has sealed since CP9.5-B
SEALED_KEYS = RESERVATION_KEYS + ("safety_factor", "pricing_version")
PAID_PROVIDER = "openai"
# recognised provider identities: the paid provider, and the offline FakeProvider (the
# only research provider before CP9.5-B; the only one the unreserved path accepts)
OFFLINE_PROVIDERS = ("fake",)
RECOGNISED_PROVIDERS = (PAID_PROVIDER, *OFFLINE_PROVIDERS)
# the unit names of the price table, unchanged since CP9.5-B (PRICING_VERSION
# e8d3a6d993aa451e); a historical contract, not imported from the current table
RESERVATION_UNIT_NAMES = frozenset(
    {"openai_input", "openai_cached_input", "openai_output", "openai_web_search_call"}
)
_PRICING_VERSION = re.compile(r"[0-9a-f]{16}")
# Recognised historical pricing contracts (CP9.5-C2a targeted refinement E1): the price
# table and safety factor each sealed ``pricing_version`` stands for, copied from the
# repository history (``research_providers/pricing.py``, identical from CP9.5-B
# ``def6bff`` to ``bbd785a``; its SHA-256-based version is ``e8d3a6d993aa451e``). A sealed
# reservation must reconcile exactly to its contract under the original rounding: the
# estimate is the unit total rounded to 6 dp, the reservation is the unit total x safety
# factor rounded to 6 dp (Decimal default context: 28 digits, ROUND_HALF_EVEN). This is a
# frozen historical record, not a pricing registry: a new price table is a new entry here
# only through owner-approved review.
HISTORICAL_PRICING_CONTRACTS = {
    "e8d3a6d993aa451e": (
        {
            "openai_input": Decimal("2.00") / 1_000_000,
            "openai_cached_input": Decimal("0.10") / 1_000_000,
            "openai_output": Decimal("10.00") / 1_000_000,
            "openai_web_search_call": Decimal("10.00") / 1000,
        },
        Decimal("1.25"),
    ),
}
SEALED = "sealed"
LEGACY = "legacy"


def _env_int(name: str, default: int) -> int:
    v = os.environ.get(name)
    return int(v) if v not in (None, "") else default


@dataclass(frozen=True)
class BudgetConfig:
    """Configurable MVP defaults (D-5B-7)."""

    monthly_ceiling_usd: Decimal = Decimal("50")
    daily_investigations: int = 15
    daily_fact_checks: int = 40
    max_running_investigations: int = 1
    max_inflight_fact_checks: int = 1
    timezone: str = "Africa/Johannesburg"
    # derived from the single limits authority (deadline + grace); not read from the
    # environment, and production runtimes refuse any other value
    abandon_after_s: int = INVESTIGATION_LIMITS.abandon_after_s
    fact_check_inflight_s: int = 120
    alert_levels_usd: tuple = (Decimal("25"), Decimal("40"))
    # C3-M (P9-C3M-LIMITS). Defaults keep the historical behaviour exactly; trusted
    # server-side profiles (``LIMITS_PROFILES``, env ``LUCY_LIMITS_PROFILE``) set them.
    profile: str = "dev"
    count_conversation_lookups: bool = True  # private: conversation not day-counted
    runaway_max_calls: int | None = None  # rolling cap on paid lookups (None: off)
    runaway_window_s: int = 600
    # CP9.8 Gate L1 corrections (C3, P9-CP98-L1-CORR-AUTH): a spoken (Talk) turn is admitted
    # while the owner's aggregate count is below this; every other lookup (Chat turns,
    # fact-checks, assessments) still needs the aggregate below ``runaway_max_calls``. One
    # owner-level count, two admission thresholds: Chat and Talk are not separate
    # allowances, so the aggregate never exceeds the larger threshold. None: Talk uses
    # ``runaway_max_calls`` (the code default keeps the historical behaviour exactly).
    talk_runaway_max_calls: int | None = None
    lookup_abandon_after_s: int = LOOKUP_ABANDON_AFTER_S
    # CP9.8 Stage B: at most this many unsettled voice reservations per owner (two
    # recognition blocks overlapping at a rotation plus one synthesis allowance)
    max_open_voice_reservations: int = 3

    @classmethod
    def from_env(cls) -> BudgetConfig:
        d = cls()
        ceiling = os.environ.get("LUCY_MONTHLY_BUDGET_USD")
        profile = limits_profile(os.environ.get("LUCY_LIMITS_PROFILE"))
        p = LIMITS_PROFILES[profile]
        return cls(
            monthly_ceiling_usd=Decimal(ceiling) if ceiling else d.monthly_ceiling_usd,
            daily_investigations=_env_int("LUCY_DAILY_INVESTIGATIONS", d.daily_investigations),
            daily_fact_checks=_env_int("LUCY_DAILY_FACT_CHECKS", d.daily_fact_checks),
            max_inflight_fact_checks=p["max_inflight_fact_checks"],
            profile=profile,
            count_conversation_lookups=p["count_conversation_lookups"],
            runaway_max_calls=_env_int("LUCY_RUNAWAY_MAX_CALLS", p["runaway_max_calls"]),
            runaway_window_s=_env_int("LUCY_RUNAWAY_WINDOW_S", p["runaway_window_s"]),
            talk_runaway_max_calls=_env_int(
                "LUCY_TALK_RUNAWAY_MAX_CALLS", p["talk_runaway_max_calls"]
            ),
        )


# Activity-limit profiles (C3-M, P9-C3M-LIMITS). Selected only by trusted server-side
# configuration; a user can never choose one. ``private`` is refused at runtime unless the
# authoriser requires the owner role (``research_service.settings``). ``beta`` is never
# looser than ``dev``. Financial ceilings are not part of a profile.
LIMITS_PROFILES = {
    "dev": {"max_inflight_fact_checks": 1, "count_conversation_lookups": True,
            "runaway_max_calls": 30, "runaway_window_s": 600, "talk_runaway_max_calls": 45},
    "private": {"max_inflight_fact_checks": 2, "count_conversation_lookups": False,
                "runaway_max_calls": 30, "runaway_window_s": 600,
                "talk_runaway_max_calls": 45},
    "beta": {"max_inflight_fact_checks": 1, "count_conversation_lookups": True,
             "runaway_max_calls": 30, "runaway_window_s": 600, "talk_runaway_max_calls": 45},
}  # fmt: skip
# CP9.8 C3: the conversation channel a lookup reservation was made for ("voice": a spoken
# Talk turn, or a fact-check inside one); anything else is "text"
CHANNELS = ("text", "voice")


def limits_profile(value: str | None) -> str:
    """The configured profile name (default ``dev``); an unknown name fails closed."""
    name = (value or "dev").strip().lower()
    if name not in LIMITS_PROFILES:
        raise ValueError(f"unknown LUCY_LIMITS_PROFILE {value!r}")
    return name


@dataclass(frozen=True)
class Periods:
    day_start: datetime
    day_end: datetime
    month_start: datetime
    month_end: datetime


def periods(now: datetime, tz: str) -> Periods:
    """Local (Africa/Johannesburg by default) day and month bounds, timezone-aware."""
    if now.tzinfo is None:
        raise ValueError("budget times must be timezone-aware")
    z = ZoneInfo(tz)
    local = now.astimezone(z)
    day = local.replace(hour=0, minute=0, second=0, microsecond=0)
    month = day.replace(day=1)
    nxt = (month + timedelta(days=32)).replace(day=1)
    return Periods(day, day + timedelta(days=1), month, nxt)


@dataclass(frozen=True)
class Reservation:
    """What a request reserves and the limits it is checked against."""

    kind: str  # research or lookup
    reserved_usd: Decimal  # cap-relevant worst case (list estimate x safety factor)
    estimated_usd: Decimal  # the reservation's list-price estimate
    now: datetime
    config: BudgetConfig
    pricing_version: str
    provider: str
    model: str
    units: dict = field(default_factory=dict)  # the reserved units
    safety_factor: Decimal = Decimal("1.25")
    # lookups only (C3-M): activity type and charge model. The production callers
    # (fact-check, collaborative assessment, discussion probe) pass USAGE_V2; the
    # dataclass default keeps the historical policy for any other construction.
    activity: str = "fact_check"
    charge_model: str = PRECHARGE
    # CP9.5-C2a U1: the monotonic reading taken with ``now``; the local execution
    # budget of an investigation counts from here (None: from worker start)
    started_monotonic: float | None = None
    # CP9.5-C2a U3: refuse, under the budget lock and before any reconciliation, when
    # the owner has any running research row (the C2a final execution gate)
    refuse_if_running: bool = False
    # CP9.6 Stage 3 R6: a fact-check made inside a conversation turn, while that turn's
    # own lookup reservation is still open. It may run beside that one reservation only
    # (one extra in flight); every ceiling, daily limit and the runaway guard still apply.
    nested_in_turn: bool = False
    # CP9.8 Stage B: for ``kind == "voice"``, the ledger operation (``stt`` or ``tts``)
    voice_operation: str | None = None
    # CP9.8 C3: for lookups, the conversation channel ("voice" admits against the Talk
    # threshold; recorded in the reservation row so the ledger shows it)
    channel: str = "text"


@dataclass
class BudgetState:
    month_cap_used: Decimal = Decimal(0)  # ledger cap-relevant rows in the month
    open_reserved: Decimal = Decimal(0)  # running investigations (any period)
    running_investigations: int = 0
    investigations_today: int = 0
    fact_checks_today: int = 0  # every lookup reservation today (the historical count)
    inflight_fact_checks: int = 0
    # C3-M
    open_lookup_reserved: Decimal = Decimal(0)  # unsettled usage_v2 lookup reservations
    conversation_lookups_today: int = 0
    # lookup reservations within the runaway window, all channels and activities (one
    # owner-level count); C3: a reservation settled ``not_sent`` (definitively never
    # dispatched, nothing charged) is not counted; an unsettled one always is
    recent_lookups: int = 0
    # C3: the times of those counted reservations, oldest first (for the resume time)
    recent_lookup_times: tuple = ()
    # CP9.8 Stage B: unsettled voice reservations (any age) and their sealed amounts
    open_voice_reservations: int = 0
    open_voice_reserved: Decimal = Decimal(0)


def runaway_limit(cfg: BudgetConfig, channel: str) -> int | None:
    """The admission threshold on the owner's aggregate count for this channel (C3)."""
    if channel == "voice" and cfg.talk_runaway_max_calls is not None:
        return cfg.talk_runaway_max_calls
    return cfg.runaway_max_calls


def runaway_resume_at(state: BudgetState, cfg: BudgetConfig, limit: int) -> datetime | None:
    """When the aggregate count next falls below ``limit``: the counted reservation that
    must leave the window, plus the window (None when the times are not known)."""
    times = sorted(state.recent_lookup_times or ())
    k = state.recent_lookups - limit
    if not times or k < 0 or k >= len(times):
        return None
    return times[k] + timedelta(seconds=cfg.runaway_window_s)


def check(state: BudgetState, r: Reservation) -> None:
    """Raise BudgetRefused unless the reservation fits every limit."""
    cfg = r.config
    if r.kind == "research":
        if state.running_investigations >= cfg.max_running_investigations:
            raise BudgetRefused("investigation_running", "one running investigation per owner")
        if state.investigations_today >= cfg.daily_investigations:
            raise BudgetRefused("daily_limit", f"{cfg.daily_investigations} investigations a day")
    elif r.kind == "lookup":
        if r.activity not in ACTIVITIES or r.charge_model not in (PRECHARGE, USAGE_V2):
            raise ValueError("unknown lookup activity or charge model")
        allowed = cfg.max_inflight_fact_checks + (1 if r.nested_in_turn else 0)
        if state.inflight_fact_checks >= allowed:
            raise BudgetRefused("fact_check_running",
                                f"{cfg.max_inflight_fact_checks} lookup(s) at a time")  # fmt: skip
        if r.channel not in CHANNELS:
            raise ValueError("unknown lookup channel")
        limit = runaway_limit(cfg, r.channel)
        if limit is not None and state.recent_lookups >= limit:
            raise BudgetRefused("runaway_guard", f"{limit} paid calls in "
                                f"{cfg.runaway_window_s // 60} minutes",
                                resume_at=runaway_resume_at(state, cfg, limit))  # fmt: skip
        if cfg.count_conversation_lookups:
            counted = state.fact_checks_today
        elif r.activity == "conversation":
            counted = None  # private profile: conversation is not day-counted
        else:
            counted = state.fact_checks_today - state.conversation_lookups_today
        if counted is not None and counted >= cfg.daily_fact_checks:
            raise BudgetRefused("daily_limit", f"{cfg.daily_fact_checks} fact-checks a day")
    elif r.kind == VOICE:
        if (r.voice_operation not in VOICE_OPERATIONS or r.activity != VOICE
                or r.charge_model != USAGE_V2):  # fmt: skip
            raise ValueError("a voice reservation needs a voice operation and usage_v2")
        if state.open_voice_reservations >= cfg.max_open_voice_reservations:
            raise BudgetRefused("voice_busy", f"{cfg.max_open_voice_reservations} open voice "
                                "reservations")  # fmt: skip
    else:
        raise ValueError(f"unknown reservation kind {r.kind!r}")
    committed = (state.month_cap_used + state.open_reserved + state.open_lookup_reserved
                 + state.open_voice_reserved)  # fmt: skip
    if committed + r.reserved_usd > cfg.monthly_ceiling_usd:
        raise BudgetRefused(
            "budget",
            f"month-to-date {committed:.2f} + reservation {r.reserved_usd:.2f} would pass "
            f"the {cfg.monthly_ceiling_usd:.2f} application ceiling",
        )


@dataclass(frozen=True)
class Settlement:
    operation: str  # research or lookup
    charge_basis: str  # CHARGE_BASES
    estimated_usd: Decimal  # list-price estimate (reported usage, else the reservation's)
    cap_relevant_usd: Decimal
    safety_factor: Decimal
    reserved_usd: Decimal
    reported_units: dict | None
    exceeded_reservation: bool
    pricing_version: str
    provider: str
    model: str
    lookup_id: str | None = None
    charge_model: str | None = None  # lookups: precharge or usage_v2

    def ledger_units(self) -> dict:
        out = {
            "kind": "settlement",
            "charge_basis": self.charge_basis,
            "reported": self.reported_units,
            "reserved_usd": str(self.reserved_usd),
            "exceeded_reservation": self.exceeded_reservation,
            "pricing_version": self.pricing_version,
        }
        if self.lookup_id is not None:
            out["lookup_id"] = self.lookup_id
        if self.charge_model is not None:
            out["charge_model"] = self.charge_model
        return out


def q6(x) -> Decimal:
    return Decimal(x).quantize(CENTS6)


def settle(
    pricing,
    r_reserved_usd: Decimal,
    r_estimated_usd: Decimal,
    *,
    operation: str,
    sent: bool,
    usage: dict | None,
    abandoned: bool = False,
    provider: str,
    model: str,
    lookup_id: str | None = None,
    charge_model: str = PRECHARGE,
) -> Settlement:
    """Conservative settlement of one request.

    Reported usage is charged in full (estimate x safety factor), even above the
    reservation; unknown usage after sending, and abandoned runs, are charged the
    full reservation; a request never sent costs nothing. For a pre-charged
    fact-check only usage above the pre-charge is cap-relevant at settlement
    (``precharge``); a ``usage_v2`` lookup settlement carries the whole charge (its
    reservation row carried none)."""
    sf = Decimal(str(pricing.SAFETY_FACTOR))
    if abandoned:
        basis, est, cap, units = "abandoned", r_estimated_usd, r_reserved_usd, None
    elif not sent:
        basis, est, cap, units = "not_sent", Decimal(0), Decimal(0), None
    elif usage:
        est = pricing.estimate(usage)
        basis, cap, units = "reported", est * sf, dict(usage)
    else:
        basis, est, cap, units = "unreported_reservation", r_estimated_usd, r_reserved_usd, None
    exceeded = basis == "reported" and q6(cap) > q6(r_reserved_usd)
    model_tag = None
    if operation in RESERVED_OPERATIONS:
        if charge_model not in (PRECHARGE, USAGE_V2):
            raise ValueError(f"unknown lookup charge model {charge_model!r}")
        model_tag = charge_model
        if charge_model == PRECHARGE and operation != "lookup":
            raise ValueError("voice usage is settled under usage_v2 only")
        if charge_model == PRECHARGE:  # the reservation row already carries the pre-charge
            cap = max(Decimal(0), cap - r_reserved_usd) if basis == "reported" else Decimal(0)
    return Settlement(operation, basis, q6(est), q6(cap), sf, q6(r_reserved_usd), units,
                      exceeded, pricing.PRICING_VERSION, provider, model, lookup_id,
                      model_tag)  # fmt: skip


def tts_characters(rows) -> int:
    """CP9.8 K6: the synthesis characters a set of ledger rows accounts for - each settled
    ``tts`` reservation at its reported characters (in full when abandoned or its usage is
    unknown, nothing when never sent), each still-open one at its reserved characters.
    Rows are ledger dicts with ``operation`` and ``units`` (either repository)."""
    reserved: dict[str, int] = {}
    settled: dict[str, dict] = {}
    for r in rows:
        if r.get("operation") != "tts":
            continue
        u = r.get("units") or {}
        lid = u.get("lookup_id")
        if u.get("kind") == "reservation":
            reserved[lid] = int((u.get("reserved") or {}).get("cartesia_characters") or 0)
        elif u.get("kind") == "settlement":
            settled[lid] = u
    total = 0
    for lid, size in reserved.items():
        s = settled.get(lid)
        if s is None or s.get("charge_basis") in ("abandoned", "unreported_reservation"):
            total += size  # open, or charged in full: counted in full
        elif s.get("charge_basis") == "reported":
            total += int((s.get("reported") or {}).get("cartesia_characters") or 0)
    return total


def reservation_metadata(r: Reservation) -> dict:
    """Sealed with the run's provider metadata: what was reserved, under which prices."""
    return {
        "reserved_usd": str(r.reserved_usd),
        "reserved_estimated_usd": str(r.estimated_usd),
        "reserved_units": dict(r.units),
        "safety_factor": str(r.safety_factor),
        "pricing_version": r.pricing_version,
    }


def lookup_reservation_units(lookup_id: str, r: Reservation) -> dict:
    out = {
        "kind": "reservation",
        "lookup_id": lookup_id,
        "reserved": dict(r.units),
        "reserved_usd": str(r.reserved_usd),
        "pricing_version": r.pricing_version,
    }
    if r.charge_model == USAGE_V2:  # rows without the marker are historical precharge rows
        out["charge_model"] = USAGE_V2
        out["activity"] = r.activity
    if r.channel != "text":  # C3: text rows stay exactly as before
        out["channel"] = r.channel
    return out


def lookup_reservation_cap(r: Reservation) -> Decimal:
    """Cap-relevant amount of a lookup reservation row: the pre-charge (historical
    policy) or 0 (usage_v2: the open reservation counts until its settlement)."""
    return r.reserved_usd if r.charge_model == PRECHARGE else Decimal(0)


def is_usage_v2(units: dict) -> bool:
    return (units or {}).get("charge_model") == USAGE_V2


def require_matching_charge_model(reservation_units: dict, settlement: Settlement) -> None:
    """A settlement must use its reservation's charge model: a precharge settlement of a
    usage_v2 reservation would charge nothing, a usage_v2 settlement of a precharge one
    would charge twice. Raises ``ValueError`` before anything is written."""
    want = USAGE_V2 if is_usage_v2(reservation_units) else PRECHARGE
    got = settlement.charge_model or PRECHARGE
    if got != want:
        raise ValueError(f"settlement charge model {got} does not match its reservation ({want})")


def abandoned_lookup_settlement(row: dict) -> Settlement:
    """Full-reservation charge for an unsettled usage_v2 reservation row (a lookup, or a
    CP9.8 voice reservation: the settlement keeps the row's own operation)."""
    u = row["units"]
    reserved = Decimal(str(u["reserved_usd"]))
    return Settlement(row.get("operation", "lookup"), "abandoned",
                      q6(Decimal(row["estimated_usd"])), q6(reserved),
                      Decimal(row["safety_factor"]), q6(reserved), None, False,
                      u["pricing_version"], row["provider"], row["model"], u["lookup_id"],
                      USAGE_V2)  # fmt: skip


def abandoned_settlement(provider: dict | None) -> Settlement:
    """Full-reservation charge for an abandoned run (no provider call needed), at the
    run's sealed reservation (recognised legacy rows: the historical 0.60), built only
    from validated metadata (``reservation_record``)."""
    r = reservation_record(provider)
    return Settlement("research", "abandoned", q6(r.estimated_usd), q6(r.reserved_usd),
                      r.safety_factor, q6(r.reserved_usd), None, False, r.pricing_version,
                      r.provider, r.model)  # fmt: skip


@dataclass(frozen=True)
class ReservationRecord:
    """The validated reservation of a running research row (what settlement consumes)."""

    kind: str  # SEALED or LEGACY
    reserved_usd: Decimal
    estimated_usd: Decimal
    safety_factor: Decimal
    pricing_version: str
    provider: str
    model: str


def _positive(value, name: str) -> Decimal:
    if isinstance(value, bool):
        raise ReservationUnknown(f"{name} is not a decimal amount")
    try:
        d = Decimal(str(value))
    except (TypeError, ArithmeticError, ValueError):
        raise ReservationUnknown(f"{name} is not a decimal amount") from None
    if not d.is_finite() or d <= 0:
        raise ReservationUnknown(f"{name} is not a positive finite amount")
    return d


def _text(value, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ReservationUnknown(f"{name} is not a non-empty string")
    return value


def _units(units) -> None:
    """Reserved units under the historical contract (CP9.5-B onwards): an object of
    known unit names (``RESERVATION_UNIT_NAMES``) to non-negative integer quantities,
    at least one positive. Quantities are not compared with any current configuration."""
    if not isinstance(units, dict) or not units:
        raise ReservationUnknown("reserved_units is not a non-empty object")
    unknown = sorted(str(k) for k in units if k not in RESERVATION_UNIT_NAMES)
    if unknown:
        raise ReservationUnknown("reserved_units has unknown unit names: " + ", ".join(unknown))
    for k, q in units.items():
        if isinstance(q, bool) or not isinstance(q, int) or q < 0:
            raise ReservationUnknown(f"reserved_units.{k} is not a non-negative integer")
    if not any(units.values()):
        raise ReservationUnknown("reserved_units reserves nothing")


def reservation_record(provider) -> ReservationRecord:
    """The validated reservation of a running research row, from its sealed provider
    metadata only. Never the current configuration's reservation, never the requesting
    operation's, and never recomputed from the current price table.

    * ``sealed``: every reserved run since CP9.5-B (R5 at 0.60, Candidate D at 0.775).
      ``reservation_metadata`` has always written all of ``SEALED_KEYS``; each is
      validated: positive finite amounts, a safety factor of at least 1 under which the
      sealed estimate and reservation agree (to rounding), a 16-hex pricing version,
      reserved units under the historical contract (``_units``) and a recognised
      provider identity with a model. The sealed amount is authoritative.
    * ``legacy``: a recognised offline row with no sealing metadata at all, i.e. the
      ``FakeProvider`` identity (``OFFLINE_PROVIDERS``): the only research provider
      before CP9.5-B and the only one the unreserved path accepts since. Charged the
      historical ``LEGACY_INVESTIGATION_RESERVED_USD``.
    * anything else is ``ReservationUnknown`` (fails closed): provider metadata that is
      missing, not an object or empty; a missing or unrecognised provider identity; a
      paid-provider row without reservation metadata; partial or malformed metadata."""
    if not isinstance(provider, dict):
        raise ReservationUnknown("provider metadata is missing or not an object")
    ident = provider.get("provider")
    if not isinstance(ident, str) or ident not in RECOGNISED_PROVIDERS:
        raise ReservationUnknown("provider identity is missing or not recognised")
    present = [k for k in SEALED_KEYS if k in provider]
    if not present:
        if ident not in OFFLINE_PROVIDERS:
            # every paid (OpenAI) run has been reserved since CP9.5-B, when that
            # provider was introduced: a paid row without reservation metadata is not
            # legacy
            raise ReservationUnknown("a paid-provider run without reservation metadata")
        model = provider.get("model", "unknown")
        _text(model, "model")
        sf = Decimal("1.25")
        reserved = LEGACY_INVESTIGATION_RESERVED_USD
        return ReservationRecord(LEGACY, reserved, reserved / sf, sf,
                                 str(provider.get("pricing_version", "unknown")), ident,
                                 model)  # fmt: skip
    if len(present) != len(SEALED_KEYS):
        missing = sorted(set(SEALED_KEYS) - set(present))
        raise ReservationUnknown("partial reservation metadata (missing " + ", ".join(missing)
                                 + ")")  # fmt: skip
    reserved = _positive(provider["reserved_usd"], "reserved_usd")
    est = _positive(provider["reserved_estimated_usd"], "reserved_estimated_usd")
    sf = _positive(provider["safety_factor"], "safety_factor")
    version = provider["pricing_version"]
    if not isinstance(version, str) or not _PRICING_VERSION.fullmatch(version):
        raise ReservationUnknown("pricing_version is not a 16-hex pricing table version")
    units = provider["reserved_units"]
    _units(units)
    _reconcile_contract(version, units, est, reserved, sf)
    model = _text(provider.get("model"), "model")
    # the sealed amounts are returned as sealed: the contract only verifies them
    return ReservationRecord(SEALED, reserved, est, sf, version, ident, model)


def _reconcile_contract(version, units, est, reserved, sf) -> None:
    """Verify a sealed reservation against its recognised historical pricing contract
    (E1). Raises ``ReservationUnknown``; never computes a replacement amount."""
    contract = HISTORICAL_PRICING_CONTRACTS.get(version)
    if contract is None:
        raise ReservationUnknown("pricing_version is not a recognised historical contract")
    prices, contract_sf = contract
    if sf != contract_sf:
        raise ReservationUnknown("safety_factor differs from the historical contract")
    try:
        with localcontext() as ctx:  # the original arithmetic: default context, traps on
            ctx.prec, ctx.rounding = 28, ROUND_HALF_EVEN
            total = sum((prices[k] * Decimal(q) for k, q in units.items()), Decimal(0))
            expected_est = total.quantize(CENTS6)
            expected_reserved = (total * contract_sf).quantize(CENTS6)
            matches = expected_est == est and expected_reserved == reserved
    except ArithmeticError:  # e.g. a quantity too large to quantise
        raise ReservationUnknown("reserved_units cannot be priced under the contract") from None
    if not matches:
        raise ReservationUnknown("sealed amounts do not reconcile to the reserved units "
                                 "under the historical pricing contract")  # fmt: skip


def classify_reservation(provider) -> tuple[str, Decimal]:
    """(kind, cap-relevant reservation) of a running research row
    (``reservation_record``; fails closed with ``ReservationUnknown``)."""
    r = reservation_record(provider)
    return r.kind, r.reserved_usd


def sealed_reservation(provider) -> Decimal:
    """The cap-relevant reservation of a running research row (``classify_reservation``)."""
    return classify_reservation(provider)[1]


def open_reserved(running) -> Decimal:
    """Sum of the sealed reservations of running research rows (fails closed)."""
    return sum((sealed_reservation(p) for p in running), Decimal(0))


__all__ = [
    "APPLICATION_CEILING_USD",
    "CHARGE_BASES",
    "RESERVED_OPERATIONS",
    "VOICE",
    "VOICE_OPERATIONS",
    "CeilingNotAuthorised",
    "HISTORICAL_APPLICATION_CEILING_USD",
    "PREVIOUS_APPLICATION_CEILINGS_USD",
    "MONTHLY_REVIEW_POINT_USD",
    "LEGACY_INVESTIGATION_RESERVED_USD",
    "BudgetConfig",
    "BudgetRefused",
    "ReservationRecord",
    "ReservationUnknown",
    "BudgetState",
    "Periods",
    "Reservation",
    "Settlement",
    "check",
    "classify_reservation",
    "open_reserved",
    "periods",
    "require_authorised_ceiling",
    "reservation_record",
    "review_point_reached",
    "tts_characters",
    "sealed_reservation",
    "settle",
]
