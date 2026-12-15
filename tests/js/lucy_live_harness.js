/* S6-R: behavioural harness for the live text client (lucy_live.js), run by
   tests/test_cp97_s6r_client.py with Node. No network, no LiveKit: the client runs in a
   VM context with a fake LivekitClient room, a fake fetch and a controllable clock.
   Prints one JSON line per scenario. */
"use strict";
const fs = require("fs");
const vm = require("vm");

const SRC = fs.readFileSync(process.argv[2], "utf8");

function world(opts) {
  opts = opts || {};
  const log = {sessions: 0, rooms: [], sent: [], disconnects: 0};
  let now = 0;
  class Room {
    constructor() {
      this.id = log.rooms.length + 1;
      this.state = "new";
      this.handlers = {};
      this.remoteParticipants = new Map([["agent", {}]]);
      this.reply = null;
      const room = this;
      this.localParticipant = {
        sendText(body) {
          const m = JSON.parse(body);
          log.sent.push({room: room.id, rid: m.rid, text: m.text});
          if (room.state !== "connected") { return Promise.reject(new Error("gone")); }
          if (opts.onSend) { opts.onSend(room, m); }
          return Promise.resolve();
        },
      };
      log.rooms.push(this);
    }
    registerTextStreamHandler(topic, fn) { this.handlers[topic] = fn; }
    on() {}
    connect() { this.state = "connected"; return Promise.resolve(); }
    disconnect() { this.state = "disconnected"; log.disconnects += 1; }
    deliver(msg) {  // the worker's reply on lucy.reply
      this.handlers["lucy.reply"]({readAll: () => Promise.resolve(JSON.stringify(msg))});
    }
  }
  const ctx = {
    window: {},
    performance: {now: () => now},
    setTimeout: (fn, ms) => setTimeout(fn, opts.realTimers ? ms : 1e9),
    clearTimeout: clearTimeout,
    LivekitClient: {Room: Room, RoomEvent: {ParticipantConnected: "pc", Disconnected: "d"}},
    fetch: () => {
      log.sessions += 1;
      if (opts.sessionFails && opts.sessionFails(log.sessions)) {
        return Promise.resolve({status: 500, ok: false,
          headers: {get: () => "application/json"},
          json: () => Promise.resolve({status: "failed"})});
      }
      return Promise.resolve({status: 200, ok: true,
        headers: {get: () => "application/json"},
        json: () => Promise.resolve({status: "ok", transport: "livekit", token: "t",
                                     url: "wss://x", expires_in: 600})});
    },
    document: {querySelector: () => null},
    Promise: Promise, JSON: JSON, Object: Object, Date: Date, Error: Error,
    Math: Math, parseInt: parseInt, isNaN: isNaN,
  };
  ctx.window = ctx;
  ctx.window.performance = ctx.performance;
  vm.createContext(ctx);
  vm.runInContext(SRC, ctx);
  return {live: ctx.diski9LucyLive, log: log, tick: (s) => { now += s * 1000; },
          room: () => log.rooms[log.rooms.length - 1]};
}

function answer(room, m, extra) {
  setImmediate(() => room.deliver(Object.assign(
    {status: "completed", text: "ok:" + m.text, rid: m.rid}, extra || {})));
}

async function scenario(name, fn) {
  try {
    const out = await fn();
    console.log(JSON.stringify(Object.assign({name: name}, out)));
  } catch (e) {
    console.log(JSON.stringify({name: name, error: String(e && e.message || e),
                                stage: e && e.stage}));
  }
}

(async () => {
  // a send within the session's life: one room, one session
  await scenario("fresh", async () => {
    const w = world({onSend: (r, m) => answer(r, m)});
    const a = await w.live.send("one", 1);
    w.tick(60);
    const b = await w.live.send("two", 1);
    return {sessions: w.log.sessions, rooms: w.log.rooms.length,
            sent: w.log.sent.map(s => s.room), replies: [a.text, b.text],
            disconnects: w.log.disconnects};
  });
  // idle past the renewal point (ttl 600 - margin 90 = 510 s): the old room is dropped
  // first and the message goes only through the fresh session
  await scenario("idle_renewal", async () => {
    const w = world({onSend: (r, m) => answer(r, m)});
    await w.live.send("one", 1);
    w.tick(520);
    const b = await w.live.send("two", 1);
    return {sessions: w.log.sessions, rooms: w.log.rooms.length,
            sent: w.log.sent.map(s => [s.room, s.text]), reply: b.text,
            first_room_state: w.log.rooms[0].state, disconnects: w.log.disconnects};
  });
  // just before the renewal point: no renewal
  await scenario("before_margin", async () => {
    const w = world({onSend: (r, m) => answer(r, m)});
    await w.live.send("one", 1);
    w.tick(500);
    await w.live.send("two", 1);
    return {sessions: w.log.sessions, rooms: w.log.rooms.length};
  });
  // a reply is pending when the renewal point passes: the room is kept (never dropped
  // under an awaited reply); the pending reply still arrives on it
  await scenario("pending_no_renewal", async () => {
    let held = null;
    const w = world({onSend: (r, m) => { if (m.text === "slow") { held = [r, m]; }
                                         else { answer(r, m); } }});
    await w.live.send("one", 1);
    const slow = w.live.send("slow", 1);
    await new Promise(r => setImmediate(r));
    w.tick(600);
    // another send while the reply is still awaited (e.g. a second tab or a re-enabled
    // composer): the room must not be dropped under the awaited reply
    const third = w.live.send("third", 1);
    await new Promise(r => setImmediate(r));
    const rooms_mid = w.log.rooms.length;
    const state_mid = w.log.rooms[0].state;
    answer(held[0], held[1]);
    const got = await slow;
    const t3 = await third;
    return {rooms_mid: rooms_mid, state_mid: state_mid, reply: got.text, third: t3.text,
            sessions: w.log.sessions};
  });
  // renewal fails: nothing is sent anywhere; the stage says nothing was sent
  await scenario("renewal_fails", async () => {
    const w = world({onSend: (r, m) => answer(r, m), sessionFails: (n) => n >= 2});
    await w.live.send("one", 1);
    w.tick(520);
    let err = null;
    try { await w.live.send("two", 1); } catch (e) { err = e.stage; }
    return {stage: err, sent: w.log.sent.map(s => s.text),
            first_room_state: w.log.rooms[0].state};
  });
  // the worker refuses an expired handoff anyway (e.g. clock skew): the existing path -
  // the room is dropped, the text goes back, nothing is resent by the client
  await scenario("expired_refusal", async () => {
    const w = world({onSend: (r, m) => setImmediate(() => r.deliver(
      {status: "refused", reason: "not_authorised", rid: m.rid}))});
    const out = await w.live.send("one", 1);
    return {stage: out.stage, unsent: out.unsent, sent: w.log.sent.length,
            state: w.log.rooms[0].state};
  });
  // a reply arriving after the page stopped waiting goes to the late handler; a refusal
  // without a waiting message does not
  await scenario("late_reply", async () => {
    const w = world({});
    const late = [];
    w.live.onLate((m) => late.push(m));
    const p = w.live.send("one", 1).catch(() => null);
    await new Promise(r => setImmediate(r));
    w.room().deliver({status: "completed", text: "late answer", rid: "not-waiting"});
    w.room().deliver({status: "refused", reason: "duplicate", rid: "x"});
    await new Promise(r => setImmediate(r));
    void p;
    return {late: late.map(m => m.text)};
  });
  process.exit(0);
})();
