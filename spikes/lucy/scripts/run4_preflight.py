"""Live-run preflight (offline, no paid calls, no credential values read or shown).

Prints the effective configuration for one natural Lucy conversation and FAILs on any
privacy, configuration or spending-control blocker. Run it in the same terminal, with
the same exported variables, as the worker:

    .venv/bin/python scripts/run4_preflight.py [--run run4|run5]

Exit code 0 only when every line is PASS or INFO.
"""

from __future__ import annotations

import importlib.util
import json
import os
import sys
from pathlib import Path

SPIKE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SPIKE))

# authorised values per live run: Run 4 (P9-CP91B-RUN4-APPROVE) and the proposed short
# verification (P9-CP91B-CLOSURE-PROPOSAL, not yet approved). Select with --run.
PROFILES = {
    "run4": {"research": 2, "lookups": 6, "lookup_usd": 0.60, "session_usd": 3.60},
    "run5": {"research": 1, "lookups": 3, "lookup_usd": 0.50, "session_usd": 1.80},
    # final owner acceptance check (proposed, not approved): personality + one lookup
    "run6": {"research": 0, "lookups": 1, "lookup_usd": 0.20, "session_usd": 1.30},
}
RUN_LABEL = "run4"
MAX_RESEARCH = 2
MAX_LOOKUPS = 6
LOOKUP_USD = 0.60
SESSION_MAX_USD = 3.60


def select(run: str) -> None:
    global RUN_LABEL, MAX_RESEARCH, MAX_LOOKUPS, LOOKUP_USD, SESSION_MAX_USD
    prof = PROFILES[run]
    RUN_LABEL = run
    MAX_RESEARCH, MAX_LOOKUPS = prof["research"], prof["lookups"]
    LOOKUP_USD, SESSION_MAX_USD = prof["lookup_usd"], prof["session_usd"]


# the active personality is whatever eval/ACTIVE.json records (re-recorded deliberately
# with `text_eval.py active` after any personality change)
ACTIVE_IDENTITY = json.loads((SPIKE / "eval" / "ACTIVE.json").read_text())["active_identity"]
ANELE = "072d954b-8379-4b6b-816a-bb0cd38725f8"  # Anele - Bright Presenter (Test 3)
# term-test settings that must not carry over into a conversation run
TERM_ONLY_VARS = ("LUCY_TERM_SET", "LUCY_KEYTERM_LIST", "LUCY_KEYTERM_EXPORT")


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name, SPIKE / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def checks() -> list[tuple[str, str, str]]:
    rows: list[tuple[str, str, str]] = []

    def add(ok: bool | None, name: str, detail: str) -> None:
        rows.append(("INFO" if ok is None else "PASS" if ok else "FAIL", name, detail))

    env = os.environ
    from lucy_spike import agent, budget, core, lookup, privacy_log, terms

    # ---- run identity and leftovers from the term test
    add(
        env.get("LUCY_RUN_LABEL") == RUN_LABEL,
        "run label",
        f"LUCY_RUN_LABEL={env.get('LUCY_RUN_LABEL')!r}",
    )
    left = [v for v in TERM_ONLY_VARS if env.get(v)]
    add(not left, "no term-test variables carried over", ", ".join(left) or "none set")

    # ---- models and speech
    add(
        (agent.CHAT_MODEL, agent.CHAT_REASONING, budget.LIMITS["max_output_tokens_chat"])
        == ("gpt-6.2-sol", "low", 600),
        "conversation model",
        f"{agent.CHAT_MODEL}, reasoning {agent.CHAT_REASONING}, "
        f"{budget.LIMITS['max_output_tokens_chat']} output tokens, Responses API, store=false",
    )
    add(agent.STT_MODEL == "nova-3", "speech recognition", f"{agent.STT_MODEL}, mip_opt_out=true")
    kt = agent.stt_keyterms(True)
    add(
        agent.KEYTERM_LIST == "football-v2" and len(kt) <= terms.KEYTERM_LIMIT,
        "keyterms",
        f"{agent.KEYTERM_LIST}: {len(kt)} terms incl. owner name if configured "
        f"(limit {terms.KEYTERM_LIMIT})",
    )
    voice = agent.selected_voice()
    add(
        agent.CARTESIA_MODEL == "sonic-3.6" and voice == ANELE,
        "speech synthesis",
        f"Cartesia {agent.CARTESIA_MODEL}, voice "
        f"{'Anele' if voice == ANELE else voice or 'NOT SET'}",
    )
    add(
        not env.get("LUCY_ENDPOINTING_MIN_S") and not env.get("LUCY_ENDPOINTING_MAX_S"),
        "endpointing unchanged",
        "LiveKit defaults (no override)",
    )

    # ---- personality (synthetic owner, the identity basis of eval/ACTIVE.json)
    saved = {k: env.get(k) for k in ("LUCY_OWNER_NAME", "LUCY_OWNER_SPOKEN_AS")}
    try:
        te = _load("text_eval")
        ident = te.Config("active", "Sam").identity()
    finally:
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
    rec = json.loads((SPIKE / "eval" / "ACTIVE.json").read_text())["active_identity"]
    add(
        ident == ACTIVE_IDENTITY == rec and env.get("LUCY_PERSONALITY", "lucy") == "lucy",
        "personality",
        f"active identity {ident} (recorded {ACTIVE_IDENTITY})",
    )
    from lucy_spike import profiles

    owner = profiles.load_owner()
    add(None, "owner profile", "configured locally" if owner.display_name else "no name configured")

    add(
        not agent.ACK_INTERRUPTIBLE,
        "acknowledgements not interruptible",
        "LUCY_ACK_INTERRUPTIBLE unset/0 (Run 4 review mitigation)",
    )

    # ---- interruption and end-of-turn stay local
    add(
        agent.INTERRUPTION_MODE == "vad",
        "interruption detection",
        f"{agent.INTERRUPTION_MODE} (local)",
    )
    add(
        not env.get("LIVEKIT_REMOTE_EOT_URL"),
        "end-of-turn model local",
        "LIVEKIT_REMOTE_EOT_URL unset",
    )
    pr = _load("privacy_report")
    ok, detail = pr.sessions_use_local_turn_handling()
    add(ok, "every session uses local turn handling", detail)
    codes = set(privacy_log.NOTICE_CODES.values())
    add(
        {"adaptive_detector_created", "cloud_turn_detector_in_use"} <= codes,
        "hosted-detector evidence recorded if it ever appears",
        "lk_notice codes adaptive_detector_created, cloud_turn_detector_in_use",
    )

    # ---- limits
    add(
        core.MAX_RESEARCH_PER_SESSION == MAX_RESEARCH,
        "full research limit",
        f"{core.MAX_RESEARCH_PER_SESSION} per session",
    )
    add(
        lookup.MAX_LOOKUPS_PER_SESSION == MAX_LOOKUPS
        and abs(lookup.LOOKUP_SESSION_USD - LOOKUP_USD) < 1e-9,
        "fact-check limits",
        f"{lookup.MAX_LOOKUPS_PER_SESSION} paid, ${lookup.LOOKUP_SESSION_USD:.2f} per session",
    )
    add(
        budget.LIMITS["research_timeout_s"] == 180
        and budget.LIMITS["web_searches_per_investigation"] == 12,
        "research settings unchanged",
        f"timeout {budget.LIMITS['research_timeout_s']:.0f} s, "
        f"{budget.LIMITS['web_searches_per_investigation']} searches",
    )

    # ---- spending: session stop = spend so far + $3.60, inside the $20 stop
    led = budget.Ledger()
    basis = led.basis_usd()
    head = led.headroom()
    add(
        (budget.SPIKE_CAP_USD, budget.STOP_CEILING_USD, budget.BILLING_BUFFER_USD)
        == (25.0, 20.0, 5.0)
        and budget.SAFETY_FACTOR == 1.25,
        "spike limits",
        "cap $25, stop ceiling $20, buffer $5, safety factor x1.25",
    )
    add(
        0 < head <= SESSION_MAX_USD + 0.005 and led.stop_at <= budget.STOP_CEILING_USD,
        "session spending stop",
        f"stop ${led.stop_at:.4f} = spent ${basis:.4f} + headroom ${head:.4f} "
        f"(authorised max ${SESSION_MAX_USD:.2f})",
    )
    add(
        budget.STOP_CEILING_USD - basis >= SESSION_MAX_USD,
        "overall headroom covers the session",
        f"${budget.STOP_CEILING_USD - basis:.2f} to the $20 stop; buffer untouched",
    )
    rem = led.cartesia_remaining()
    add(
        led.voice_allowed() and budget.LIMITS["cartesia_reserve"] == 2000,
        "Cartesia reserve",
        f"remaining ~{rem} credits, reserve {budget.LIMITS['cartesia_reserve']}",
    )
    return rows


def main() -> int:
    if "--run" in sys.argv:
        select(sys.argv[sys.argv.index("--run") + 1])
    rows = checks()
    for status, name, detail in rows:
        print(f"{status:<5} {name:<48} {detail}")
    blockers = [r for r in rows if r[0] == "FAIL"]
    print("\nPREFLIGHT " + ("FAILED: stop, do not start the session" if blockers else "PASSED"))
    return 1 if blockers else 0


if __name__ == "__main__":
    sys.exit(main())
