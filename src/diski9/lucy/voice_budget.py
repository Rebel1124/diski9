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

**Gate L1 readiness - connection time, not just audio.** The recognition stream is open
only while the meter is listening (``voice.listening_stt``), and a block is consumed by
the *wall-clock time it has been active* or by the audio admitted under it, whichever is
larger (the two are one quantity, never added). Muted, quiet or idle-but-connected time
is therefore inside the reservations and the ceiling, whatever the provider bills for a
connection without audio, and leaving Talk connected cannot pass them: an unrenewed block
stops listening, which closes the stream. Settlement adds ``STT_CLOSE_MARGIN_S`` for the
stream's closing (never more than the block).

Nothing here talks to a provider; the meter only reserves, counts and settles.
"""

from __future__ import annotations

import contextlib
import logging
import math
import threading
from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal
from uuid import uuid4

from diski9.match_research import budget

log = logging.getLogger(__name__)
STT_CLOSE_MARGIN_S = 2  # a closing recognition stream, counted at settlement


# CP9.8 K6 (owner, approved 17 Dec 2026): the most synthesis one owner evaluation session
# may be allowed. The code default (``VoiceLimits.session_tts_chars``, 20,000) is unchanged
# for every other runtime; only the evaluation launcher sets ``LUCY_SESSION_TTS_CHARS``, and
# no value above this is ever accepted. Characters are never a promise of money: every
# synthesis chunk is still reserved against the session's monetary allowance first.
MAX_SESSION_TTS_CHARS = 50_000
SESSION_TTS_ENV = "LUCY_SESSION_TTS_CHARS"
# when the evaluation session started (set by the launcher): a new Talk room in the same
# session continues its synthesis count from the ledger instead of starting again at zero
SESSION_STARTED_ENV = "LUCY_EVAL_SESSION_STARTED_AT"


@dataclass(frozen=True)
class VoiceLimits:
    stt_block_s: int = 120
    stt_renew_before_s: int = 30  # of block audio left
    stt_block_max_age_s: int = 240  # an idle block is settled well inside the 300 s sweep
    tts_chunk_chars: int = 1_200
    tts_chunk_max_age_s: int = 120  # settled well inside the 300 s abandoned sweep
    session_max_s: int = 3_600  # design record §10.1 (60 minutes)
    idle_s: int = 600  # design record §10.1 (10 minutes)
    session_tts_chars: int = 20_000  # a runaway bound on synthesis per session
    participants: int = 2  # the owner and the agent (LiveKit participant seconds)


def limits_from_env(env=None) -> VoiceLimits:
    """The session's voice limits: the defaults, with the evaluation launcher's synthesis
    allowance when it set one. Fails closed (``ValueError``) on anything not a whole number
    in 1..``MAX_SESSION_TTS_CHARS``."""
    import os

    raw = (os.environ if env is None else env).get(SESSION_TTS_ENV)
    if raw in (None, ""):
        return VoiceLimits()
    try:
        chars = int(str(raw).strip())
    except ValueError:
        raise ValueError(f"{SESSION_TTS_ENV} must be a whole number") from None
    if not 0 < chars <= MAX_SESSION_TTS_CHARS:
        raise ValueError(f"{SESSION_TTS_ENV} must be 1..{MAX_SESSION_TTS_CHARS}")
    return VoiceLimits(session_tts_chars=chars)


def session_tts_used(repo, owner_id: str, started_at: str | None) -> int:
    """CP9.8 K6: synthesis characters this evaluation session has already accounted for in
    the ledger (open reservations in full), so a new Talk room continues the session's
    count. 0 outside a launcher session. Any failure raises: Talk does not start."""
    if not started_at:
        return 0
    from datetime import datetime

    since = datetime.fromisoformat(started_at)
    if since.tzinfo is None:
        raise ValueError("the session start must be timezone-aware")
    return budget.tts_characters(repo.tts_rows_since(since, user_id=owner_id))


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
    started_mono: float | None = None  # stt: when it became the active block
    used: int = 0  # tts: characters sent
    audio: float = 0.0  # stt: audio seconds admitted to recognition


class VoiceMeter:
    """One Talk session's recognition blocks and synthesis allowance."""

    def __init__(self, *, repo, config, clock: Callable, monotonic: Callable[[], float],
                 owner_id: str, assistant: str, pricing, authorise: Callable[[], None],
                 limits: VoiceLimits = VoiceLimits(), models: dict | None = None,
                 prior_tts_chars: int = 0):  # fmt: skip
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
        # K6: what earlier Talk rooms of this evaluation session already used (never reset)
        self.tts_sent = max(0, int(prior_tts_chars))
        self.stop_reason: str | None = None  # why recognition will stop (refused renewal)
        self.exhausted = False  # no block covers further audio
        self.closed = False
        # B1: when set, every reservation also needs the owner's Talk claim to be held by
        # this session (a superseded or stale session reserves nothing further)
        self.exclusive: Callable[[], bool] | None = None
        self.settled: list[dict] = []  # content-free record of what was settled (diagnostics)
        # Gate L1 preparation: content-free timeline events (reservations, settlements)
        self.on_event: Callable[..., None] | None = None

    def _emit(self, name: str, /, **fields) -> None:
        if self.on_event is not None:
            with contextlib.suppress(Exception):  # diagnostics never affect metering
                self.on_event(name, **fields)

    def _authority(self) -> bool:
        """B1 + claim-loss fencing: this session's Talk claim lease is current (in memory;
        never blocks). Always True when no claim is in use (offline tests)."""
        return self.exclusive is None or bool(self.exclusive())

    # ------------------------------------------------------------ reservations
    def _units(self, op: str, size: int) -> dict:
        if op == "stt":
            return _stt_units(size, self.limits)
        return {"cartesia_characters": size}

    def _reserve(self, op: str, size: int) -> _Open:
        if not self._authority():
            self._emit("voice_refused", op=op, reason="superseded")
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
            self._emit("voice_refused", op=op, reason=exc.reason)
            raise VoiceRefused(exc.reason) from None
        except Exception:  # noqa: BLE001 - ledger unavailable: nothing billable starts
            log.warning("lucy voice: a voice reservation could not be recorded")
            self._emit("voice_refused", op=op, reason="unavailable")
            raise VoiceRefused("unavailable") from None
        self._emit("voice_reserved", op=op, size=size, usd=float(reserved))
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
            self._emit("voice_settled", op=o.operation, used=used, basis=st.charge_basis,
                       usd=float(st.cap_relevant_usd))  # fmt: skip
        except Exception:  # noqa: BLE001 - left for the sweep: settled in full, once
            log.warning("lucy voice: a voice settlement was not recorded (the abandoned "
                        "sweep charges the full reservation)")  # fmt: skip

    # ------------------------------------------------------------ recognition
    # Correction (Stage B review, 6.1): coverage is enforced where audio is DISPATCHED.
    # Every audio frame passes :meth:`admit_audio` before it can reach the recognition
    # stream (the worker's ``stt_node``); a frame no reserved block has room for is dropped,
    # whatever the timing of the control loop. Blocks are consumed by the audio seconds
    # admitted - exactly what recognition can bill - and settled on those seconds. The
    # one-second tick only reserves the next block ahead and rotates an idle block before
    # the abandoned sweep could charge it in full.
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
            self.current, self.stop_reason, self.exhausted = blk, None, False
            if self.started_at is None:
                self.started_at = blk.started_mono

    def _session_over(self) -> bool:
        return self.mono() - self.started_at >= self.limits.session_max_s

    def admit_audio(self, seconds: float) -> bool:
        """May ``seconds`` of audio be sent to recognition? Consumes reserved block time;
        moves to a block reserved ahead when the current one is full. False: drop it."""
        seconds = max(0.0, float(seconds))
        if not self._authority():
            return False  # claim lease lapsed or lost: no audio, whatever is reserved
        with self._lock:
            while True:
                b = self.current
                if b is None or self.closed:
                    return False
                if max(b.audio + seconds, self._wall(b)) <= b.size:
                    b.audio += seconds
                    return True
                if self.next is None:
                    self.exhausted = True  # no further audio is covered
                    self.stop_reason = self.stop_reason or "not_renewed"
                    return False
                self._settle_stt(b)
                self.current, self.next = self.next, None
                self.current.started_mono = self.mono()

    def _wall(self, b: _Open) -> float:
        """Seconds this block has been the active one (the stream was open)."""
        return 0.0 if b.started_mono is None else max(0.0, self.mono() - b.started_mono)

    def _used(self, b: _Open) -> float:
        return max(b.audio, self._wall(b))  # one quantity: never audio + time

    def _settle_stt(self, b: _Open) -> None:
        used = math.ceil(self._used(b) - 1e-9) + STT_CLOSE_MARGIN_S  # whole seconds, up
        self._settle(b, min(used, b.size))

    def tick(self) -> str:
        """Called about once a second by the worker. Returns ``ok``, or ``stop_audio``
        when audio input must be disabled (nothing further is covered)."""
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
            if self.exhausted:
                self.stop_listening()
                return "stop_audio"
            b = self.current
            if self._used(b) >= b.size:  # its time is up (connection time counts)
                if self.next is None:
                    self.exhausted = True
                    self.stop_reason = self.stop_reason or "not_renewed"
                    self.stop_listening()
                    return "stop_audio"
                self._settle_stt(b)
                self.current, self.next = self.next, None
                self.current.started_mono = now
                b = self.current
            if now - b.opened_mono >= self.limits.stt_block_max_age_s:
                # an idle (muted, quiet) block is settled on what it admitted before the
                # sweep could charge it in full, and a fresh one takes its place
                self._settle_stt(b)
                self.current, nxt, self.next = None, self.next, None
                try:
                    self.current = nxt or self._reserve("stt", self.limits.stt_block_s)
                except VoiceRefused as exc:
                    self.stop_reason = exc.reason
                    return "stop_audio"
                self.current.started_mono = now
                return "ok"
            if b.size - self._used(b) <= self.limits.stt_renew_before_s and self.next is None \
                    and self.stop_reason is None:  # fmt: skip
                try:
                    self.next = self._reserve("stt", self.limits.stt_block_s)
                except VoiceRefused as exc:
                    self.stop_reason = exc.reason  # audio stops when this block is full
            return "ok"

    def stop_listening(self) -> None:
        """Audio input has been disabled: settle the active block on the audio seconds it
        admitted and release a block reserved ahead (nothing was admitted under it)."""
        with self._lock:
            if self.current is not None:
                self._settle_stt(self.current)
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
            left = self.current.size - self._used(self.current)
            return left + (self.next.size if self.next is not None else 0)

    # ------------------------------------------------------------ synthesis
    def authorise_tts(self, chars: int) -> bool:
        """Cover ``chars`` characters before they are sent for synthesis. False: do not
        send them (session limit, budget, authorisation or ledger refusal)."""
        chars = int(chars)
        if chars <= 0:
            return True
        if not self._authority():
            return False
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


__all__ = [
    "MAX_SESSION_TTS_CHARS",
    "VoiceLimits",
    "VoiceMeter",
    "VoiceRefused",
    "limits_from_env",
    "session_tts_used",
    "worst_case",
]
