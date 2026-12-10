/* Lucy live text client (CP9.6-F). Text only: no microphone, no camera, no tracks. */
(function () {
  "use strict";
  var room = null;
  var connecting = null;
  var waiting = [];
  var AGENT_WAIT_MS = 20000;
  var REPLY_WAIT_MS = 120000;

  function agentPresent(r) {
    return r && r.remoteParticipants && r.remoteParticipants.size > 0;
  }

  function waitForAgent(r) {
    if (agentPresent(r)) { return Promise.resolve(); }
    return new Promise(function (resolve, reject) {
      var done = false;
      var t = setTimeout(function () {
        if (!done) { done = true; reject(new Error("Lucy did not join in time.")); }
      }, AGENT_WAIT_MS);
      r.on(LivekitClient.RoomEvent.ParticipantConnected, function () {
        if (!done) { done = true; clearTimeout(t); resolve(); }
      });
    });
  }

  function connect() {
    if (room && room.state === "connected") { return Promise.resolve(room); }
    if (connecting) { return connecting; }
    connecting = fetch("/lucy/session", {
      method: "POST", credentials: "same-origin",
      headers: {"Content-Type": "application/json"}, body: "{}"
    }).then(function (resp) {
      return resp.json().then(function (s) {
        if (!resp.ok || s.transport !== "livekit" || !s.token || !s.url) {
          throw new Error(s.message || "Lucy is unavailable.");
        }
        var r = new LivekitClient.Room({adaptiveStream: false, dynacast: false});
        r.registerTextStreamHandler("lucy.reply", function (reader) {
          reader.readAll().then(function (raw) {
            var msg;
            try { msg = JSON.parse(raw); } catch (e) { msg = {status: "failed", text: raw}; }
            var next = waiting.shift();
            if (next) { next(msg); }
          });
        });
        r.on(LivekitClient.RoomEvent.Disconnected, function () { room = null; });
        return r.connect(s.url, s.token).then(function () {
          room = r;
          return waitForAgent(r);
        }).then(function () { return r; });
      });
    }).finally(function () { connecting = null; });
    return connecting;
  }

  function send(text, fixtureId) {
    return connect().then(function (r) {
      return new Promise(function (resolve, reject) {
        var t = setTimeout(function () { reject(new Error("No reply from Lucy.")); }, REPLY_WAIT_MS);
        waiting.push(function (msg) { clearTimeout(t); resolve(msg); });
        var body = JSON.stringify({text: text, fixture_id: fixtureId || null});
        r.localParticipant.sendText(body, {topic: "lk.chat"}).catch(function (e) {
          clearTimeout(t); waiting.pop(); reject(e);
        });
      });
    });
  }

  function fixture() {
    var el = document.querySelector("[data-lucy-fixture]");
    var v = el ? parseInt(el.getAttribute("data-lucy-fixture"), 10) : NaN;
    return isNaN(v) ? null : v;
  }

  window.diski9LucyLive = {send: send, fixture: fixture};
})();
