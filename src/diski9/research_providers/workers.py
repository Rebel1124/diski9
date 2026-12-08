"""Bounded, supervised provider calls (Phase 9 CP9.5-B, D-5B-6).

The ``ResearchProvider`` protocol is synchronous. Each paid call runs in its own
dedicated worker thread; the caller waits on it with an **overall deadline** that holds
even when no streaming event ever arrives, and monitors cancellation continuously (every
``poll_s``), not only between events.

* On deadline or cancellation the caller returns at once (``timeout`` / ``cancelled``)
  and asks the call to stop: a separate closer thread invokes the closers the provider
  registered (closing the HTTP stream), so a blocked close can never block the caller.
* Python cannot forcibly terminate a thread. The worker stops at its next event, when
  the closed stream raises, or when the bounded read timeout expires. Its result, if
  any arrives late, is discarded: workers never hold database transactions or finalise
  research records (the caller does, under the lifecycle's terminal-state guards).
* Capacity is bounded (``max_active``) and a slot is released only when the worker
  thread **and** its closer thread have both finished, so repeated timeouts or
  cancellations cannot accumulate threads or active provider calls without bound; new
  requests are refused (``ProviderBusy``) before any reservation while capacity is full.
* Local cancellation or timeout does not necessarily stop provider-side processing or
  billing; either may continue.
* **Dispatch commitment (CP9.5-C2a runtime safeguard correction, R-1):** a provider
  commits to dispatch through ``ExecutionHandle.commit_dispatch()`` and the caller gives
  up through ``ExecutionHandle.stop()``. Both take the handle's lock, so exactly one of
  them wins: a call stopped first never dispatches (and is correctly ``not_sent``), and a
  call committed first is treated as possibly sent (settled conservatively). ``sent``
  means *dispatch committed*, not "the provider received it"; ``call_started`` and
  ``responded`` record the later, observed steps as evidence only.
* **Monotonic execution budget (CP9.5-C2a U1):** the deadline is measured on the pool's
  monotonic clock from ``started_monotonic`` when the caller gives one (an
  investigation passes the reading taken with its reservation), otherwise from worker
  start. Wall-clock changes cannot extend it. ``commit_dispatch`` also refuses once the
  deadline has passed, under the same lock, so a delayed authorisation or a scheduling
  race can never dispatch after the deadline even before the caller's next poll; an
  already exhausted budget returns ``timeout`` without starting the call (not sent).
* **Commitment, final entry check, SDK invocation, transmission and provider processing
  are distinct (targeted corrections B and E3).** ``commit_dispatch`` is the settlement
  basis. Between it and the SDK call, ``enter_provider_call`` re-checks stop,
  cancellation and the deadline under the handle's lock. The guarantee is limited to
  what that check observes: if a stop, cancellation or the deadline is observed there,
  the application refuses to invoke the SDK (the committed request is still settled
  conservatively). The lock is released before the SDK is invoked, so a small
  scheduling window remains in which the deadline can pass after the check and the SDK
  is still invoked; network transmission (request building, connection, TLS) happens
  inside the SDK and is not observed by the application. ``provider_call_started``
  records that the final check passed and the application proceeded to invoke the SDK;
  it is not proof that anything was transmitted. Provider-side processing and billing
  may continue after a local timeout, cancellation or close. No guarantee is made that
  the SDK is never invoked, or that no network activity reaches the provider, after
  the deadline; settlement stays conservative, late results are discarded and
  settlement is exactly once.
"""

from __future__ import annotations

import contextlib
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any


def utc_now() -> datetime:
    return datetime.now(UTC)


def monotonic_now() -> float:
    """The execution-budget clock (resolved at call time, never the wall clock)."""
    return time.monotonic()


class ProviderBusy(RuntimeError):
    """All provider worker slots are in use (refused before any reservation)."""


class CancelToken:
    def __init__(self):
        self._event = threading.Event()

    def cancel(self) -> None:
        self._event.set()

    @property
    def cancelled(self) -> bool:
        return self._event.is_set()


class ExecutionHandle:
    """Shared between the caller and the provider call: sent marking (the
    application-observed request start), stage diagnostics, cancellation and closers."""

    def __init__(self, cancel: CancelToken, clock: Callable[[], datetime] = utc_now, *,
                 monotonic: Callable[[], float] = monotonic_now,
                 deadline_at: float | None = None):  # fmt: skip
        self.cancel_token = cancel
        self.clock = clock
        self.monotonic = monotonic
        self.deadline_at = deadline_at  # monotonic instant after which nothing dispatches
        self.deadline_expired = False
        self.sent_at: datetime | None = None  # dispatch committed (conservative basis)
        # the final entry check passed and the application proceeded to invoke the SDK
        # (application-observed; not proof of transmission)
        self.call_started_at: datetime | None = None
        self.entry_refused = False  # committed, but stopped before the SDK was entered
        self.responded_at: datetime | None = None  # the provider call returned
        self.stage = "request"
        self.searches = 0
        self.stopped = threading.Event()  # set by the caller on deadline or cancellation
        self._closers: list[Callable[[], Any]] = []
        self._lock = threading.Lock()
        self._closed = False

    @property
    def sent(self) -> bool:
        return self.sent_at is not None

    @property
    def should_stop(self) -> bool:
        return self.stopped.is_set() or self.cancel_token.cancelled

    @property
    def dispatch_committed(self) -> bool:
        return self.sent_at is not None

    @property
    def call_started(self) -> bool:
        return self.call_started_at is not None

    @property
    def responded(self) -> bool:
        return self.responded_at is not None

    def mark_sent(self) -> None:
        """Unconditional sent marking (legacy and test callers). Paid providers use
        :meth:`commit_dispatch`, which cannot win against :meth:`stop`."""
        with self._lock:
            if self.sent_at is None:
                self.sent_at = self.clock()

    def commit_dispatch(self) -> bool:
        """Atomically commit to dispatching the request unless the caller has already
        stopped waiting (deadline or cancellation). Returns False, and marks nothing,
        when the caller won: the request must then not be sent. Once this returns True
        the request is treated as possibly sent, whatever happens afterwards."""
        with self._lock:
            if self.stopped.is_set() or self.cancel_token.cancelled:
                return False
            if self.deadline_at is not None and self.monotonic() >= self.deadline_at:
                self.deadline_expired = True  # never dispatch after the deadline
                return False
            if self.sent_at is None:
                self.sent_at = self.clock()
            return True

    def stop(self) -> None:
        """The caller gives up (deadline or cancellation). Serialised with
        :meth:`commit_dispatch`: after this returns, ``sent`` is final for settlement."""
        with self._lock:
            self.stopped.set()

    def mark_call_started(self) -> None:
        with self._lock:
            if self.call_started_at is None:
                self.call_started_at = self.clock()

    def enter_provider_call(self) -> bool:
        """The final application check before the SDK call (CP9.5-C2a targeted
        corrections B and E3), after :meth:`commit_dispatch`. Under the handle's lock,
        serialised with :meth:`stop`: returns False, and records ``entry_refused``, when
        it observes that the caller has stopped waiting, the request was cancelled or
        the execution deadline has passed; otherwise records ``call_started_at`` (the
        application is proceeding to invoke the SDK) and returns True. The lock is
        released before the SDK is invoked, so a deadline that passes after this check
        is not observed here. Dispatch stays committed either way, so a refused entry is
        still settled conservatively (commitment is the settlement basis)."""
        with self._lock:
            expired = self.deadline_at is not None and self.monotonic() >= self.deadline_at
            if self.stopped.is_set() or self.cancel_token.cancelled or expired:
                self.deadline_expired = self.deadline_expired or expired
                self.entry_refused = True
                return False
            if self.call_started_at is None:
                self.call_started_at = self.clock()
            return True

    def mark_responded(self) -> None:
        with self._lock:
            if self.responded_at is None:
                self.responded_at = self.clock()

    def evidence(self) -> dict:
        """Dispatch evidence for reports, as the application observes it: commitment
        (the settlement basis); ``provider_call_started`` (the final check passed and
        the SDK was about to be invoked, not proof of transmission);
        ``provider_call_entry_refused`` (committed, but the final check refused SDK
        invocation); ``provider_responded`` (the SDK call returned)."""
        return {
            "dispatch_committed": self.dispatch_committed,
            "provider_call_started": self.call_started,
            "provider_call_entry_refused": self.entry_refused,
            "provider_responded": self.responded,
        }

    def register_closer(self, fn: Callable[[], Any]) -> None:
        with self._lock:
            closed = self._closed
            if not closed:
                self._closers.append(fn)
        if closed:  # registered after the caller gave up: close immediately
            _quiet(fn)

    def close(self) -> None:
        with self._lock:
            self._closed = True
            closers, self._closers = self._closers, []
        for fn in closers:
            _quiet(fn)


def _quiet(fn) -> None:
    with contextlib.suppress(Exception):  # closing is best effort
        fn()


@dataclass
class WorkerOutcome:
    status: str  # completed, failed, timeout, cancelled
    handle: ExecutionHandle
    value: Any = None
    error: BaseException | None = None
    finished_at: datetime | None = None  # when the call returned (completed/failed)
    ended_at: datetime | None = None  # when the caller stopped waiting
    elapsed_s: float = 0.0


class ProviderWorkers:
    def __init__(self, max_active: int = 2, *, clock: Callable[[], datetime] = utc_now,
                 poll_s: float = 0.05,
                 monotonic: Callable[[], float] = monotonic_now):  # fmt: skip
        if max_active < 1:
            raise ValueError("max_active must be at least 1")
        self.max_active = max_active
        self.clock = clock
        self.monotonic = monotonic  # the execution-budget clock (never the wall clock)
        self.poll_s = poll_s
        self._sem = threading.BoundedSemaphore(max_active)
        self._lock = threading.Lock()
        self._active = 0
        self._threads: set[threading.Thread] = set()

    @property
    def active(self) -> int:
        """Slots held (including workers still running after a timeout)."""
        with self._lock:
            return self._active

    @property
    def live_threads(self) -> int:
        with self._lock:
            return sum(t.is_alive() for t in self._threads)

    def acquire(self) -> Slot:
        if not self._sem.acquire(blocking=False):
            raise ProviderBusy("all research provider workers are busy")
        with self._lock:
            self._active += 1
        return Slot(self)

    def _release(self) -> None:
        with self._lock:
            self._active -= 1
            self._threads = {t for t in self._threads if t.is_alive()}
        self._sem.release()

    def _track(self, t: threading.Thread) -> None:
        with self._lock:
            self._threads.add(t)


class Slot:
    """One unit of provider capacity, released when every thread it started is done."""

    def __init__(self, pool: ProviderWorkers):
        self.pool = pool
        self._parts = 0
        self._lock = threading.Lock()
        self._released = False
        self._used = False

    def release_unused(self) -> None:
        """Release a slot whose call never started (e.g. the reservation was refused)."""
        with self._lock:
            if self._used or self._released:
                return
            self._released = True
        self.pool._release()

    def _start_part(self) -> None:
        with self._lock:
            self._parts += 1

    def _end_part(self) -> None:
        with self._lock:
            self._parts -= 1
            done = self._parts == 0 and not self._released
            if done:
                self._released = True
        if done:
            self.pool._release()

    def _spawn(self, target, name: str) -> threading.Thread:
        self._start_part()

        def body():
            try:
                target()
            finally:
                self._end_part()

        t = threading.Thread(target=body, name=name, daemon=True)
        self.pool._track(t)
        t.start()
        return t

    def run(
        self,
        fn: Callable[[ExecutionHandle], Any],
        *,
        deadline_s: float,
        cancel: CancelToken | None = None,
        started_monotonic: float | None = None,
    ) -> WorkerOutcome:
        cancel = cancel or CancelToken()
        mono = self.pool.monotonic
        t0 = mono() if started_monotonic is None else started_monotonic
        handle = ExecutionHandle(cancel, self.pool.clock, monotonic=mono,
                                 deadline_at=t0 + deadline_s)  # fmt: skip
        with self._lock:
            self._used = True
        if cancel.cancelled:  # cancelled before anything was sent
            self._used = False
            self.release_unused()
            return WorkerOutcome("cancelled", handle, ended_at=self.pool.clock())
        if mono() - t0 >= deadline_s:  # budget exhausted before the call: nothing sent
            self._used = False
            self.release_unused()
            handle.stop()
            return WorkerOutcome("timeout", handle, ended_at=self.pool.clock(),
                                 elapsed_s=round(mono() - t0, 3))  # fmt: skip
        box: dict = {}
        done = threading.Event()

        def work():
            try:
                box["value"] = fn(handle)
            except BaseException as exc:  # noqa: BLE001 - reported to the caller
                box["error"] = exc
            finally:
                box["finished_at"] = self.pool.clock()
                done.set()

        self._spawn(work, "research-provider")
        status = None
        while not done.wait(self.pool.poll_s):
            if cancel.cancelled:
                status = "cancelled"
                break
            if mono() - t0 >= deadline_s:
                status = "timeout"
                break
        if status is None:
            ok = "error" not in box
            return WorkerOutcome("completed" if ok else "failed", handle, box.get("value"),
                                 box.get("error"), box.get("finished_at"), self.pool.clock(),
                                 round(mono() - t0, 3))  # fmt: skip
        handle.stop()  # serialised with commit_dispatch: ``sent`` is final from here
        self._spawn(handle.close, "research-provider-closer")  # never blocks the caller
        return WorkerOutcome(status, handle, ended_at=self.pool.clock(),
                             elapsed_s=round(mono() - t0, 3))  # fmt: skip


__all__ = [
    "CancelToken",
    "ExecutionHandle",
    "ProviderBusy",
    "ProviderWorkers",
    "Slot",
    "WorkerOutcome",
    "utc_now",
]
