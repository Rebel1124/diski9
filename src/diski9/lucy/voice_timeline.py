"""Content-free Talk timeline (CP9.8 Gate L1 preparation).

One JSON line per event, appended to the file named by ``LUCY_TIMELINE_PATH`` (set by the
live-session launcher for a Talk session only, beside the session record). ``reconcile``
summarises it, so the owner collects no timings by hand.

Content-free **by construction** (K1, schema version 2): every event name has its own
field schema in :data:`SCHEMA`. A field is written only when the event declares it and its
value passes that field's check - a bounded number, a boolean, a code from a closed list
(a code-shaped value outside the list is written as ``"other"``, never itself) or an
identifier the code generated (a LiveKit speech handle id). Anything else - a sentence, a
transcript, a reply, a key - is dropped before it is written, and the names of dropped
fields are not kept. An event name the schema does not know is written as
``schema_miss`` (without the name) instead of being silently discarded (D-TIMELINE: in
schema version 1, six emitted event names were dropped without trace). The writer never
raises: diagnostics never affect Talk.

Time: ``at`` is wall-clock seconds (3 dp). Measures inside an event are the controller's
own (``*_server_s`` from the worker's LiveKit timestamps, ``*_proxy_s`` from synthesis
release); ``browser_*`` measures come from the owner's browser (an energy probe on the
microphone and on Lucy's audio) and are the only ones closest to what was actually heard.
"""

from __future__ import annotations

import json
import math
import os
import re
import threading
import time
from collections.abc import Callable
from pathlib import Path

ENV = "LUCY_TIMELINE_PATH"
SCHEMA_VERSION = 2  # K1: event-specific field schemas (version 1: a generic short-code filter)
CODE = re.compile(r"^[a-z0-9_.:-]{1,48}$")
FIELD = re.compile(r"^[a-z][a-z0-9_]{0,47}$")
# the browser measures the worker accepts (lucy.playout RPC)
# WP-A: "barge_not_stopped_s" = Lucy was still audible this long after the owner began
# speaking over her (the bound; she carried on, so no stop time exists)
BROWSER_MEASURES = frozenset({"end_to_audible_s", "barge_to_silence_s", "barge_not_stopped_s"})
BROWSER_MAX_S = 120.0

# --------------------------------------------------------------- field validators (K1)
# A field is written only when its event declares it and its value passes the field's
# validator; anything else is dropped and only counted. Codes come from closed lists; a
# code-shaped value outside its list is written as "other" (never the value itself).
_DROP = object()
OTHER = "other"

# reasons and statuses the controller, meter, bridge and engine use (codes, never text)
REASONS = frozenset({
    "budget", "busy", "cancelled", "closed", "competing_process", "context_changed",
    "daily_limit", "disabled", "disconnected", "duplicate", "empty_message", "ended",
    "idle", "paused_idle", "input_too_large", "insufficient", "insufficient_allowance", "integrity",
    "invalid_arguments", "market_reference_unavailable", "message_too_long", "model_failed",
    "model_not_offline", "month_boundary", "no_context", "no_numerical_research",
    "no_research", "not_authorised", "not_entitled", "not_renewable", "not_renewed",
    "one_per_turn", "outcome_not_in_assessment", "owner_left", "owner_stop",
    "prices_not_approved", "recognition_failed", "result_too_large", "retry_after_rejection",
    "runaway_guard", "session_failed",
    "scenario_limit", "session_limit", "superseded", "thread", "tool_error", "tool_limit",
    "tool_not_available", "turn_detector", "turn_detector_degraded", "unavailable",
    "voice_busy", "voice_off",
})  # fmt: skip
# CP9.8 Stage D: why a spoken confirmation was not relayed, how an offer ended, or the
# web process's outcome code
VERBAL_REASONS = frozenset({
    "none", "not_read_back", "window_expired", "offer_expired", "changed", "replaced",
    "other_match", "match_changed", "withdrawn", "cancelled", "busy", "not_authorised",
    "unavailable", "question", "quoted", "negation", "conditional", "compound",
    "start_phrase", "extra_words", "no_object", "talk_off", "pending", "no_match",
    "already_running", "insufficient_allowance", "challenge_started", "research_started",
    "challenge_returned", "research_used", "stale", "context_changed", "relay_refused",
    "invalid", "settled", "unknown", "screen", "already_confirmed",
    "already_cancelled", "offer_used", "offer_cancelled",
})  # fmt: skip
STATUSES = frozenset({"completed", "refused", "failed", "superseded"})
AGENT_STATES = frozenset({"initializing", "idle", "listening", "thinking", "speaking"})
USER_STATES = frozenset({"speaking", "listening", "away"})
CONTROLLER_STATES = frozenset({"off", "listening", "thinking", "checking", "speaking", "muted",
                               "paused", "unavailable"})  # fmt: skip
CONTEXT_STATES = frozenset({"unset", "pending", "match", "invalid", "general", "none"})
TURN_KINDS = frozenset({"ordinary", "analytical", "research"})
SPEECH_END_SOURCES = frozenset({"message_metrics", "vad_speech_end", "state_change",
                                "after_commit", "follow_up_addition"})  # fmt: skip
# CP9.8 WP-A: why a turn measure is null, and which endpointing path LiveKit took
NULL_REASONS = frozenset({"admitted_while_speaking", "stale_speech_end", "no_speech_end",
                          "deferred_follow_up", "shared_delivery", "no_audio",
                          "not_interrupted", "playback_not_stopped"})  # fmt: skip
EOT_PATHS = frozenset({"min_delay", "max_delay", "no_prediction", "no_threshold", "failed"})
# K2
BINDING_STATUSES = frozenset({"bound", "unsupported", "unavailable", "not_announced",
                              "claimed", "fifo_mismatch"})  # fmt: skip
DETAILS = frozenset({"off", "listening", "thinking", "checking", "preparing_voice",
                     "speaking", "muted", "paused", "paused_stop", "paused_wait",
                     "unavailable", "holding"})  # fmt: skip
OUTCOMES = frozenset({"answered_spoken", "answered_partial", "answered_unspoken",
                      "delivery_unknown", "superseded_by_owner", "refused", "failed",
                      "expired", "delivery_exhausted", "match_switched", "stopped",
                      "ended", "corrected_by_owner", "merged"})  # fmt: skip


def _bool(v):
    return v if isinstance(v, bool) else _DROP


def _int(lo: int = 0, hi: int = 10_000_000):
    def f(v):
        return v if isinstance(v, int) and not isinstance(v, bool) and lo <= v <= hi else _DROP

    return f


def _num(lo: float = -1e6, hi: float = 1e10):
    def f(v):
        if isinstance(v, bool) or not isinstance(v, int | float):
            return _DROP
        if not math.isfinite(v) or not lo <= v <= hi:
            return _DROP
        return round(float(v), 6)

    return f


def _opt(inner):
    """None is a valid value (unknown measure)."""
    return lambda v: None if v is None else inner(v)


def _enum(choices):
    def f(v):
        if isinstance(v, str) and CODE.match(v):
            return v if v in choices else OTHER
        return _DROP

    return f


# K2 (review s.10): identifiers must come from a trusted generator. LiveKit makes speech
# handle and chat item ids as ``speech_``/``item_`` + the first 12 hex digits of a UUID4
# (``utils.shortuuid``); nothing else is accepted. The controller's own ids are integers.
TRUSTED_ID = re.compile(r"^(speech|item)_[0-9a-f]{12}$")


def _ident(v):
    """An identifier LiveKit generated (a speech handle or chat item id), never content."""
    return v if isinstance(v, str) and TRUSTED_ID.fullmatch(v) else _DROP


_SECS = _opt(_num(-60.0, 3600.0))
_TURN = _int(0, 1_000_000)
_PROB = _opt(_num(0.0, 1.0))


def _reasons(v):
    """WP-A: {measure: reason} for the turn's null measures (declared names and codes)."""
    if v is None:
        return None
    if not isinstance(v, dict):
        return _DROP
    out = {}
    for k, r in v.items():
        if k in TURN_MEASURE_NAMES and isinstance(r, str) and r in NULL_REASONS:
            out[k] = r
    return out or None


TURN_MEASURE_NAMES = frozenset({
    "commit_delay_server_s", "engine_s", "first_audio_server_s", "first_substantive_server_s",
    "first_substantive_release_proxy_s", "playout_end_server_s", "research_ack_s",
    "interruption_server_s", "interrupt_to_next_release_proxy_s", "followup_deferral_s",
    "speech_end_after_commit_s",
})  # fmt: skip
TURN_FIELDS = {
    "turn": _TURN, "interrupted": _bool, "kind": _enum(TURN_KINDS),
    "speech_end_source": _opt(_enum(SPEECH_END_SOURCES)),
    "commit_delay_server_s": _SECS, "engine_s": _SECS, "first_audio_server_s": _SECS,
    "first_substantive_server_s": _SECS, "first_substantive_release_proxy_s": _SECS,
    "playout_end_server_s": _SECS, "research_ack_s": _SECS, "interruption_server_s": _SECS,
    "interrupt_to_next_release_proxy_s": _SECS, "spoken_chars": _opt(_int()),
    # CP9.8 WP-A: attribution and honest nulls
    "followup_deferral_s": _SECS, "speech_end_after_commit_s": _SECS,
    "follow_up": _opt(_bool), "shared_with": _opt(_TURN),
    "first_audio_attempt": _opt(_int(0, 1_000_000)), "admitted_while_speaking": _opt(_bool),
    "eot_probability": _PROB, "eot_threshold": _PROB, "eot_path": _opt(_enum(EOT_PATHS)),
    "eot_age_s": _SECS, "null_reasons": _reasons,
    # CP9.8 WP-B: the speech-state gate
    "gate_hold_s": _SECS, "gate_commits": _opt(_int(0, 1000)),
    "gate_outcome": _opt(_enum({"released"})),
}  # fmt: skip

SCHEMA: dict[str, dict] = {
    "timeline": {"schema": _int(1, 100), "sdk": _enum({"1.9.1"}), "sdk_supported": _bool},
    "worker": {"state": _enum({"talk_room"})},
    "talk": {"state": _enum({"on", "off", "refused"}), "reason": _opt(_enum(REASONS))},
    "claim": {"state": _enum({"lost", "superseded"})},
    "mute": {"muted": _bool},
    # K1: who stopped Lucy's speech (the Stop control or a change of match)
    "stop_speaking": {
        "source": _enum({"owner_control", "match_switch", "unknown"}),
        "turn": _opt(_TURN),
        "audio_started": _opt(_bool),
    },
    "interrupt": {"turn": _opt(_TURN)},
    "turn": TURN_FIELDS,
    "turn_result": {
        "status": _enum(STATUSES),
        "reason": _opt(_enum(REASONS)),
        "tools": _int(0, 100),
        "turn": _opt(_TURN),
        "replied": _opt(_bool),
        "unlabelled_numbers": _opt(_int(0, 1000)),
        "notice": _opt(
            _enum(
                {
                    "confirm_on_screen",
                    "cut_short",
                    "corrected",
                    "refusal_or_failure",
                    "verbal_readback",
                }
            )
        ),
    },  # fmt: skip
    "renewal": {"ok": _bool},
    "voice_reserved": {"op": _enum({"stt", "tts"}), "size": _int(), "usd": _num(0, 1000)},
    "voice_settled": {
        "op": _enum({"stt", "tts"}),
        "used": _int(),
        "basis": _enum(
            {"reported", "unreported_reservation", "abandoned", "not_sent"}
        ),  # budget.CHARGE_BASES
        "usd": _num(0, 1000),
    },  # fmt: skip
    "voice_refused": {"op": _enum({"stt", "tts"}), "reason": _enum(REASONS)},
    "browser": {
        "measure": _enum(BROWSER_MEASURES),
        "s": _num(0, BROWSER_MAX_S),
        "turn": _opt(_TURN),
    },
    # CP9.8 WP-A: LiveKit's end-of-turn decision (content-free) and late speech ends
    "endpointing": {
        "phase": _enum({"prediction", "speech_end_after_commit"}),
        "probability": _PROB,
        "threshold": _PROB,
        "path": _opt(_enum(EOT_PATHS)),
        "inference_s": _SECS,
        "lag_s": _SECS,
    },
    # emitted since C1-C3 but dropped by schema version 1 (D-TIMELINE)
    "utterance": {
        "kind": _enum({"stop", "wait", "ack", "ack_over_speech"}),
        "turn": _opt(_TURN),
    },
    "context": {
        "state": _enum(CONTEXT_STATES),
        "ok": _opt(_bool),
        "reason": _opt(_enum(REASONS | {"invalid", "stale", "malformed"})),
    },
    "refusal": {"reason": _enum(REASONS), "spoken": _bool},
    "guard": {"spoken": _bool},
    "turn_detector": {"state": _enum({"degraded", "failed"})},
    "backchannel_gate": {"installed": _bool},
    # K1 diagnostics: each recognised utterance's outcome at the controller
    "admission": {
        "outcome": _enum(
            {
                "admitted",
                "not_talk",
                "duplicate",
                "empty",
                "stop",
                "ack_overlap",
                "context_not_ready",
                # K2
                "wait",
                "ack",
                "presence",
                "resume",
                "addition",
                "overflow",
                "ignored_while_paused",
                "reengaged",
                # K2 closure
                "correction",
                "correction_overflow",
                "resume_nothing",
                # CP9.8 WP-B: held before dispatch (B1), merged (B2)
                "held",
                "held_added",
                "held_cumulative",
                "held_duplicate",
                "held_overflow",
                "held_replaced",
                "held_ignored",
                "merged",
                "residual_dropped",
            }
        ),
        "while_speaking": _opt(_bool),
        "turn": _opt(_TURN),
        "words": _int(0, 10_000),
        "overlapped": _bool,
        "previous_running": _bool,
        "segment": _opt(_ident),
    },  # fmt: skip
    "supersede": {
        "upto": _TURN,
        "cause": _enum(
            {
                "new_turn",
                "stop_phrase",
                "transport",
                "talk_off",
                "change_of_intention",
                "barge_in",
                "correction",
                "merge",
            }
        ),
    },  # fmt: skip
    # how a turn's speech stream to LiveKit ended (the transport may cancel it)
    "delivery": {
        "turn": _TURN,
        "outcome": _enum(
            {"released", "cancelled_before_audio", "cancelled_during_audio", "owner_stop", "empty"}
        ),
        "chunks": _int(0, 100_000),
        "engine_running": _bool,
        "attempt": _opt(_int(0, 1_000_000)),
    },  # fmt: skip
    # which LiveKit speech handle a turn's reply was bound to, by each available route
    # K2: how a delivery attempt's speech handle was identified (voice_binding)
    "binding": {
        "turn": _opt(_TURN),
        "route": _enum({"reply", "say"}),
        "status": _enum(BINDING_STATUSES),
        "handle": _opt(_ident),
        "oldest": _opt(_ident),
    },
    "speech": {
        "phase": _enum({"created", "done"}),
        "handle": _ident,
        "source": _opt(_enum({"say", "generate_reply", "tool_response", "preemptive"})),
        "user_initiated": _opt(_bool),
        "interrupted": _opt(_bool),
    },  # fmt: skip
    "agent_state": {"state": _enum(AGENT_STATES)},
    "user_state": {"state": _enum(USER_STATES)},
    "state": {
        "state": _enum(CONTROLLER_STATES),
        "reason": _opt(_enum(REASONS)),
        "turn": _opt(_TURN),
        "detail": _opt(_enum(DETAILS)),
    },
    # K2 lifecycle: questions, delivery attempts, the follow-up, pauses, recovery
    "question": {
        "turn": _TURN,
        "phase": _enum({"admitted", "terminal", "heard"}),
        "kind": _enum({"ordinary", "follow_up", "corrected", "merged"}),
        "outcome": _opt(_enum(OUTCOMES)),
        "attempts": _opt(_int(0, 1000)),
        "recoveries": _opt(_int(0, 1000)),
        "heard": _opt(_int(0, 100_000)),
        "segments": _opt(_int(0, 100_000)),
        # WP-A: the match it was asked about (an app fixture id), LiveKit still reporting
        # speech at admission, and whether playback reports were still due at termination
        "fixture": _opt(_int(0, 2_000_000_000)),
        "while_speaking": _opt(_bool),
        "reports_pending": _opt(_bool),
    },
    "attempt": {
        "attempt": _int(0, 1_000_000),
        "phase": _enum({"start", "report"}),
        "vehicle": _opt(_enum({"reply", "follow_on", "recovery"})),
        "handle": _opt(_ident),
        "binding": _opt(_enum(BINDING_STATUSES | {"none"})),
        "interrupted": _opt(_bool),
        "heard": _opt(_int(0, 100_000)),
        "items": _opt(_int(0, 100_000)),
    },
    "followup": {
        "action": _enum({"added", "overflow", "dropped", "admitted", "kept"}),
        "parts": _int(0, 100),
        "chars": _int(0, 1_000_000),
        "of": _TURN,
        "turn": _opt(_TURN),
        "reason": _opt(
            _enum(
                OUTCOMES
                | {
                    "talk_off",
                    "change_of_intention",
                    "barge_in",
                    "expired",
                    "match_switch",
                    "stopped",
                    "context_changed",
                }
            )
        ),
    },
    "pause": {
        "kind": _enum({"stop", "wait"}),
        "action": _enum({"start", "resume", "released", "expired"}),
        "source": _enum(
            {"phrase", "owner_control", "continue", "reengaged", "new", "control", "idle"}
        ),
    },
    "recovery": {"turn": _opt(_TURN), "action": _enum({"started", "exhausted"})},
    # CP9.8 WP-B B1: the speech-state gate; B2: bounded supersession
    "gate": {
        "phase": _enum(
            {"hold", "consolidated", "extended", "released", "abandoned", "dropped", "residual"}
        ),
        "action": _opt(_enum({"added", "cumulative", "duplicate", "overflow", "replaced"})),
        "outcome": _opt(
            _enum(
                {
                    "admitted",
                    "merged",
                    "addition",
                    "overflow",
                    "duplicate",
                    "correction",
                    "correction_overflow",
                }
            )
        ),
        "reason": _opt(_enum({"talk_off", "context_changed"})),
        "speaking": _opt(_bool),
        "extended": _opt(_bool),
        "commits": _opt(_int(0, 1000)),
        "parts": _opt(_int(0, 100)),
        "chars": _opt(_int(0, 1_000_000)),
        "held_s": _SECS,
    },
    "merge": {
        "action": _enum({"added", "cumulative", "duplicate", "overflow", "capped", "recorded"}),
        "of": _TURN,
        "turn": _opt(_TURN),
        "merges": _opt(_int(0, 100)),
        "running": _opt(_bool),
    },
    # CP9.8 Stage D: verbal confirmation and announcements (codes only, never words)
    "verbal": {
        "phase": _enum(
            {
                "offered",
                "eligible",
                "refused",
                "relayed",
                "outcome",
                "timeout",
                "cancelled",
                "request",
                "request_refused",
                "near",
                "ended",
                "stale_result",
            }
        ),
        "kind": _opt(_enum({"research", "reassessment"})),
        "reason": _opt(_enum(VERBAL_REASONS)),
    },
    "line": {
        "kind": _enum({"readback", "outcome", "announce"}),
        "result": _enum({"delivered", "not_delivered", "dropped", "started"}),
    },
    "announce": {
        "phase": _enum({"queued", "spoken", "requeued", "dropped"}),
        "count": _int(0, 100),
    },
    # CP9.8 WP-E: the recognition context (counts only, never the terms)
    "keyterms": {
        "phase": _enum({"pending", "applied", "failed", "stale", "cancelled"}),
        "count": _int(0, 1000),
        "dynamic": _int(0, 1000),
    },
    "lifecycle": {
        "turn": _TURN,
        "step": _enum(
            {
                "still_working",
                "delay_notice",
                "synthesis_refused",
                "actionable_withdrawn",
                "withdrawal_failed",
            }
        ),
    },
    # an event name the schema does not know (the name only if code-shaped)
    "schema_miss": {"name": _enum(set())},
}
EVENTS = frozenset(SCHEMA)


def clean(fields: dict, schema: dict | None = None) -> dict:
    """Only declared fields with valid values survive (see the module notes). Without a
    schema (version 1 callers), only numbers, booleans, None and short codes."""
    out: dict = {}
    for k, v in fields.items():
        if not isinstance(k, str) or not FIELD.match(k):
            continue
        if schema is not None:
            check = schema.get(k)
            if check is None:
                continue
            val = check(v)
            if val is not _DROP:
                out[k] = val
            continue
        if v is None or isinstance(v, bool | int):
            out[k] = v
        elif isinstance(v, float):
            if math.isfinite(v):
                out[k] = round(v, 6)
        elif isinstance(v, str) and CODE.match(v):
            out[k] = v
    return out


class Timeline:
    """Appends events to ``path`` (None: discards them). ``seq`` orders lines written in
    the same millisecond; ``misses`` counts events the schema does not know."""

    def __init__(self, path: str | os.PathLike | None, clock: Callable[[], float] = time.time):
        self.path = Path(path) if path else None
        self.clock = clock
        self._mx = threading.Lock()
        self.seq = 0
        self.misses = 0
        self.dropped = 0  # fields given but not written (a count only; never their names)

    @classmethod
    def from_env(cls) -> Timeline:
        return cls(os.environ.get(ENV) or None)

    def line(self, name: str, /, **fields) -> dict | None:
        """The row ``event`` would write (no file needed; tests and the harness)."""
        schema = SCHEMA.get(name)
        if schema is None:
            self.misses += 1
            return {"event": "schema_miss", "name": OTHER}
        kept = clean(fields, schema)
        self.dropped += len(fields) - len(kept)
        return {"event": name, **kept}

    def event(self, name: str, /, **fields) -> None:
        try:
            row = self.line(name, **fields)
            if self.path is None:
                return
            with self._mx:
                self.seq += 1
                row = {"at": round(self.clock(), 3), "seq": self.seq, **row}
                with open(self.path, "a", encoding="utf-8") as f:
                    f.write(json.dumps(row, sort_keys=True) + "\n")
        except Exception:  # noqa: BLE001 - never affects Talk
            pass

    def browser(self, body: dict) -> bool:
        """A measure reported by the owner's browser: accepted only as a known name and a
        plausible number of seconds."""
        m, s = body.get("m"), body.get("s")
        if m not in BROWSER_MEASURES or isinstance(s, bool) or not isinstance(s, int | float):
            return False
        if not math.isfinite(s) or not 0 <= s <= BROWSER_MAX_S:
            return False
        turn = body.get("turn")  # WP-A: linked by id (the turn the browser was playing)
        if isinstance(turn, bool) or not isinstance(turn, int) or not 0 <= turn <= 1_000_000:
            turn = None
        self.event("browser", measure=m, s=round(float(s), 3), turn=turn)
        return True


# ------------------------------------------------------------------ summary
def read(path: Path) -> list[dict]:
    out = []
    if not path.is_file():
        return out
    for line in path.read_text(errors="replace").splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if isinstance(row, dict) and row.get("event") in EVENTS:
            out.append(row)
    return out


def _stats(values: list[float]) -> dict:
    v = sorted(x for x in values if isinstance(x, int | float))
    if not v:
        return {"n": 0}
    mid = len(v) // 2
    median = v[mid] if len(v) % 2 else (v[mid - 1] + v[mid]) / 2
    p90 = v[min(len(v) - 1, math.ceil(0.9 * len(v)) - 1)]
    return {"n": len(v), "median": round(median, 3), "p90": round(p90, 3),
            "max": round(v[-1], 3)}  # fmt: skip


TURN_MEASURES = ("commit_delay_server_s", "engine_s", "speech_end_after_commit_s",
                 "followup_deferral_s", "first_audio_server_s", "first_substantive_server_s",
                 "first_substantive_release_proxy_s", "playout_end_server_s",
                 "interruption_server_s", "interrupt_to_next_release_proxy_s")  # fmt: skip
SLOW_TURN_S = 10.0  # every turn slower than this is itemised (Stage A §8.4)


def _reason_counts(turns: list[dict]) -> dict:
    out: dict = {}
    for t in turns:
        for k, r in (t.get("null_reasons") or {}).items():
            key = f"{k}:{r}"
            out[key] = out.get(key, 0) + 1
    return dict(sorted(out.items()))


def summarise(rows: list[dict]) -> dict:
    """The Gate L1 measures from a session's timeline (numbers and codes only)."""
    turns = [r for r in rows if r["event"] == "turn"]
    by_kind: dict = {}
    for kind in sorted({t.get("kind") or "ordinary" for t in turns}):
        ts = [t for t in turns if (t.get("kind") or "ordinary") == kind]
        by_kind[kind] = {m: _stats([t.get(m) for t in ts]) for m in TURN_MEASURES}
    browser = {m: _stats([r.get("s") for r in rows
                          if r["event"] == "browser" and r.get("measure") == m])
               for m in sorted(BROWSER_MEASURES)}  # fmt: skip
    talk = [r for r in rows if r["event"] == "talk"]
    results = [r for r in rows if r["event"] == "turn_result"]
    reserved = [r for r in rows if r["event"] == "voice_reserved"]
    settled = [r for r in rows if r["event"] == "voice_settled"]

    def count(rs, key):
        out: dict = {}
        for r in rs:
            out[str(r.get(key))] = out.get(str(r.get(key)), 0) + 1
        return out

    slow = [{"at": t["at"], "kind": t.get("kind"), "first_audio_server_s":
             t.get("first_audio_server_s"), "playout_end_server_s": t.get("playout_end_server_s")}
            for t in turns if (t.get("playout_end_server_s") or 0) > SLOW_TURN_S]  # fmt: skip
    return {
        "events": len(rows),
        "turns": len(turns),
        "turns_interrupted": sum(1 for t in turns if t.get("interrupted")),
        "interrupt_events": sum(1 for r in rows if r["event"] == "interrupt"),
        "stop_speaking": sum(1 for r in rows if r["event"] == "stop_speaking"),
        # K1 (schema version 2): what happened to each recognised utterance and reply
        "stop_sources": count([r for r in rows if r["event"] == "stop_speaking"], "source"),
        "admissions": count([r for r in rows if r["event"] == "admission"], "outcome"),
        "admitted_while_previous_running": sum(
            1
            for r in rows
            if r["event"] == "admission"
            and r.get("outcome") == "admitted"
            and r.get("previous_running")
        ),
        "utterances": count([r for r in rows if r["event"] == "utterance"], "kind"),
        "deliveries": count([r for r in rows if r["event"] == "delivery"], "outcome"),
        "supersede_causes": count([r for r in rows if r["event"] == "supersede"], "cause"),
        "bindings": count([r for r in rows if r["event"] == "binding"], "status"),
        "question_outcomes": count(
            [r for r in rows if r["event"] == "question" and r.get("phase") == "terminal"],
            "outcome",
        ),
        "followups": count([r for r in rows if r["event"] == "followup"], "action"),
        # WP-B: the gate and bounded supersession (content-free)
        "gate": count([r for r in rows if r["event"] == "gate"], "phase"),
        "gate_hold_s": _stats(
            [r.get("held_s") for r in rows if r["event"] == "gate" and r.get("phase") == "released"]
        ),
        "merges": count([r for r in rows if r["event"] == "merge"], "action"),
        # WP-A: endpointing and attribution (content-free)
        "admitted_while_speaking": sum(1 for t in turns if t.get("admitted_while_speaking")),
        "eot_paths": count([t for t in turns if not t.get("follow_up")], "eot_path"),
        "null_reasons": _reason_counts(turns),
        "shared_deliveries": sum(1 for t in turns if t.get("shared_with") is not None),
        "heard_settled_later": sum(
            1 for r in rows if r["event"] == "question" and r.get("phase") == "heard"
        ),
        "pauses": count([r for r in rows if r["event"] == "pause"], "action"),
        "recoveries": count([r for r in rows if r["event"] == "recovery"], "action"),
        "speech_handles": {
            "created": sum(
                1 for r in rows if r["event"] == "speech" and r.get("phase") == "created"
            ),
            "done_interrupted": sum(
                1
                for r in rows
                if r["event"] == "speech" and r.get("phase") == "done" and r.get("interrupted")
            ),
        },
        "schema_misses": sum(1 for r in rows if r["event"] == "schema_miss"),
        "mute_changes": count([r for r in rows if r["event"] == "mute"], "muted"),
        "server_measures_by_kind": by_kind,
        "browser_measures": browser,
        "turns_over_10_s": slow,
        "turn_results": count(results, "status"),
        "turn_refusals": count([r for r in results if r.get("status") != "completed"], "reason"),
        "notices": count([r for r in results if r.get("notice")], "notice"),
        "talk": {
            "on": sum(1 for r in talk if r.get("state") == "on"),
            "refused": count([r for r in talk if r.get("state") == "refused"], "reason"),
            "off": count([r for r in talk if r.get("state") == "off"], "reason"),
        },
        "claim": count([r for r in rows if r["event"] == "claim"], "state"),
        "renewals": count([r for r in rows if r["event"] == "renewal"], "ok"),
        "voice": {
            "reserved": count(reserved, "op"),
            "settled": count(settled, "op"),
            "refused": count([r for r in rows if r["event"] == "voice_refused"], "reason"),
            "admitted_audio_s": sum(
                int(r.get("used") or 0) for r in settled if r.get("op") == "stt"
            ),
            "characters_sent": sum(
                int(r.get("used") or 0) for r in settled if r.get("op") == "tts"
            ),
            "settled_usd": round(sum(float(r.get("usd") or 0) for r in settled), 6),
        },  # fmt: skip
    }


__all__ = [
    "BROWSER_MEASURES",
    "ENV",
    "EVENTS",
    "REASONS",
    "SCHEMA",
    "SCHEMA_VERSION",
    "Timeline",
    "clean",
    "read",
    "summarise",
]
