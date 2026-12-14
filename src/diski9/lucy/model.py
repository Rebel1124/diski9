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
        self, instructions: str, items: list[dict], tools: list[dict], *, final: bool = False
    ) -> ModelStep:
        self.calls.append(
            {
                "instructions": instructions,
                "items": list(items),
                "tools": [t["name"] for t in tools],
                "final": final,
            }
        )
        if callable(self.script):
            out = self.script(instructions, items, tools)
        else:
            if not self.script:
                raise ModelFailure("script_exhausted")
            out, self.script = self.script[0], list(self.script[1:])
        if isinstance(out, BaseException):
            raise out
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


def usage_units(usage) -> dict:
    """Responses usage object (or dict) -> pricing units."""
    if usage is None:
        return {}
    get = (
        (lambda k: usage.get(k)) if isinstance(usage, dict) else (lambda k: getattr(usage, k, None))
    )
    inp, out = get("input_tokens") or 0, get("output_tokens") or 0
    details = get("input_tokens_details")
    cached = 0
    if details is not None:
        cached = (
            details.get("cached_tokens")
            if isinstance(details, dict)
            else getattr(details, "cached_tokens", 0)
        ) or 0
    units = {"openai_input": int(inp) - int(cached), "openai_output": int(out)}
    if cached:
        units["openai_cached_input"] = int(cached)
    return units


@dataclass
class OpenAIConversationModel:
    """Responses API with application function tools. ``client`` is an OpenAI client (or
    a registered offline transport in tests)."""

    client: object
    model: str = "gpt-6.2-sol"
    max_output_tokens: int = 700
    timeout_s: float = 45.0
    name: str = "openai"

    def respond(
        self, instructions: str, items: list[dict], tools: list[dict], *, final: bool = False
    ) -> ModelStep:
        """``final``: the turn's last permitted call (CP9.7 Stage 4C, R-4C-5). The tools are
        still listed, so the cached prefix is unchanged, but the model may not call one
        (``tool_choice`` ``none``): it answers from the results it already has."""
        payload = {
            "model": self.model,
            "instructions": instructions,
            "input": items,
            "tools": responses_tools(tools),
            "max_output_tokens": self.max_output_tokens,
            "store": False,
        }
        if final:
            payload["tool_choice"] = "none"
        try:
            resp = self.client.with_options(timeout=self.timeout_s).responses.create(**payload)
        except Exception as exc:  # noqa: BLE001 - provider errors become a failure code
            raise ModelFailure(f"provider_error:{type(exc).__name__}") from None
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
    "FunctionCall",
    "ModelFailure",
    "ModelStep",
    "OpenAIConversationModel",
    "ScriptedModel",
    "is_offline",
    "responses_tools",
    "usage_units",
]
