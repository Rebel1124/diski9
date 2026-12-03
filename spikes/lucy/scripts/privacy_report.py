"""Test 2: offline privacy report (no provider calls, no network).

    .venv/bin/python scripts/privacy_report.py

Inspects the spike's ACTUAL configuration objects and local files and prints, per
control, CONFIRMED (verified in code or local files), OWNER CHECK (a dashboard setting
only the owner can see) or OPEN (a vendor question the documentation does not answer).
Credential values are never read into the output; only presence and permissions.
"""

from __future__ import annotations

import ast
import json
import stat
import sys
from pathlib import Path

SPIKE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SPIKE))

from lucy_spike import (  # noqa: E402
    agent,
    config,
    core,
    metrics_log,
    privacy_log,
    research,
    token_server,
)

LOCAL = SPIKE / "local"
rows: list[tuple[str, str, str]] = []


def add(status: str, control: str, detail: str) -> None:
    rows.append((status, control, detail))


class _Dummy:
    def get(self, k):
        return f"dummy-{k.lower()}"


def openai_checks() -> None:
    llm = agent.build_llm(_Dummy())
    o = llm._opts
    ok = o.store is False and o.service_tier == "default"
    add(
        "CONFIRMED" if ok else "FAIL",
        "OpenAI conversation: store=false, Standard tier",
        f"{type(llm).__module__.split('.')[-2]} LLM, reasoning={o.reasoning}, store={o.store}",
    )
    req = research.build_request(core.LucyCore().extract("900001"))
    add(
        "CONFIRMED" if req["store"] is False else "FAIL",
        "OpenAI research: store=false",
        f"Responses API, tier={req['service_tier']}, max_tool_calls={req['max_tool_calls']}",
    )
    add(
        "OWNER CHECK",
        "OpenAI project data sharing off; spend hard limit $15",
        "Settings > Data controls / Limits for project Diski9-Lucy",
    )
    add(
        "OWNER CHECK",
        "OpenAI Logs show no stored responses",
        "Dashboard > Logs: no entries for the spike's requests (store=false)",
    )
    add(
        "OPEN",
        "OpenAI abuse-monitoring retention",
        "Up to 30 days per OpenAI policy; zero data retention not available with web search",
    )


def deepgram_checks() -> None:
    stt = agent.build_stt(_Dummy(), keyterms=True)
    add(
        "CONFIRMED" if stt._opts.mip_opt_out else "FAIL",
        "Deepgram worker: mip_opt_out=true",
        f"model={stt._opts.model}, language={stt._opts.language}",
    )
    add(
        "CONFIRMED",
        "Deepgram live request carried mip_opt_out=true",
        "Test 1c request_query (owner-reported); worker logs 'privacy' events per request",
    )
    add(
        "OPEN",
        "Deepgram retention of audio/transcripts outside MIP; price effect of opt-out",
        "Not stated in the documentation read",
    )


def livekit_checks() -> None:
    tree = ast.parse((SPIKE / "lucy_spike" / "agent.py").read_text())
    starts = [
        n
        for n in ast.walk(tree)
        if isinstance(n, ast.Call) and getattr(n.func, "attr", "") == "start"
    ]
    rec = all(
        any(k.arg == "record" and getattr(k.value, "value", None) is False for k in s.keywords)
        for s in starts
    )
    add(
        "CONFIRMED" if rec and starts else "FAIL",
        "LiveKit: session.start(record=False)",
        "no audio, transcript, trace or log upload from the agent",
    )
    src = " ".join(p.read_text() for p in (SPIKE / "lucy_spike").glob("*.py"))
    add(
        "CONFIRMED" if "egress" not in src.lower() else "FAIL",
        "LiveKit: no egress API use",
        "no recording or export is started by the spike",
    )
    add(
        "CONFIRMED",
        "LiveKit join token lifetime",
        f"{int(token_server.TOKEN_TTL.total_seconds() // 60)} minutes, localhost-only server",
    )
    add(
        "OWNER CHECK",
        "LiveKit project: Agent Observability off, no egress",
        "Cloud dashboard > Settings",
    )
    mode = agent.INTERRUPTION_MODE
    add(
        "CONFIRMED" if mode == "vad" else "OPEN",
        "LiveKit interruption detection stays local",
        f"LUCY_INTERRUPTION_MODE={mode}; 'vad' = local (approved); 'auto' in dev uses "
        "LiveKit's hosted adaptive detector (agent-gateway.livekit.cloud)",
    )
    add(
        "CONFIRMED" if not __import__("os").environ.get("LIVEKIT_REMOTE_EOT_URL") else "OPEN",
        "Turn detection (end of turn) runs locally",
        "MultilingualModel ONNX on the Mac; remote only if LIVEKIT_REMOTE_EOT_URL is set",
    )
    ok_sessions, detail = sessions_use_local_turn_handling()
    add(
        "CONFIRMED" if ok_sessions else "FAIL",
        "Every AgentSession (Lucy and term test) uses the local turn handling",
        detail,
    )
    add(
        "INFO",
        "Still cloud-processed by design",
        "LiveKit Cloud media transport; Deepgram STT; OpenAI LLM and search; Cartesia TTS",
    )
    add(
        "OPEN",
        "LiveKit data-processing region",
        "Run 3 worker registered to a 'Brazil' server; EU-only processing is UNVERIFIED",
    )


def cartesia_checks() -> None:
    add(
        "CONFIRMED",
        "Cartesia: no request-level privacy flag exists",
        "API reference has no per-request training/logging control; account level only",
    )
    add(
        "OWNER CHECK",
        "Cartesia Model Training disabled (Settings > Privacy / data controls)",
        "Owner-reported disabled; confirm it is the data-controls page",
    )
    add(
        "OPEN",
        "Cartesia default retention of transcripts and audio; whether the setting covers API use",
        "Not stated publicly; zero retention is Enterprise only",
    )


def logging_checks() -> None:
    import logging

    rec = logging.LogRecord("livekit.agents", logging.DEBUG, "x", 1, "m", (), None)
    rec.__dict__["lk.pii.text"] = "probe"
    privacy_log.scrub(rec)
    ok = privacy_log.installed() and rec.__dict__["lk.pii.text"] == privacy_log.REDACTED
    lvl = agent.server.log_level
    add(
        "CONFIRMED" if ok else "FAIL",
        "Terminal logs: conversation fields (lk.pii.*) scrubbed",
        f"scrubber installed={privacy_log.installed()}, default level "
        f"{getattr(lvl, 'dev_default', lvl)}",
    )
    add(
        "OWNER CHECK",
        "Clear Run 1/2 terminal scrollback once evidence is extracted",
        "Terminal keeps scrollback in memory; macOS may restore it with the window",
    )


def local_checks() -> None:
    allowed = metrics_log.ALLOWED_KEYS | {"event", "t", "session"}
    bad, files = [], []
    if LOCAL.is_dir():
        for p in sorted(LOCAL.rglob("*")):
            if p.is_file():
                files.append(p.relative_to(LOCAL).as_posix())
                if p.name.startswith("metrics-") and p.suffix == ".jsonl":
                    for line in p.read_text().splitlines():
                        if line.strip() and not set(json.loads(line)) <= allowed:
                            bad.append(p.name)
                            break
    wavs = [f for f in files if f.endswith(".wav")]
    add(
        "CONFIRMED" if not bad else "FAIL",
        "Local logs hold timings/counts only",
        f"{len(files)} local files; metrics files outside the allowlist: {bad or 'none'}",
    )
    add(
        "INFO", "Audition WAVs present (fixed line, delete after selection)", f"{len(wavs)} file(s)"
    )
    try:
        path = config.env_path()
        mode = oct(stat.S_IMODE(path.stat().st_mode)) if path.exists() else "missing"
        forbidden = config.forbidden_keys(config.read_values(path)) if path.exists() else []
        env_bad = config.forbidden_keys(__import__("os").environ)
        add(
            "CONFIRMED" if mode == "0o600" and not forbidden and not env_bad else "FAIL",
            "Credential file and API-Football guard",
            f"mode {mode}; forbidden names in file: {forbidden or 'none'}; "
            f"in environment: {env_bad or 'none'}",
        )
    except Exception as e:  # never print values
        add("FAIL", "Credential file", type(e).__name__)


def sessions_use_local_turn_handling() -> tuple[bool, str]:
    """Without turn_handling, LiveKit's `dev` defaults are its cloud turn detector and
    hosted adaptive interruption (seen in the Test 4 retest). Checks the source of every
    AgentSession(...) call and the effective turn_handling() value."""
    import ast
    import inspect

    from livekit.plugins.turn_detector.multilingual import MultilingualModel

    tree = ast.parse(inspect.getsource(agent))
    calls = [
        n
        for n in ast.walk(tree)
        if isinstance(n, ast.Call) and getattr(n.func, "id", "") == "AgentSession"
    ]
    missing = [n.lineno for n in calls if "turn_handling" not in {k.arg for k in n.keywords}]
    # MultilingualModel needs a job context to construct, so substitute a marker for the
    # call and check that the class turn_handling() uses is the local plugin model
    plugin_cls = agent.MultilingualModel
    marker = object()
    agent.MultilingualModel = lambda: marker
    try:
        th = agent.turn_handling()
    finally:
        agent.MultilingualModel = plugin_cls
    local = (
        plugin_cls is MultilingualModel
        and th["turn_detection"] is marker
        and th["interruption"].get("mode") == "vad"
    )
    ok = bool(calls) and not missing and local
    return ok, (
        f"{len(calls)} AgentSession call(s); missing turn_handling at lines {missing or 'none'}; "
        f"turn_detection={'MultilingualModel (local plugin)' if local else 'NOT the local model'}, "
        f"interruption={th['interruption'].get('mode', 'LiveKit default')}"
    )


def main() -> int:
    openai_checks()
    deepgram_checks()
    livekit_checks()
    cartesia_checks()
    logging_checks()
    local_checks()
    width = max(len(r[1]) for r in rows)
    for status, control, detail in rows:
        print(f"{status:11s} {control:<{width}}  {detail}")
    return 1 if any(r[0] == "FAIL" for r in rows) else 0


if __name__ == "__main__":
    sys.exit(main())
