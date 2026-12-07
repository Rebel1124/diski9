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
* Local cancellation does not stop provider-side processing or billing.
* **Dispatch commitment (CP9.5-C2a runtime safeguard correction, R-1):** a provider
  commits to dispatch through ``ExecutionHandle.commit_dispatch()`` and the caller gives
  up through ``ExecutionHandle.stop()``. Both take the handle's lock, so exactly one of
  them wins: a call stopped first never dispatches (and is correctly ``not_sent``), and a
  call committed first is treated as possibly sent (settled conservatively). ``sent``
  means *dispatch committed*, not "the provider received it"; ``call_started`` and
  ``responded`` record the later, observed steps as evidence only.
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

    def __init__(self, cancel: CancelToken, clock: Callable[[], datetime] = utc_now):
        self.cancel_token = cancel
        self.clock = clock
        self.sent_at: datetime | None = None  # dispatch committed (conservative basis)
        self.call_started_at: datetime | None = None  # the provider call was entered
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

    def mark_responded(self) -> None:
        with self._lock:
            if self.responded_at is None:
                self.responded_at = self.clock()

    def evidence(self) -> dict:
        """Dispatch evidence for reports: commitment (the settlement basis) is kept
        apart from the observed provider call."""
        return {
            "dispatch_committed": self.dispatch_committed,
            "provider_call_started": self.call_started,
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
                 poll_s: float = 0.05):  # fmt: skip
        if max_active < 1:
            raise ValueError("max_active must be at least 1")
        self.max_active = max_active
        self.clock = clock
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
    ) -> WorkerOutcome:
        cancel = cancel or CancelToken()
        handle = ExecutionHandle(cancel, self.pool.clock)
        t0 = time.monotonic()
        with self._lock:
            self._used = True
        if cancel.cancelled:  # cancelled before anything was sent
            self._used = False
            self.release_unused()
            return WorkerOutcome("cancelled", handle, ended_at=self.pool.clock())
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
            if time.monotonic() - t0 >= deadline_s:
                status = "timeout"
                break
        if status is None:
            ok = "error" not in box
            return WorkerOutcome("completed" if ok else "failed", handle, box.get("value"),
                                 box.get("error"), box.get("finished_at"), self.pool.clock(),
                                 round(time.monotonic() - t0, 3))  # fmt: skip
        handle.stop()  # serialised with commit_dispatch: ``sent`` is final from here
        self._spawn(handle.close, "research-provider-closer")  # never blocks the caller
        return WorkerOutcome(status, handle, ended_at=self.pool.clock(),
                             elapsed_s=round(time.monotonic() - t0, 3))  # fmt: skip


__all__ = [
    "CancelToken",
    "ExecutionHandle",
    "ProviderBusy",
    "ProviderWorkers",
    "Slot",
    "WorkerOutcome",
    "utc_now",
]
