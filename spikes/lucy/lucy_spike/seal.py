"""Seal before reveal (design record 6.2), in memory for the spike.

A validated State A assessment is sealed (SHA-256 of its canonical JSON plus the
baseline stamp). ``market_comparison`` refuses until the run is sealed. Changes after
the reveal are append-only revisions labelled "revised after market reveal"; the
sealed original is never modified. Nothing is written to any database; runs live only
in the worker process (no persistent research store in the spike).
"""

from __future__ import annotations

import copy
import hashlib
import json
import time
import uuid
from dataclasses import dataclass, field


class SealError(RuntimeError):
    pass


def canonical_hash(obj: dict) -> str:
    return hashlib.sha256(
        json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


@dataclass
class Run:
    id: str
    fixture_id: str
    state: str  # "A" or "B"
    baseline_stamp: str
    assessment: dict
    sealed_at: float | None = None
    seal_hash: str | None = None
    revealed_at: float | None = None
    revisions: list = field(default_factory=list)

    @property
    def sealed(self) -> bool:
        return self.seal_hash is not None

    def verify(self) -> bool:
        return (
            self.sealed
            and canonical_hash({"a": self.assessment, "b": self.baseline_stamp}) == self.seal_hash
        )


class RunStore:
    def __init__(self):
        self._runs: dict[str, Run] = {}

    def create(self, fixture_id: str, state: str, baseline_stamp: str, assessment: dict) -> Run:
        r = Run(uuid.uuid4().hex[:12], fixture_id, state, baseline_stamp, copy.deepcopy(assessment))
        self._runs[r.id] = r
        return r

    def seal(self, run_id: str) -> Run:
        r = self.get(run_id)
        if r.sealed:
            raise SealError("run already sealed")
        r.seal_hash = canonical_hash({"a": r.assessment, "b": r.baseline_stamp})
        r.sealed_at = time.time()
        return r

    def get(self, run_id: str) -> Run:
        try:
            return self._runs[run_id]
        except KeyError:
            raise SealError(f"unknown run {run_id}") from None

    def reveal(self, run_id: str) -> Run:
        r = self.get(run_id)
        if not r.sealed:
            raise SealError("market comparison refused: the assessment is not sealed yet")
        if not r.verify():
            raise SealError("sealed assessment failed verification")
        r.revealed_at = r.revealed_at or time.time()
        return r

    def revise(self, run_id: str, adjustments: dict, reason: str) -> dict:
        r = self.get(run_id)
        if not r.sealed:
            raise SealError("revise the draft directly; it is not sealed")
        rev = {
            "n": len(r.revisions) + 1,
            "at": time.time(),
            "reason": reason,
            "adjustments": copy.deepcopy(adjustments),
            "label": "revised after market reveal" if r.revealed_at else "revised before reveal",
        }
        r.revisions.append(rev)
        return rev

    def latest_adjustments(self, run_id: str) -> dict:
        r = self.get(run_id)
        return copy.deepcopy(
            r.revisions[-1]["adjustments"] if r.revisions else r.assessment["adjustments"]
        )
