"""Test 3: Lucy voice audition (Cartesia stock voices; no cloning).

Workflow (only `list` and `generate` call the provider, and both need --live):

    python scripts/voice_audition.py text                 # audition script + checklist
    python scripts/voice_audition.py list --live          # stock voices, metadata only
    python scripts/voice_audition.py estimate --voice ID [--voice ID ...]   # offline
    python scripts/voice_audition.py generate --live --voice ID [--voice ID ...]
    python scripts/voice_audition.py play --blind         # macOS afplay, letters A-F
    python scripts/voice_audition.py reveal               # letters -> voices + scores
    python scripts/voice_audition.py select ID --name "..." [--notes "..."]
    python scripts/voice_audition.py cleanup              # delete audition audio

Every sample reads the same AUDITION_TEXT with model sonic-3.6, the worker's Cartesia API
version, default speed and no emotion controls, so voices are compared like for like.
Audio is written only to spikes/lucy/local/audition/ (git-ignored) and contains only this
fixed text, never the owner's voice. Credits are charged to the shared ledger and checked
against the owner-recorded Cartesia balance minus the 2,000-credit reserve before any
request.
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import csv
import json
import os
import random
import shutil
import subprocess
import sys
import time
import wave
from pathlib import Path

SPIKE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SPIKE))

from lucy_spike import budget, config  # noqa: E402

BASE = "https://api.cartesia.ai"
API_VERSION = os.environ.get("LUCY_CARTESIA_API_VERSION", "") or "2025-04-16"  # = worker
MODEL = "sonic-3.6"
MAX_VOICES = 6
OUT = SPIKE / "local" / "audition"
SELECTION = SPIKE / "local" / "voice_selection.json"

# One identical text for every voice: conversational opener, club and player names (English
# and South African), Diski 9 terms, a probability, expected goals, mild disagreement and a
# light tease. One credit per character.
AUDITION_TEXT = (
    "Right, let's talk Chelsea against Liverpool. Mohamed Salah has been sharp, but "
    "Enzo Fernández is a doubt, so I've nudged Chelsea's expected goals down to one point "
    "three. That still leaves them about a forty-three percent chance. Closer to home, "
    "Mamelodi Sundowns host Kaizer Chiefs, and Teboho Mokoena could decide it. Honestly? "
    "I think the market is a touch generous to Liverpool. You can disagree, of course. "
    "You'd be wrong, but I'll hear you out. Shall we open the Match Lab?"
)
PRONUNCIATION_CHECKS = (
    "Mohamed Salah",
    "Enzo Fernández",
    "Mamelodi Sundowns",
    "Kaizer Chiefs",
    "Teboho Mokoena",
    "expected goals / one point three",
    "forty-three percent",
    "Match Lab",
)
CRITERIA = (  # scored 1-5; weights sum to 100
    ("naturalness", 20, "Sounds like a real person talking, not reading"),
    ("warmth", 15, "Friendly, engaging, pleasant over a long session"),
    ("confidence", 15, "Intelligent and assured without sounding arrogant"),
    ("pronunciation", 15, "Names and football terms right (see checklist)"),
    ("clarity", 10, "Easy to follow at normal speed, clean diction"),
    ("conversational", 10, "Conversational, not newsreader or advert"),
    ("character_fit", 10, "Carries the playful tease and the disagreement"),
    ("youtube", 5, "Would work as the presenter voice on YouTube"),
)
# Shortlisting hints for `list` (descriptions are Cartesia's own text).
PREFER = (
    "warm",
    "friendly",
    "conversational",
    "natural",
    "confident",
    "engaging",
    "approachable",
    "casual",
    "smooth",
    "clear",
)
AVOID = (
    "news",
    "announcer",
    "narrat",
    "commercial",
    "child",
    "kid",
    "elderly",
    "old ",
    "whisper",
    "asmr",
    "robot",
    "meditat",
    "sleep",
    "storytell",
    "angry",
    "villain",
)
ACCENTS = (
    "british",
    "english",
    "london",
    "scottish",
    "irish",
    "south african",
    "australian",
    "american",
    "neutral",
    "canadian",
)
KNOWN_CANDIDATES = {  # IDs from official sources; character only as stated there
    "f786b574-daa5-4673-aa0c-cbe3e8534c02": "Katie (LiveKit Cartesia plugin default voice)",
    "db6b0ed5-d5d3-463d-ae85-518a07d3c2b4": "Skylar (Cartesia docs example; general American)",
}


def headers(creds) -> dict:
    return {"X-API-Key": creds.get("CARTESIA_API_KEY"), "Cartesia-Version": API_VERSION}


def credits_needed(n_voices: int) -> int:
    return n_voices * len(AUDITION_TEXT)


def check_credits(ledger: budget.Ledger, n_voices: int) -> dict:
    """Pre-flight: refuse unless every sample fits above the reserve."""
    need = credits_needed(n_voices)
    ledger.refresh()
    rem = ledger.cartesia_remaining()
    ok = rem is not None and rem - need >= budget.LIMITS["cartesia_reserve"]
    return {
        "voices": n_voices,
        "chars_per_voice": len(AUDITION_TEXT),
        "credits_needed": need,
        "remaining_estimate": rem,
        "remaining_after": None if rem is None else rem - need,
        "reserve": budget.LIMITS["cartesia_reserve"],
        "ok": ok,
    }


def score_voice(desc: str, name: str) -> tuple[int, str]:
    t = f"{name} {desc}".lower()
    if any(a in t for a in AVOID):
        return -1, ""
    accent = next((a for a in ACCENTS if a in t), "")
    return sum(p in t for p in PREFER), accent


def shortlist(voices: list[dict]) -> list[dict]:
    rows = []
    for v in voices:
        if not str(v.get("language", "en")).startswith("en"):
            continue
        score, accent = score_voice(v.get("description") or "", v.get("name") or "")
        if score < 0:
            continue
        rows.append(
            {
                "id": v.get("id"),
                "name": v.get("name"),
                "accent": accent or "-",
                "score": score,
                "description": (v.get("description") or "")[:110],
            }
        )
    rows.sort(key=lambda r: (-r["score"], r["accent"] == "-", r["name"] or ""))
    return rows


async def list_voices(creds) -> None:
    import aiohttp

    voices, cursor = [], None
    async with aiohttp.ClientSession() as s:
        for _ in range(5):  # at most 500 voices
            params = {"limit": "100", "gender": "feminine"}
            if cursor:
                params["starting_after"] = cursor
            async with s.get(f"{BASE}/voices", headers=headers(creds), params=params) as r:
                if r.status >= 400:
                    sys.exit(f"HTTP {r.status}: {(await r.text())[:200]}")
                data = await r.json()
            page = data.get("data", data) if isinstance(data, dict) else data
            voices += page
            if not (isinstance(data, dict) and data.get("has_more") and page):
                break
            cursor = page[-1].get("id")
    rows = shortlist(voices)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "voices.json").write_text(json.dumps(rows, indent=2))  # metadata only
    print(f"{len(voices)} feminine voices listed; {len(rows)} English after exclusions.\n")
    print(f"{'score':>5}  {'accent':13s} {'name':22s} {'id':36s}  description")
    for r in rows[:40]:
        print(
            f"{r['score']:>5}  {r['accent']:13s} {r['name'] or '':22.22s} {r['id']}  "
            f"{r['description']}"
        )
    for vid, label in KNOWN_CANDIDATES.items():
        print(f"\nknown: {label}: {vid}")
    print(f"\nFull list saved to {OUT / 'voices.json'}. Pick up to {MAX_VOICES}.")


async def generate(creds, voice_ids: list[str]) -> None:
    import aiohttp

    if not 1 <= len(voice_ids) <= MAX_VOICES:
        sys.exit(f"choose 1-{MAX_VOICES} voices")
    ledger = budget.Ledger()
    pre = check_credits(ledger, len(voice_ids))
    print(json.dumps(pre, indent=2))
    if not pre["ok"]:
        sys.exit(
            "refused: not enough recorded Cartesia credits above the reserve "
            "(record the dashboard balance with lucy_spike.budget first)"
        )
    OUT.mkdir(parents=True, exist_ok=True)
    names = {}
    if (OUT / "voices.json").is_file():
        names = {r["id"]: r["name"] for r in json.loads((OUT / "voices.json").read_text())}
    manifest = []
    async with aiohttp.ClientSession() as s:
        for vid in voice_ids:
            ledger.require_voice(len(AUDITION_TEXT))
            res = ledger.reserve({"cartesia_char": len(AUDITION_TEXT)}, "audition")
            body = {
                "model_id": MODEL,
                "transcript": AUDITION_TEXT,
                "language": "en",
                "voice": {"mode": "id", "id": vid},
                "output_format": {
                    "container": "raw",
                    "encoding": "pcm_s16le",
                    "sample_rate": 24000,
                },
            }
            t0 = time.monotonic()
            async with s.post(f"{BASE}/tts/bytes", headers=headers(creds), json=body) as r:
                status = r.status
                pcm = await r.read() if status < 400 else b""
                err = None if status < 400 else (await r.text())[:200]
            # charged whether or not it succeeded (conservative)
            ledger.settle(res, {"cartesia_char": len(AUDITION_TEXT)})
            if err:
                print(f"{vid}: HTTP {status} {err}")
                continue
            path = OUT / f"{vid}.wav"
            with wave.open(str(path), "wb") as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(24000)
                w.writeframes(pcm)
            manifest.append(
                {
                    "id": vid,
                    "name": names.get(vid) or KNOWN_CANDIDATES.get(vid, ""),
                    "file": path.name,
                    "seconds_audio": round(len(pcm) / 48000, 1),
                    "seconds_request": round(time.monotonic() - t0, 2),
                }
            )
            print(f"wrote {path.name} ({manifest[-1]['seconds_audio']} s)")
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=2))
    write_scoresheet([m["id"] for m in manifest])
    print(json.dumps(ledger.summary(), indent=2))


def write_scoresheet(labels: list[str]) -> Path:
    path = OUT / "scores.csv"
    with path.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["label", *[c for c, _, _ in CRITERIA], "pronunciation_misses", "notes"])
        for lab in labels:
            w.writerow([lab, *[""] * len(CRITERIA), "", ""])
    return path


def weighted(scores: dict) -> float:
    """Weighted score out of 100 from 1-5 ratings (1 -> 0, 5 -> full weight)."""
    total = 0.0
    for c, w, _ in CRITERIA:
        v = float(scores[c])
        if not 1 <= v <= 5:
            raise ValueError(f"{c} must be 1-5")
        total += w * (v - 1) / 4
    return round(total, 1)


def blind_order(manifest: list[dict], seed: int | None = None) -> dict:
    rng = random.Random(seed)
    items = manifest[:]
    rng.shuffle(items)
    return {chr(65 + i): m["id"] for i, m in enumerate(items)}


def play(blind: bool, seed: int | None = None) -> None:
    manifest = json.loads((OUT / "manifest.json").read_text())
    if blind:
        key = blind_order(manifest, seed)
        (OUT / "blind_key.json").write_text(json.dumps(key, indent=2))
        write_scoresheet(sorted(key))
        order = list(key.items())
    else:
        order = [(m["id"], m["id"]) for m in manifest]
    player = shutil.which("afplay")
    for label, vid in order:
        print(f"\n=== Voice {label} ===")
        if player:
            subprocess.run([player, str(OUT / f"{vid}.wav")], check=False)
        else:
            print(f"(open {OUT / f'{vid}.wav'} in any audio player)")
    print(
        f"\nScore each voice 1-5 in {OUT / 'scores.csv'} "
        f"(criteria: {', '.join(c for c, _, _ in CRITERIA)})."
    )


def reveal() -> list[dict]:
    key = json.loads((OUT / "blind_key.json").read_text())
    names = {m["id"]: m["name"] for m in json.loads((OUT / "manifest.json").read_text())}
    totals = {}
    sheet = OUT / "scores.csv"
    if sheet.is_file():
        with sheet.open() as f:
            for row in csv.DictReader(f):
                with contextlib.suppress(KeyError, ValueError):
                    totals[row["label"]] = weighted(row)
    out = []
    for label, vid in key.items():
        out.append(
            {
                "label": label,
                "voice_id": vid,
                "name": names.get(vid) or "?",
                "weighted": totals.get(label),
            }
        )
        t = f"  weighted {totals[label]}/100" if label in totals else "  (not scored)"
        print(f"{label}: {names.get(vid) or '?'}  {vid}{t}")
    return out


def select(voice_id: str, name: str, notes: str) -> None:
    SELECTION.parent.mkdir(parents=True, exist_ok=True)
    SELECTION.write_text(
        json.dumps(
            {
                "voice_id": voice_id,
                "name": name,
                "notes": notes,
                "model": MODEL,
                "selected": time.strftime("%Y-%m-%dT%H:%M:%S"),
                "audition_text_chars": len(AUDITION_TEXT),
            },
            indent=2,
        )
    )
    print(
        f"Recorded Lucy's initial voice in {SELECTION} (used by the worker when "
        "LUCY_VOICE_ID is not set)."
    )


def cleanup() -> int:
    removed = 0
    if OUT.is_dir():
        for p in OUT.glob("*.wav"):
            p.unlink()
            removed += 1
        for name in ("blind_key.json", "manifest.json"):
            (OUT / name).unlink(missing_ok=True)
    print(
        f"Deleted {removed} audition audio file(s). Kept: scores.csv, voices.json "
        "(metadata) and voice_selection.json."
    )
    return removed


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "command",
        choices=["list", "estimate", "generate", "play", "reveal", "select", "cleanup", "text"],
    )
    ap.add_argument("voice_id", nargs="?")
    ap.add_argument("--live", action="store_true", help="required for provider calls")
    ap.add_argument("--voice", action="append", default=[])
    ap.add_argument("--blind", action="store_true")
    ap.add_argument("--name", default="")
    ap.add_argument("--notes", default="")
    a = ap.parse_args()
    if a.command in ("list", "generate"):
        if not a.live:
            sys.exit("refused: live provider calls need --live (Stage 2 authorisation)")
        creds = config.load()
        asyncio.run(list_voices(creds) if a.command == "list" else generate(creds, a.voice))
    elif a.command == "estimate":
        print(json.dumps(check_credits(budget.Ledger(), len(a.voice) or MAX_VOICES), indent=2))
    elif a.command == "text":
        print(f"{AUDITION_TEXT}\n\n{len(AUDITION_TEXT)} characters = credits per voice")
        print("Pronunciation checklist: " + "; ".join(PRONUNCIATION_CHECKS))
        print("Criteria (weight): " + ", ".join(f"{c} ({w})" for c, w, _ in CRITERIA))
    elif a.command == "play":
        play(a.blind)
    elif a.command == "reveal":
        reveal()
    elif a.command == "select":
        if not a.voice_id:
            sys.exit("usage: select <voice_id> --name NAME")
        select(a.voice_id, a.name, a.notes)
    else:
        cleanup()


if __name__ == "__main__":
    main()
