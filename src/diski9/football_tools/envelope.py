"""The single result envelope every football tool returns (CP9.4-A).

Status vocabulary (closed): ``ok``, ``unavailable``, ``ambiguous``, ``not_found``,
``refused``. Staleness is **not** a status: it is reported in the separate
``freshness`` metadata (and, for a research baseline, as its ``condition``), so a
stale but usable answer is still ``ok`` and says so.

* ``data`` - stored facts and clearly labelled deterministic derivations only;
  never conclusions.
* ``coverage`` - which competitions and seasons the answer covers and what is not
  covered (missing records are never zero matches).
* ``freshness`` - timestamps of the source data used (latest result, retrieval and
  ingestion times), never the time the tool was called.
* ``notes`` - limitations in plain words.
* ``provenance`` - internal diagnostics (tables, parameters, row counts) for logs and
  tests; excluded from :meth:`ToolResult.model_view`, the model-facing form.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from diski9.match_research import sealing

OK = "ok"
UNAVAILABLE = "unavailable"
AMBIGUOUS = "ambiguous"
NOT_FOUND = "not_found"
REFUSED = "refused"
STATUSES = (OK, UNAVAILABLE, AMBIGUOUS, NOT_FOUND, REFUSED)


@dataclass(frozen=True)
class ToolResult:
    status: str
    data: Any = None
    reason: str | None = None
    message: str | None = None
    coverage: dict | None = None
    freshness: dict | None = None
    notes: tuple[str, ...] = ()
    provenance: dict = field(default_factory=dict)

    def __post_init__(self):
        if self.status not in STATUSES:
            raise ValueError(f"unknown tool status {self.status!r}")
        if self.status != OK and not self.reason:
            raise ValueError("a non-ok result needs a reason")

    def model_view(self) -> dict:
        """The JSON-ready form given to an assistant: no internal provenance."""
        out: dict[str, Any] = {"status": self.status}
        for key in ("reason", "message", "data", "coverage", "freshness"):
            value = getattr(self, key)
            if value is not None:
                out[key] = value
        if self.notes:
            out["notes"] = list(self.notes)
        return sealing.plain(out)


def ok(data, **kw) -> ToolResult:
    return ToolResult(OK, data, **kw)


def fail(status: str, reason: str, message: str, **kw) -> ToolResult:
    return ToolResult(status, kw.pop("data", None), reason, message, **kw)


__all__ = [
    "AMBIGUOUS",
    "NOT_FOUND",
    "OK",
    "REFUSED",
    "STATUSES",
    "UNAVAILABLE",
    "ToolResult",
    "fail",
    "ok",
]
