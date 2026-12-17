"""The conversation model interface of the Lucy core (CP9.6-D).

A model is anything with ``respond(instructions, items, tools) -> ModelStep``: given the
system instructions, the conversation items so far (transcript-shaped, voice-ready) and the
function tools the trusted registry allows, it returns either a written reply or one or
more function calls, with the usage of that single call in the pricing units of
``research_providers.pricing`` (``openai_input``, ``openai_output``, ...).

Two implementations:

* :class:`ScriptedModel` - offline: a fixed script or a callable. It has no network code
  and holds no credentials (tests, the CP9.6-D demonstration).
* :class:`OpenAIConversationModel` - the Responses API with function tools (``strict``
  schemas, ``store=false``). Imported lazily; it is only ever built inside the Lucy worker
  process (design record: no LLM loop inside the web server), never in the Dash app.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field


@dataclass(frozen=True)
class FunctionCall:
    call_id: str
    name: str
    arguments: dict


@dataclass(frozen=True)
class ModelStep:
    """One model call's result: a reply (``text``) or function calls, never both used."""

    text: str | None = None
    calls: tuple[FunctionCall, ...] = ()
    usage: dict = field(default_factory=dict)  # pricing units of this call

    @property
    def wants_tools(self) -> bool:
        return bool(self.calls)


class ModelFailure(Exception):
    """A model call failed. ``reason`` is a short code; ``usage`` what was reported;
    ``detail`` a non-sensitive diagnostic code (never message or prompt content)."""

    def __init__(self, reason: str, usage: dict | None = None, detail: str | None = None):
        super().__init__(reason)
        self.reason = reason
        self.usage = usage or {}
        self.detail = detail


@dataclass
class ScriptedModel:
    """Offline model. ``script`` is a list of :class:`ModelStep` (or exceptions) used in
    order, or a callable ``(instructions, items, tools) -> ModelStep``."""

    script: Sequence | Callable
    name: str = "scripted"
    model: str = "scripted-offline"
    calls: list = field(default_factory=list)

    offline = True  # positively offline: no network code, no credentials

    def respond(
        self,
        instructions: str,
        items: list[dict],
        tools: list[dict],
        *,
        final: bool = False,
        sink=None,
        max_output_tokens: int | None = None,
    ) -> ModelStep:
        self.calls.append(
            {
                "instructions": instructions,
                "items": list(items),
                "tools": [t["name"] for t in tools],
                "final": final,
                "max_output_tokens": max_output_tokens,
            }
        )
        if callable(self.script):
            out = self.script(instructions, items, tools)
        else:
            if not self.script:
                raise ModelFailure("script_exhausted")
            out, self.script = self.script[0], list(self.script[1:])
        if isinstance(out, BaseException):
            if sink is not None:
                sink.discard()
            raise out
        if sink is not None:  # the offline equivalent of a streamed call (Talk demos, tests)
            for c in out.calls:
                sink.tool_started(c.name)
            if final and out.text and not out.calls:
                sink.reply_delta(out.text)
        return out


# --------------------------------------------------------------- Responses API adapter
def responses_tools(tools: list[dict]) -> list[dict]:
    """The registry's tool descriptions as Responses API function tools (strict)."""
    return [
        {
            "type": "function",
            "name": t["name"],
            "description": t["description"],
            "parameters": t["parameters"],
            "strict": True,
        }
        for t in tools
    ]


def _count(value) -> int | None:
    """A token count as reported: a non-negative whole number, else unknown (``None``)."""
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        return None
    return value


def usage_units(usage) -> dict:
    """Responses usage object (or dict) -> pricing units. ``openai_output`` is the
    provider's ``output_tokens``, which already includes reasoning tokens (the turn's
    output reservation and the per-call ``max_output_tokens`` count them the same way).

    CP9.8 K7: missing or malformed usage (absent, non-numeric or negative input or output
    counts, or more cached than input) is unknown - ``{}`` - never silently zero: the
    engine then assumes the call used its whole requested allowance and the turn settles
    conservatively (see ``engine.run_turn``)."""
    if usage is None:
        return {}
    get = (
        (lambda k: usage.get(k)) if isinstance(usage, dict) else (lambda k: getattr(usage, k, None))
    )
    inp, out = _count(get("input_tokens")), _count(get("output_tokens"))
    if inp is None or out is None:
        return {}
    details = get("input_tokens_details")
    cached = 0
    if details is not None:
        raw = (
            details.get("cached_tokens")
            if isinstance(details, dict)
            else getattr(details, "cached_tokens", 0)
        )
        cached = 0 if raw is None else _count(raw)
        if cached is None or cached > inp:
            return {}
    units = {"openai_input": int(inp) - int(cached), "openai_output": int(out)}
    if cached:
        units["openai_cached_input"] = int(cached)
    return units


# CP9.8 Stage B (D9, owner, 15 Dec 2026): the accepted conversation configuration, sent
# explicitly. CP9.6 sent neither, so the provider's defaults applied; the CP9.1(b)
# accepted configuration (P9-CP91B-CLOSE) is reasoning ``low`` on the Standard tier. The
# SDK (openai 3.62.2) names the Standard tier ``default``. Configuration alignment only:
# same model, same provider, same output limit.
REASONING_EFFORT = "low"
SERVICE_TIER = "default"


class StreamSink:
    """Where a streamed model call reports progress (CP9.8 Stage B, safe streaming).

    The adapter only ever calls these three methods, from the turn's worker thread:

    * ``tool_started(name)`` - the model has begun a function call (a tool round will run).
      No content: the name only, so the voice layer can choose a contextual
      acknowledgement before the call completes.
    * ``reply_delta(text)`` - reply text, sent **only** on a reply-only call (``final``:
      ``tool_choice`` ``none``, so no tool call can follow and supersede it). On any other
      call text is held until the response completes, because a message may be followed
      by a function call in the same response (Stage B instruction 4.1).
    * ``discard()`` - the streamed text must not be used (the response ended incomplete,
      failed or broke off). What was already released is the voice layer's to stop.

    The base class ignores everything (text mode passes no sink and never streams)."""

    def tool_started(self, name: str) -> None:  # noqa: B027 - optional hook
        pass

    def reply_delta(self, text: str) -> None:  # noqa: B027 - optional hook
        pass

    def discard(self) -> None:  # noqa: B027 - optional hook
        pass


_TERMINAL = ("response.completed", "response.incomplete", "response.failed")


@dataclass
class OpenAIConversationModel:
    """Responses API with application function tools. ``client`` is an OpenAI client (or
    a registered offline transport in tests)."""

    client: object
    model: str = "gpt-6.2-sol"
    max_output_tokens: int = 700
    timeout_s: float = 45.0
    name: str = "openai"
    reasoning_effort: str = REASONING_EFFORT
    service_tier: str = SERVICE_TIER

    def payload(self, instructions: str, items: list[dict], tools: list[dict], *,
                final: bool = False, max_output_tokens: int | None = None) -> dict:  # fmt: skip
        """The exact request body (also used by the capacity and configuration tests).
        ``max_output_tokens`` (CP9.8 K7): the turn's remaining output allowance, when
        smaller than this call's own maximum; never larger than it."""
        limit = self.max_output_tokens
        if max_output_tokens is not None:
            limit = max(0, min(limit, int(max_output_tokens)))
        payload = {
            "model": self.model,
            "instructions": instructions,
            "input": items,
            "tools": responses_tools(tools),
            "max_output_tokens": limit,
            "store": False,
            "reasoning": {"effort": self.reasoning_effort},
            "service_tier": self.service_tier,
        }
        if final:
            payload["tool_choice"] = "none"
        return payload

    def respond(
        self,
        instructions: str,
        items: list[dict],
        tools: list[dict],
        *,
        final: bool = False,
        sink: StreamSink | None = None,
        max_output_tokens: int | None = None,
    ) -> ModelStep:
        """``final``: the turn's last permitted call (CP9.7 Stage 4C, R-4C-5). The tools are
        still listed, so the cached prefix is unchanged, but the model may not call one
        (``tool_choice`` ``none``): it answers from the results it already has.

        ``sink`` (CP9.8 Talk only): the call is streamed and progress reported to it (see
        :class:`StreamSink`). The result is parsed from the provider's own terminal
        response object, exactly as an unstreamed one, so validation is unchanged."""
        payload = self.payload(instructions, items, tools, final=final,
                               max_output_tokens=max_output_tokens)  # fmt: skip
        if sink is not None:
            return self._streamed(payload, final, sink)
        try:
            resp = self.client.with_options(timeout=self.timeout_s).responses.create(**payload)
        except Exception as exc:  # noqa: BLE001 - provider errors become a failure code
            raise ModelFailure(f"provider_error:{type(exc).__name__}") from None
        return _parse(resp)

    def _streamed(self, payload: dict, final: bool, sink: StreamSink) -> ModelStep:
        terminal = None
        try:
            events = self.client.with_options(timeout=self.timeout_s).responses.create(
                **payload, stream=True
            )
            for ev in events:
                kind = _get(ev, "type")
                if kind == "response.output_item.added":
                    item = _get(ev, "item")
                    if _get(item, "type") == "function_call":
                        sink.tool_started(str(_get(item, "name") or ""))
                elif kind == "response.output_text.delta":
                    if final:  # a reply-only call: nothing can follow that supersedes it
                        sink.reply_delta(_get(ev, "delta") or "")
                elif kind in _TERMINAL:
                    terminal = _get(ev, "response")
                elif kind == "error":
                    sink.discard()
                    raise ModelFailure("provider_failed", detail=_code(_get(ev, "code")))
        except ModelFailure:
            raise
        except Exception as exc:  # noqa: BLE001 - a broken stream is a provider error
            sink.discard()
            raise ModelFailure(f"provider_error:{type(exc).__name__}") from None
        if terminal is None:  # the stream ended without the provider's terminal event
            sink.discard()
            raise ModelFailure("provider_error:stream_ended")
        try:
            return _parse(terminal)
        except ModelFailure:
            sink.discard()  # incomplete or failed: streamed text is never presented as final
            raise


def _parse(resp) -> ModelStep:
    """One Responses result -> :class:`ModelStep` (identical for streamed and unstreamed)."""
    usage = usage_units(_get(resp, "usage"))
    status = _get(resp, "status")
    if status == "failed":  # the provider reports the response itself failed
        code = _get(_get(resp, "error"), "code")
        raise ModelFailure("provider_failed", usage, detail=_code(code))
    output = _get(resp, "output") or []
    calls, texts = [], []
    for item in output:
        kind = _get(item, "type")
        if kind == "function_call":
            try:
                args = json.loads(_get(item, "arguments") or "{}")
            except json.JSONDecodeError:
                raise ModelFailure("bad_tool_arguments", usage) from None
            calls.append(FunctionCall(_get(item, "call_id"), _get(item, "name"), args))
        elif kind == "message":
            for part in _get(item, "content") or []:
                if _get(part, "type") == "output_text":
                    texts.append(_get(part, "text") or "")
    if status == "incomplete":
        # cut short (e.g. the output token limit, reasoning included): a partial
        # answer is never shown as if complete; complete tool calls may still proceed
        why = _code(_get(_get(resp, "incomplete_details"), "reason"))
        if texts or not calls:
            raise ModelFailure("incomplete", usage, detail=why)
    return ModelStep(
        text="".join(texts).strip() or None,
        calls=tuple(calls),
        usage=usage,
    )


def _get(obj, key):
    if obj is None:
        return None
    return obj.get(key) if isinstance(obj, dict) else getattr(obj, key, None)


def _code(value) -> str | None:
    """A provider status code, reduced to a short identifier safe to log."""
    if value is None:
        return None
    text = "".join(ch for ch in str(value) if ch.isalnum() or ch in "_-.")
    return text[:40] or None


def is_offline(model) -> bool:
    """Positive identification of a model that cannot contact a provider: the exact
    :class:`ScriptedModel`, or the Responses adapter over a registered offline transport."""
    if type(model) is ScriptedModel:
        return True
    if type(model) is OpenAIConversationModel:
        from diski9.research_service.authorisation import _OFFLINE_TRANSPORTS, _sdk_module

        ct = type(model.client)
        return ct in _OFFLINE_TRANSPORTS and not _sdk_module(ct)
    return False


__all__ = [
    "REASONING_EFFORT",
    "SERVICE_TIER",
    "FunctionCall",
    "ModelFailure",
    "ModelStep",
    "OpenAIConversationModel",
    "ScriptedModel",
    "StreamSink",
    "is_offline",
    "responses_tools",
    "usage_units",
]
