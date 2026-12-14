"""Scripted demonstration replies for the CP9.6-D workspace (offline, no AI).

A deterministic stand-in for the language model so the workspace, the tool loop, match
switching, budget accounting and error handling can be shown and tested without any
provider call. It reads the owner's message, asks the trusted registry for the read-only
tools a real model would use (ratings, recent matches, head-to-head, fixture facts,
league table), and writes a short reply from what those tools return - so every figure
it quotes is the application's. It is labelled "scripted demo replies" in the workspace.

It is not Lucy's intelligence: the real conversation model (CP9.6-F, separately
authorised) receives the same instructions, context and tools.
"""

from __future__ import annotations

import json
import re
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from .model import FunctionCall, ModelStep, ScriptedModel

DEMO_LABEL = "Scripted demo replies (offline, no AI)"


def _usage(items: list, text: str) -> dict:
    """A plausible token count so the demo exercises settlement (about 4 chars a token)."""
    size = sum(len(json.dumps(i, default=str)) for i in items)
    return {"openai_input": 1_800 + size // 4, "openai_output": 60 + len(text) // 4}


def _last_user(items: list) -> tuple[str, int]:
    for i in range(len(items) - 1, -1, -1):
        it = items[i]
        if it.get("role") == "user":
            return str(it.get("content", "")), i
    return "", -1


def _context(items: list) -> dict:
    for it in items:
        c = it.get("content")
        if it.get("role") == "developer" and isinstance(c, str) and c.startswith("Application"):
            try:
                return json.loads(c.split(":", 1)[1])
            except (IndexError, json.JSONDecodeError):
                return {}
    return {}


def _has(text: str, *words) -> bool:
    return any(re.search(rf"\b{w}", text) for w in words)


def _plan(text: str, tools: set, ctx: dict) -> list[tuple[str, dict]]:
    """Which read-only tools a real model would reasonably call for this message."""
    m = ctx.get("match_in_context") or {}
    t = text.lower()
    calls = []
    if _has(
        t,
        "power",
        "tempo",
        "rating",
        "strong",
        "stronger",
        "who's better",
        "shortlist",
        "screen",
        "worth",
        "goals market",
        "over 2.5",
        "btts",
    ):
        calls.append(("team_ratings", {}))
    if _has(t, "head.to.head", "h2h", "met", "meetings", "history between", "last time"):
        calls.append(("head_to_head", {"limit": 5}))
    if _has(t, "form", "recent", "last five", "last 5", "results"):
        for side in ("home_team", "away_team"):
            if m.get(side):
                calls.append(
                    (
                        "team_matches",
                        {"team_id": m[side]["team_id"], "direction": "previous", "limit": 5},
                    )
                )
    if _has(t, "research", "finding", "discuss", "team news", "injur", "what did you find",
            "news", *DISAGREE, *WHAT_IF):  # fmt: skip
        calls.append(("research_findings", {}))
    if _has(t, "table", "standing", "position", "league place"):
        calls.append(("standings", {"team_id": None}))
    if _has(t, "kick", "when", "venue", "rest", "schedule", "fixture congestion", "tired"):
        calls.append(("fixture_facts", {}))
    return [(n, a) for n, a in calls if n in tools]


DISAGREE = ("disagree", "underplay", "overplay", "too much", "too little", "don't think",
            "do not think", "you're wrong", "not convinced")  # fmt: skip
POWER_WORDS = ("power", "tempo", "rating", "strong", "stronger", "who's better")
SAST = ZoneInfo("Africa/Johannesburg")  # the application's user-facing time zone


def local_kickoff(kickoff: str) -> str:
    """Kick-off in the application's user-facing convention (as the Match Lab shows it)."""
    try:
        dt = datetime.fromisoformat(str(kickoff).replace("Z", "+00:00"))
    except ValueError:
        return str(kickoff)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(SAST).strftime("%a %d %b, %H:%M") + " SAST"


def _names(ctx: dict) -> tuple[str, str]:
    m = ctx.get("match_in_context") or {}
    return (m.get("home_team") or {}).get("name", "the home side"), (m.get("away_team") or {}).get(
        "name", "the away side"
    )


def _ratings_reply(r: dict, ctx: dict) -> list[str]:
    """Football meaning first: who is stronger, what the venue does, what to expect; one or
    two of the application's figures; the detail is offered, not recited."""
    if r.get("status") != "ok":
        return [f"I couldn't get the ratings for this one: {r.get('message', 'not available')}."]
    home, away = _names(ctx)
    mu = r.get("matchup") or {}
    if r.get("numbers") and mu.get("available"):
        v = mu.get("values") or {}
        fav = {"home": home, "away": away}.get(mu.get("favoured_before_venue") or "")
        diff = mu.get("power_difference")
        if diff == "evenly_matched" or not fav:
            fav = None
            first = "There's not much between them on quality - they're evenly matched on Power."
        elif "power_difference" in (mu.get("borderline") or []):
            first = f"{fav} are the stronger side on Power, though not by a big margin."
        else:
            size = "a clear" if diff == "clear_power_edge" else "a big"
            first = f"{fav} are the stronger side, with {size} edge on Power."
        out = [first]
        try:
            lh, la = float(v["lambda_home"]), float(v["lambda_away"])
        except (KeyError, TypeError, ValueError):
            lh = la = None
        if lh is not None:
            lead = home if lh > la else away
            goals = f"the model has {home} on {lh:.2f} goals and {away} on {la:.2f}"
            if abs(lh - la) < 0.08:
                out.append(f"Once home advantage is added it's very even: {goals}.")
            elif fav and lead != fav:
                out.append(f"But home advantage tips it back the other way: {goals}.")
            elif not fav and abs(lh - la) >= 0.3:
                out.append(f"Home advantage makes the difference: {goals}.")
            else:
                out.append(f"With the venue included, {goals}.")
        tempo = mu.get("matchup_tempo_effect")
        total = mu.get("fixture_total")
        t_words = {
            "negligible": "Tempo won't change much here",
            "modest": "Tempo nudges the goals a little",
            "notable": "Tempo makes a real difference to the goals here",
        }.get(tempo)
        g_words = {
            "typical": "a fairly typical game for goals in this league",
            "higher_scoring": "a higher-scoring game than usual for this league",
            "lower_scoring": "a lower-scoring game than usual for this league",
        }.get(total)
        if t_words and g_words:
            out.append(f"{t_words}, and it looks like {g_words}.")
        out.append("Want me to unpack the Power and Tempo detail, or look at recent form?")
        return out
    # State C (words only): the qualitative descriptions, no figures
    out = []
    for team in (r.get("league") or {}).get("teams", []):
        if team.get("team_name") in (home, away):
            out.append(f"{team['team_name']}: {team['power'].lower()}; {team['tempo'].lower()}.")
    if not out:
        out.append(
            f"I don't have a Power and Tempo description for {home} or {away} in the stored data."
        )
    out.append(
        "There's no model estimate for this match, so I'll describe the teams rather than "
        "put numbers on them."
    )
    return out


def _research_reply(r: dict, ctx: dict, *, disagree: bool = False) -> list[str]:
    """Discuss the owner's research: the football first, then the change, then an
    invitation to challenge it (agreement is the owner's own action). When the owner
    disagrees, point to the formal route rather than quietly changing anything."""
    if r.get("status") != "ok":
        return [
            "I haven't researched this match yet. If you'd like me to, use Analyse Match - "
            "it's a paid investigation, so I'll ask you to confirm first."
        ]
    based = (r.get("based_on") or {}).get("research", "my research")
    if disagree:
        return [
            f"Fair challenge. What I said rests on {based.lower()}, and I won't change it "
            "in passing.",
            "Tell me the change you have in mind (which area, and the value if you have "
            "one) and ask me to reconsider: that starts a formal reassessment automatically "
            "after my reply, a small separate paid check. If your argument rests on the "
            "research evidence, I can propose a "
            "formal revision for you to approve or decline; otherwise it stays as part of "
            "our discussion.",
        ]
    out = [r.get("summary") or "Here's what my research found."]
    eg = r.get("estimated_goals")
    home, away = _names(ctx)
    if eg:
        moved = [
            f"{home if side == 'home' else away} from {v['before']} to {v['after']}"
            for side, v in eg.items()
            if v["before"] != v["after"]
        ]
        if moved:
            out.append("That moves the estimated goals for " + " and ".join(moved) + ".")
    pending = (r.get("what_could_change_it") or {}).get("pending_revisions") or []
    if pending:
        out.append("There's a revision waiting for your decision in the research panel.")
    out.append(
        "Does that match what you're seeing? If you think I've over- or under-played it, "
        "tell me why and we can look again."
    )
    return out


def _unavailable_ratings(ctx: dict) -> str:
    """Asked about Power and Tempo where the research state offers no ratings: say so,
    plainly, and what can still be discussed (never invent ratings)."""
    m = ctx.get("match_in_context") or {}
    tools = set(ctx.get("tools_available") or [])
    offered = (
        ("team_matches", "recent form"),
        ("head_to_head", "head-to-head"),
        ("fixture_facts", "the fixture details"),
        ("standings", "the league table"),
    )
    still = [w for t, w in offered if t in tools]
    can = ", ".join(still[:-1]) + (" and " + still[-1] if len(still) > 1 else "".join(still))
    return (
        f"I can't give you a Power and Tempo comparison for {m.get('match', 'this match')}: "
        "there's no model estimate or market starting point stored for it, so the ratings "
        "aren't available and I won't guess them. "
        + (f"I can still go through {can}. Shall I start with recent form?" if can else "")
    ).strip()


def _compose(text: str, outputs: list[tuple[str, dict]], ctx: dict) -> str:
    m = ctx.get("match_in_context") or {}
    t = text.lower()
    parts: list[str] = []
    if _has(t, "certain", "banker", "sure thing", "can't lose", "guaranteed", "lock"):
        parts.append(
            "Careful - nothing here is a sure thing. A likely winner can still be "
            "poor value, so let's look at what the numbers actually say."
        )
    for name, r in outputs:
        if name == "team_ratings":
            parts += _ratings_reply(r, ctx)
        elif name == "head_to_head":
            d = r.get("data") or {}
            s = d.get("summary_for_team_a") or {}
            if r.get("status") == "ok" and s.get("played"):
                parts.append(
                    f"They've met {s['played']} times in the stored leagues: "
                    f"{d['team_a']} won {s['won']}, drew {s['drawn']} and lost "
                    f"{s['lost']}. Older meetings say less about this season, so I "
                    "wouldn't lean on them much."
                )
            else:
                parts.append("There are no earlier meetings in the stored leagues.")
        elif name == "team_matches" and r.get("status") == "ok":
            d = r["data"]
            res = " ".join(x["result"] for x in d["matches"] if x.get("result"))
            parts.append(f"{d['team']}'s last {len(d['matches'])}: {res} (most recent first).")
        elif name == "standings":
            if r.get("status") == "ok":
                parts.append("I've checked the league table.")
            else:
                parts.append(
                    "There's no official league table stored for this season, so "
                    "I'd go by the ratings and recent results instead."
                )
        elif name == "research_findings":
            parts += _research_reply(r, ctx, disagree=_has(t, *DISAGREE))
        elif name == "fixture_facts" and r.get("status") == "ok":
            d = r["data"]
            parts.append(
                f"{d['home_team']} v {d['away_team']} kicks off {local_kickoff(d['kickoff'])}."
            )
    asked = {n for n, _ in outputs}
    if _has(t, *POWER_WORDS) and "team_ratings" not in asked and m:
        parts.append(_unavailable_ratings(ctx))
    if not parts:
        if not m:
            return (
                "Hi! Pick a match on the right (or use Ask Lucy in the Match Lab) and "
                "I'll dig into it with you - ratings, recent form, head-to-head, the "
                "lot."
            )
        return (
            f"Happy to talk about {m.get('match')}. Ask me about Power and Tempo, recent "
            "form, head-to-head or the fixture itself, and I'll check the data."
        )
    if "team_matches" in asked and "team_ratings" not in asked:
        parts.append(
            "Form is already part of the model's numbers, so I'd use it as "
            "context rather than a reason to change anything."
        )
    return " ".join(parts)


_XG = re.compile(r"([+\-\u2212]?\d\.\d{1,2})")
REPLACE_WORDS = ("instead", "should be", "rather than", "replace")
ADD_WORDS = ("also", "in addition", "another", "on top", "extra")
ASK_WORDS = ("reassess", "reconsider", "factor", "change it", "should be", "instead")


def _draft_args(text: str, research: dict) -> dict | None:
    """A concrete, reassessable point (a value and a request to reconsider), mapped onto
    the research the owner is discussing; anything vaguer gets a conversational answer."""
    t = text.lower()
    m = _XG.search(text)
    if m is None or not _has(t, *ASK_WORDS):
        return None
    factors = (research or {}).get("factors") or []
    if not factors:
        return None
    f = next((x for x in factors if x.get("area", "").split(" ")[0].lower() in t), factors[0])
    value = m.group(1).replace("\u2212", "-")
    sem = "add" if _has(t, *ADD_WORDS) and not _has(t, *REPLACE_WORDS) else "replace"
    cur = float(f.get("value") or 0)
    up = float(value) > (cur if sem == "replace" else 0)
    return {
        "area": f.get("category") or "squad",
        "side": f.get("side") or "home",
        "semantics": sem,
        "direction": "up" if up else "down",
        "value": value,
        "point": text.strip()[:400],
        "kind": None,
        "source": None,
        "condition": None,
        "reconsideration": None,
        "new_reasoning": None,
        # Stage 4C (R-4C-4): only an explicit request to try the point again
        "retry_requested": True if _has(t, "try again", "try it again", "try that again") else None,
    }


WHAT_IF = ("what if", "what would", "suppose", "imagine", "hypothetically")


def _scenario_args(text: str, research: dict) -> dict | None:
    """R4: a hypothetical number ("what if City's ... were -0.10?"): the owner's scenario,
    never a reassessment."""
    t = text.lower()
    m = _XG.search(text)
    if m is None or not _has(t, *WHAT_IF):
        return None
    factors = (research or {}).get("factors") or []
    if not factors:
        return None
    f = next((x for x in factors if x.get("area", "").split(" ")[0].lower() in t), factors[0])
    sem = "add" if _has(t, *ADD_WORDS) and not _has(t, *REPLACE_WORDS) else "replace"
    return {"area": f.get("category") or "squad", "side": f.get("side") or "home",
            "semantics": sem, "value": m.group(1).replace("\u2212", "-")}  # fmt: skip


def demo_policy(instructions: str, items: list[dict], tools: list[dict]) -> ModelStep:
    text, at = _last_user(items)
    ctx = _context(items)
    after = items[at + 1 :] if at >= 0 else []
    outputs = []
    names = {}
    for it in after:
        if it.get("type") == "function_call":
            names[it["call_id"]] = it["name"]
        elif it.get("type") == "function_call_output":
            try:
                outputs.append((names.get(it["call_id"], ""), json.loads(it["output"])))
            except json.JSONDecodeError:
                outputs.append((names.get(it["call_id"], ""), {"status": "unavailable"}))
    if not after:  # first step of the turn: decide which tools to consult
        plan = _plan(text, {t["name"] for t in tools}, ctx)
        if plan:
            calls = tuple(FunctionCall(f"call_{i}", n, a) for i, (n, a) in enumerate(plan))
            return ModelStep(calls=calls, usage=_usage(items, ""))
    names_done = {n for n, _ in outputs}
    research = next((r for n, r in outputs if n == "research_findings"), None)
    available = {t["name"] for t in tools}
    if ("explore_scenario" in available and "explore_scenario" not in names_done
            and research and research.get("status") == "ok"):  # fmt: skip
        sargs = _scenario_args(text, research)
        if sargs is not None:
            return ModelStep(calls=(FunctionCall("call_scn", "explore_scenario", sargs),),
                             usage=_usage(items, ""))  # fmt: skip
    scenario = next((r for n, r in outputs if n == "explore_scenario"), None)
    if scenario is not None:
        if scenario.get("status") == "ok":
            eg, p = scenario["estimated_goals"], scenario["probabilities_percent"]
            reply = (f"Here's your scenario ({scenario['change']}): estimated goals "
                     f"{eg['home']} to {eg['away']}, so home {p['home']}%, draw "
                     f"{p['draw']}%, away {p['away']}%. That's your number, not mine: "
                     "I'd still keep my own estimate unless you'd like me to reconsider "
                     "it.")  # fmt: skip
        else:
            reply = f"I can't calculate that one: {scenario.get('message')}"
        return ModelStep(text=reply, usage=_usage(items, reply))
    if ("draft_challenge" in available and "draft_challenge" not in names_done
            and research and research.get("status") == "ok"):  # fmt: skip
        args = _draft_args(text, research)
        if args is not None:
            return ModelStep(calls=(FunctionCall("call_draft", "draft_challenge", args),),
                             usage=_usage(items, ""))  # fmt: skip
    reply = _compose(text, outputs, ctx)
    drafted = next((r for n, r in outputs if n == "draft_challenge"), None)
    if drafted is not None:
        if drafted.get("status") == "ok":
            reply = ("That's a fair challenge. Let me take a proper look at it against my "
                     "research; I'll come back to you in a moment.")  # fmt: skip
        elif drafted.get("reason") == "unanswered":
            reply = "That earlier point is still waiting, so I'll try it again now."
        elif drafted.get("for_lucy"):  # K-9 guard: the plain words, said as they are
            reply = drafted.get("message")
        else:
            reply = f"Before I can reassess that: {drafted.get('message')}"
    return ModelStep(text=reply, usage=_usage(items, reply))


def demo_model(delay_s: float = 0.0) -> ScriptedModel:
    """``delay_s`` paces each scripted reply so the loading state is visible in the demo."""
    if delay_s <= 0:
        return ScriptedModel(demo_policy, name="demo", model="scripted-demo")

    def paced(instructions, items, tools):
        import time

        time.sleep(delay_s)
        return demo_policy(instructions, items, tools)

    return ScriptedModel(paced, name="demo", model="scripted-demo")


__all__ = ["DEMO_LABEL", "demo_model", "demo_policy"]
