"""Stage 2 Test 1: provider connectivity and model availability (synthetic content only).

    .venv/bin/python scripts/connectivity.py --live            # all checks
    .venv/bin/python scripts/connectivity.py --live --only lucy_llm --variant chat:none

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
    "lucy_llm",
    "openai_research",
    "deepgram_auth",
    "cartesia_tts",
    "deepgram_stt",
)


class Ctx:
    def __init__(self, creds: config.Credentials, ledger: budget.Ledger, variants=()):
        self.creds, self.ledger = creds, ledger
        self.variants = list(variants) or ["responses:low"]
        self.openai = None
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
    """One shared SDK client per run, closed by run() (no unclosed sessions)."""
    from openai import AsyncOpenAI

    if c.openai is None:
        c.openai = AsyncOpenAI(api_key=c.creds.get("OPENAI_API_KEY"), max_retries=0, timeout=60)
    return c.openai


async def check_openai_model(c: Ctx) -> dict:
    m = await openai_client(c).models.retrieve(MODEL)
    return {"ok": m.id == MODEL, "model": m.id, "owned_by": getattr(m, "owned_by", None)}


LLM_PLAIN = "Hi Lucy, just say hello to me in one short sentence."
LLM_TOOL = "Lucy, which fixtures do you have available right now?"


async def _lucy_turn(c: Ctx, model, tools, text: str) -> dict:
    """One turn through the WORKER's LiveKit LLM object with Lucy's real persona and
    real tool schemas (exactly what the AgentSession sends), no retries."""
    from livekit.agents import APIConnectOptions
    from livekit.agents import llm as lkllm

    from lucy_spike import persona

    ctx = lkllm.ChatContext.empty()
    ctx.add_message(role="system", content=persona.instructions())
    ctx.add_message(role="user", content=text)
    pess = {"openai_input": 4000, "openai_output": budget.LIMITS["max_output_tokens_chat"]}
    res = c.ledger.reserve(pess, "conn-lucy-llm")
    usage = pess
    try:
        t0 = time.monotonic()
        ttft, content, calls = None, "", []
        stream = model.chat(
            chat_ctx=ctx, tools=tools, conn_options=APIConnectOptions(max_retry=0, timeout=30)
        )
        async with stream:
            async for ch in stream:
                if ch.delta and (ch.delta.content or ch.delta.tool_calls) and ttft is None:
                    ttft = time.monotonic() - t0
                if ch.delta and ch.delta.content:
                    content += ch.delta.content
                if ch.delta and ch.delta.tool_calls:
                    calls += [tc.name for tc in ch.delta.tool_calls]
                if ch.usage:
                    u = ch.usage
                    usage = {
                        "openai_input": max(u.prompt_tokens - u.prompt_cached_tokens, 0),
                        "openai_cached_input": u.prompt_cached_tokens,
                        "openai_output": u.completion_tokens,
                    }
        return {
            "ttft_s": round(ttft, 2) if ttft is not None else None,
            "total_s": round(time.monotonic() - t0, 2),
            "reply_chars": len(content),
            "tool_calls": calls,
            "usage": usage,
        }
    finally:
        c.ledger.settle(res, usage)


async def check_lucy_llm(c: Ctx) -> dict:
    """Conversational LLM exactly as the worker builds it, for each requested variant:
    three ordinary turns (first = cold connection) and one turn that should call a tool."""
    from livekit.agents.utils import http_context

    from lucy_spike import agent
    from lucy_spike.core import LucyCore

    tools = agent.LucyAgent(LucyCore(), panel=None, metrics=None).tools
    out = {"ok": True, "variants": {}}
    # plugins expect a job-style HTTP session; open() closes it on exit, success or failure
    async with http_context.open():
        for variant in c.variants:
            api, effort = variant.split(":")
            model = None
            v = {}
            try:
                model = agent.build_llm(c.creds, api, effort)
                plain = [await _lucy_turn(c, model, tools, LLM_PLAIN) for _ in range(3)]
                tool = await _lucy_turn(c, model, tools, LLM_TOOL)
                warm = sorted(t["ttft_s"] for t in plain[1:] if t["ttft_s"] is not None)
                v = {
                    "ok": all(t["reply_chars"] > 0 for t in plain)
                    and "list_fixtures" in tool["tool_calls"],
                    "ttft_cold_s": plain[0]["ttft_s"],
                    "ttft_warm_s": warm,
                    "tool_turn": {"ttft_s": tool["ttft_s"], "tool_calls": tool["tool_calls"]},
                    "usage_first_turn": plain[0]["usage"],
                    "note": "LLM first token only; first audio needs EOU + TTS and is "
                    "measured end-to-end in the conversation tests",
                }
            except Exception as e:  # report per variant, scrubbed
                v = {"ok": False, "error": f"{type(e).__name__}: {c.scrub(e)}"}
            finally:
                if model is not None:
                    await model.aclose()  # closes the Responses WebSocket
            out["variants"][variant] = v
            out["ok"] = out["ok"] and v["ok"]
    return out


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


async def run(only: list[str], variants: list[str] = ()) -> int:
    creds = config.load()
    ledger = budget.Ledger()
    ledger.check_open()
    from lucy_spike import agent

    for v in variants:  # validate before any call (e.g. chat:low is refused)
        if v.count(":") != 1:
            raise config.ConfigError(f"--variant must be api:effort, not {v!r}")
        agent.llm_variant(*v.split(":"))
    c = Ctx(creds, ledger, variants)
    todo = [x for x in CHECKS if not only or x in only]
    if "deepgram_stt" in todo and "cartesia_tts" not in todo:
        todo.insert(todo.index("deepgram_stt"), "cartesia_tts")
    try:
        await _run_checks(c, todo)
    finally:
        if c.openai is not None:
            await c.openai.close()
    return _report(c, ledger)


async def _run_checks(c: Ctx, todo: list[str]) -> None:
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


def _report(c: Ctx, ledger: budget.Ledger) -> int:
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
    ap.add_argument(
        "--variant",
        action="append",
        default=[],
        choices=["chat:none", "responses:none", "responses:low"],
        help="conversational LLM variant(s) for lucy_llm (default chat:none)",
    )
    a = ap.parse_args()
    if not a.live:
        sys.exit("refused: live provider calls need --live (Stage 2 authorisation)")
    sys.exit(asyncio.run(run(a.only, a.variant)))


if __name__ == "__main__":
    main()
