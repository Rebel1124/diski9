"""Voice metering and reservations (CP9.8 Stage B, owner decision D6, corrected method).

The method is derived from bounds the worker itself enforces, not from averages:

* **Recognition is bounded by time.** Audio reaches Deepgram only while Talk's audio input
  is enabled, and the worker enables it only while it holds a recognition block: a
  reservation of ``stt_block_s`` seconds of recognition (and the LiveKit participant
  seconds of the same period, tracked). The next block is reserved ``stt_renew_before_s``
  before the current one ends; if that reservation is refused, the worker disables audio
  input when the current block ends (:meth:`VoiceMeter.tick` returns ``stop_audio``). So
  the most recognition that can ever be billed is what the open blocks reserved.
* **Synthesis is bounded by characters.** No text reaches Cartesia unless
  :meth:`VoiceMeter.authorise_tts` has first covered its characters from a synthesis
  allowance reserved in advance (``tts_chunk_chars`` at a time). A streamed reply is
  authorised piece by piece before each piece is sent, so streaming cannot pass the
  allowance. Characters are counted when sent, not when heard: interrupted synthesis is
  charged in full.
* **Settlement.** A block is settled on the whole seconds it was active (rounded up); an
  allowance on the characters sent. A reservation that is never settled - a lost meter, a
  crashed worker - is settled at its full amount by the existing abandoned sweep (300 s),
  exactly once. Every reservation and settlement goes through the per-owner budget lock and
  the one monthly ceiling (open voice reservations count while open), so concurrent turns,
  research and voice can never overspend it together. The meter lives with the room's job:
  a browser reconnect to the same room reuses it and reserves nothing new.
* **Authorisation.** ``authorise()`` (owner entitlement, voice feature, research
  authoriser, a valid session handoff) runs before every reservation; when it fails, no
  further block is reserved and audio stops at the end of the current one at the latest.

Nothing here talks to a provider; the meter only reserves, counts and settles.
"""

from __future__ import annotations

import logging
import math
import threading
from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal
from uuid import uuid4

from diski9.match_research import budget

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class VoiceLimits:
    stt_block_s: int = 120
    stt_renew_before_s: int = 30
    tts_chunk_chars: int = 1_200
    tts_chunk_max_age_s: int = 120  # settled well inside the 300 s abandoned sweep
    session_max_s: int = 3_600  # design record §10.1 (60 minutes)
    idle_s: int = 600  # design record §10.1 (10 minutes)
    session_tts_chars: int = 20_000  # a runaway bound on synthesis per session
    participants: int = 2  # the owner and the agent (LiveKit participant seconds)


class VoiceRefused(RuntimeError):
    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


@dataclass
class _Open:
    voice_id: str
    operation: str  # stt | tts
    est: Decimal
    reserved: Decimal
    opened_mono: float
    size: int  # seconds (stt) or characters (tts) reserved
    started_mono: float | None = None  # stt: when audio started flowing under it
    used: int = 0  # tts: characters sent


class VoiceMeter:
    """One Talk session's recognition blocks and synthesis allowance."""

    def __init__(self, *, repo, config, clock: Callable, monotonic: Callable[[], float],
                 owner_id: str, assistant: str, pricing, authorise: Callable[[], None],
                 limits: VoiceLimits = VoiceLimits(), models: dict | None = None):  # fmt: skip
        self.repo, self.config, self.clock, self.mono = repo, config, clock, monotonic
        self.owner_id, self.assistant, self.pricing = owner_id, assistant, pricing
        self.authorise, self.limits = authorise, limits
        self.models = {"stt": ("deepgram", "nova-3"), "tts": ("cartesia", "sonic-3.6")}
        self.models.update(models or {})
        self._lock = threading.RLock()
        self.current: _Open | None = None
        self.next: _Open | None = None
        self.tts: _Open | None = None
        self.started_at: float | None = None
        self.tts_sent = 0
        self.stop_reason: str | None = None  # why recognition will stop (refused renewal)
        self.closed = False
        # B1: when set, every reservation also needs the owner's Talk claim to be held by
        # this session (a superseded or stale session reserves nothing further)
        self.exclusive: Callable[[], bool] | None = None
        self.settled: list[dict] = []  # content-free record of what was settled (diagnostics)

    # ------------------------------------------------------------ reservations
    def _units(self, op: str, size: int) -> dict:
        if op == "stt":
            return _stt_units(size, self.limits)
        return {"cartesia_characters": size}

    def _reserve(self, op: str, size: int) -> _Open:
        if self.exclusive is not None and not self.exclusive():
            raise VoiceRefused("superseded")
        try:
            self.authorise()
        except VoiceRefused:
            raise
        except Exception:  # noqa: BLE001 - any authorisation failure refuses
            raise VoiceRefused("not_authorised") from None
        units = self._units(op, size)
        est, reserved = self.pricing.reservation_amounts(units)
        provider, model = self.models[op]
        r = budget.Reservation(budget.VOICE, reserved, est, self.clock(), self.config,
                               self.pricing.PRICING_VERSION, provider, model, units,
                               self.pricing.SAFETY_FACTOR, activity=budget.VOICE,
                               charge_model=budget.USAGE_V2, voice_operation=op)  # fmt: skip
        vid = f"voice-{op}-{uuid4()}"
        try:
            self.repo.reserve_voice(vid, r, user_id=self.owner_id, assistant=self.assistant)
        except budget.BudgetRefused as exc:
            raise VoiceRefused(exc.reason) from None
        except Exception:  # noqa: BLE001 - ledger unavailable: nothing billable starts
            log.warning("lucy voice: a voice reservation could not be recorded")
            raise VoiceRefused("unavailable") from None
        return _Open(vid, op, est, reserved, self.mono(), size)

    def _settle(self, o: _Open, used: int) -> None:
        used = max(0, min(int(used), o.size))  # never more than was reserved (enforced)
        units = self._units(o.operation, used) if used else None
        provider, model = self.models[o.operation]
        st = budget.settle(self.pricing, o.reserved, o.est, operation=o.operation,
                           sent=bool(used), usage=units, provider=provider, model=model,
                           lookup_id=o.voice_id, charge_model=budget.USAGE_V2)  # fmt: skip
        try:
            self.repo.settle_voice(o.voice_id, st, user_id=self.owner_id,
                                   assistant=self.assistant, at=self.clock())  # fmt: skip
            self.settled.append({"op": o.operation, "used": used, "basis": st.charge_basis,
                                 "usd": str(st.cap_relevant_usd)})  # fmt: skip
        except Exception:  # noqa: BLE001 - left for the sweep: settled in full, once
            log.warning("lucy voice: a voice settlement was not recorded (the abandoned "
                        "sweep charges the full reservation)")  # fmt: skip

    # ------------------------------------------------------------ recognition
    def start_listening(self) -> None:
        """Reserve the first recognition block; audio may be enabled only after this
        returns. Raises :class:`VoiceRefused` (nothing billable starts)."""
        with self._lock:
            if self.closed:
                raise VoiceRefused("closed")
            if self.current is not None:
                return
            if self.started_at is not None and self._session_over():
                raise VoiceRefused("session_limit")
            blk = self._reserve("stt", self.limits.stt_block_s)
            blk.started_mono = self.mono()
            self.current, self.stop_reason = blk, None
            if self.started_at is None:
                self.started_at = blk.started_mono

    def _session_over(self) -> bool:
        return self.mono() - self.started_at >= self.limits.session_max_s

    def _block_end(self, b: _Open) -> float:
        return b.started_mono + b.size

    def tick(self) -> str:
        """Called about once a second by the worker. Returns ``ok``, or ``stop_audio``
        when audio input must be disabled now (no block covers further audio)."""
        with self._lock:
            now = self.mono()
            age = now - self.tts.opened_mono if self.tts is not None else 0
            if self.tts is not None and age >= self.limits.tts_chunk_max_age_s:
                self._settle(self.tts, self.tts.used)
                self.tts = None
            if self.current is None:
                return "ok"
            if self._session_over():
                self.stop_reason = "session_limit"
                self.stop_listening()
                return "stop_audio"
            end = self._block_end(self.current)
            if now >= end:
                self._settle(self.current, self.current.size)
                self.current, nxt, self.next = None, self.next, None
                if nxt is None:
                    self.stop_reason = self.stop_reason or "not_renewed"
                    return "stop_audio"
                nxt.started_mono = end
                self.current = nxt
                return self.tick()  # a long gap between ticks: check the new block too
            if now >= end - self.limits.stt_renew_before_s and self.next is None \
                    and self.stop_reason is None:  # fmt: skip
                try:
                    self.next = self._reserve("stt", self.limits.stt_block_s)
                except VoiceRefused as exc:
                    self.stop_reason = exc.reason  # audio stops at the end of this block
            return "ok"

    def stop_listening(self) -> None:
        """Audio input has been disabled: settle the active block on the seconds it ran
        and release a block reserved ahead (nothing was streamed under it)."""
        with self._lock:
            if self.current is not None:
                ran = math.ceil(max(0.0, min(self.mono(), self._block_end(self.current))
                                    - self.current.started_mono))  # fmt: skip
                self._settle(self.current, ran)
                self.current = None
            if self.next is not None:
                self._settle(self.next, 0)
                self.next = None

    @property
    def listening(self) -> bool:
        return self.current is not None

    def seconds_left(self) -> float | None:
        """Seconds of recognition the open blocks still cover (None when not listening)."""
        with self._lock:
            if self.current is None:
                return None
            left = self._block_end(self.current) - self.mono()
            return left + (self.next.size if self.next is not None else 0)

    # ------------------------------------------------------------ synthesis
    def authorise_tts(self, chars: int) -> bool:
        """Cover ``chars`` characters before they are sent for synthesis. False: do not
        send them (session limit, budget, authorisation or ledger refusal)."""
        chars = int(chars)
        if chars <= 0:
            return True
        with self._lock:
            if self.closed or self.tts_sent + chars > self.limits.session_tts_chars:
                return False
            o = self.tts
            if o is None or o.size - o.used < chars:
                if o is not None:
                    self._settle(o, o.used)
                    self.tts = None
                try:
                    o = self.tts = self._reserve("tts", max(self.limits.tts_chunk_chars, chars))
                except VoiceRefused:
                    return False
            o.used += chars
            self.tts_sent += chars
            return True

    def tts_remaining(self) -> int:
        """Characters already covered by the open allowance (for a budget notice)."""
        with self._lock:
            return 0 if self.tts is None else self.tts.size - self.tts.used

    # ------------------------------------------------------------ end
    def close(self) -> None:
        """Settle everything still open (idempotent)."""
        with self._lock:
            if self.closed:
                return
            self.stop_listening()
            if self.tts is not None:
                self._settle(self.tts, self.tts.used)
                self.tts = None
            self.closed = True


def _stt_units(seconds: int, limits: VoiceLimits) -> dict:
    return {
        "deepgram_stt_seconds": seconds,
        "livekit_participant_seconds": seconds * limits.participants,
    }


def worst_case(pricing, limits: VoiceLimits = VoiceLimits()) -> dict:
    """The bounded exposures of this method at ``pricing`` (worked examples)."""
    cost = lambda units: pricing.reservation_amounts(units)[1]  # noqa: E731
    stt = cost(_stt_units(limits.stt_block_s, limits))
    tts = cost({"cartesia_characters": limits.tts_chunk_chars})
    sess_stt = cost(_stt_units(limits.session_max_s, limits))
    sess_tts = cost({"cartesia_characters": limits.session_tts_chars})
    return {"stt_block_usd": stt, "tts_chunk_usd": tts,
            "max_open_usd": 2 * stt + tts,  # a rotation overlap plus one allowance
            "session_stt_max_usd": sess_stt, "session_tts_max_usd": sess_tts,
            "session_max_usd": sess_stt + sess_tts}  # fmt: skip


__all__ = ["VoiceLimits", "VoiceMeter", "VoiceRefused", "worst_case"]
