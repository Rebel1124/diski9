"""Lucy voice audition (Stage 2 only; makes live Cartesia calls when --live is given).

    # 1. List stock female English voices (metadata only; no TTS credits expected)
    .venv/bin/python scripts/voice_audition.py list --live
    # 2. Synthesise one fixed line per shortlisted voice (about 190 credits each)
    .venv/bin/python scripts/voice_audition.py audition --live --voice <id> --voice <id> ...

WAV files go to spikes/lucy/local/audition/ (git-ignored). They contain only the fixed
audition line below, never the user's voice; delete them after selection.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import wave
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lucy_spike import budget, config  # noqa: E402

BASE = "https://api.cartesia.ai"
API_VERSION = os.environ.get("LUCY_CARTESIA_API_VERSION", "") or "2025-04-16"  # plugin default
MODEL = "sonic-3.6"
LINE = (
    "Hi, I'm Lucy. Chelsea's home form is patchy, but Liverpool travel well, so I'd lean "
    "towards a tight game. Tell me if you disagree, I'm happy to argue it out."
)
MAX_VOICES = 8
ACCENT_HINTS = (
    "british",
    "english",
    "south african",
    "australian",
    "american",
    "neutral",
    "irish",
    "scottish",
    "london",
)
OUT = Path(__file__).resolve().parents[1] / "local" / "audition"


def headers(creds):
    return {"X-API-Key": creds.get("CARTESIA_API_KEY"), "Cartesia-Version": API_VERSION}


async def list_voices(creds) -> None:
    import aiohttp

    async with aiohttp.ClientSession() as s:
        params = {"limit": "100", "gender": "feminine"}
        async with s.get(f"{BASE}/voices", headers=headers(creds), params=params) as r:
            r.raise_for_status()
            data = await r.json()
    voices = data.get("data", data) if isinstance(data, dict) else data
    rows = []
    for v in voices:
        if not str(v.get("language", "en")).startswith("en"):
            continue
        desc = (v.get("description") or "").lower()
        accent = next((h for h in ACCENT_HINTS if h in desc or h in v.get("name", "").lower()), "")
        rows.append((accent or "-", v.get("name"), v.get("id"), (v.get("description") or "")[:90]))
    for accent, name, vid, desc in sorted(rows, key=lambda r: (r[0] == "-", r[0], r[1] or "")):
        print(f"{accent:13s} {name:24s} {vid}  {desc}")
    print(f"\n{len(rows)} feminine English voices. Shortlist 4-6 for the audition.")


async def audition(creds, voice_ids: list[str]) -> None:
    import aiohttp

    if len(voice_ids) > MAX_VOICES:
        sys.exit(f"at most {MAX_VOICES} voices per run")
    ledger = budget.Ledger()
    OUT.mkdir(parents=True, exist_ok=True)
    async with aiohttp.ClientSession() as s:
        for vid in voice_ids:
            ledger.require_voice(len(LINE))  # actual recorded balance minus reserve
            res = ledger.reserve({"cartesia_char": len(LINE)}, "audition")
            body = {
                "model_id": MODEL,
                "transcript": LINE,
                "language": "en",
                "voice": {"mode": "id", "id": vid},
                "output_format": {
                    "container": "raw",
                    "encoding": "pcm_s16le",
                    "sample_rate": 24000,
                },
            }
            async with s.post(f"{BASE}/tts/bytes", headers=headers(creds), json=body) as r:
                if r.status >= 400:
                    ledger.settle(res, {"cartesia_char": len(LINE)})
                    print(f"{vid}: HTTP {r.status} {(await r.text())[:200]}")
                    continue
                pcm = await r.read()
            ledger.settle(res, {"cartesia_char": len(LINE)})
            path = OUT / f"{vid}.wav"
            with wave.open(str(path), "wb") as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(24000)
                w.writeframes(pcm)
            print(f"wrote {path} ({len(pcm) / 48000:.1f} s)")
    print(json.dumps(ledger.summary(), indent=2))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=["list", "audition"])
    ap.add_argument("--live", action="store_true", help="required: confirms Stage 2 is authorised")
    ap.add_argument("--voice", action="append", default=[])
    a = ap.parse_args()
    if not a.live:
        sys.exit("refused: live provider calls need --live (Stage 2 authorisation)")
    creds = config.load()
    asyncio.run(list_voices(creds) if a.command == "list" else audition(creds, a.voice))


if __name__ == "__main__":
    main()
