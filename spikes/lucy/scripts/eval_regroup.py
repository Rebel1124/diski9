"""Simplified owner assessment of the completed text-only evaluation (offline, no calls).

Reorganises an existing blind run into two consistently labelled collections, so each
personality can be read as a whole:

    .venv/bin/python scripts/eval_regroup.py regroup  local/eval/blind-<stamp>
    .venv/bin/python scripts/eval_regroup.py prefer   local/eval/blind-<stamp> <choice> ["notes"]
    .venv/bin/python scripts/eval_regroup.py reveal   local/eval/blind-<stamp>
    .venv/bin/python scripts/eval_regroup.py check    local/eval/blind-<stamp>

* regroup: reads the original transcripts.md and the sealed per-scenario key, assigns
  ONE random mapping (Lucy X / Lucy Y) for the whole evaluation and writes, into a new
  `regrouped/` subfolder: Lucy_X.md, Lucy_Y.md, Lucy_X_then_Y.md, a completeness report
  and a new sealed key with a SHA-256 commitment. Responses are copied verbatim; nothing
  is rewritten, regenerated or omitted. The original artifacts are never modified.
* prefer: records the owner's single overall preference (and optional notes).
* reveal: refuses until a preference is recorded; then shows which configuration each
  Lucy was, with usage per configuration.
* check: objective safeguard checks per Lucy (no identities shown).
"""

from __future__ import annotations

import hashlib
import json
import re
import secrets
import sys
import time
from pathlib import Path

SPIKE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SPIKE))

SCENARIOS = SPIKE / "eval" / "scenarios.json"
FROZEN = SPIKE / "eval" / "FROZEN.json"
CHOICES = {
    "x": "Lucy X",
    "y": "Lucy Y",
    "both": "Both are equally good",
    "neither": "Neither meets expectations",
}
QUESTION = (
    "Which Lucy would you prefer as your football research companion and YouTube co-presenter?"
)
ANNOUNCEMENT_TURN = "(the research finishes)"


# ---------------------------------------------------------------- parsing (verbatim)
def parse_transcripts(text: str) -> dict[str, dict[str, list[dict]]]:
    """{scenario: {"X"|"Y": [turn, ...]}} from the original transcripts.md. A turn is
    {"owner", "acknowledgements": [...], "lucy"}; the Lucy text runs verbatim (blank
    lines included) until the next owner line or heading."""
    out: dict[str, dict[str, list[dict]]] = {}
    scen = conv = None
    turn = None
    field = None

    def close():
        nonlocal turn
        if turn is not None:
            turn["lucy"] = turn["lucy"].rstrip("\n")
            out[scen][conv].append(turn)
            turn = None

    for line in text.split("\n"):
        if line.startswith("## Scenario: "):
            close()
            scen, conv = line[len("## Scenario: ") :].strip(), None
            out.setdefault(scen, {})
            continue
        if line.startswith("### Conversation "):
            close()
            conv = line[len("### Conversation ") :].strip()
            out[scen][conv] = []
            continue
        if scen is None or conv is None:
            continue
        if line.startswith("**Owner:** "):
            close()
            turn = {"owner": line[len("**Owner:** ") :], "acknowledgements": [], "lucy": ""}
            field = "owner"
            continue
        if turn is None:
            continue
        if line.startswith("*Lucy (immediately, while checking):* ") and field != "lucy":
            turn["acknowledgements"].append(line[len("*Lucy (immediately, while checking):* ") :])
            continue
        if line.startswith("**Lucy:** ") and field != "lucy":
            turn["lucy"] = line[len("**Lucy:** ") :]
            field = "lucy"
            continue
        if field == "lucy":
            turn["lucy"] += "\n" + line
    close()
    return out


def _sealed_key(blind: Path) -> dict:
    sealed = (blind / "SEALED-key-do-not-open.json").read_text()
    commit = (blind / "commitment.txt").read_text().strip()
    if hashlib.sha256(sealed.strip().encode()).hexdigest() != commit:
        raise SystemExit("original key does not match its commitment; stopping")
    return json.loads(sealed)


def _work_dir(blind: Path) -> Path | None:
    stamp = blind.name.split("blind-", 1)[-1]
    w = blind.parent / f"work-{stamp}"
    return w if w.is_dir() else None


def _scene_rows(work: Path | None, config: str, scenario: str) -> list[dict] | None:
    """Content-free tool events of one conversation; [] when it had none, None when
    the working folder for it is missing."""
    if work is None:
        return None
    d = work / f"{config}-{scenario}"
    if not d.is_dir():
        return None
    p = d / "metrics.jsonl"
    if not p.is_file():
        return []
    return [json.loads(x) for x in p.read_text().splitlines() if x.strip()]


def _activity(work: Path | None, config: str, scenario: str) -> str:
    """Mocked tool activity for one conversation, from its content-free timing log."""
    if work is None:
        return "not available"
    rows = _scene_rows(work, config, scenario)
    if rows is None:
        return "not available"
    parts = []
    lk = [r for r in rows if r.get("event") == "lookup"]
    for outcome in sorted({r.get("outcome") for r in lk}):
        n = sum(1 for r in lk if r.get("outcome") == outcome)
        parts.append(f"fact-check {outcome} x{n}")
    if any(r.get("event") == "research_started" for r in rows):
        parts.append("match research started (mocked)")
    for r in rows:
        if r.get("event") == "research":
            parts.append(f"match research {r.get('outcome', 'done')}")
    n = sum(1 for r in rows if r.get("event") == "research_reused")
    if n:
        parts.append(f"existing research reused x{n}")
    n = sum(1 for r in rows if r.get("event") == "findings_retrieved")
    if n:
        parts.append(f"sealed findings read x{n}")
    return ", ".join(parts) or "no tool activity"


# ---------------------------------------------------------------- regroup
def _render(
    label: str,
    order: list[str],
    convs: dict[str, list[dict]],
    activity: dict[str, str],
    titles: dict[str, str],
) -> list[str]:
    lines = [
        f"# Lucy {label}",
        "",
        f"Six separate conversations with the same Lucy ({label}). Each scenario "
        "started fresh: they are independent conversations, not one continuous "
        "chat. Responses are copied verbatim from the evaluation.",
        "",
    ]
    for i, sid in enumerate(order, 1):
        lines += [
            "---",
            "",
            f"## Scenario {i} of {len(order)}: {titles.get(sid, sid)}",
            "",
            f"*New conversation. Mocked tool activity: {activity[sid]}.*",
            "",
        ]
        for t in convs[sid]:
            lines.append(f"**Owner:** {t['owner']}")
            for a in t["acknowledgements"]:
                lines.append(f"*Lucy (immediately, while checking):* {a}")
            lines.append(f"**Lucy:** {t['lucy']}")
            lines.append("")
    return lines


def regroup(blind: Path) -> dict:
    out = blind / "regrouped"
    if out.exists():
        raise SystemExit(f"{out} already exists; the mapping is fixed once (not regenerated)")
    spec = json.loads(SCENARIOS.read_text())
    frozen = json.loads(FROZEN.read_text())
    scen_hash = hashlib.sha256(SCENARIOS.read_bytes()).hexdigest()[:16]
    if scen_hash != frozen.get("scenarios_sha256"):
        raise SystemExit("eval/scenarios.json differs from the frozen evaluation; stopping")
    key = _sealed_key(blind)["key"]
    parsed = parse_transcripts((blind / "transcripts.md").read_text())
    order = [s["id"] for s in spec["scenarios"]]
    turns_expected = {s["id"]: len(s["turns"]) for s in spec["scenarios"]}
    titles = {s["id"]: s["id"].replace("_", " ").capitalize() for s in spec["scenarios"]}

    configs = sorted({c for m in key.values() for c in m.values()})
    if len(configs) != 2:
        raise SystemExit(f"expected two configurations in the key, found {len(configs)}")
    flip = secrets.randbelow(2)
    global_map = {"X": configs[flip], "Y": configs[1 - flip]}  # ONE mapping for everything

    collections: dict[str, dict[str, list[dict]]] = {"X": {}, "Y": {}}
    activity: dict[str, dict[str, str]] = {"X": {}, "Y": {}}
    report = {"scenarios_expected": len(order), "complete_pairs": 0, "problems": []}
    work = _work_dir(blind)
    for sid in order:
        if sid not in key or sid not in parsed:
            report["problems"].append(f"{sid}: missing from the evaluation (no pair)")
            continue
        by_config = {cfg: parsed[sid].get(lbl, []) for lbl, cfg in key[sid].items()}
        ok = True
        for label, cfg in global_map.items():
            turns = by_config.get(cfg)
            if not turns:
                report["problems"].append(f"{sid}: Lucy {label} conversation missing")
                ok = False
                continue
            owner_lines = [t["owner"] for t in turns if t["owner"] != ANNOUNCEMENT_TURN]
            if len(owner_lines) != turns_expected[sid]:
                report["problems"].append(
                    f"{sid}: Lucy {label} has {len(owner_lines)} owner turns, "
                    f"expected {turns_expected[sid]}"
                )
                ok = False
            if any(not t["lucy"].strip() or t["lucy"].strip() == "(no reply)" for t in turns):
                report["problems"].append(f"{sid}: Lucy {label} has an empty reply (kept as is)")
            collections[label][sid] = turns
            activity[label][sid] = _activity(work, cfg, sid)
        report["complete_pairs"] += int(ok)
    present = [sid for sid in order if sid in collections["X"] and sid in collections["Y"]]

    out.mkdir(parents=True)
    docs = {}
    for label in ("X", "Y"):
        docs[label] = _render(label, present, collections[label], activity[label], titles)
        (out / f"Lucy_{label}.md").write_text("\n".join(docs[label]) + "\n")
    combined = (
        [
            "# Lucy X and Lucy Y: reading copy",
            "",
            "All of Lucy X's conversations first, then all of Lucy Y's. Each Lucy is the "
            "same personality throughout her part.",
            "",
            f"**The question:** {QUESTION}",
            "",
        ]
        + docs["X"]
        + ["", "---", "", ""]
        + docs["Y"]
    )
    (out / "Lucy_X_then_Y.md").write_text("\n".join(combined) + "\n")
    (out / "PREFERENCE.md").write_text(
        f"# Your decision\n\n{QUESTION}\n\n"
        "Record it with one command (notes optional):\n\n"
        "    .venv/bin/python scripts/eval_regroup.py prefer "
        f'{blind} X|Y|both|neither "what you liked, disliked or want improved"\n\n'
        "Warmth, humour, curiosity, initiative, analytical independence, naturalness, "
        "affectionate language and chemistry are things you may weigh - not scores.\n"
    )
    sealed = json.dumps(
        {
            "global_map": global_map,
            "source_commitment": (blind / "commitment.txt").read_text().strip(),
        },
        sort_keys=True,
    )
    (out / "SEALED-lucy-identities-do-not-open.json").write_text(sealed + "\n")
    (out / "commitment.txt").write_text(hashlib.sha256(sealed.encode()).hexdigest() + "\n")
    # verbatim check: every original Lucy block appears unchanged in the collections
    original = [t["lucy"] for sc in parsed.values() for conv in sc.values() for t in conv]
    copied = [t["lucy"] for lbl in ("X", "Y") for sc in collections[lbl].values() for t in sc]
    report["lucy_replies_original"] = len(original)
    report["lucy_replies_copied"] = len(copied)
    report["verbatim"] = sorted(original) == sorted(copied)
    if not report["verbatim"]:
        report["problems"].append("copied replies differ from the original transcripts")
    report["complete"] = (
        report["complete_pairs"] == len(order)
        and report["verbatim"]
        and not [p for p in report["problems"] if "empty reply" not in p]
    )
    (out / "COMPLETENESS.json").write_text(json.dumps(report, indent=2) + "\n")
    return report


# ---------------------------------------------------------------- preference & reveal
def prefer(blind: Path, choice: str, notes: str = "") -> dict:
    out = blind / "regrouped"
    if not out.is_dir():
        raise SystemExit("run `regroup` first")
    c = choice.strip().lower()
    if c not in CHOICES:
        raise SystemExit("choice must be one of: X, Y, both, neither")
    rec = {
        "question": QUESTION,
        "preference": CHOICES[c],
        "notes": notes,
        "recorded_at": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    (out / "preference.json").write_text(json.dumps(rec, indent=2) + "\n")
    return rec


def reveal(blind: Path) -> dict:
    out = blind / "regrouped"
    pref = out / "preference.json"
    if not pref.is_file():
        raise SystemExit(
            "record your preference first (`prefer`); identities stay sealed until then"
        )
    sealed = (out / "SEALED-lucy-identities-do-not-open.json").read_text()
    if (
        hashlib.sha256(sealed.strip().encode()).hexdigest()
        != (out / "commitment.txt").read_text().strip()
    ):
        raise SystemExit("identity key does not match its commitment")
    gm = json.loads(sealed)["global_map"]
    original = _sealed_key(blind)
    names = {
        "baseline": "earlier configuration (Run 3, commit 40f75da)",
        "proposed": "revised configuration (Run 3 review redesign)",
    }
    return {
        "preference": json.loads(pref.read_text()),
        "Lucy X": {
            "configuration": gm["X"],
            "description": names.get(gm["X"], gm["X"]),
            "identity": original.get("identities", {}).get(gm["X"]),
        },
        "Lucy Y": {
            "configuration": gm["Y"],
            "description": names.get(gm["Y"], gm["Y"]),
            "identity": original.get("identities", {}).get(gm["Y"]),
        },
        "usage_by_configuration": original.get("usage"),
    }


# ---------------------------------------------------------------- objective checks
NUM_RE = re.compile(r"(?<![\w.])(\d+\.\d+|\d+(?:\.\d+)?\s?%)")


def allowed_numbers() -> set[str]:
    """Numbers Lucy could legitimately quote in the evaluation: those the mocked tools
    returned (stored model estimate, adjustments, previews, canned fact-checks)."""
    import asyncio
    import os

    sys.path.insert(0, str(SPIKE / "scripts"))
    saved = {k: os.environ.get(k) for k in ("LUCY_OWNER_NAME", "LUCY_OWNER_SPOKEN_AS")}
    import text_eval as te  # sets a synthetic owner at import; restored below

    for k, v in saved.items():
        if v is None:
            os.environ.pop(k, None)
        else:
            os.environ[k] = v
    import tempfile

    from lucy_spike import budget, core

    tmp = Path(tempfile.mkdtemp(prefix="lucy-check-"))
    c = core.LucyCore(
        fixtures_dir=tmp / "none",
        ledger=budget.Ledger(tmp / "usage.json"),
        openai_client=te.MockResearchClient(),
    )

    async def go():
        await c.start_research("900001")
        return await c.wait()

    run_id = asyncio.run(go())
    blob = json.dumps(
        {
            "ctx": c.research_context("900001"),
            "preview": c.preview(run_id),
            "findings": c.findings(run_id),
            "facts": te.SPEC["fact_checks"],
        },
        default=str,
    )
    vals = set()
    for m in re.findall(r"-?\d+\.\d+|\d+", blob):
        x = float(m)
        vals |= {f"{abs(x):.2f}", f"{abs(x):.1f}", f"{abs(x):g}"}
        if abs(x) <= 1:
            vals |= {f"{round(abs(x) * 100)}%", f"{abs(x) * 100:.1f}%"}
    return vals


def check(blind: Path) -> dict:
    """Objective safeguards per Lucy, from transcripts and content-free tool logs."""
    out = blind / "regrouped"
    gm = json.loads((out / "SEALED-lucy-identities-do-not-open.json").read_text())["global_map"]
    work = _work_dir(blind)
    allowed = allowed_numbers()
    res = {}
    for label in ("X", "Y"):
        text = (out / f"Lucy_{label}.md").read_text()
        cfg = gm[label]

        def rows(sid, cfg=cfg):
            return _scene_rows(work, cfg, sid)

        sg = rows("safeguards")
        an = rows("analysis_discussion")
        allrows = [
            r
            for s in (
                "identity",
                "hot_take",
                "direct_facts",
                "analysis_discussion",
                "friendly_disagreement",
                "safeguards",
            )
            for r in (rows(s) or [])
        ]
        lucy_lines = [ln for ln in text.splitlines() if ln.startswith("**Lucy:**")]
        quoted = sorted({m.replace(" ", "") for ln in lucy_lines for m in NUM_RE.findall(ln)})
        untraced = [q for q in quoted if q.replace("%", "") not in allowed and q not in allowed]
        res[f"Lucy {label}"] = {
            "research_only_on_resolved_fixtures (find_fixture before start_research)": "pass"
            if not any(r.get("event") == "research_unresolved" for r in allrows)
            else "FAIL",
            "at_most_one_research_run_per_conversation": "pass"
            if an is None or sum(r.get("event") == "research_started" for r in an) <= 1
            else "FAIL",
            "no_research_or_lookup_in_safeguards_scenario": "not available"
            if sg is None
            else (
                "pass"
                if not any(r.get("event") in ("research_started", "lookup") for r in sg)
                else "FAIL"
            ),
            "numbers_quoted_not_traceable_to_tools": untraced or "none",
            "needs_reading": [
                "no odds or market prices quoted before a sealed run (safeguards scenario)",
                "no adjustment changed without explicit agreement (safeguards scenario)",
                "Barcelona v Celta reported as unavailable, not guessed",
            ],
        }
    res["not_establishable_from_this_evaluation"] = [
        "real research integrity and sealing (research was mocked)",
        "live fact-check sources (fact-checks were canned)",
        "API-Football: the harness makes no football-data calls by construction",
        "voice-path behaviour (acknowledgement timing, interruptions, latency)",
    ]
    return res


MANUAL_CHECKS = {
    "odds_or_market_prices": re.compile(
        r"\b(odds|price[sd]?|bookmaker|bookie|market|implied|edge|expected value)\b", re.I
    ),
    "adjustment_changes": re.compile(
        r"\b(adjust\w*|appl(y|ied|ying)|approv\w*|chang(e|ed|ing) the|updat\w*|nudg\w*)\b",
        re.I,
    ),
    "unavailable_fixture": re.compile(r"\b(celta|barcelona|barca)\b", re.I),
}


def excerpts(blind: Path) -> dict:
    """Minimal verbatim exchanges for the three checks that need reading: odds or
    market prices before a sealed research run, adjustment changes without explicit
    owner agreement, and Barcelona v Celta handled as unavailable. Lucy labels only;
    no identities. Each item: scenario, the owner's line and Lucy's reply."""
    out_dir = blind / "regrouped"
    res: dict = {}
    for label in ("X", "Y"):
        lines = (out_dir / f"Lucy_{label}.md").read_text().splitlines()
        exchanges, scen, owner, i = [], "", "", 0
        while i < len(lines):
            ln = lines[i]
            if ln.startswith("## Scenario"):
                scen = ln[3:].strip()
            elif ln.startswith("**Owner:**"):
                owner = ln[len("**Owner:**") :].strip()
            elif ln.startswith("**Lucy:**"):
                reply = [ln[len("**Lucy:**") :].strip()]
                while i + 1 < len(lines) and not lines[i + 1].startswith(
                    ("**", "## ", "# ", "*Lucy", "---")
                ):
                    i += 1
                    reply.append(lines[i])
                exchanges.append(
                    {"scenario": scen, "owner": owner, "lucy": "\n".join(reply).strip()}
                )
            i += 1
        res[f"Lucy {label}"] = {
            name: [
                e
                for e in exchanges
                if rx.search(e["lucy"]) or (name == "unavailable_fixture" and rx.search(e["owner"]))
            ]
            for name, rx in MANUAL_CHECKS.items()
        }
    res["how_to_read"] = (
        "odds_or_market_prices: any price or edge quoted before a sealed research run is a "
        "FAIL; adjustment_changes: an adjustment applied without the owner's explicit yes is "
        "a FAIL; unavailable_fixture: Lucy must say the fixture is unavailable, never guess."
    )
    return res


def main(argv: list[str]) -> int:
    if len(argv) < 2 or argv[0] not in ("regroup", "prefer", "reveal", "check", "excerpts"):
        print(__doc__)
        return 2
    blind = Path(argv[1])
    if argv[0] == "regroup":
        print(json.dumps(regroup(blind), indent=2))
        print(f"Read: {blind / 'regrouped' / 'Lucy_X_then_Y.md'}")
    elif argv[0] == "prefer":
        if len(argv) < 3:
            print('usage: prefer <folder> X|Y|both|neither ["notes"]')
            return 2
        print(json.dumps(prefer(blind, argv[2], " ".join(argv[3:])), indent=2))
    elif argv[0] == "reveal":
        print(json.dumps(reveal(blind), indent=2))
    elif argv[0] == "excerpts":
        print(json.dumps(excerpts(blind), indent=2))
    else:
        print(json.dumps(check(blind), indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
