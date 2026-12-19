/* Lucy Talk client (CP9.8 Stage B, Voice Foundation). Loaded only when Talk is offered
   (live mode with voice switched on). The text client (lucy_live.js) stays text-only.

   - Start: POST /lucy/session {mode: "talk"} (the server checks the signed-in owner, the
     voice entitlement, that Talk is switched on and that voice prices are approved), join
     the Talk room, ask the worker to start listening (it reserves a recognition block
     first), then publish the microphone with echo cancellation, noise suppression and
     automatic gain. A refusal shows its reason; nothing is published.
   - Mute: stops publishing the microphone and tells the worker (audio input off).
   - Stop: silences Lucy's current reply only; her analysis still finishes and shows.
   - End: ends Talk (the worker settles its voice reservations) and leaves the room.
   - States arrive from the worker on "lucy.voice" (content-free) and are shown in every
     [data-lucy-talk-state] element; replies arrive on "lucy.reply" and redraw the
     conversation exactly as Chat replies do.
   - Renewal: about RENEW_MARGIN_S before the handoff expires, POST /lucy/session/renew
     (signed-in owner and Talk re-checked) and hand the renewed handoff to the worker over
     RPC, without leaving the room. If renewal is refused, Talk stops when the handoff
     expires; nothing is retried automatically.
   - While Talk is connected, typed messages go through the same room (one lock for typed
     and spoken turns).
   - Playout probe (Gate L1 timeline): two loudness meters, on the microphone and on Lucy's
     audio as this browser plays it, time (a) the end of the owner's speech to Lucy becoming
     audible and (b) the owner starting to speak over Lucy to Lucy going silent. Only those
     two numbers are sent to the worker ("lucy.playout"); no audio, level or text leaves the
     page. Threshold-based and approximate (echo or background noise can move them); they
     are the only measures of what was actually heard, and are labelled browser_*.
   - Selected match (CP9.8 C1): on start, after a renewal and whenever the page's match
     changes, the page sends {kind: match|none|pending, fixture_id, seq} on "lucy.context";
     the worker validates and acknowledges it. Talk does not start until the match (or "no
     match") is acknowledged; a refusal is shown, never silently replaced by an older match.
   - Live captions (CP9.8 C4): LiveKit's own transcription events ("lk.transcription", no
     extra provider call) are drawn in the Talk panel as they arrive - the owner's words
     provisionally while speaking (replaced in place, then final), Lucy's in step with her
     voice. Only this room's agent and this browser's own identity are accepted; anything
     else, or anything after the room has ended, is ignored. Captions live in the page only:
     never stored, logged or sent anywhere, and cleared when Talk ends.
   - Lucy's final reply for a spoken turn ("lucy.reply", channel "voice") is held until her
     speech for that turn has finished playing (or was cut off), then drawn in the
     conversation from the saved history (with its cards), and that turn's captions are
     removed, so nothing appears twice. When she was interrupted, her caption keeps only what
     was heard, marked as interrupted; the conversation shows the saved reply with the
     "interrupted here" record (the heard-versus-generated policy).
   - K5 (one conversation): the live words are chat bubbles in the conversation itself
     (".lucy-live-bubbles", directly under the saved transcript), the owner's dimmed while
     provisional; when the saved exchange is drawn its live bubbles are removed - including
     an interrupted reply, whose saved form shows the heard part with the unspoken rest
     collapsed - so nothing appears twice. The orb ([data-lucy-orb]) and its words
     ([data-lucy-orb-label]) follow the worker's state and detail only (plus "hearing you"
     while this browser's own words are being recognised); the paused banner offers Resume
     (exactly "go on"), and Wait pauses like saying "wait". */
(function () {
  "use strict";
  var room = null;
  var connecting = null;  // the room being joined (before it is current)
  var meta = null;
  var renewTimer = null;
  var muted = false;
  var RENEW_MARGIN_S = 90;
  var AGENT_WAIT_MS = 20000;
  var waiting = {};
  var counter = 0;
  var MSG = {
    start: "Talk couldn't start. Nothing was recorded and nothing was charged. Chat still works.",
    refused: "Talk isn't available right now. Chat still works.",
    mic: "Your microphone isn't available. Check the browser's permission, then try again.",
    renew: "Talk couldn't be renewed, so it will stop shortly. Start it again to carry on.",
    context: "Lucy couldn't confirm which match is selected. Choose the match again, or " +
      "start Talk again.",
    noMatch: "No match is selected, so Lucy is talking generally and this conversation " +
      "isn't saved to a match.",
    resume: "She can carry on from ",
    disconnected: "Talk was disconnected. Nothing more is being heard. Start talking again " +
      "to carry on, or type below."
  };
  var ctxSeq = 0;
  var ctxSent = null;
  var ctxAcked = null;
  var ctxTimer = null;
  var ctxObserver = null;
  var CTX_DEBOUNCE_MS = 150;
  var caps = {};  // "you:<segment>" | "lucy:<segment>" -> {el, text, final, stream}
  var capOrder = [];
  var MAX_CAPTIONS = 8;
  var held = [];  // voice replies waiting for their playback to finish
  var HOLD_MAX_MS = 120000;
  var HOLD_QUIET_MS = 1500;
  var lastState = "off";
  var played = {};  // turn -> "done" | "interrupted"
  var capSerial = 0;
  var lastDetail = "off";
  var lastReason = null;  // WP-E: why Talk last stopped (an idle limit shows as "Talk off")
  var paused = null;  // "stop" | "wait" while the worker says so
  var ORB_LABELS = {idle: "Ready", listening: "Listening", recognising: "Hearing you",
    holding: "Still listening", off: "Talk off",
    thinking: "Thinking", checking: "Checking the data", preparing: "Getting ready to speak",
    speaking: "Speaking", "paused-stop": "Stopped", "paused-wait": "Waiting",
    interrupted: "Interrupted", muted: "Microphone muted", unavailable: "Talk unavailable",
    disconnected: "Disconnected", failed: "Something went wrong"};
  var PAUSED_TEXT = {
    stop: "Lucy has stopped. Press Resume or say \u201cgo on\u201d to hear the rest, or ask " +
      "something new.",
    wait: "Lucy is waiting. Press Resume or say \u201cgo on\u201d when you're ready, or say " +
      "\u201cLucy\u201d and your question."};

  // ---- K5: the orb, from authoritative states only
  function orbFor(state, detail) {
    // WP-E: Talk switched off by an idle limit is "Talk off", not "unavailable"
    if (state === "paused" && (lastReason === "idle" || lastReason === "paused_idle")) {
      return "off";
    }
    if (detail === "holding") { return "holding"; }  // steady while the owner is mid-question
    if (detail === "paused_stop") { return "paused-stop"; }
    if (detail === "paused_wait") { return "paused-wait"; }
    if (detail === "preparing_voice") { return "preparing"; }
    if (state === "listening" && hearing()) { return "recognising"; }
    return ({off: "idle", listening: "listening", thinking: "thinking", checking: "checking",
             speaking: "speaking", muted: "muted", paused: "unavailable",
             unavailable: "unavailable"})[state] || "idle";
  }
  function setOrb(s) {
    var orbs = document.querySelectorAll("[data-lucy-orb]");
    for (var i = 0; i < orbs.length; i++) { orbs[i].setAttribute("data-state", s); }
    var labels = document.querySelectorAll("[data-lucy-orb-label]");
    for (var j = 0; j < labels.length; j++) {
      if (labels[j].textContent !== ORB_LABELS[s]) { labels[j].textContent = ORB_LABELS[s] || ""; }
    }
  }
  function hearing() {
    for (var i = 0; i < capOrder.length; i++) {
      var c = caps[capOrder[i]];
      if (c && c.who === "you" && !c.final && !c.incomplete) { return true; }
    }
    return false;
  }
  function refreshOrb() { if (room) { setOrb(orbFor(lastState, lastDetail)); } }
  function showPaused() {
    var box = document.querySelectorAll("[data-lucy-paused]");
    for (var i = 0; i < box.length; i++) {
      box[i].hidden = !paused;
      var t = box[i].querySelector("[data-lucy-paused-text]");
      if (t) { t.textContent = paused ? PAUSED_TEXT[paused] : ""; }
    }
  }

  function notice(text) {
    var els = document.querySelectorAll("[data-lucy-talk-notice]");
    for (var i = 0; i < els.length; i++) { els[i].textContent = text || ""; }
  }

  function localTime(iso) {
    var d = iso ? new Date(iso) : null;
    if (!d || isNaN(d.getTime())) { return null; }
    return d.toLocaleTimeString([], {hour: "2-digit", minute: "2-digit"});
  }

  function show(state) {
    if (state.notice) {
      var at = state.resume_at ? localTime(state.resume_at) : null;
      notice(state.notice + (at ? " " + MSG.resume + at + "." : ""));
    }
    if (typeof state.turn === "number") { lastTurn = state.turn; }  // WP-A: probe link
    if (state.turn !== undefined && state.playback) {
      played[state.turn] = state.playback;
      if (state.playback === "interrupted") { markInterrupted(); }
    }
    if (state.state) {
      lastReason = state.reason || null;  // WP-E
      lastState = state.state;
      lastDetail = state.detail || state.state;
      paused = lastDetail === "paused_stop" ? "stop" : (lastDetail === "paused_wait" ? "wait" : null);
    }
    releaseHeld();
    if (!state.state) { return; }
    if (state.playback === "interrupted" && !paused) { setOrb("interrupted"); }
    else if (room || state.state === "off") { setOrb(room ? orbFor(lastState, lastDetail) : "idle"); }
    if (state.state === "unavailable" && !room) { setOrb("unavailable"); }
    showPaused();
    var els = document.querySelectorAll("[data-lucy-talk-state]");
    // K5: the state line agrees with the orb and the paused banner
    var text = state.message || (paused === "stop" ? "Stopped." : (paused === "wait" ?
      "Waiting." : label(state.state)));
    for (var i = 0; i < els.length; i++) {
      els[i].setAttribute("data-state", state.state || "off");
      els[i].textContent = text;
    }
    var btns = document.querySelectorAll("[data-lucy-talk]");
    for (var j = 0; j < btns.length; j++) {
      var kind = btns[j].getAttribute("data-lucy-talk");
      var on = !!room;
      btns[j].disabled = (kind === "start") ? on
        : (kind === "resume" ? !(on && paused) : (kind === "wait" ? !(on && !paused) : !on));
      if (kind === "mute") { btns[j].setAttribute("aria-pressed", String(muted)); }
    }
  }

  function label(s) {
    return ({off: "Talk is off.", listening: "Listening…", thinking: "Thinking…",
             checking: "Checking…", speaking: "Lucy is speaking.", muted: "Microphone muted.",
             paused: "Talk paused.", unavailable: "Talk is unavailable."})[s] || "";
  }

  function rpc(method, body, timeoutMs) {
    var lucy = agent();
    if (!room || !lucy) { return Promise.reject(new Error("not connected")); }
    var req = {destinationIdentity: lucy, method: method, payload: JSON.stringify(body || {})};
    if (timeoutMs) { req.responseTimeout = timeoutMs; }
    return room.localParticipant.performRpc(req)
      .then(function (r) { try { return JSON.parse(r); } catch (e) { return {}; } });
  }

  function agent() {
    if (!room || !room.remoteParticipants) { return null; }
    var first = null;
    room.remoteParticipants.forEach(function (p, id) { if (!first) { first = id; } });
    return first;
  }

  function waitForAgent(r) {
    if (r.remoteParticipants && r.remoteParticipants.size > 0) { return Promise.resolve(); }
    return new Promise(function (ok, bad) {
      var t = setTimeout(function () { bad(new Error("join")); }, AGENT_WAIT_MS);
      r.on(LivekitClient.RoomEvent.ParticipantConnected, function () { clearTimeout(t); ok(); });
    });
  }

  function deliver(raw) {
    var msg;
    try { msg = JSON.parse(raw); } catch (e) { return; }
    if (!msg || typeof msg !== "object") { return; }
    var w = msg.rid ? waiting[msg.rid] : null;
    if (w) { delete waiting[msg.rid]; w(msg); return; }
    if (msg.channel === "verbal") { relayVerbal(msg); return; }  // Stage D
    // WP-E: a merged fragment's reply is not redrawn (its exchange is kept for audit and
    // hidden from the conversation); a refusal is still shown
    if (msg.channel === "voice" && msg.merged && msg.status !== "refused") { return; }
    if (msg.channel === "voice" && msg.status !== "notice" && !msg.superseded &&
        msg.turn !== undefined) {
      held.push({msg: msg, at: Date.now(), mark: capSerial});  // drawn once it has played
      releaseHeld();
      return;
    }
    if (msg.status === "refused" && msg.reason === "runaway_guard" && msg.resume_at) {
      var at = localTime(msg.resume_at);
      if (at) { notice(msg.text + " " + MSG.resume + at + "."); }
    }
    toPage(msg);
  }

  // ---- Stage D: a spoken confirmation is handed to the web process (nonce and signed
  // grant only: the page never decides whether it is valid), and the outcome goes back
  function relayVerbal(msg) {
    if (typeof msg.n !== "string" || msg.n.length > 64 || typeof msg.g !== "string" ||
        msg.g.length > 2000 || (msg.k !== "research" && msg.k !== "reassessment")) { return; }
    if (window.dash_clientside && window.dash_clientside.set_props) {
      window.dash_clientside.set_props("lucy-verbal-in",
        {data: {n: msg.n, g: msg.g, k: msg.k, at: Date.now()}});
    }
  }
  function verbalResult(res) {
    if (!res || typeof res.n !== "string" || typeof res.outcome !== "string") { return; }
    rpc("lucy.verbal_result", {n: res.n, outcome: res.outcome}, 5000).catch(function () {});
  }
  function announce(events) {
    if (!room || !events || !events.length) { return; }
    rpc("lucy.announce", {events: events.slice(0, 20)}, 5000).catch(function () {});
  }

  function toPage(msg) {
    if (window.dash_clientside && window.dash_clientside.set_props) {
      var el = document.querySelector("[data-lucy-talk-w]");
      window.dash_clientside.set_props("lucy-live-in", {data: Object.assign(
        {at: Date.now(), w: el ? el.getAttribute("data-lucy-talk-w") : null, late: true},
        msg)});
    }
  }

  // ---- held voice replies (C4): drawn after the turn's speech has played
  function releaseHeld() {
    var now = Date.now();
    var keep = [];
    for (var i = 0; i < held.length; i++) {
      var h = held[i];
      var turn = h.msg.turn;
      var outcome = played[turn];
      var quiet = lastState !== "speaking" && lastState !== "thinking" &&
        now - h.at >= HOLD_QUIET_MS;  // nothing was spoken for this turn
      if (outcome || quiet || now - h.at >= HOLD_MAX_MS || !room) {
        delete played[turn];
        toPage(h.msg);
        clearCaptions(outcome === "interrupted", h.mark);
      } else {
        keep.push(h);
      }
    }
    held = keep;
    if (held.length) { setTimeout(releaseHeld, 500); }
  }

  // ---- live captions (C4): page memory only
  function captionBox() { return document.querySelector("[data-lucy-captions]"); }

  function newCaption(who, key) {
    // K5: a live chat bubble in the conversation (same look as a saved message), dimmed
    // while provisional; replaced by the saved exchange once it is drawn
    var box = captionBox();
    var el = document.createElement("div");
    el.className = "lucy-msg " + (who === "lucy" ? "lucy" : "owner") +
      " lucy-live lucy-caption lucy-caption-" + who + " provisional";
    var name = document.createElement("span");
    name.className = "sr-only";
    name.textContent = who === "lucy" ? "Lucy, speaking: " : "You, being heard: ";
    var body = document.createElement("span");
    body.className = "lucy-text";
    if (who === "lucy") {
      var av = document.createElement("span");
      av.className = "lucy-avatar";
      var wrap = document.createElement("div");
      wrap.className = "lucy-body";
      wrap.appendChild(name);
      wrap.appendChild(body);
      el.appendChild(av);
      el.appendChild(wrap);
    } else {
      el.appendChild(name);
      el.appendChild(body);
    }
    if (box) { box.appendChild(el); }
    capSerial += 1;
    var c = {el: el, body: body, name: name, who: who, text: "", final: false, stream: 0,
             serial: capSerial, incomplete: false, tag: null};
    caps[key] = c;
    capOrder.push(key);
    while (capOrder.length > MAX_CAPTIONS) { dropCaption(capOrder[0]); }
    return c;
  }

  function dropCaption(key) {
    var c = caps[key];
    if (c && c.el && c.el.parentNode) { c.el.parentNode.removeChild(c.el); }
    delete caps[key];
    var i = capOrder.indexOf(key);
    if (i >= 0) { capOrder.splice(i, 1); }
  }

  function clearCaptions(keepInterrupted, mark) {
    // the saved conversation now shows this exchange: remove its finished captions - the
    // owner's words captioned before the reply arrived, and Lucy's spoken caption. A
    // provisional caption, or the owner's words after it (a newer exchange), stay.
    // K5: an interrupted reply's bubble goes too - the saved reply shows the heard part
    // with the unspoken rest collapsed, so keeping the live one would show it twice
    capOrder.slice().forEach(function (key) {
      var c = caps[key];
      if (c && c.incomplete && !c.final) { dropCaption(key); return; }  // never a message
      if (!c || !c.final) { return; }
      if (c.who === "you" && mark !== undefined && c.serial > mark) { return; }
      dropCaption(key);
    });
  }

  // K5 refinement: recognition that will not finish. LiveKit sends no cancellation for an
  // interim-only segment, so only two authoritative signals mark one as not finished: a
  // newer segment of the owner's words started (LiveKit opens a new segment only after
  // closing the previous one), or the owner turned the microphone off (Mute, Chat, End).
  // It is dimmed and labelled, never saved and never turned into a message; more words
  // for the same segment make it live again. No timer ever removes ongoing recognition.
  function markIncomplete(c) {
    if (!c || c.who !== "you" || c.final || c.incomplete) { return; }
    c.incomplete = true;
    c.el.classList.remove("provisional");
    c.el.classList.add("incomplete");
    if (c.name) { c.name.textContent = "You, not finished: "; }
    if (!c.tag) {
      c.tag = document.createElement("span");
      c.tag.className = "lucy-live-tag";
      c.tag.textContent = "not finished";
      c.el.appendChild(c.tag);
    }
  }
  function liveAgain(c) {
    if (!c || !c.incomplete) { return; }
    c.incomplete = false;
    c.el.classList.remove("incomplete");
    c.el.classList.add("provisional");
    if (c.name) { c.name.textContent = "You, being heard: "; }
    if (c.tag && c.tag.parentNode) { c.tag.parentNode.removeChild(c.tag); }
    c.tag = null;
  }
  function micOff() {
    capOrder.forEach(function (key) { markIncomplete(caps[key]); });
    refreshOrb();
  }

  function markInterrupted() {
    for (var i = capOrder.length - 1; i >= 0; i--) {
      var c = caps[capOrder[i]];
      if (c && c.who === "lucy") {
        c.final = true;
        c.interrupted = true;
        c.el.classList.remove("provisional");
        c.el.classList.add("interrupted");
        c.el.setAttribute("title", "Interrupted: only this part was spoken");
        var tag = document.createElement("span");
        tag.className = "lucy-live-tag";
        tag.textContent = "interrupted";
        c.body.parentNode.appendChild(tag);
        return;
      }
    }
  }

  function readEach(reader, onChunk) {
    if (reader && typeof reader[Symbol.asyncIterator] === "function") {
      var it = reader[Symbol.asyncIterator]();
      var step = function () {
        return it.next().then(function (x) {
          if (x.done) { return; }
          onChunk(String(x.value || ""));
          return step();
        });
      };
      return step();
    }
    return reader.readAll().then(function (t) { onChunk(String(t || "")); });
  }

  function onTranscription(r, reader, info) {
    if (room !== r) { return; }  // a stale or ended room
    var lucy = agent();
    var id = info && info.identity;
    var who = id && id === r.localParticipant.identity ? "you"
      : (id && lucy && id === lucy ? "lucy" : null);
    if (!who) { return; }  // only this room's agent, and this browser's own words
    var attrs = (reader && reader.info && reader.info.attributes) || {};
    var seg = attrs["lk.segment_id"];
    if (typeof seg !== "string" || !seg || seg.length > 128) { return; }
    var key = who + ":" + seg;
    var c = caps[key];
    if (c && c.final) { return; }  // a late stream for a finished segment
    if (!c && who === "you") {  // a newer segment: earlier unfinished ones won't finish
      capOrder.forEach(function (k) { if (caps[k] && caps[k].who === "you") { markIncomplete(caps[k]); } });
    }
    if (!c) { c = newCaption(who, key); }
    if (who === "you") { refreshOrb(); }
    c.stream += 1;
    var mine = c.stream;
    var text = "";
    var finalHeader = attrs["lk.transcription_final"] === "true";
    readEach(reader, function (chunk) {
      if (room !== r || caps[key] !== c || c.stream !== mine || c.final) { return; }
      text += chunk;  // each stream carries the whole current text, or streams its deltas
      c.text = text;
      c.body.textContent = text;
      if (who === "you" && c.incomplete) { liveAgain(c); refreshOrb(); }
    }).then(function () {
      if (room !== r || caps[key] !== c || c.stream !== mine) { return; }
      var a = (reader.info && reader.info.attributes) || {};
      // the owner's words: final when the stream says so; Lucy's: when her stream closes
      if (who === "lucy" || finalHeader || a["lk.transcription_final"] === "true") {
        c.final = true;
        if (c.incomplete) { liveAgain(c); }
        c.el.classList.remove("provisional");
        if (who === "you") { refreshOrb(); }
      }
    }).catch(function () { /* the room went away */ });
  }

  // ---- selected match (C1)
  function currentContext() {
    if (document.body && document.body.dataset.lucyLoading === "1") {
      // WP-B: the match being loaded (a redraw names the match already shown), so the
      // worker stops Lucy's speech once, and only for a genuine change of match
      var want = window.__lucyCtxWant;
      return typeof want === "number" ? {kind: "pending", target: want} : {kind: "pending"};
    }
    var el = document.querySelector("[data-lucy-fixture]");
    var v = el ? parseInt(el.getAttribute("data-lucy-fixture"), 10) : NaN;
    return isNaN(v) ? {kind: "none"} : {kind: "match", fixture_id: v};
  }

  function sameContext(a, b) {
    return !!(a && b && a.kind === b.kind && (a.fixture_id || null) === (b.fixture_id || null) &&
              (a.target || null) === (b.target || null));
  }

  function sendContext(force) {
    if (!room) { return Promise.resolve(null); }
    var c = currentContext();
    if (!force && sameContext(c, ctxSent)) { return Promise.resolve({ok: true}); }
    ctxSeq += 1;
    var body = {kind: c.kind, seq: ctxSeq};
    if (c.kind === "match") { body.fixture_id = c.fixture_id; }
    if (c.kind === "pending" && typeof c.target === "number") { body.target = c.target; }
    ctxSent = c;
    return rpc("lucy.context", body, 10000).then(function (res) {
      if (!res || !res.ok) {
        if (res && res.reason === "stale") { return res; }  // a newer one is on its way
        ctxSent = null;
        notice(MSG.context);
        return res || {ok: false};
      }
      notice(res.state === "none" ? MSG.noMatch : "");
      if (ctxAcked && !sameContext(ctxAcked, c)) { clearForMatchChange(); }
      ctxAcked = c;
      return res;
    }, function () {
      ctxSent = null;
      notice(MSG.context);
      return {ok: false};
    });
  }

  function clearForMatchChange() {
    // a new match: the previous match's captions go (Lucy's answer about it is still
    // saved to that match); only the owner's words still being spoken stay
    capOrder.slice().forEach(function (key) {
      var c = caps[key];
      if (c && !(c.who === "you" && !c.final)) { dropCaption(key); }
    });
  }

  function watchContext() {
    if (ctxObserver || !window.MutationObserver || !document.body) { return; }
    ctxObserver = new MutationObserver(function () {
      if (ctxTimer) { clearTimeout(ctxTimer); }
      ctxTimer = setTimeout(function () { ctxTimer = null; sendContext(false); },
                            CTX_DEBOUNCE_MS);
    });
    ctxObserver.observe(document.body, {subtree: true, childList: true, attributes: true,
      attributeFilter: ["data-lucy-fixture", "data-lucy-loading"]});
  }

  function unwatchContext() {
    if (ctxObserver) { ctxObserver.disconnect(); ctxObserver = null; }
    if (ctxTimer) { clearTimeout(ctxTimer); ctxTimer = null; }
  }

  function scheduleRenewal(ttl) {
    if (renewTimer) { clearTimeout(renewTimer); }
    renewTimer = setTimeout(renew, Math.max(1, ttl - RENEW_MARGIN_S) * 1000);
  }

  function renew() {
    if (!room || !meta) { return; }
    fetch("/lucy/session/renew", {method: "POST", credentials: "same-origin",
      headers: {"Content-Type": "application/json"}, body: JSON.stringify({metadata: meta})})
      .then(function (r) { return r.json().then(function (j) { return [r.ok, j]; }); })
      .then(function (x) {
        if (!x[0] || !x[1] || x[1].status !== "ok") { throw new Error("renew"); }
        return rpc("lucy.renew", {metadata: x[1].metadata}).then(function (res) {
          if (!res || !res.ok) { throw new Error("renew"); }
          meta = x[1].metadata;
          scheduleRenewal(x[1].expires_in || 600);
          return sendContext(true);  // C1: the selected match, confirmed under the renewal
        });
      })
      .catch(function () { show({state: "paused", message: MSG.renew}); });
  }

  // ---- playout probe (approximate; numbers only)
  var probe = null;
  var PROBE = {tickMs: 20, micOn: 0.02, lucyOn: 0.01, micEndMs: 400, lucyGapMs: 300,
               lucySilentMs: 150, bargeMaxMs: 3000};
  var lastTurn = null;  // WP-A: the newest turn id the worker sent (browser measure link)
  function level(an, buf) {
    an.getFloatTimeDomainData(buf);
    var sum = 0;
    for (var i = 0; i < buf.length; i++) { sum += buf[i] * buf[i]; }
    return Math.sqrt(sum / buf.length);
  }
  function meterFor(ctx, track) {
    try {
      var src = ctx.createMediaStreamSource(new MediaStream([track]));
      var an = ctx.createAnalyser();
      an.fftSize = 1024;
      src.connect(an);
      return {an: an, buf: new Float32Array(an.fftSize)};
    } catch (e) { return null; }
  }
  function report(m, ms) {
    if (!(ms >= 0) || ms > 120000) { return; }
    var body = {m: m, s: Math.round(ms) / 1000};
    if (typeof lastTurn === "number") { body.turn = lastTurn; }  // linked by id, not clocks
    rpc("lucy.playout", body).catch(function () {});
  }
  function probeStart() {
    if (probe) { return; }
    var Ctx = window.AudioContext || window.webkitAudioContext;
    if (!Ctx) { return; }
    try { probe = probeState(); probe.ctx = new Ctx(); } catch (e) { probe = null; return; }
    probe.timer = setInterval(probeTick, PROBE.tickMs);
  }
  function probeAttach(kind, track) {
    if (!probe || !track) { return; }
    if (probe.ctx.state === "suspended" && probe.ctx.resume) { probe.ctx.resume(); }
    probe[kind] = meterFor(probe.ctx, track);
  }
  function probeState() {
    return {ctx: null, mic: null, lucy: null, timer: null, micLoudAt: 0, micActive: false,
            micEndAt: 0, lucyLoudAt: 0, lucyAudible: false, bargeAt: 0, bargeDone: false};
  }
  // CP9.8 WP-A: one probe step, pure (no audio, no clocks of its own): the loudness of the
  // microphone and of Lucy at browser time ``now`` (performance.now, one clock) in, the
  // measures to report out. Every measure is a difference of two times on that one clock.
  // A barge starts only when the owner is loud while Lucy is loud *now* (not in her
  // silence tail, and whether or not the owner was already speaking); it ends when Lucy
  // goes silent (barge_to_silence_s) or, if she is still audible PROBE.bargeMaxMs later,
  // it is reported as not stopped (barge_not_stopped_s = the bound), never as a stop time.
  function probeStep(p, now, micLoud, lucyLoud) {
    var out = [];
    if (micLoud) {
      if (lucyLoud && !p.bargeAt && !p.bargeDone) { p.bargeAt = now; }  // over Lucy
      p.micActive = true; p.micLoudAt = now;
    } else if (p.micActive && now - p.micLoudAt >= PROBE.micEndMs) {
      p.micActive = false; p.micEndAt = p.micLoudAt;  // the owner's speech ended here
    }
    if (lucyLoud) {
      if (!p.lucyAudible && now - p.lucyLoudAt >= PROBE.lucyGapMs && p.micEndAt &&
          !p.micActive) {
        out.push(["end_to_audible_s", now - p.micEndAt]);
        p.micEndAt = 0;
      }
      p.lucyAudible = true; p.lucyLoudAt = now;
      if (p.bargeAt && now - p.bargeAt >= PROBE.bargeMaxMs) {
        out.push(["barge_not_stopped_s", PROBE.bargeMaxMs]);
        p.bargeAt = 0; p.bargeDone = true;  // one per stretch of Lucy's audio
      }
    } else if (p.lucyAudible && now - p.lucyLoudAt >= PROBE.lucySilentMs) {
      p.lucyAudible = false; p.bargeDone = false;
      if (p.bargeAt) { out.push(["barge_to_silence_s", p.lucyLoudAt - p.bargeAt]); p.bargeAt = 0; }
    }
    return out;
  }
  function probeTick() {
    var p = probe, now = performance.now();
    if (!p) { return; }
    var micLoud = !!(p.mic && !muted && level(p.mic.an, p.mic.buf) > PROBE.micOn);
    var lucyLoud = !!(p.lucy && level(p.lucy.an, p.lucy.buf) > PROBE.lucyOn);
    var out = probeStep(p, now, micLoud, lucyLoud);
    for (var i = 0; i < out.length; i++) { report(out[i][0], out[i][1]); }
  }
  function probeStop() {
    if (!probe) { return; }
    clearInterval(probe.timer);
    try { probe.ctx.close(); } catch (e) { /* closed */ }
    probe = null;
  }

  function start() {
    if (room) { return Promise.resolve(); }
    show({state: "thinking", message: "Starting Talk…"});
    probeStart();  // inside the click: the browser allows audio analysis
    return fetch("/lucy/session", {method: "POST", credentials: "same-origin",
      headers: {"Content-Type": "application/json"}, body: JSON.stringify({mode: "talk"})})
      .then(function (r) {
        var type = (r.headers.get("Content-Type") || "").toLowerCase();
        if (type.indexOf("application/json") < 0) { throw new Error(MSG.start); }
        return r.json().then(function (s) {
          if (!r.ok || !s || s.status !== "ok" || s.mode !== "talk") {
            throw new Error((s && s.message) || MSG.refused);
          }
          return s;
        });
      })
      .then(function (s) {
        if (window.diski9LucyLive && window.diski9LucyLive.disconnect) {
          window.diski9LucyLive.disconnect();  // one room: typed messages move to Talk
        }
        var r = new LivekitClient.Room({adaptiveStream: false, dynacast: false});
        connecting = r;
        r.registerTextStreamHandler("lucy.reply", function (reader) {
          reader.readAll().then(function (raw) {
            // Stage D: a spoken confirmation is relayed only from the current room (an
            // older room's relay after a takeover or a reconnect is dropped here, and the
            // web process refuses any room but the owner's newest Talk room anyway)
            if (raw.indexOf('"verbal"') >= 0 && room !== r) { return; }
            deliver(raw);
          });
        });
        r.registerTextStreamHandler("lucy.voice", function (reader) {
          reader.readAll().then(function (raw) {
            if (room !== r && connecting !== r) { return; }  // a stale or ended room
            try { show(JSON.parse(raw)); } catch (e) { /* content-free state only */ }
          });
        });
        r.registerTextStreamHandler("lk.transcription", function (reader, info) {
          onTranscription(r, reader, info);
        });
        r.on(LivekitClient.RoomEvent.TrackSubscribed, function (track) {
          if (track && track.kind === "audio" && track.attach) {
            var el = track.attach();
            el.setAttribute("data-lucy-voice", "1");
            document.body.appendChild(el);
            probeAttach("lucy", track.mediaStreamTrack);
          }
        });
        r.on(LivekitClient.RoomEvent.Disconnected, function () {
          // K5 refinement: only the current room's loss changes the page; an obsolete
          // room's late disconnect never touches a newer Talk. Nothing restarts by itself
          if (room !== r && connecting !== r) { return; }
          stopLocal();
          show({state: "off", message: MSG.disconnected});
          setOrb("disconnected");
        });
        r.on(LivekitClient.RoomEvent.ParticipantDisconnected, function () {
          if (room !== r) { return; }
          // the worker left (stopped, ended or shut down): leave too, never linger alone
          if (room === r && (!r.remoteParticipants || r.remoteParticipants.size === 0)) {
            try { r.disconnect(); } catch (e) { /* gone */ }
            stopLocal();
            show({state: "off"});
          }
        });
        meta = s.metadata;
        return r.connect(s.url, s.token).then(function () {
          if (connecting !== r) { try { r.disconnect(); } catch (e) { /* gone */ } throw new Error(MSG.start); }
          room = r;
          connecting = null;
          return waitForAgent(r);
        }).then(function () {
          ctxSeq = 0;
          ctxSent = null;
          ctxAcked = null;
          return sendContext(true);  // C1: the selected match first, acknowledged
        }).then(function (res) {
          if (!res || !res.ok) { throw new Error(MSG.context); }
          watchContext();
          return rpc("lucy.set_mode", {mode: "talk"}, 20000);  // claim, fence, first block
        }).then(function (res) {
          if (!res || !res.ok) { throw new Error(MSG.refused); }  // the worker said why
          scheduleRenewal(s.expires_in || 600);
          return r.localParticipant.setMicrophoneEnabled(true, {echoCancellation: true,
            noiseSuppression: true, autoGainControl: true}).then(function (pub) {
              var t = pub && pub.track ? pub.track.mediaStreamTrack : null;
              probeAttach("mic", t);
            }, function () {
              throw new Error(MSG.mic);
            });
        });
      })
      .catch(function (e) {
        end();
        show({state: "unavailable", message: (e && e.message) || MSG.start});
      });
  }

  function setMuted(m) {
    if (!room) { return Promise.resolve(); }
    muted = !!m;
    if (muted) { micOff(); }
    return room.localParticipant.setMicrophoneEnabled(!muted).then(function () {
      return rpc("lucy.mute", {muted: muted});
    }).then(function () { show({state: muted ? "muted" : "listening"}); });
  }

  function stopSpeaking() { return rpc("lucy.stop_speaking", {}).catch(function () {}); }

  function setMode(mode) {  // the page's Chat | Talk switch while Talk is connected
    if (!room) { return Promise.resolve(); }
    if (mode !== "talk") { micOff(); }
    return rpc("lucy.set_mode", {mode: mode === "talk" ? "talk" : "chat"}).then(function () {
      return room.localParticipant.setMicrophoneEnabled(mode === "talk" && !muted);
    }).catch(function () {});
  }

  function stopLocal() {
    if (renewTimer) { clearTimeout(renewTimer); renewTimer = null; }
    var els = document.querySelectorAll("[data-lucy-voice]");
    for (var i = 0; i < els.length; i++) { els[i].remove(); }
    micOff();  // the microphone is off: nothing unfinished is still being heard
    room = null; connecting = null; meta = null; muted = false;
    probeStop();
    unwatchContext();
    ctxSent = null;
    ctxAcked = null;
    releaseHeld();  // anything still held is drawn now (the room has gone)
    capOrder.slice().forEach(dropCaption);  // captions never outlive Talk
    played = {};
    paused = null;
    showPaused();
    notice("");
  }

  function end() {
    var r = room;
    if (!r) { stopLocal(); return Promise.resolve(); }
    return rpc("lucy.end", {}).catch(function () {}).then(function () {
      try { r.localParticipant.setMicrophoneEnabled(false); } catch (e) { /* gone */ }
      try { r.disconnect(); } catch (e) { /* gone */ }
      stopLocal();
      show({state: "off"});
    });
  }

  function send(text, fixtureId) {  // a typed message while Talk is connected
    return new Promise(function (resolve, reject) {
      counter += 1;
      var rid = "t" + Date.now().toString(36) + "-" + counter;
      waiting[rid] = resolve;
      room.localParticipant.sendText(JSON.stringify({text: text, fixture_id: fixtureId || null,
                                                     rid: rid}), {topic: "lk.chat"})
        .catch(function (e) { delete waiting[rid]; reject(e); });
    });
  }

  document.addEventListener("click", function (ev) {
    var b = ev.target && ev.target.closest ? ev.target.closest("[data-lucy-talk]") : null;
    if (!b) { return; }
    var k = b.getAttribute("data-lucy-talk");
    if (k === "start") { start(); }
    else if (k === "mute") { setMuted(!muted); }
    else if (k === "stop") { stopSpeaking(); }
    else if (k === "wait") { rpc("lucy.wait", {}).catch(function () {}); }
    else if (k === "resume") { rpc("lucy.resume", {}).catch(function () {}); }
    else if (k === "end") { end(); }
  });

  window.diski9LucyTalk = {start: start, end: end, mute: setMuted, stopSpeaking: stopSpeaking,
                           setMode: setMode, send: send,
                           active: function () { return !!room; }, messages: MSG,
                           refreshOrb: refreshOrb,
                           verbalResult: verbalResult, announce: announce,
                           context: currentContext,
                           renewal: {marginS: RENEW_MARGIN_S},
                           probe: {step: probeStep, fresh: probeState, limits: PROBE},
                           // WP-E: the state and reply handling, for the browser tests
                           ui: {orbFor: orbFor, show: show, deliver: deliver,
                                labels: ORB_LABELS, relayVerbal: relayVerbal}};
  show({state: "off"});
})();
