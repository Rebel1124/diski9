"""Deterministic serialisation and SHA-256 sealing (CP9.2-B).

``plain`` turns contracts, decimals and timestamps into canonical JSON values:
decimals as fixed two-place strings, datetimes as UTC ISO 8601, tuples as lists,
dataclasses as dicts. ``digest`` hashes the compact, key-sorted JSON.

A seal proves record **integrity** only: the sealed fields are exactly what was
written. It says nothing about whether a claim is true or an adjustment correct.

Promoted from the accepted spike (``seal.canonical_hash``), with canonical decimals
and timestamps added.
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
from datetime import UTC, date, datetime
from decimal import Decimal

TWO = Decimal("0.01")


def plain(obj):
    if dataclasses.is_dataclass(obj) and not isinstance(obj, type):
        # a field marked ``omit_if_none`` (CP9.5-F1) is left out while unset, so adding
        # an optional contract field never changes the canonical form of records that
        # do not carry it; no field had this marker before, so nothing else changes
        return {
            f.name: plain(getattr(obj, f.name))
            for f in dataclasses.fields(obj)
            if not (f.metadata.get("omit_if_none") and getattr(obj, f.name) is None)
        }
    if isinstance(obj, dict):
        return {str(k): plain(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [plain(v) for v in obj]
    if isinstance(obj, Decimal):
        return format(obj.quantize(TWO), "f")
    if isinstance(obj, datetime):
        if obj.tzinfo is None:
            raise ValueError("timestamps must be timezone-aware")
        return obj.astimezone(UTC).isoformat()
    if isinstance(obj, date):
        return obj.isoformat()
    if isinstance(obj, float):
        return round(obj, 12)
    return obj


def canonical(obj) -> bytes:
    return json.dumps(
        plain(obj), sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode()


def digest(obj) -> str:
    return hashlib.sha256(canonical(obj)).hexdigest()


def chain(previous_hash: str, content) -> str:
    """Hash of a revision linked to its predecessor (the run seal or the last revision)."""
    return hashlib.sha256(previous_hash.encode() + b"\n" + canonical(content)).hexdigest()
