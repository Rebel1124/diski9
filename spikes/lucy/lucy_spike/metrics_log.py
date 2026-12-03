"""Timing-only measurement log (no transcripts, no audio, no message content).

Writes one JSON line per event to ``local/metrics-<date>.jsonl``: latency fields from
LiveKit metrics, agent state changes, interruption timings, research durations and
usage counts. ``summarise()`` turns a log into the Stage 2 results table.
"""

from __future__ import annotations

import json
import statistics
import time
from pathlib import Path

LOCAL = Path(__file__).resolve().parents[1] / "local"
ALLOWED_KEYS = {
    "event",
    "t",
    "session",
    "mode",
    "ttft",
    "ttfb",
    "end_of_utterance_delay",
    "transcription_delay",
    "detection_delay",
    "num_interruptions",
    "audio_duration",
    "characters_count",
    "prompt_tokens",
    "completion_tokens",
    "prompt_cached_tokens",
    "state",
    "old_state",
    "first_audio_s",
    "stop_s",
    "seconds",
    "searches",
    "cost_usd",
    "outcome",
    "llm_node_ttft",
    "tts_node_ttfb",
    "end_of_turn_delay",
    "e2e_latency",
    "hit",
    "keyterms",
    "rss_mb",
    "cpu_s",
    "label",
    "sv",
    "completed",
    "chars",
}


class MetricsLog:
    def __init__(self, session: str, path: Path | None = None):
        self.session = session
        self.path = path or LOCAL / f"metrics-{time.strftime('%Y%m%d')}.jsonl"
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def write(self, event: str, **fields) -> dict:
        rec = {"event": event, "t": round(time.time(), 3), "session": self.session}
        for k, v in fields.items():
            if k not in ALLOWED_KEYS:
                raise KeyError(f"metrics field {k!r} is not on the timing-only allowlist")
            if isinstance(v, str) and len(v) > 40:
                raise ValueError(f"metrics field {k!r} looks like content, refusing")
            rec[k] = round(v, 4) if isinstance(v, float) else v
        with self.path.open("a") as f:
            f.write(json.dumps(rec) + "\n")
        return rec


def _pct(xs, q):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(round(q * (len(xs) - 1))))] if xs else None


def summarise(path: Path) -> dict:
    rows = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]

    def col(event, key):
        return [r[key] for r in rows if r["event"] == event and r.get(key) is not None]

    out = {}
    for name, ev, key, target in [
        ("time_to_first_speech_s", "turn", "e2e_latency", 2.0),
        ("interruption_stop_s", "interruption", "stop_s", 0.5),
        ("llm_ttft_s", "llm", "ttft", None),
        ("tts_ttfb_s", "tts", "ttfb", None),
        ("eou_delay_s", "eou", "end_of_utterance_delay", None),
        ("browser_first_audio_s", "browser_turn", "first_audio_s", 2.0),
        ("browser_interruption_stop_s", "browser_interruption", "stop_s", 0.5),
        ("server_first_audio_s", "first_audio", "first_audio_s", 2.0),
        ("research_seconds", "research", "seconds", 90.0),
        ("research_cost_usd", "research", "cost_usd", 0.60),
    ]:
        xs = col(ev, key)
        out[name] = {
            "n": len(xs),
            "median": statistics.median(xs) if xs else None,
            "p90": _pct(xs, 0.9),
            "max": max(xs) if xs else None,
            "target": target,
        }
    # Scorer v2 (corrected) is the headline; v1 events (Test 4 run 1, no "sv" field) are
    # reported separately and never mixed in.
    for sv, prefix in (("v2", "term"), ("v1", "term_v1")):
        for kt in (False, True):
            ev = [
                r
                for r in rows
                if r["event"] == "term" and r.get("keyterms") is kt and r.get("sv", "v1") == sv
            ]
            h = [r["hit"] for r in ev]
            key = "on" if kt else "off"
            out[f"{prefix}_accuracy_keyterms_{key}"] = {
                "n": len(h),
                "rate": (sum(h) / len(h)) if h else None,
                "target": 0.90,
            }
            out[f"{prefix}_misses_keyterms_{key}"] = sorted(
                {r.get("label") for r in ev if not r["hit"]}
            )
            if sv == "v2":
                out[f"term_completed_by_keyterms_{key}"] = {
                    c: sum(1 for r in ev if r.get("completed") == c)
                    for c in ("anchor", "length", "manual")
                }
    privacy = sorted({r.get("label") for r in rows if r["event"] == "privacy"})
    out["deepgram_privacy_flags_seen"] = privacy
    hits = [r["hit"] for r in rows if r["event"] == "term" and r.get("sv", "v1") == "v2"]
    out["term_accuracy"] = {
        "n": len(hits),
        "rate": (sum(hits) / len(hits)) if hits else None,
        "target": 0.90,
    }
    return out


if __name__ == "__main__":
    import sys

    p = Path(sys.argv[1]) if len(sys.argv) > 1 else max(LOCAL.glob("metrics-*.jsonl"))
    print(json.dumps(summarise(p), indent=2))
