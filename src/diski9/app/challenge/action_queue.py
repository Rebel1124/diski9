"""Sequential selection-action queue for the Weekly Challenge builder and the Match Lab
selection panel (CP9.6, defect found by CI 229; design
``docs/architecture/phase9_cp96/builder_rapid_selection_design.md``).

The defect: every action read the working state from the ``ch-session`` store and wrote
the new state back. A tap sent before the previous response arrived carried the state
without the previous pick, and its response replaced it (lost picks; for a signed-in
participant the stale selections were also saved).

The correction, in two parts:

1. **Capture in the browser** (:data:`CAPTURE_JS`). Each selection tap is appended at
   once to the in-memory queue ``ch-intents`` as an **idempotent operation**: a tap on
   an outcome becomes "add" or "remove" according to the selection the participant sees
   at that moment (the acknowledged selections with the earlier queued operations
   applied). Replaying an operation whose outcome is unknown therefore cannot reverse
   it. Taps are recognised by each button's click count, so a repeated tap is never
   folded into one. Every operation carries the mode and round it was made in.
2. **Apply on the server, one request at a time** (:func:`apply_intents`). The reducer
   is triggered by the queue and applies, in order, every operation newer than the
   session's ``applied`` mark, through the existing ``account_action`` (unchanged
   rules, validation, authorisation and persistence). Requests are serialised with the
   ML-01 gate (``ch-gate``): Dash holds a new request until the previous response has
   been applied, so each starts from the current state.

The server never writes the queue, so an acknowledgement can never remove an operation
captured meanwhile: the browser prunes only what ``applied`` covers.

Recovery: after a request that failed or whose response was lost, the operations stay
in the queue (``applied`` did not move) and the status line says so after
:data:`STUCK_MS` and offers "Try again". Replaying them is safe because they are
idempotent and are re-applied, in order, to the last state this tab acknowledged; a
signed-in participant's save from that state is accepted only as this tab's own newer
save (``save_decision``), so another device's change is still reported as a conflict.
"""

from __future__ import annotations

import logging

log = logging.getLogger(__name__)

# button type -> queued operation. ``pick`` is resolved in the browser to add/remove.
QUEUED = {
    "pick": "toggle",
    "labpick": "add",
    "remove": "remove",
    "labremove": "remove",
    "labreplace": "ask_replace",
    "confirmreplace": "replace",
    "clear": "clear",
}
STUCK_MS = 10_000  # no acknowledgement after this long: explain and offer "Try again"

NOT_APPLIED_CONTEXT = ("A change made before the round or mode changed was not applied. "
                       "Please check your portfolio.")  # fmt: skip
NOT_APPLIED_ERROR = "A change could not be applied. Please check your portfolio and try again."
CHECK_FIRST = ("Your latest changes have just been applied. Please check your portfolio "
               "before you continue.")  # fmt: skip
STILL_PENDING = "Your latest changes are still being applied. Please wait a moment."

# The capture callback: Inputs are the n_clicks of every queued button type (pattern
# ALL), then State ch-intents and State ch-session. ``inputs_list`` carries each
# button's id and count, so taps are found by comparing counts, not by the trigger list.
CAPTURE_JS = """function() {
    const C = window.dash_clientside, cx = C.callback_context;
    const n = arguments.length, q0 = arguments[n - 2] || {}, s = arguments[n - 1] || {};
    const OPS = %(ops)s;
    const applied = s.applied || 0;
    const q = {seq: Math.max(q0.seq || 0, applied), seen: Object.assign({}, q0.seen || {}),
               items: (q0.items || []).filter(function (it) { return it.seq > applied; }),
               multi: q0.multi || 0};
    const keyOf = function (id) {
        return JSON.stringify(Object.keys(id).sort().reduce(function (o, k) {
            o[k] = id[k]; return o; }, {}));
    };
    // the selection as the participant sees it: acknowledged, plus queued operations
    const view = new Set(s.selections || []);
    const fx = function (k) { return String(k).split('|')[0]; };
    const play = function (it) {
        if (it.op === 'add') { view.add(it.k); }
        else if (it.op === 'remove') { view.delete(it.k); }
        else if (it.op === 'clear') { view.clear(); }
        else if (it.op === 'replace') {
            Array.from(view).forEach(function (k) { if (fx(k) === fx(it.k)) view.delete(k); });
            view.add(it.k);
        }
    };
    q.items.forEach(play);
    const ctx = {mode: s.mode || null, round: s.round_id || null};
    let added = 0;
    (cx.inputs_list || []).forEach(function (group) {
        (Array.isArray(group) ? group : [group]).forEach(function (inp) {
            if (!inp || !inp.id || typeof inp.id !== 'object') { return; }
            const key = keyOf(inp.id), now = inp.value || 0, was = q.seen[key] || 0;
            q.seen[key] = now;
            if (now <= was) { return; }  // re-rendered (count back to 0) or unchanged
            for (let i = was; i < now; i++) {
                let op = OPS[inp.id.t];
                if (!op) { continue; }
                if (op === 'toggle') { op = view.has(inp.id.k) ? 'remove' : 'add'; }
                const it = {seq: ++q.seq, at: Date.now(), t: inp.id.t, op: op,
                            k: inp.id.k === undefined ? null : inp.id.k, ctx: ctx};
                play(it); q.items.push(it); added++;
            }
        });
    });
    if (!added) { return C.no_update; }
    if (added > 1) { q.multi++; }  // several taps seen by one call (diagnostic)
    window.__d9Queue = q;  // read-only diagnostic handle (tests)
    return q;
}""".replace("%(ops)s", "{" + ",".join(f'"{k}":"{v}"' for k, v in QUEUED.items()) + "}")

# The ML-01 gate: written whenever ch-session changes; an input of the reducer, so Dash
# holds a new reducer request until the previous one's state has been applied.
GATE_JS = "function(s) { return Date.now(); }"

# Status line (and the beforeunload / review guard flags). Settled only when every
# queued operation is acknowledged and the builder has rendered that state.
STATUS_JS = """function(q, s, rendered, tick) {
    const C = window.dash_clientside;
    const applied = (s && s.applied) || 0;
    const items = ((q && q.items) || []).filter(function (it) { return it.seq > applied; });
    const drawn = (rendered === null || rendered === undefined) ? applied : rendered;
    const waiting = items.length + (drawn < applied ? 1 : 0);
    document.body.dataset.d9pending = String(items.length);
    window.__d9Pending = items.length > 0;
    const oldest = items.length ? Math.min.apply(null, items.map(function (it) {
        return it.at; })) : Date.now();
    const mode = !waiting ? 'idle'
        : (Date.now() - oldest < (window.__d9StuckMs || %(stuck)d) ? 'updating' : 'stuck');
    // redraw only when the line changes: redrawing "Try again" on every tick would
    // mount a new button (and a reducer request) each time
    if (mode === window.__d9StatusMode) { return [C.no_update, C.no_update, mode === 'idle']; }
    window.__d9StatusMode = mode;
    if (mode === 'idle') { return ['', 'ch-qstatus', true]; }
    if (mode === 'updating') {
        return ['Updating your selections\\u2026', 'ch-qstatus on', false];
    }
    return [[
        'Your latest changes have not been confirmed yet, but they have not been lost. ',
        {namespace: 'dash_html_components', type: 'Button',
         props: {id: {t: 'qretry', i: 0}, n_clicks: 0, children: 'Try again',
                 className: 'ch-btn small ghost'}}
    ], 'ch-qstatus on stuck', false];
}""".replace("%(stuck)d", str(STUCK_MS))


def review_blocked(action: str, arg, changed: bool) -> bool:
    """Review and final submission wait when the portfolio changed in the same request:
    the participant has not seen it yet. Never auto-submitted (owner requirement)."""
    return changed and (action == "submit" or (action == "nav" and arg == "review"))


def pending_items(queue: dict | None, state: dict | None) -> list[dict]:
    """The queued operations not yet covered by the session's ``applied`` mark, in
    order (never trusting the order the browser sent them in)."""
    applied = int((state or {}).get("applied") or 0)
    items = [it for it in (queue or {}).get("items") or [] if int(it.get("seq") or 0) > applied]
    return sorted(items, key=lambda it: int(it["seq"]))


def _context_ok(state: dict, it: dict) -> bool:
    """The operation was made in the mode and round the state is now in. An operation
    from before the state had a round (a fresh tab) applies to the round it got."""
    want = it.get("ctx") or {}
    mode, rnd = state.get("mode") or None, state.get("round_id") or None
    if want.get("mode") and mode and want["mode"] != mode:
        return False
    return not (want.get("round") and rnd and want["round"] != rnd)


def combine(flashes: list[dict]) -> dict | None:
    """One flash for a batch: a save problem (with its recovery) first, then a pending
    replacement question if it came last, otherwise every warning (deduplicated) so a
    refused operation is never hidden behind a later one."""
    flashes = [f for f in flashes if f and f.get("text")]
    if not flashes:
        return None
    for f in flashes:
        if f.get("recover"):
            return f
    if flashes[-1].get("kind") == "confirm":
        return flashes[-1]
    warns = list(dict.fromkeys(f["text"] for f in flashes if f.get("kind") == "warn"))
    if len(warns) > 1:
        return {"text": " ".join(warns), "kind": "warn"}
    return next((f for f in reversed(flashes) if f.get("kind") == "warn"), flashes[-1])


def apply_intents(service, state, items, *, act, lab_allowed: bool):
    """Apply queued operations in order with ``act`` (the reducer's ``account_action``).
    Returns ``(state, flashes)``; the state's ``applied`` mark covers every operation
    seen, applied or refused, so none is retried silently."""
    from . import pages

    s = state
    flashes: list[dict] = []
    last = int((state or {}).get("applied") or 0)
    for it in items:
        last = max(last, int(it["seq"]))
        op, key, origin = it.get("op"), it.get("k"), it.get("t")
        cur = pages.normal_state(s)
        if not _context_ok(cur, it):
            flashes.append({"text": NOT_APPLIED_CONTEXT, "kind": "warn"})
            continue
        if origin in ("labpick", "labremove", "labreplace", "confirmreplace") and not lab_allowed:
            from .callbacks import LATEST_REFUSED

            flashes.append({"text": LATEST_REFUSED, "kind": "warn"})
            continue
        if op == "add" and key in cur["selections"]:
            continue  # already selected: an "add" is idempotent (replay-safe)
        if op == "remove" and key not in cur["selections"]:
            continue  # already absent
        action = {"add": "pick", "remove": "remove", "replace": "replace",
                  "ask_replace": "ask_replace", "clear": "clear"}.get(op)  # fmt: skip
        if action is None:
            continue
        try:
            s, flash = act(service, s, action, key, None)
        except Exception:  # noqa: BLE001 - reported to the participant, never retried
            log.exception("selection operation could not be applied")
            flashes.append({"text": NOT_APPLIED_ERROR, "kind": "warn"})
            continue
        if flash:
            flashes.append(flash)
    s = dict(s or {})
    s["applied"] = last
    return s, flashes
