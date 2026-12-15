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
     and spoken turns). */
(function () {
  "use strict";
  var room = null;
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
    renew: "Talk couldn't be renewed, so it will stop shortly. Start it again to carry on."
  };

  function show(state) {
    var els = document.querySelectorAll("[data-lucy-talk-state]");
    var text = state.message || label(state.state);
    for (var i = 0; i < els.length; i++) {
      els[i].setAttribute("data-state", state.state || "off");
      els[i].textContent = text;
    }
    var btns = document.querySelectorAll("[data-lucy-talk]");
    for (var j = 0; j < btns.length; j++) {
      var kind = btns[j].getAttribute("data-lucy-talk");
      var on = !!room;
      btns[j].disabled = (kind === "start") ? on : !on;
      if (kind === "mute") { btns[j].setAttribute("aria-pressed", String(muted)); }
    }
  }

  function label(s) {
    return ({off: "Talk is off.", listening: "Listening…", thinking: "Thinking…",
             checking: "Checking…", speaking: "Lucy is speaking.", muted: "Microphone muted.",
             paused: "Talk paused.", unavailable: "Talk is unavailable."})[s] || "";
  }

  function rpc(method, body) {
    var lucy = agent();
    if (!room || !lucy) { return Promise.reject(new Error("not connected")); }
    return room.localParticipant.performRpc({destinationIdentity: lucy, method: method,
                                             payload: JSON.stringify(body || {})})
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
    if (window.dash_clientside && window.dash_clientside.set_props) {
      var el = document.querySelector("[data-lucy-talk-w]");
      window.dash_clientside.set_props("lucy-live-in", {data: Object.assign(
        {at: Date.now(), w: el ? el.getAttribute("data-lucy-talk-w") : null, late: true},
        msg)});
    }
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
        });
      })
      .catch(function () { show({state: "paused", message: MSG.renew}); });
  }

  function start() {
    if (room) { return Promise.resolve(); }
    show({state: "thinking", message: "Starting Talk…"});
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
        r.registerTextStreamHandler("lucy.reply", function (reader) {
          reader.readAll().then(deliver);
        });
        r.registerTextStreamHandler("lucy.voice", function (reader) {
          reader.readAll().then(function (raw) {
            try { show(JSON.parse(raw)); } catch (e) { /* content-free state only */ }
          });
        });
        r.on(LivekitClient.RoomEvent.TrackSubscribed, function (track) {
          if (track && track.kind === "audio" && track.attach) {
            var el = track.attach();
            el.setAttribute("data-lucy-voice", "1");
            document.body.appendChild(el);
          }
        });
        r.on(LivekitClient.RoomEvent.Disconnected, function () { stopLocal(); });
        meta = s.metadata;
        return r.connect(s.url, s.token).then(function () {
          room = r;
          return waitForAgent(r);
        }).then(function () {
          return rpc("lucy.set_mode", {mode: "talk"});
        }).then(function (res) {
          if (!res || !res.ok) { throw new Error(MSG.refused); }  // the worker said why
          scheduleRenewal(s.expires_in || 600);
          return r.localParticipant.setMicrophoneEnabled(true, {echoCancellation: true,
            noiseSuppression: true, autoGainControl: true}).catch(function () {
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
    return room.localParticipant.setMicrophoneEnabled(!muted).then(function () {
      return rpc("lucy.mute", {muted: muted});
    }).then(function () { show({state: muted ? "muted" : "listening"}); });
  }

  function stopSpeaking() { return rpc("lucy.stop_speaking", {}).catch(function () {}); }

  function setMode(mode) {  // the page's Chat | Talk switch while Talk is connected
    if (!room) { return Promise.resolve(); }
    return rpc("lucy.set_mode", {mode: mode === "talk" ? "talk" : "chat"}).then(function () {
      return room.localParticipant.setMicrophoneEnabled(mode === "talk" && !muted);
    }).catch(function () {});
  }

  function stopLocal() {
    if (renewTimer) { clearTimeout(renewTimer); renewTimer = null; }
    var els = document.querySelectorAll("[data-lucy-voice]");
    for (var i = 0; i < els.length; i++) { els[i].remove(); }
    room = null; meta = null; muted = false;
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
    else if (k === "end") { end(); }
  });

  window.diski9LucyTalk = {start: start, end: end, mute: setMuted, stopSpeaking: stopSpeaking,
                           setMode: setMode, send: send,
                           active: function () { return !!room; }, messages: MSG,
                           renewal: {marginS: RENEW_MARGIN_S}};
  show({state: "off"});
})();
