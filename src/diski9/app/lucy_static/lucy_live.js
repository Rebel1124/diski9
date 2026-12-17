/* Lucy live text client (CP9.6-F; error handling CP9.6 Stage 1).
   Text only: no microphone, no camera, no tracks.

   Every failure is a plain message with a stage, so the page can say what happened:
   - session, connect, join: nothing was sent and nothing was charged (the typed message
     is given back to the composer);
   - send, reply: the message may have reached Lucy, so the page never implies there was no
     charge and never retries by itself;
   - expired: the worker refused the message before any turn because this connection's
     signed handoff has lapsed (it is valid for about ten minutes) or does not name this
     participant. Nothing was processed or charged; the connection is dropped, the message
     goes back to the composer and the owner's next send prepares a fresh session (S3
     correction after the R1-R6 live session: this refusal used to show nothing).
   Replies are matched to their message by a request id. A late reply (after the page
   stopped waiting) is passed to the page's late-reply handler, so an answer is never
   silently dropped (S6-R).

   Renewal (S6-R): the signed handoff and the join token are valid for about ten minutes
   (``expires_in``). When a send is due within RENEW_MARGIN_S of that expiry and no reply
   is pending, the old room is disconnected first and the send goes through a fresh
   session (``POST /lucy/session``, which checks the signed-in owner and entitlement
   again). One room at a time: the old room is gone before the message is sent, so a
   message can never be dispatched on both. Nothing runs in the background while idle
   except one check (CP9.8 Gate L1 readiness): once the handoff has expired - the worker
   would refuse the room anyway - an idle room is disconnected, so neither the page nor
   the worker stays in a useless room accruing participant minutes. Credential lifetimes
   are unchanged. If renewal fails, the usual "nothing was sent"
   notice applies and the message goes back to the box. */
(function () {
  "use strict";
  var room = null;
  var connecting = null;
  var waiting = {};
  var counter = 0;
  var AGENT_WAIT_MS = 20000;
  var REPLY_WAIT_MS = 120000;
  var RENEW_MARGIN_S = 90;  // renew this long before the handoff would expire
  var DEFAULT_TTL_S = 600;
  var renewAt = 0;  // monotonic ms after which the next idle send uses a fresh session
  var lateHandler = null;

  function clock() {
    return (window.performance && performance.now) ? performance.now() : Date.now();
  }

  function pending() {
    return Object.keys(waiting).length > 0;
  }

  var MSG = {
    session: "Lucy couldn't start the conversation. Nothing was sent and nothing was " +
      "charged. Your message is still in the box: try again in a moment.",
    refused: "Lucy is available to the signed-in owner only. Nothing was sent. " +
      "Sign in again, then try once more.",
    unavailable: "Lucy is unavailable at the moment. Nothing was sent and nothing was " +
      "charged. Your message is still in the box.",
    connect: "Lucy couldn't connect. Nothing was sent and nothing was charged. Your " +
      "message is still in the box: try again in a moment.",
    join: "Lucy didn't join the conversation in time. Nothing was sent and nothing was " +
      "charged. Your message is still in the box.",
    send: "Your message may not have reached Lucy. If she answers it, any charge will " +
      "show in your allowance, so check the conversation before sending it again.",
    reply: "Lucy hasn't replied yet. Your message was sent, so she may still answer it " +
      "and any charge will show in your allowance. Check the conversation before " +
      "asking again.",
    expired: "Lucy's connection had timed out, so she didn't receive your message and " +
      "nothing was charged. Your message is back in the box: send it again to reconnect."
  };

  function fail(stage, text, sent) {
    var e = new Error(text);
    e.stage = stage;
    e.sent = !!sent;
    return e;
  }

  function agentPresent(r) {
    return r && r.remoteParticipants && r.remoteParticipants.size > 0;
  }

  function waitForAgent(r) {
    if (agentPresent(r)) { return Promise.resolve(); }
    return new Promise(function (resolve, reject) {
      var done = false;
      var t = setTimeout(function () {
        if (!done) { done = true; reject(fail("join", MSG.join)); }
      }, AGENT_WAIT_MS);
      r.on(LivekitClient.RoomEvent.ParticipantConnected, function () {
        if (!done) { done = true; clearTimeout(t); resolve(); }
      });
    });
  }

  /* The session answer is read only when it is JSON; an HTML error page, a proxy page
     or an empty body is never parsed (the cause of the live "Unexpected token '<'"). */
  function readSession(resp) {
    var type = (resp.headers.get("Content-Type") || "").toLowerCase();
    if (type.indexOf("application/json") < 0) {
      return Promise.reject(fail("session", MSG.session));
    }
    return resp.json().then(function (s) {
      if (resp.status === 401 || resp.status === 403) { throw fail("session", MSG.refused); }
      if (resp.status === 503) { throw fail("session", MSG.unavailable); }
      if (!resp.ok || !s || s.status !== "ok" || s.transport !== "livekit" ||
          !s.token || !s.url) {
        throw fail("session", MSG.session);
      }
      return s;
    }, function () { throw fail("session", MSG.session); });
  }

  function onReply(reader) {
    reader.readAll().then(function (raw) {
      var msg;
      try { msg = JSON.parse(raw); } catch (e) { msg = null; }
      if (!msg || typeof msg !== "object") { return; }
      var w = msg.rid ? waiting[msg.rid] : null;
      if (w) { delete waiting[msg.rid]; w(msg); return; }
      if (lateHandler && msg.status !== "refused") { lateHandler(msg); }
    });
  }

  /* Forget a room whose handoff the worker no longer accepts, so the next send asks the
     web app for a fresh session (which checks the signed-in owner again). */
  function drop(r) {
    if (room === r) { room = null; }
    try { r.disconnect(); } catch (e) { /* already gone */ }
  }

  /* Before a send: when the session is close to expiry and nothing is pending, drop the
     room so connect() prepares a fresh session. Never while a reply is awaited. */
  function renewIfDue() {
    if (room && !pending() && clock() >= renewAt) { drop(room); return true; }
    return false;
  }

  /* An expired room is left as soon as nothing is pending (re-checked every 15 s while a
     reply is still awaited); the next send connects afresh as before. */
  function scheduleIdleDrop(r, ttl) {
    function check() {
      if (room !== r) { return; }
      if (pending()) { setTimeout(check, 15000); return; }
      drop(r);
    }
    setTimeout(check, ttl * 1000);
  }

  function connect() {
    if (room && room.state === "connected") { return Promise.resolve(room); }
    if (connecting) { return connecting; }
    var asked = clock();  // before the server signs: the local deadline is never late
    connecting = fetch("/lucy/session", {
      method: "POST", credentials: "same-origin",
      headers: {"Content-Type": "application/json"}, body: "{}"
    }).then(readSession, function () {
      throw fail("session", MSG.session);
    }).then(function (s) {
      var r = new LivekitClient.Room({adaptiveStream: false, dynacast: false});
      r.registerTextStreamHandler("lucy.reply", onReply);
      r.on(LivekitClient.RoomEvent.Disconnected, function () { room = null; });
      r.on(LivekitClient.RoomEvent.ParticipantDisconnected, function () {
        // the worker left (stopped or ended the job): do not stay alone in the room
        if (!r.remoteParticipants || r.remoteParticipants.size === 0) { drop(r); }
      });
      var ttl = (typeof s.expires_in === "number" && s.expires_in > 0) ? s.expires_in
                                                                       : DEFAULT_TTL_S;
      return r.connect(s.url, s.token).then(function () {
        room = r;
        renewAt = asked + Math.max(0, ttl - RENEW_MARGIN_S) * 1000;
        scheduleIdleDrop(r, ttl);
        return waitForAgent(r);
      }, function () {
        throw fail("connect", MSG.connect);
      }).then(function () { return r; });
    }).finally(function () { connecting = null; });
    return connecting;
  }

  /* K5: the orb while a typed message is with Lucy - "Thinking" only while its turn is
     genuinely awaited, then back to Talk's own state (or "Ready"). */
  function orb(state, words) {
    // the orb is presentation only: a page without it (or no document) never breaks a send
    if (typeof document === "undefined" || !document.querySelectorAll) { return; }
    var orbs = document.querySelectorAll("[data-lucy-orb]");
    for (var i = 0; i < orbs.length; i++) { orbs[i].setAttribute("data-state", state); }
    var labels = document.querySelectorAll("[data-lucy-orb-label]");
    for (var j = 0; j < labels.length; j++) { labels[j].textContent = words; }
  }

  function settled() {
    var talk = window.diski9LucyTalk;
    if (talk && talk.active && talk.active() && talk.refreshOrb) { talk.refreshOrb(); }
    else { orb("idle", "Ready"); }
  }

  function send(text, fixtureId) {
    orb("thinking", "Thinking");
    var p;
    try { p = sendNow(text, fixtureId); } catch (e) { settled(); throw e; }
    return p.then(function (m) { settled(); return m; },
                  function (e) { settled(); throw e; });
  }

  function sendNow(text, fixtureId) {
    // CP9.8 Stage B: while Talk is connected, typed messages share its room (one lock)
    var talk = window.diski9LucyTalk;
    if (talk && talk.active && talk.active()) { return talk.send(text, fixtureId); }
    renewIfDue();
    return connect().then(function (r) {
      return waitForAgent(r).then(function () { return r; });
    }).then(function (r) {
      return new Promise(function (resolve, reject) {
        counter += 1;
        var rid = Date.now().toString(36) + "-" + counter;
        var t = setTimeout(function () {
          delete waiting[rid];
          reject(fail("reply", MSG.reply, true));
        }, REPLY_WAIT_MS);
        waiting[rid] = function (msg) {
          clearTimeout(t);
          if (msg && msg.status === "refused" && msg.reason === "not_authorised") {
            // refused before any turn: nothing was processed or charged; not retried
            drop(r);
            resolve({status: "failed", stage: "expired", unsent: text, text: MSG.expired});
            return;
          }
          resolve(msg);
        };
        var body = JSON.stringify({text: text, fixture_id: fixtureId || null, rid: rid});
        r.localParticipant.sendText(body, {topic: "lk.chat"}).catch(function () {
          clearTimeout(t);
          delete waiting[rid];
          reject(fail("send", MSG.send, true));
        });
      });
    });
  }

  function fixture() {
    var el = document.querySelector("[data-lucy-fixture]");
    var v = el ? parseInt(el.getAttribute("data-lucy-fixture"), 10) : NaN;
    return isNaN(v) ? null : v;
  }

  function onLate(fn) { lateHandler = typeof fn === "function" ? fn : null; }

  function disconnect() { if (room) { drop(room); } }  // Talk takes over the conversation

  window.diski9LucyLive = {send: send, fixture: fixture, messages: MSG, onLate: onLate,
                           disconnect: disconnect,
                           renewal: {marginS: RENEW_MARGIN_S, defaultTtlS: DEFAULT_TTL_S}};
})();
