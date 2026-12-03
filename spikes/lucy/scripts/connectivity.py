"""Stage 2 Test 1: provider connectivity and model availability (synthetic content only).

    .venv/bin/python scripts/connectivity.py --live            # all checks
    .venv/bin/python scripts/connectivity.py --live --only openai_chat

Each check uses a tiny synthetic request (no football, no Diski 9 data), is charged to
the shared local ledger before it runs, and prints PASS/FAIL with non-sensitive facts
(model id, status code, latency, usage counts). Credential values are never printed:
any error text is scrubbed of them. Results (statuses and numbers only) are saved to
local/connectivity-<time>.json.

Approximate cost of a full run: OpenAI < $0.05 (one web-search call), Deepgram a few
seconds of audio, Cartesia about 70 credits, LiveKit nothing.
"""

from __future__ import annotations

import argparse
import asyncio
import io
import json
import sys
import time
import wave
from pathlib import Path
from urllib.parse import urlencode

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lucy_spike import budget, config  # noqa: E402

MODEL = "gpt-6.2-sol"
LOCAL = Path(__file__).resolve().parents[1] / "local"
TTS_TEXT = "Connectivity test. Diski nine, one two three."
CARTESIA_VERSIONS = ("2025-04-16", "2026-08-14")  # plugin default, current documented
CHECKS = (
    "livekit",
    "openai_model",
    "openai_chat",
    "openai_tools",
    "openai_research",
    "deepgram_auth",
    "cartesia_tts",
    "deepgram_stt",
)


class Ctx:
    def __init__(self, creds: config.Credentials, ledger: budget.Ledger):
        self.creds, self.ledger = creds, ledger
        self.secrets = [creds.get(k) for k in config.REQUIRED if k != "LIVEKIT_URL"]
        self.results: dict[str, dict] = {}
        self.wav: bytes | None = None

    def scrub(self, text: str) -> str:
        text = str(text)
        for s in self.secrets:
            if s:
                text = text.replace(s, "***")
        return text[:300]


def wav_from_pcm(pcm: bytes, rate: int = 24000) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm)
    return buf.getvalue()


async def check_livekit(c: Ctx) -> dict:
    from livekit import api

    lk = api.LiveKitAPI(
        c.creds.get("LIVEKIT_URL"),
        c.creds.get("LIVEKIT_API_KEY"),
        c.creds.get("LIVEKIT_API_SECRET"),
    )
    try:
        t0 = time.monotonic()
        rooms = await lk.room.list_rooms(api.ListRoomsRequest())
        return {
            "ok": True,
            "active_rooms": len(rooms.rooms),
            "latency_s": round(time.monotonic() - t0, 2),
        }
    finally:
        await lk.aclose()


def openai_client(c: Ctx):
    from openai import AsyncOpenAI

    return AsyncOpenAI(api_key=c.creds.get("OPENAI_API_KEY"), max_retries=0, timeout=60)


async def check_openai_model(c: Ctx) -> dict:
    m = await openai_client(c).models.retrieve(MODEL)
    return {"ok": m.id == MODEL, "model": m.id, "owned_by": getattr(m, "owned_by", None)}


async def check_openai_chat(c: Ctx) -> dict:
    res = c.ledger.reserve({"openai_input": 200, "openai_output": 50}, "conn-chat")
    usage = {"openai_input": 200, "openai_output": 50}
    try:
        t0 = time.monotonic()
        ttft, text, model, tier, u = None, "", None, None, None
        stream = await openai_client(c).chat.completions.create(
            model=MODEL,
            store=False,
            service_tier="default",
            max_completion_tokens=40,
            stream=True,
            stream_options={"include_usage": True},
            messages=[
                {"role": "system", "content": "You are a connectivity test."},
                {"role": "user", "content": "Reply with exactly: ready"},
            ],
        )
        async for ch in stream:
            model = ch.model or model
            tier = getattr(ch, "service_tier", None) or tier
            if ch.choices and ch.choices[0].delta.content:
                ttft = ttft or time.monotonic() - t0
                text += ch.choices[0].delta.content
            if ch.usage:
                u = ch.usage
        if u:
            usage = {"openai_input": u.prompt_tokens, "openai_output": u.completion_tokens}
        return {
            "ok": "ready" in text.lower(),
            "reply": text.strip()[:40],
            "model": model,
            "service_tier": tier,
            "ttft_s": round(ttft or 0, 2),
            "total_s": round(time.monotonic() - t0, 2),
            "usage": usage,
        }
    finally:
        c.ledger.settle(res, usage)


async def check_openai_tools(c: Ctx) -> dict:
    usage = {"openai_input": 300, "openai_output": 60}
    res = c.ledger.reserve(usage, "conn-tools")
    try:
        r = await openai_client(c).chat.completions.create(
            model=MODEL,
            store=False,
            service_tier="default",
            max_completion_tokens=80,
            messages=[{"role": "user", "content": "Look up test value number 7."}],
            tools=[
                {
                    "type": "function",
                    "function": {
                        "name": "get_test_value",
                        "description": "Return a synthetic test value.",
                        "parameters": {
                            "type": "object",
                            "additionalProperties": False,
                            "properties": {"n": {"type": "integer"}},
                            "required": ["n"],
                        },
                        "strict": True,
                    },
                }
            ],
            tool_choice="required",
        )
        calls = r.choices[0].message.tool_calls or []
        if r.usage:
            usage = {
                "openai_input": r.usage.prompt_tokens,
                "openai_output": r.usage.completion_tokens,
            }
        args = json.loads(calls[0].function.arguments) if calls else {}
        return {
            "ok": bool(calls) and calls[0].function.name == "get_test_value" and args.get("n") == 7,
            "tool_args": args,
            "usage": usage,
        }
    finally:
        c.ledger.settle(res, usage)


async def check_openai_research(c: Ctx) -> dict:
    """Responses API + hosted web_search + strict json_schema, with blocked_domains."""
    from lucy_spike import leakage

    schema = {
        "type": "object",
        "additionalProperties": False,
        "required": ["answer", "source_url"],
        "properties": {"answer": {"type": "string"}, "source_url": {"type": "string"}},
    }
    pess = {"openai_input": 20_000, "openai_output": 400, "openai_web_search_call": 2}
    res = c.ledger.reserve(pess, "conn-research")
    usage = pess
    try:

        def req(with_filters: bool) -> dict:
            tool = {"type": "web_search", "search_context_size": "low"}
            if with_filters:
                tool["filters"] = {"blocked_domains": list(leakage.BLOCKED_DOMAINS)}
            return dict(
                model=MODEL,
                store=False,
                service_tier="default",
                max_output_tokens=400,
                max_tool_calls=2,
                tools=[tool],
                include=["web_search_call.action.sources"],
                input="What is the capital city of Australia? Search the web and "
                "give one official source URL.",
                text={
                    "format": {
                        "type": "json_schema",
                        "name": "conn_test",
                        "schema": schema,
                        "strict": True,
                    }
                },
            )

        client = openai_client(c)
        blocked_ok = True
        t0 = time.monotonic()
        try:
            r = await client.responses.create(**req(True))
        except Exception as e:
            if "blocked_domains" not in str(e):
                raise
            blocked_ok = False
            r = await client.responses.create(**req(False))
        searches = sum(1 for o in r.output if o.type == "web_search_call")
        data = json.loads(r.output_text)
        u = r.usage
        cached = getattr(getattr(u, "input_tokens_details", None), "cached_tokens", 0) or 0
        usage = {
            "openai_input": max(u.input_tokens - cached, 0),
            "openai_cached_input": cached,
            "openai_output": u.output_tokens,
            "openai_web_search_call": searches,
        }
        return {
            "ok": "canberra" in data.get("answer", "").lower() and searches >= 1,
            "answer": data.get("answer", "")[:60],
            "source": data.get("source_url", "")[:80],
            "web_searches": searches,
            "blocked_domains_accepted": blocked_ok,
            "status": r.status,
            "seconds": round(time.monotonic() - t0, 1),
            "usage": usage,
        }
    finally:
        c.ledger.settle(res, usage)


async def check_deepgram_auth(c: Ctx) -> dict:
    import aiohttp

    async with (
        aiohttp.ClientSession() as s,
        s.get(
            "https://api.deepgram.com/v1/projects",
            headers={"Authorization": f"Token {c.creds.get('DEEPGRAM_API_KEY')}"},
        ) as r,
    ):
        body = await r.json(content_type=None)
        return {
            "ok": r.status == 200,
            "http": r.status,
            "projects": len(body.get("projects", [])) if r.status == 200 else None,
        }


async def check_cartesia_tts(c: Ctx) -> dict:
    import aiohttp

    out = {"ok": False, "versions": {}}
    async with aiohttp.ClientSession() as s:
        for version in CARTESIA_VERSIONS:
            c.ledger.require_voice(len(TTS_TEXT))
            res = c.ledger.reserve({"cartesia_char": len(TTS_TEXT)}, "conn-tts")
            body = {
                "model_id": "sonic-3.6",
                "transcript": TTS_TEXT,
                "language": "en",
                "voice": {"mode": "id", "id": "f786b574-daa5-4673-aa0c-cbe3e8534c02"},
                "output_format": {
                    "container": "raw",
                    "encoding": "pcm_s16le",
                    "sample_rate": 24000,
                },
            }
            t0 = time.monotonic()
            async with s.post(
                "https://api.cartesia.ai/tts/bytes",
                json=body,
                headers={"X-API-Key": c.creds.get("CARTESIA_API_KEY"), "Cartesia-Version": version},
            ) as r:
                data = await r.read()
                c.ledger.settle(res, {"cartesia_char": len(TTS_TEXT)})
                ok = r.status == 200 and len(data) > 1000
                out["versions"][version] = {
                    "http": r.status,
                    "ok": ok,
                    "seconds": round(time.monotonic() - t0, 2),
                    "audio_s": round(len(data) / 48000, 1) if ok else None,
                    "error": None if ok else c.scrub(data.decode(errors="replace")),
                }
                if ok:
                    out["ok"] = True
                    c.wav = c.wav or wav_from_pcm(data)
    return out


async def check_deepgram_stt(c: Ctx) -> dict:
    import aiohttp

    if not c.wav:
        return {"ok": False, "skipped": "no synthetic audio (cartesia_tts failed or not run)"}
    params = {"model": "nova-3", "language": "en", "smart_format": "true", "mip_opt_out": "true"}
    seconds = len(c.wav) / 48000
    usage = {"deepgram_second": seconds}
    res = c.ledger.reserve(usage, "conn-stt")
    try:
        async with (
            aiohttp.ClientSession() as s,
            s.post(
                "https://api.deepgram.com/v1/listen?" + urlencode(params),
                data=c.wav,
                headers={
                    "Authorization": f"Token {c.creds.get('DEEPGRAM_API_KEY')}",
                    "Content-Type": "audio/wav",
                },
            ) as r,
        ):
            body = await r.json(content_type=None)
        if r.status != 200:
            return {"ok": False, "http": r.status, "error": c.scrub(json.dumps(body))}
        alt = body["results"]["channels"][0]["alternatives"][0]
        meta = body.get("metadata", {})
        return {
            "ok": "connectivity test" in alt["transcript"].lower(),
            "transcript_of_synthetic_audio": alt["transcript"][:80],
            "confidence": round(alt.get("confidence", 0), 3),
            "model": (meta.get("model_info") or {}),
            "request_query": urlencode(params),
        }
    finally:
        c.ledger.settle(res, usage)


async def run(only: list[str]) -> int:
    creds = config.load()
    ledger = budget.Ledger()
    ledger.check_open()
    c = Ctx(creds, ledger)
    todo = [x for x in CHECKS if not only or x in only]
    if "deepgram_stt" in todo and "cartesia_tts" not in todo:
        todo.insert(todo.index("deepgram_stt"), "cartesia_tts")
    for name in todo:
        fn = globals()[f"check_{name}"]
        try:
            r = await fn(c)
        except budget.BudgetExceeded as e:
            r = {"ok": False, "refused": str(e)}
        except Exception as e:  # report, scrubbed
            r = {"ok": False, "error": f"{type(e).__name__}: {c.scrub(e)}"}
        c.results[name] = r
        flag = "PASS" if r.get("ok") else "FAIL"
        print(f"{flag:4s}  {name:16s} {json.dumps({k: v for k, v in r.items() if k != 'ok'})}")
    summary = ledger.summary()
    print(
        "\nLocal spend estimate: ${:.4f} of ${:.2f} stop; Cartesia left ~ {}".format(
            summary["committed_usd_estimate"],
            summary["local_stop_usd"],
            summary["cartesia_remaining_estimate"],
        )
    )
    LOCAL.mkdir(exist_ok=True)
    path = LOCAL / f"connectivity-{time.strftime('%Y%m%d-%H%M%S')}.json"
    path.write_text(json.dumps({"results": c.results, "ledger": summary}, indent=2))
    print(f"Saved (statuses and numbers only): {path}")
    return 0 if all(r.get("ok") for r in c.results.values()) else 1


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--live", action="store_true", help="required: Stage 2 live calls")
    ap.add_argument("--only", action="append", choices=CHECKS, default=[])
    a = ap.parse_args()
    if not a.live:
        sys.exit("refused: live provider calls need --live (Stage 2 authorisation)")
    sys.exit(asyncio.run(run(a.only)))


if __name__ == "__main__":
    main()
