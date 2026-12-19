"""Timing-only measurement log (no transcripts, no audio, no message content).

Writes one JSON line per event to ``local/metrics-<date>.jsonl``: latency fields from
LiveKit metrics, agent state changes, interruption timings, research durations and
usage counts. ``summarise()`` turns a log into the Stage 2 results table.
"""

from __future__ import annotations

import json
import os
import re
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
    "stt",
    "kind",
    "chars",
    "reasoning_tokens",
    "run",
    # Test 4 retest (content-free): keyterm list, supplementary coverage class, miss
    # diagnosis (partial/absent), final fragments per phrase, longest gap between them
    "ktl",
    "cov",
    "miss",
    "fragments",
    "set",
    "gap_s",
    # CP9.8 WP-E Option A (content-free): the production export's digest prefix and
    # whether the target term was in the list actually sent
    "ktd",
    "inl",
}
# Run label (e.g. LUCY_RUN_LABEL=run3) stamped on every record written by the worker, the
# token server (browser timings) and the CLI, so a run's metrics can be summarised on
# their own instead of with the day's earlier sessions (Run 3 preparation).
RUN_LABEL = re.sub(r"[^a-z0-9_-]", "", os.environ.get("LUCY_RUN_LABEL", "").lower())[:40]
AUDIO_CONDITIONS = ("headset", "speakers", "external_mic", "other")


class MetricsLog:
    def __init__(self, session: str, path: Path | None = None):
        self.session = session
        self.path = path or LOCAL / f"metrics-{time.strftime('%Y%m%d')}.jsonl"
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def write(self, event: str, **fields) -> dict:
        rec = {"event": event, "t": round(time.time(), 3), "session": self.session}
        if RUN_LABEL:
            rec["run"] = RUN_LABEL
        for k, v in fields.items():
            if k not in ALLOWED_KEYS:
                raise KeyError(f"metrics field {k!r} is not on the timing-only allowlist")
            if isinstance(v, str) and len(v) > 40:
                raise ValueError(f"metrics field {k!r} looks like content, refusing")
            rec[k] = round(v, 4) if isinstance(v, float) else v
        with self.path.open("a") as f:
            f.write(json.dumps(rec) + "\n")
        return rec


def _num(v):
    """A finite number, or None. Missing, null, boolean, text and NaN/inf values are
    'not measured' and are never treated as zero (Run 3: turn_msg events without
    e2e_latency crashed the summary)."""
    if isinstance(v, bool) or not isinstance(v, int | float):
        return None
    v = float(v)
    return v if v == v and v not in (float("inf"), float("-inf")) else None


def _values(rows, event, key, **match):
    return [
        x
        for r in rows
        if r.get("event") == event
        and all(r.get(k) == val for k, val in match.items())
        and (x := _num(r.get(key))) is not None
    ]


def _stats(xs, target=None):
    return {
        "n": len(xs),
        "median": statistics.median(xs) if xs else None,
        "p90": _pct(xs, 0.9),
        "max": max(xs) if xs else None,
        "target": target,
    }


def _pct(xs, q):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(round(q * (len(xs) - 1))))] if xs else None


def load_rows(
    paths: list[Path], run: str | None = None, sessions: list[str] | None = None
) -> list[dict]:
    """Rows from the given files, optionally limited to a run label or to session ids.
    A session filter (for runs recorded before run labels existed, e.g. Runs 1 and 2)
    keeps that session's rows, the browser timings recorded during the session's time
    span (the browser log has its own session id) and owner-recorded understanding rows
    inside that span. Rows are never modified."""
    rows = [json.loads(x) for p in paths for x in p.read_text().splitlines() if x.strip()]
    if run:
        rows = [r for r in rows if r.get("run") == run]
    if sessions:
        wanted = set(sessions)
        spans = []
        for sid in wanted:
            ts = [r["t"] for r in rows if r.get("session") == sid and "t" in r]
            if ts:
                spans.append((min(ts) - 5.0, max(ts) + 5.0))
        shared = {"browser", "understanding", "owner"}
        rows = [
            r
            for r in rows
            if r.get("session") in wanted
            or (r.get("session") in shared and any(a <= r.get("t", -1) <= b for a, b in spans))
        ]
    return rows


def record_audio_condition(condition: str, path: Path | None = None) -> dict:
    """Owner-recorded audio condition actually used for the run (never assumed)."""
    if condition not in AUDIO_CONDITIONS:
        raise ValueError(f"condition must be one of {AUDIO_CONDITIONS}")
    return MetricsLog("owner", path).write("audio_condition", label=condition)


def summarise(
    path: Path | list[Path], run: str | None = None, sessions: list[str] | None = None
) -> dict:
    paths = path if isinstance(path, list) else [path]
    rows = load_rows(paths, run, sessions)

    def col(event, key):
        # research durations/costs come from COMPLETED runs only: a failed run's elapsed
        # time is a diagnostic, not a completion time (Test 5 run 2)
        return [
            x
            for r in rows
            if r.get("event") == event
            and (x := _num(r.get(key))) is not None
            and not (event == "research" and r.get("outcome", "done") != "done")
        ]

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
            # n == 0 means the session never exercised it: not measured, never "failed"
            "status": "measured" if xs else "not measured",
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
                # per PHRASE: 'phrase' events, else de-duplicated older per-term records
                ph = [r for r in rows if r["event"] == "phrase" and r.get("keyterms") is kt]
                counts = {c: 0 for c in ("anchor", "length", "manual")}
                if ph:
                    for r in ph:
                        counts[r["completed"]] = counts.get(r["completed"], 0) + 1
                else:
                    pidx, seen = _label_phrase_index(), set()
                    for r in ev:
                        k2 = (r["session"], pidx.get(r.get("label")))
                        if r.get("completed") and k2[1] is not None and k2 not in seen:
                            seen.add(k2)
                            counts[r["completed"]] += 1
                out[f"term_phrases_completed_by_keyterms_{key}"] = counts
                # per keyterm list: runs 1-2 (no "ktl") used the benchmark-only list;
                # the retest's production list is never pooled with them
                for ktl in sorted({r.get("ktl", "benchmark-v1") for r in ev}):
                    kh = [r["hit"] for r in ev if r.get("ktl", "benchmark-v1") == ktl]
                    out[f"term_accuracy_keyterms_{key}_list_{ktl}"] = {
                        "n": len(kh),
                        "rate": sum(kh) / len(kh),
                        "target": 0.90,
                    }
                    # WP-E Option A: the benchmark split by whether the term was in the
                    # list sent (reported alongside; the 90 % target is on all 58)
                    lr = [r for r in ev if r.get("ktl", "benchmark-v1") == ktl and "inl" in r]
                    if lr:
                        for inl, name in ((True, "in_list"), (False, "not_in_list")):
                            sh = [r["hit"] for r in lr if r["inl"] is inl]
                            out[f"term_accuracy_keyterms_{key}_list_{ktl}_{name}"] = {
                                "n": len(sh),
                                "rate": (sum(sh) / len(sh)) if sh else None,
                                "misses": sorted({r.get("label") for r in lr
                                                  if r["inl"] is inl and not r["hit"]}),
                            }  # fmt: skip
                        out[f"term_list_{ktl}_exports"] = sorted({r.get("ktd") for r in lr})
                models = sorted({r.get("stt", "not logged") for r in ev})
                if len(models) > 1 or (models and models != ["not logged"]):
                    for m in models:
                        mh = [r["hit"] for r in ev if r.get("stt", "not logged") == m]
                        out[f"term_accuracy_{m}_keyterms_{key}"] = {
                            "n": len(mh),
                            "rate": sum(mh) / len(mh),
                            "target": 0.90,
                        }
    supp = [r for r in rows if r["event"] == "term_supp"]
    if supp:
        out["supplementary_not_for_benchmark_acceptance"] = supplementary_summary(supp)
    wpe = [r for r in rows if r["event"] == "term_wpe"]
    if wpe:
        out["wpe_phrases_not_for_benchmark_acceptance"] = wpe_summary(wpe)
    privacy = sorted({r.get("label") for r in rows if r["event"] == "privacy"})
    out["deepgram_privacy_flags_seen"] = privacy
    # cold (first turn of a session) and warm turns separately
    for ev_name, key, name in (
        ("turn", "e2e_latency", "time_to_first_speech"),
        ("turn_msg", "e2e_latency", "livekit_message_e2e"),
        ("first_audio", "first_audio_s", "server_first_audio"),
    ):
        for kind in ("cold", "warm"):
            xs = _values(rows, ev_name, key, label=kind)
            out[f"{name}_{kind}_s"] = _stats(xs, 2.0)
        # events of this kind that carried no usable value (e.g. a typed Chat turn or a
        # research announcement has no 'user stopped speaking' moment): not measured
        out[f"{name}_not_measured"] = sum(
            1 for r in rows if r.get("event") == ev_name and _num(r.get(key)) is None
        )
    # browser measurements by audio condition and cold/warm (v2 page); older events
    # have neither and are reported as 'unlabelled'
    for ev_name, key, name in (
        ("browser_turn", "first_audio_s", "browser_first_audio"),
        ("browser_interruption", "stop_s", "browser_interruption_stop"),
    ):
        groups: dict[str, list[float]] = {}
        for r in rows:
            if r.get("event") == ev_name and (x := _num(r.get(key))) is not None:
                g = f"{r.get('mode', 'unlabelled')}_{r.get('label', 'all')}"
                groups.setdefault(g, []).append(x)
        out[f"{name}_by_condition"] = {
            g: {"n": len(xs), "median": statistics.median(xs), "p90": _pct(xs, 0.9)}
            for g, xs in sorted(groups.items())
        }
    # the two per-turn instruments are reported side by side, never pooled: 'turn'
    # (deprecated metrics_collected: eou + llm ttft + tts ttfb) and 'turn_msg'
    # (supported ChatMessage.metrics e2e_latency) measure the same turns differently
    out["latency_instruments"] = {
        "time_to_first_speech": "deprecated metrics_collected (eou + ttft + ttfb)",
        "livekit_message_e2e": "supported ChatMessage.metrics e2e_latency",
        "server_first_audio": "worker: user stopped speaking -> agent speaking",
        "note": "same turns, different definitions: compare, do not pool",
    }
    out["interruptions"] = {
        "worker_measured": len(_values(rows, "interruption", "stop_s")),
        "worker_stop_s": _stats(_values(rows, "interruption", "stop_s"), 0.5),
        "adaptive_detector_events": sum(1 for r in rows if r.get("event") == "interruption_detect"),
        "fallback_to_vad_notices": sum(
            1
            for r in rows
            if r.get("event") == "lk_notice" and r.get("label") == "interruption_vad_fallback"
        ),
        "note": "adaptive_detector_events counts LiveKit's remote adaptive detector only; "
        "after a fallback to VAD it emits nothing, so 0 does not mean no interruptions",
    }
    # targeted fact-checks: paid lookups (verified/conflicting/unavailable), cache reuse
    # and failures, with the paid lookups' durations (where delays may have come from)
    lk = [r for r in rows if r.get("event") == "lookup"]
    paid = [r for r in lk if r.get("outcome") in ("verified", "conflicting", "unavailable")]
    out["lookups"] = {
        "paid": len(paid),
        "reused_from_cache": sum(1 for r in lk if r.get("outcome") == "reused"),
        "failed": sum(1 for r in lk if r.get("outcome") == "failed"),
        "by_outcome": {
            o: sum(1 for r in lk if r.get("outcome") == o)
            for o in sorted({r.get("outcome") for r in lk if r.get("outcome")})
        },
        "seconds": _stats([x for r in paid if (x := _num(r.get("seconds"))) is not None]),
        "acknowledgements_dispatched": sum(
            1 for r in rows if r.get("event") == "ack_dispatched" and r.get("kind") == "lookup"
        ),
    }
    out["lk_notices"] = sorted(
        {r.get("label") for r in rows if r.get("event") == "lk_notice" and r.get("label")}
    )
    out["understanding"] = understanding_summary(rows)
    out["research_outcomes"] = research_timeline(rows)["outcomes"]
    out["run_filter"] = run or "none (all sessions in the file)"
    out["session_filter"] = sessions or "none"
    # the audio condition from two independent sources, never merged: the owner's own
    # record (metrics_log audio) and the condition the browser page was set to
    out["audio_condition_browser_reported"] = (
        sorted(
            {r.get("mode") for r in rows if str(r.get("event", "")).startswith("browser_")} - {None}
        )
        or "not reported"
    )
    out["audio_condition_recorded"] = (
        sorted({r.get("label") for r in rows if r["event"] == "audio_condition"}) or "not recorded"
    )
    hits = [r["hit"] for r in rows if r["event"] == "term" and r.get("sv", "v1") == "v2"]
    longs = [r for r in rows if r["event"] == "browser_turn_long"]
    out["browser_turn_long"] = {
        "n": len(longs),
        "max": max((r["first_audio_s"] for r in longs), default=None),
        "note": "15 s or more; reported separately from browser_first_audio_s",
    }
    out["term_accuracy_note"] = (
        "term_accuracy pools every model and keyterm setting and is NOT used for "
        "acceptance; use the per-session result of the selected configuration below. "
        + selected_stt_result(rows)
    )
    out["term_accuracy"] = {
        "n": len(hits),
        "rate": (sum(hits) / len(hits)) if hits else None,
        "target": 0.90,
    }
    return out


def research_timeline(rows: list[dict]) -> dict:
    """Each investigation's start and end from the timing log alone (no content):
    'research_started' paired with the next 'research' event of the same session.
    Works on older logs (Test 5 run 2), where a failure was logged with only its
    outcome: the elapsed time is then derived from the two timestamps."""
    runs: list[dict] = []
    open_: dict[str, list[dict]] = {}
    for r in sorted(rows, key=lambda x: x.get("t", 0)):
        if r["event"] == "research_started":
            open_.setdefault(r["session"], []).append(r)
        elif r["event"] == "research":
            pending = open_.get(r["session"])
            st = pending.pop(0) if pending else None
            runs.append(
                {
                    "session": r["session"],
                    "outcome": r.get("outcome", "done"),
                    "elapsed_s": round(r["t"] - st["t"], 1) if st else None,
                    "reported_seconds": r.get("seconds"),
                    "stage": r.get("kind"),
                    "reason": r.get("label") if r.get("outcome") == "failed" else None,
                    "searches": r.get("searches"),
                    "started_at_unix": st["t"] if st else None,
                }
            )
    outcomes: dict[str, int] = {}
    for x in runs:
        outcomes[x["outcome"]] = outcomes.get(x["outcome"], 0) + 1
    unfinished = [r for v in open_.values() for r in v]
    return {"runs": runs, "outcomes": outcomes, "started_without_end": len(unfinished)}


UNDERSTANDING_KINDS = {
    "clear": ("resolved", "wrong"),
    "ambiguous": ("clarified", "wrong"),
    # a fixture that is not in the store ("Barcelona against Celta"): reported separately,
    # never counted as ambiguous (Run 2 review)
    "unavailable": ("identified", "wrong"),
}


SELECTED_STT = {"stt": "nova-3", "keyterms": True, "ktl": "football-v2", "sv": "v2"}
SELECTED_STT_ACCEPTED = "55/58 = 94.83 %, session b1bb1ff8 (P9-CP91B-T4-ACCEPT)"


def selected_stt_result(rows: list[dict]) -> str:
    """The selected configuration's benchmark result, derived from the records rather
    than hard-coded: one line per complete 58-term session in these rows; otherwise
    'not measured in these records' with the accepted reference."""
    by: dict[str, list[dict]] = {}
    for r in rows:
        if r.get("event") == "term" and all(
            r.get(k, "benchmark-v1" if k == "ktl" else None) == v for k, v in SELECTED_STT.items()
        ):
            by.setdefault(r["session"], []).append(r)
    done = []
    for sid, ev in by.items():
        if len(ev) == 58:
            h = sum(1 for r in ev if r["hit"])
            verdict = "met" if h >= 53 else "not met"
            done.append(f"session {sid}: {h}/58 = {h / 58:.2%} (target >= 53/58, {verdict})")
    head = "Selected configuration: Nova-3, keyterms on, list football-v2, scorer v2. "
    if done:
        return head + "; ".join(done) + "."
    return head + f"Not measured in these records (accepted: {SELECTED_STT_ACCEPTED})."


def understanding_summary(rows: list[dict]) -> dict:
    """Test 5 conversational-understanding measure (owner-recorded outcomes only)."""
    ev = [r for r in rows if r["event"] == "understanding"]
    clear = [r for r in ev if r.get("kind") == "clear"]
    amb = [r for r in ev if r.get("kind") == "ambiguous"]
    resolved = sum(1 for r in clear if r.get("outcome") == "resolved")
    clarified = sum(1 for r in amb if r.get("outcome") == "clarified")
    unav = [r for r in ev if r.get("kind") == "unavailable"]
    wrong = sum(1 for r in ev if r.get("outcome") == "wrong")
    research_unresolved = sum(1 for r in rows if r["event"] == "research_unresolved")
    rate = resolved / len(clear) if clear else None
    if not ev:  # not exercised (e.g. a term-only session): not measured, not failed
        return {"status": "not measured", "pass": None}
    passed = (
        len(clear) >= 10
        and rate is not None
        and rate >= 0.9
        and len(amb) >= 2
        and clarified == len(amb)
        and wrong == 0
        and research_unresolved == 0
    )
    return {
        "clear": len(clear),
        "clear_resolved": resolved,
        "clear_rate": rate,
        "ambiguous": len(amb),
        "ambiguous_clarified": clarified,
        "unavailable": len(unav),
        "unavailable_identified": sum(1 for r in unav if r.get("outcome") == "identified"),
        "wrong": wrong,
        "research_on_unresolved_fixture": research_unresolved,
        "pass": passed,
        "criteria": ">=10 clear with >=90% resolved; >=2 ambiguous all clarified; "
        "0 wrong (any kind); 0 research on unresolved fixtures; unavailable reported separately",
    }


def record_understanding(kind: str, outcome: str, label: str, path: Path | None = None) -> dict:
    if kind not in UNDERSTANDING_KINDS or outcome not in UNDERSTANDING_KINDS[kind]:
        raise ValueError(f"kind/outcome must be one of {UNDERSTANDING_KINDS}")
    return MetricsLog("understanding", path).write(
        "understanding", kind=kind, outcome=outcome, label=label[:40]
    )


def _label_phrase_index() -> dict[str, int]:
    from .terms import PHRASES

    return {t[:40]: i for i, (_, ts) in enumerate(PHRASES) for t in ts}


def supplementary_summary(ev: list[dict]) -> dict:
    """Supplementary generalisation phrases: reported by coverage class, never pooled
    with the 58-term benchmark and never used for its 90 % acceptance."""
    out = {}
    for cov in ("keyterm", "uncovered"):
        h = [r["hit"] for r in ev if r.get("cov") == cov]
        out[cov] = {
            "n": len(h),
            "hits": sum(h),
            "rate": round(sum(h) / len(h), 4) if h else None,
            "misses": sorted(
                f"{r.get('label')} ({r.get('miss', '?')})"
                for r in ev
                if r.get("cov") == cov and not r["hit"]
            ),
        }
    allh = [r["hit"] for r in ev]
    out["all"] = {"n": len(allh), "hits": sum(allh)}
    return out


def wpe_summary(ev: list[dict]) -> dict:
    """CP9.8 WP-E phrases (analytical vocabulary and the exported match): reported by
    class, never pooled with the 58-term benchmark or its 90 % acceptance."""
    out = {}
    for cov in ("analytical", "match"):
        h = [r["hit"] for r in ev if r.get("cov") == cov]
        out[cov] = {
            "n": len(h),
            "hits": sum(h),
            "rate": round(sum(h) / len(h), 4) if h else None,
            "misses": sorted(
                f"{r.get('label')} ({r.get('miss', '?')})"
                for r in ev
                if r.get("cov") == cov and not r["hit"]
            ),
        }
    out["exports"] = sorted({r.get("ktd") for r in ev if r.get("ktd")})
    return out


def sessions(
    paths: list[Path], run: str | None = None, only: list[str] | None = None
) -> list[dict]:
    """Per-session breakdown, so runs that the day summary aggregates (for example a
    Nova-3 and a Flux keyterms-ON run) can be separated from the stored events alone.
    Model: from the session's 'session' event (logged from now on) or, for older runs,
    'not logged'. Completions are counted per PHRASE (older v2 events carried the
    completion on every term; they are de-duplicated by phrase)."""
    rows = load_rows(paths, run, only)
    by: dict[str, list[dict]] = {}
    for r in rows:
        by.setdefault(r["session"], []).append(r)
    phrase_of = _label_phrase_index()
    out = []
    for sid, ev in sorted(by.items(), key=lambda kv: min(r["t"] for r in kv[1])):
        terms_ev = [r for r in ev if r["event"] == "term"]
        if not terms_ev:
            continue
        sess = next((r for r in ev if r["event"] == "session"), {})
        hits = sum(1 for r in terms_ev if r["hit"])
        completions: dict[str, int] = {}
        phrase_ev = [r for r in ev if r["event"] == "phrase"]
        if phrase_ev:
            for r in phrase_ev:
                completions[r["completed"]] = completions.get(r["completed"], 0) + 1
        else:
            seen = set()
            for r in terms_ev:
                idx = phrase_of.get(r.get("label"))
                if r.get("completed") and idx is not None and idx not in seen:
                    seen.add(idx)
                    completions[r["completed"]] = completions.get(r["completed"], 0) + 1
        kts = sorted({r.get("keyterms") for r in terms_ev}, key=str)
        # content-free miss diagnosis: term label + partial/absent (retest onwards)
        misses = sorted(
            f"{r.get('label')}" + (f" ({r['miss']})" if r.get("miss") else "")
            for r in terms_ev
            if not r["hit"]
        )
        frags = [r["fragments"] for r in phrase_ev if isinstance(r.get("fragments"), int)]
        gaps = [g for r in phrase_ev if (g := _num(r.get("gap_s"))) is not None]
        supp_ev = [r for r in ev if r["event"] == "term_supp"]
        out.append(
            {
                "session": sid,
                "start": time.strftime(
                    "%Y-%m-%d %H:%M:%S", time.localtime(min(r["t"] for r in ev))
                ),
                "end": time.strftime("%H:%M:%S", time.localtime(max(r["t"] for r in ev))),
                "stt_model": sess.get("stt")
                or next((r["stt"] for r in terms_ev if r.get("stt")), "not logged"),
                "keyterms": kts[0] if len(kts) == 1 else kts,
                "scorer": sorted({r.get("sv", "v1") for r in terms_ev}),
                "terms": len(terms_ev),
                "hits": hits,
                "rate": round(hits / len(terms_ev), 4),
                "phrases_completed_by": completions,
                "privacy_labels": sorted({r["label"] for r in ev if r["event"] == "privacy"}),
                "privacy_events": sum(1 for r in ev if r["event"] == "privacy"),
                "keyterm_list": sorted({r.get("ktl", "benchmark-v1") for r in terms_ev}),
                "misses": misses,
                "multi_fragment_phrases": sum(1 for f in frags if f > 1) if frags else None,
                "max_fragment_gap_s": max(gaps) if gaps else None,
                **(
                    {"supplementary_not_for_benchmark_acceptance": supplementary_summary(supp_ev)}
                    if supp_ev
                    else {}
                ),
            }
        )
    return out


def conversation_report(
    paths: list[Path], run: str | None = None, only: list[str] | None = None
) -> list[dict]:
    """Per Lucy session (from stored events only, no content): research runs (seconds,
    searches, estimated cost, outcome), reuse, interruptions and TTS character counts as
    LiveKit reported them (these exclude interrupted segments; see Test 5 findings)."""
    rows = load_rows(paths, run, only)
    by: dict[str, list[dict]] = {}
    for r in rows:
        by.setdefault(r["session"], []).append(r)
    out = []
    for sid, ev in sorted(by.items(), key=lambda kv: min(r["t"] for r in kv[1])):
        if not any(
            r["event"]
            in ("llm", "research", "turn", "turn_msg", "research_started", "findings_retrieved")
            for r in ev
        ):
            continue
        research = [r for r in ev if r["event"] == "research"]
        tts = [r for r in ev if r["event"] == "tts"]
        out.append(
            {
                "session": sid,
                "start": time.strftime(
                    "%Y-%m-%d %H:%M:%S", time.localtime(min(r["t"] for r in ev))
                ),
                "end": time.strftime("%H:%M:%S", time.localtime(max(r["t"] for r in ev))),
                "llm_turns": sum(1 for r in ev if r["event"] == "llm"),
                "research_runs": [
                    {k: r.get(k) for k in ("outcome", "seconds", "searches", "cost_usd")}
                    for r in research
                ],
                "research_searches_total": sum(r.get("searches") or 0 for r in research),
                # research_reused: start_research returned existing sealed findings;
                # findings_retrieved: get_findings/preview/market tools read a sealed run
                # (deterministic retrieval). Neither counts answers given from the
                # conversation history alone, which leave no tool event.
                "research_reused": sum(1 for r in ev if r["event"] == "research_reused"),
                "findings_retrieved": sum(1 for r in ev if r["event"] == "findings_retrieved"),
                "research_started": [
                    r.get("outcome") for r in ev if r["event"] == "research_started"
                ],
                "interruptions_measured": sum(1 for r in ev if r["event"] == "interruption"),
                "interruptions_detected": sum(
                    r.get("num_interruptions") or 0
                    for r in ev
                    if r["event"] == "interruption_detect"
                ),
                "interruptions_detected_source": "LiveKit adaptive detector only (0 after "
                "a fallback to VAD; not a count of interruptions)",
                "lk_notices": sorted(
                    {r.get("label") for r in ev if r["event"] == "lk_notice"} - {None}
                ),
                "run": sorted({r.get("run") for r in ev if r.get("run")}),
                "tts_segments_reported": len(tts),
                "tts_chars_reported_by_livekit": sum(r.get("characters_count") or 0 for r in tts),
                "tts_chars_sent_counted": sum(
                    r.get("chars") or 0 for r in ev if r["event"] == "tts_sent"
                ),
            }
        )
    return out


OUTLIER_SERIES = (
    ("eou", "end_of_utterance_delay", "end-of-turn delay"),
    ("turn", "e2e_latency", "legacy first speech"),
    ("first_audio", "first_audio_s", "server first audio"),
    ("turn_msg", "e2e_latency", "supported message e2e"),
    ("llm", "ttft", "LLM time to first token"),
    ("interruption", "stop_s", "worker interruption stop"),
    ("browser_turn", "first_audio_s", "browser first audio"),
    ("browser_turn_long", "first_audio_s", "browser first audio (15 s or more)"),
    ("browser_interruption", "stop_s", "browser interruption stop"),
)
USER_TURN_SERIES = {
    "end-of-turn delay",
    "legacy first speech",
    "server first audio",
    "browser first audio",
    "browser first audio (15 s or more)",
}
CONTEXT_EVENTS = {
    "lookup",
    "research_started",
    "research",
    "research_progress_spoken",
    "ack_dispatched",
    "lk_notice",
    "mode",
    "interruption",
    "findings_retrieved",
    "research_reused",
    # Run 4 additions (content-free timing only)
    "lookup_started",
    "user_state",
    "stt_final",
    "ack_playout_started",
    "ack_done",
    "agent_state",
    "adjustment_revised",
    "findings_announced",
}


def outliers(rows: list[dict], top: int = 3, before_s: float = 60.0, after_s: float = 10.0):
    """The largest values of each latency series with their time, session and the
    surrounding events (names and fixed labels only, never content), plus groups of
    extremes that fall within 15 s of each other (probably the same conversational
    event). Evidence for investigation, not a diagnosis."""
    rows = sorted(rows, key=lambda r: r.get("t", 0))
    found = []
    for ev, key, name in OUTLIER_SERIES:
        vals = [
            (x, r) for r in rows if r.get("event") == ev and (x := _num(r.get(key))) is not None
        ]
        for x, r in sorted(vals, key=lambda v: v[0], reverse=True)[:top]:
            t = r.get("t", 0)
            near = [
                {
                    "dt_s": round(o["t"] - t, 1),
                    "event": o["event"],
                    **{k: o[k] for k in ("label", "outcome", "kind", "mode", "state") if k in o},
                    # an operation logged at its END: when it began
                    **(
                        {"seconds": o["seconds"], "began_dt_s": round(o["t"] - o["seconds"] - t, 1)}
                        if _num(o.get("seconds")) is not None
                        else {}
                    ),
                }
                for o in rows
                if o.get("event") in CONTEXT_EVENTS and t - before_s <= o.get("t", 0) <= t + after_s
            ]
            states = [
                o.get("state")
                for o in rows
                if o.get("event") == "agent_state" and t - 15 <= o.get("t", 0) <= t
            ]
            found.append(
                {
                    "series": name,
                    "value_s": round(x, 4),
                    "at": time.strftime("%H:%M:%S", time.localtime(t)),
                    # the instant the measurement counts from (event time minus value):
                    # outliers that share an origin describe the same user turn
                    "implied_origin_at": time.strftime("%H:%M:%S", time.localtime(t - x)),
                    "origin_t": round(t - x, 3),
                    "t": t,
                    "session": r.get("session"),
                    "label": r.get("label"),
                    "agent_states_prev_15s": states[-6:],
                    "nearby_events": near[-12:],
                }
            )
    found.sort(key=lambda f: f["t"])
    groups, cur = [], []
    for f in found:
        if cur and f["t"] - cur[-1]["t"] > 15:
            groups.append(cur)
            cur = []
        cur.append(f)
    if cur:
        groups.append(cur)
    return {
        "outliers": found,
        "co_occurring_groups": [
            {
                "at": g[0]["at"],
                "series": [(f["series"], f["value_s"]) for f in g],
                # only series measured from the end of the user's speech share an
                # origin (LLM TTFT counts from the model request, interruptions from
                # the barge-in)
                "user_turn_origins": [
                    f["implied_origin_at"] for f in g if f["series"] in USER_TURN_SERIES
                ],
                "origin_spread_s": (
                    round(max(o) - min(o), 1)
                    if (o := [f["origin_t"] for f in g if f["series"] in USER_TURN_SERIES])
                    else None
                ),
            }
            for g in groups
            if len({f["series"] for f in g}) > 1
        ],
        "note": "events within 15 s are grouped as possibly the same conversational event; "
        "nearby events show what else happened; neither proves a cause",
    }


def ack_report(rows: list[dict], window_s: float = 60.0) -> list[dict]:
    """What happened after each acknowledgement was dispatched (content-free).

    New runs carry the speech-handle lifecycle (ack_playout_started, ack_done). For older
    runs (Run 4) the evidence is indirect: the first agent 'speaking' transition after
    the dispatch and whether it came BEFORE the operation finished (lookup or research
    event logged at its end, or the research panel's completion). Server-side events
    show that the worker started playing audio, never that the owner heard it."""
    rows = sorted(rows, key=lambda r: r.get("t", 0))
    out = []
    for i, a in enumerate(rows):
        if a.get("event") != "ack_dispatched":
            continue
        t0, sid, kind = a["t"], a.get("session"), a.get("kind")
        later = [r for r in rows[i + 1 :] if r.get("session") == sid and r["t"] - t0 <= window_s]
        op_end = next(
            (r for r in later if r.get("event") == ("lookup" if kind == "lookup" else "research")),
            None,
        )
        speaking = next(
            (r for r in later if r.get("event") == "agent_state" and r.get("state") == "speaking"),
            None,
        )
        playout = next((r for r in later if r.get("event") == "ack_playout_started"), None)
        done = next((r for r in later if r.get("event") == "ack_done"), None)
        tts = [r for r in later if r.get("event") == "tts_sent"]
        rec = {
            "at": time.strftime("%H:%M:%S", time.localtime(t0)),
            "session": sid,
            "kind": kind,
            "operation_ended_after_s": round(op_end["t"] - t0, 2) if op_end else None,
        }
        if playout or done:
            rec["lifecycle"] = {
                "playout_started_after_s": round(playout["seconds"], 2) if playout else None,
                "outcome": done.get("outcome") if done else "not recorded",
            }
        else:
            sp = round(speaking["t"] - t0, 2) if speaking else None
            rec["indirect"] = {
                "first_speaking_after_s": sp,
                "speaking_before_operation_ended": (
                    None if sp is None or op_end is None else speaking["t"] < op_end["t"]
                ),
                "tts_segments_before_operation_ended": sum(
                    1 for r in tts if op_end is None or r["t"] <= op_end["t"]
                ),
            }
        rec["note"] = "server-side evidence only; not proof the owner heard it"
        out.append(rec)
    return out


LATENCY_BY_TURN = (
    ("first_audio", "first_audio_s", "server first audio"),
    ("turn", "e2e_latency", "legacy first speech"),
    ("turn_msg", "e2e_latency", "supported message e2e"),
    ("browser_turn", "first_audio_s", "browser first audio"),
)


def classify_turn(window: list[dict]) -> str:
    """What happened between the end of the user's speech and the measured reply, from
    stored event names only. Precedence: an acknowledgement turn, then a turn that
    carried a lookup result, research findings, extra model calls (tool steps), else
    ordinary conversation. Attribution is approximate: events are matched by time."""
    names = [r.get("event") for r in window]
    acks = [r.get("kind") for r in window if r.get("event") == "ack_dispatched"]
    if acks:
        return f"{acks[-1]}_acknowledgement"
    if "lookup" in names:
        return "lookup_result"
    if {"research", "findings_retrieved", "research_reused"} & set(names):
        return "research_findings"
    if "research_started" in names:
        return "research_start"
    if names.count("llm") >= 2:
        return "multi_step_tools"
    return "ordinary"


def latency_by_turn(rows: list[dict]) -> dict:
    """Latency per turn type, where the turn's origin (event time minus value) can be
    placed. Never subtracts one series' median from another."""
    rows = sorted(rows, key=lambda r: r.get("t", 0))
    out: dict = {}
    for ev, key, name in LATENCY_BY_TURN:
        groups: dict[str, list[float]] = {}
        for r in rows:
            if r.get("event") != ev or (v := _num(r.get(key))) is None:
                continue
            t = r["t"]
            win = [o for o in rows if t - v <= o.get("t", 0) <= t and o is not r]
            groups.setdefault(classify_turn(win), []).append(v)
        out[name] = {
            k: {
                "n": len(vs),
                "median": round(statistics.median(vs), 4),
                "max": round(max(vs), 4),
            }
            for k, vs in sorted(groups.items())
        }
    longs = [r for r in rows if r.get("event") == "browser_turn_long"]
    out["browser_turn_long"] = {
        "n": len(longs),
        "values_s": [round(r["first_audio_s"], 2) for r in longs],
        "note": "browser waits of 15 s or more; never pooled with browser first audio",
    }
    out["note"] = (
        "turn types are attributed from event times only (approximate); a median per type "
        "is a measurement for that type, not a component of another measure"
    )
    return out


TIMELINE_KEYS = ("state", "old_state", "label", "outcome", "kind", "mode", "seconds")


def timeline(rows: list[dict], start: str, end: str) -> list[dict]:
    """Every stored event between two local clock times (HH:MM:SS), with names, fixed
    labels, states and timing values only (never content). For reading what the worker
    was doing during a latency outlier; evidence, not a diagnosis."""

    def secs(hms: str) -> int:
        h, mi, s = (int(v) for v in hms.split(":"))
        return h * 3600 + mi * 60 + s

    lo, hi = secs(start), secs(end)
    out = []
    for r in sorted(rows, key=lambda r: r.get("t", 0)):
        lt = time.localtime(r.get("t", 0))
        if lo <= lt.tm_hour * 3600 + lt.tm_min * 60 + lt.tm_sec <= hi:
            rec = {"at": time.strftime("%H:%M:%S", lt), "event": r.get("event")}
            rec.update({k: r[k] for k in TIMELINE_KEYS if k in r})
            for k in (
                "end_of_utterance_delay",
                "transcription_delay",
                "ttft",
                "ttfb",
                "first_audio_s",
                "e2e_latency",
                "end_of_turn_delay",
                "stop_s",
            ):
                if _num(r.get(k)) is not None:
                    rec[k] = r[k]
            rec["session"] = r.get("session")
            out.append(rec)
    return out


def _pop_sessions(argv: list[str]) -> tuple[list[str], list[str] | None]:
    if "--session" in argv:
        i = argv.index("--session")
        val = argv[i + 1] if i + 1 < len(argv) else ""
        return argv[:i] + argv[i + 2 :], [x for x in val.split(",") if x]
    return argv, None


def _pop_run(argv: list[str]) -> tuple[list[str], str | None]:
    if "--run" in argv:
        i = argv.index("--run")
        return argv[:i] + argv[i + 2 :], argv[i + 1] if i + 1 < len(argv) else None
    return argv, None


def main(argv: list[str]) -> None:
    argv, run = _pop_run(list(argv))
    argv, sess = _pop_sessions(argv)
    if argv[:1] == ["outliers"]:
        files = [Path(a) for a in argv[1:]] or sorted(LOCAL.glob("metrics-*.jsonl"))
        print(json.dumps(outliers(load_rows(files, run, sess)), indent=2))
        return
    if argv[:1] == ["latency"]:
        files = [Path(a) for a in argv[1:]] or sorted(LOCAL.glob("metrics-*.jsonl"))
        print(json.dumps(latency_by_turn(load_rows(files, run, sess)), indent=2))
        return
    if argv[:1] == ["acks"]:
        files = [Path(a) for a in argv[1:]] or sorted(LOCAL.glob("metrics-*.jsonl"))
        print(json.dumps(ack_report(load_rows(files, run, sess)), indent=2))
        return
    if argv[:1] == ["timeline"] and len(argv) >= 3:
        files = [Path(a) for a in argv[3:]] or sorted(LOCAL.glob("metrics-*.jsonl"))
        rows = load_rows(files, run, sess)
        print(json.dumps(timeline(rows, argv[1], argv[2]), indent=2))
        return
    if argv[:1] == ["audio"] and len(argv) == 2:
        print(record_audio_condition(argv[1]))
        return
    if argv[:1] == ["conversation"]:
        files = [Path(a) for a in argv[1:]] or sorted(LOCAL.glob("metrics-*.jsonl"))
        print(json.dumps(conversation_report(files, run, sess), indent=2))
        return
    if argv[:1] == ["understanding"] and len(argv) >= 3:
        print(record_understanding(argv[1], argv[2], " ".join(argv[3:]) or "-"))
        return
    if argv[:1] == ["research"]:
        files = [Path(a) for a in argv[1:]] or sorted(LOCAL.glob("metrics-*.jsonl"))
        print(json.dumps(research_timeline(load_rows(files, run)), indent=2))
        return
    if argv[:1] == ["sessions"]:
        files = [Path(a) for a in argv[1:]] or sorted(LOCAL.glob("metrics-*.jsonl"))
        print(json.dumps(sessions(files, run, sess), indent=2))
        return
    if (run or sess) and not argv:  # a run may span files (days): read all, then filter
        files = sorted(LOCAL.glob("metrics-*.jsonl"))
        print(json.dumps(summarise(files, run, sess), indent=2))
        return
    p = Path(argv[0]) if argv else max(LOCAL.glob("metrics-*.jsonl"))
    print(json.dumps(summarise(p, run, sess), indent=2))


if __name__ == "__main__":
    import sys

    main(sys.argv[1:])
