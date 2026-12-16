"""Content-free Talk timeline (CP9.8 Gate L1 preparation).

One JSON line per event, appended to the file named by ``LUCY_TIMELINE_PATH`` (set by the
live-session launcher for a Talk session only, beside the session record). ``reconcile``
summarises it, so the owner collects no timings by hand.

Content-free **by construction**: an event has a name from :data:`EVENTS`, and each field
must be a number, a boolean, ``None`` or a short code (lower-case letters, digits and
``_ . : -``, at most 48 characters). Anything else - a sentence, a transcript, a reply, a
key - is dropped before it is written, and the names of dropped fields are not kept. The
writer never raises: diagnostics never affect Talk.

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
EVENTS = frozenset({
    "worker", "talk", "claim", "mute", "stop_speaking", "interrupt", "turn", "turn_result",
    "renewal", "voice_reserved", "voice_settled", "voice_refused", "browser",
})  # fmt: skip
CODE = re.compile(r"^[a-z0-9_.:-]{1,48}$")
FIELD = re.compile(r"^[a-z][a-z0-9_]{0,47}$")
# the browser measures the worker accepts (lucy.playout RPC)
BROWSER_MEASURES = frozenset({"end_to_audible_s", "barge_to_silence_s"})
BROWSER_MAX_S = 120.0


def clean(fields: dict) -> dict:
    """Only numbers, booleans, None and short codes survive (see the module notes)."""
    out: dict = {}
    for k, v in fields.items():
        if not isinstance(k, str) or not FIELD.match(k):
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
    """Appends events to ``path`` (None: discards them)."""

    def __init__(self, path: str | os.PathLike | None, clock: Callable[[], float] = time.time):
        self.path = Path(path) if path else None
        self.clock = clock
        self._mx = threading.Lock()

    @classmethod
    def from_env(cls) -> Timeline:
        return cls(os.environ.get(ENV) or None)

    def event(self, name: str, **fields) -> None:
        if self.path is None or name not in EVENTS:
            return
        try:
            line = json.dumps({"at": round(self.clock(), 3), "event": name, **clean(fields)},
                              sort_keys=True)  # fmt: skip
            with self._mx, open(self.path, "a", encoding="utf-8") as f:
                f.write(line + "\n")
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
        self.event("browser", measure=m, s=round(float(s), 3))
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


TURN_MEASURES = ("first_audio_server_s", "first_substantive_server_s",
                 "first_substantive_release_proxy_s", "playout_end_server_s",
                 "interruption_server_s", "interrupt_to_next_release_proxy_s")  # fmt: skip
SLOW_TURN_S = 10.0  # every turn slower than this is itemised (Stage A §8.4)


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


__all__ = ["BROWSER_MEASURES", "ENV", "EVENTS", "Timeline", "clean", "read", "summarise"]
