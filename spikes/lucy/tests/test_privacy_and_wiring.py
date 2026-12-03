import ast
import json
import threading
import urllib.error
import urllib.request

import pytest
from conftest import SPIKE

from lucy_spike import agent, metrics_log, persona, terms, token_server

AGENT_SRC = (SPIKE / "lucy_spike" / "agent.py").read_text()


def calls(name):
    for node in ast.walk(ast.parse(AGENT_SRC)):
        if isinstance(node, ast.Call):
            f = node.func
            n = f.attr if isinstance(f, ast.Attribute) else getattr(f, "id", None)
            if n == name:
                yield {k.arg: k.value for k in node.keywords}


def const(v):
    return getattr(v, "value", None)


def test_session_start_never_records():
    starts = list(calls("start"))
    assert starts and all(const(k.get("record")) is False for k in starts)


def test_deepgram_opt_out_and_openai_store_off():
    stt = list(calls("STT")) + list(calls("STTv2"))
    assert stt and all(const(k["mip_opt_out"]) is True for k in stt)
    llm = list(calls("LLM"))
    assert llm and all(const(k["store"]) is False for k in llm)


def test_metrics_log_refuses_content(tmp_path):
    log = metrics_log.MetricsLog("s1", tmp_path / "m.jsonl")
    log.write("llm", ttft=0.4)
    with pytest.raises(KeyError):
        log.write("turn", transcript="hello Lucy")
    with pytest.raises(ValueError):
        log.write("term", label="x" * 60)
    rec = json.loads((tmp_path / "m.jsonl").read_text().splitlines()[0])
    assert set(rec) == {"event", "t", "session", "ttft"}


def test_metrics_summary(tmp_path):
    log = metrics_log.MetricsLog("s1", tmp_path / "m.jsonl")
    for v in (1.2, 1.8, 2.6):
        log.write("turn", e2e_latency=v)
    log.write("term", hit=True, keyterms=True, label="Lucy")
    log.write("term", hit=False, keyterms=True, label="Ødegaard")
    s = metrics_log.summarise(tmp_path / "m.jsonl")
    assert s["time_to_first_speech_s"]["median"] == 1.8
    assert s["term_accuracy"]["rate"] == 0.5


def test_terms_cover_at_least_30():
    assert terms.term_count() >= 30 and len(terms.PHRASES) >= 25
    assert terms.score("their x G was low", ["xG"]) == [("xG", True)]
    assert terms.score("Diski nine weekly challenge", ["Diski 9"]) == [("Diski 9", True)]
    assert len(" ".join(terms.KEYTERMS).split()) < 400  # Deepgram keyterm budget (500 tokens)


def test_persona_rules():
    p = persona.PERSONA
    for must in ("disagree", "uncertainty", "Section D", "never place", "sealed", "State C"):
        assert must.lower() in p.lower()


def test_agent_tools_registered():
    from lucy_spike.core import LucyCore

    a = agent.LucyAgent(LucyCore(), panel=None, metrics=None)
    names = {t.info.name if hasattr(t, "info") else getattr(t, "name", str(t)) for t in a.tools}
    expected = {
        "list_fixtures",
        "fixture_facts",
        "research_context",
        "store_coverage",
        "start_research",
        "research_status",
        "cancel_research",
        "get_findings",
        "preview",
        "revise_adjustment",
        "market_comparison",
    }
    assert expected <= names, names


@pytest.fixture
def local_server(tmp_path):
    from http.server import ThreadingHTTPServer

    class Creds:
        def get(self, k):
            return {
                "LIVEKIT_URL": "wss://example.invalid",
                "LIVEKIT_API_KEY": "APIfake",
                "LIVEKIT_API_SECRET": "s" * 40,
            }[k]

    token_server.Handler.creds = Creds()
    srv = ThreadingHTTPServer(("127.0.0.1", 0), token_server.Handler)
    port = srv.server_address[1]
    token_server.ALLOWED_HOSTS.add(f"127.0.0.1:{port}")
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield port
    srv.shutdown()
    token_server.ALLOWED_HOSTS.discard(f"127.0.0.1:{port}")


def test_token_server_local_only(local_server):
    base = f"http://127.0.0.1:{local_server}"
    assert urllib.request.urlopen(base + "/").status == 200
    req = urllib.request.Request(base + "/token?mode=lucy", method="POST")
    body = json.loads(urllib.request.urlopen(req).read())
    assert body["url"] == "wss://example.invalid" and body["token"].count(".") == 2
    assert "s" * 40 not in json.dumps(body)
    bad = urllib.request.Request(
        base + "/token", method="POST", headers={"Origin": "https://evil.example"}
    )
    with pytest.raises(urllib.error.HTTPError) as e:
        urllib.request.urlopen(bad)
    assert e.value.code == 403
    bad_host = urllib.request.Request(base + "/", headers={"Host": "evil.example"})
    with pytest.raises(urllib.error.HTTPError):
        urllib.request.urlopen(bad_host)


def test_token_claims():
    import base64

    class Creds:
        def get(self, k):
            return {
                "LIVEKIT_URL": "wss://x",
                "LIVEKIT_API_KEY": "APIfake",
                "LIVEKIT_API_SECRET": "s" * 40,
            }[k]

    t = token_server.make_token(Creds(), "terms", False)["token"]
    claims = json.loads(base64.urlsafe_b64decode(t.split(".")[1] + "=="))
    assert claims["exp"] - claims["nbf"] <= 600
    agents = claims["roomConfig"]["agents"]
    assert agents[0]["agentName"] == "lucy-spike"
    assert json.loads(agents[0]["metadata"]) == {"mode": "terms", "keyterms": False}


class DummyCreds:
    def get(self, k):
        return f"dummy-{k.lower()}"


def test_plugins_construct_offline_with_explicit_keys(monkeypatch):
    for k in ("OPENAI_API_KEY", "DEEPGRAM_API_KEY", "CARTESIA_API_KEY"):
        monkeypatch.delenv(k, raising=False)
    stt = agent.build_stt(DummyCreds(), keyterms=True)
    assert stt._opts.mip_opt_out is True and stt._opts.model == "nova-3"
    assert "Diski 9" in stt._opts.keyterm
    assert agent.build_stt(DummyCreds(), keyterms=False)._opts.keyterm in ([], None)
    tts = agent.build_tts(DummyCreds())
    assert tts._opts.model == "sonic-3.6"
    llm = agent.build_llm(DummyCreds())
    assert llm.model == "gpt-6.2-sol"


def test_flux_option(monkeypatch):
    monkeypatch.setattr(agent, "STT_MODEL", "flux-general-en")
    stt = agent.build_stt(DummyCreds(), keyterms=True)
    assert type(stt).__name__ == "STTv2" and stt._opts.mip_opt_out is True


def test_deepgram_opt_out_verified_from_actual_url(tmp_path):
    from livekit.plugins.deepgram import stt as dg_stt

    original = dg_stt._to_deepgram_url
    log = metrics_log.MetricsLog("s", tmp_path / "m.jsonl")
    try:
        agent._watch_deepgram_privacy(log)
        url = dg_stt._to_deepgram_url(
            {"model": "nova-3", "mip_opt_out": True},
            "wss://api.deepgram.com/v1/listen",
            websocket=True,
        )
        assert "mip_opt_out=true" in url
        dg_stt._to_deepgram_url(
            {"model": "nova-3", "mip_opt_out": False},
            "wss://api.deepgram.com/v1/listen",
            websocket=True,
        )
    finally:
        dg_stt._to_deepgram_url = original
    labels = [json.loads(x)["label"] for x in (tmp_path / "m.jsonl").read_text().splitlines()]
    assert labels == ["deepgram mip_opt_out=true", "deepgram mip_opt_out=MISSING"]


def test_browser_metrics_validation(tmp_path, monkeypatch):
    monkeypatch.setattr(
        token_server, "_browser_log", metrics_log.MetricsLog("b", tmp_path / "m.jsonl")
    )
    assert token_server.record_browser_metric({"event": "browser_turn", "first_audio_s": 1.4})
    assert token_server.record_browser_metric({"event": "browser_interruption", "stop_s": 0.3})
    assert not token_server.record_browser_metric({"event": "browser_turn", "first_audio_s": "x"})
    assert not token_server.record_browser_metric({"event": "transcript", "text": "hello"})
    assert not token_server.record_browser_metric({"event": "browser_turn", "first_audio_s": 999})
    s = metrics_log.summarise(tmp_path / "m.jsonl")
    assert s["browser_first_audio_s"]["median"] == 1.4
    assert s["browser_interruption_stop_s"]["median"] == 0.3


def test_connectivity_script_refuses_without_live_and_scrubs():
    import subprocess
    import sys

    out = subprocess.run(
        [sys.executable, str(SPIKE / "scripts/connectivity.py")], capture_output=True, text=True
    )
    assert out.returncode != 0 and "--live" in out.stderr
    sys.path.insert(0, str(SPIKE / "scripts"))
    import connectivity

    class C:
        def get(self, k):
            return f"secret-{k}"

    ctx = connectivity.Ctx(C(), None)
    assert "secret-OPENAI_API_KEY" not in ctx.scrub("bad key secret-OPENAI_API_KEY here")


def test_term_scorer_joins_fragments_and_advances():
    phrases = [
        (
            "Mamelodi Sundowns host Kaizer Chiefs on Saturday.",
            ["Mamelodi Sundowns", "Kaizer Chiefs"],
        ),
        ("Their xG was well below the league average.", ["xG"]),
    ]
    s = terms.TermScorer(phrases)
    assert s.feed("Mamelodi Sundowns") is None  # fragment: too few words yet
    r = s.feed("host Kaizer Chiefs on Saturday")
    assert r["fragments"] == 2 and r["results"] == [
        ("Mamelodi Sundowns", True),
        ("Kaizer Chiefs", True),
    ]
    assert s.current.startswith("Their xG")
    r = s.feed("their x g was well below the league average")
    assert r["results"] == [("xG", True)] and s.done
    assert s.feed("anything") is None


def test_term_scorer_caps_fragments():
    s = terms.TermScorer([("one two three four five six seven eight nine ten", ["seven"])])
    assert s.feed("one") is None and s.feed("two") is None
    r = s.feed("three")  # third fragment forces scoring
    assert r["fragments"] == 3 and r["results"] == [("seven", False)]


def test_term_misses_summary(tmp_path):
    log = metrics_log.MetricsLog("s", tmp_path / "m.jsonl")
    log.write("term", hit=False, keyterms=False, label="Teboho Mokoena")
    log.write("term", hit=True, keyterms=True, label="Teboho Mokoena")
    log.write("privacy", label="deepgram mip_opt_out=true")
    s = metrics_log.summarise(tmp_path / "m.jsonl")
    assert s["term_misses_keyterms_off"] == ["Teboho Mokoena"]
    assert s["term_misses_keyterms_on"] == []
    assert s["deepgram_privacy_flags_seen"] == ["deepgram mip_opt_out=true"]
