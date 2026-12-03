/* Lucy spike test client. Nothing is stored: the conversation lives in this page only. */
const LK = window.LivekitClient;
const $ = (id) => document.getElementById(id);
let room = null, audioOn = true, agentId = null;
const interim = new Map();

function esc(s) { return String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c])); }
function status(s) { $("status").textContent = s; }
function addMsg(who, text, cls = "") {
  const d = document.createElement("div");
  d.className = `msg ${cls}`; d.innerHTML = `<b>${esc(who)}:</b> ${esc(text)}`;
  $("log").appendChild(d); $("log").scrollTop = 1e9; return d;
}
function transcriptKey(identity, segmentId, streamId) { return `${identity}|${segmentId || streamId}`; }
function opLine(op) {
  if (!op) return "";
  const label = { pending: "Pending", running: "Running", completed: "Completed", failed: "Failed", cancelled: "Cancelled" }[op.state] || op.state;
  let t = `<span class="tag op-${esc(op.state)}">${esc(label)}</span> ${esc(op.fixture)}`;
  if (op.state === "pending" || op.state === "running") t += ` · ${esc(op.progress || op.stage)} · ${esc(op.elapsed_s)} s`;
  if (op.state === "failed") t += ` · stage ${esc(op.stage)} · ${esc(op.reason_text || op.reason)} · after ${esc(op.elapsed_s)} s`;
  return `<p>${t}</p>`;
}
function panel(html) { $("panel").innerHTML = html; $("panel").scrollTop = 0; }
async function usage() {
  try { const u = await (await fetch("/usage")).json();
    const basis = u.stop_basis === "cap_relevant" ? "cap-relevant: subscription + non-plan usage" : "all usage estimates";
    $("usage").textContent = `Counted against stop: $${u.stop_basis_usd.toFixed(2)} of $${u.local_stop_usd.toFixed(2)} (${basis}) · headroom $${u.headroom_usd.toFixed(2)} · cap $${u.spike_cap_usd} · resource estimate $${u.committed_usd_estimate.toFixed(2)} · Cartesia left ≈ ${u.cartesia_remaining_estimate ?? "not recorded"} · searches ${u.openai_web_search_calls}`;
  } catch (e) { /* ignore */ }
}

function table(rows, cols) {
  return `<table><tr>${cols.map((c) => `<th>${esc(c)}</th>`).join("")}</tr>${rows.map((r) => `<tr>${cols.map((c) => `<td>${esc(typeof r[c] === "number" ? (Math.abs(r[c]) < 1 && c !== "odds" ? r[c].toFixed(3) : r[c]) : r[c])}</td>`).join("")}</tr>`).join("")}</table>`;
}

function renderPanel(msg) {
  switch (msg.type) {
    case "research_progress": panel(opLine(msg.operation) || `<p class="warn">Research in progress: ${esc(msg.progress)}</p>`); break;
    case "research_cancelled": panel(opLine(msg.operation) + `<p class="warn">Research cancelled. No findings or numbers were produced.</p>`); break;
    case "research_failed": panel(opLine(msg.operation) + `<p class="miss">Research did not complete. No findings, adjustments or probabilities were produced.</p>`); break;
    case "fact_check": panel(factHtml(msg.result)); break;
    case "research_findings": {
      const f = msg.findings, a = f.assessment;
      let h = opLine(msg.operation) + `<p><span class="tag">run ${esc(f.run_id)}</span> <span class="tag">${f.sealed ? "sealed" : "draft"}</span>`;
      if (f.market_exposure_check?.possible_market_exposure) h += ` <span class="tag warn">possible market exposure</span>`;
      h += `</p><p>${esc(a.summary)}</p>`;
      h += table(a.categories.map((c) => ({ category: c.key, home: c.home, away: c.away, impact: c.impact_confidence, rationale: c.rationale })), ["category", "home", "away", "impact", "rationale"]);
      h += `<p><small>${esc(a.overlap_note)}</small></p><p><small>Uncertainty: ${esc(a.uncertainty)}</small></p>`;
      for (const c of a.categories) for (const fd of c.findings) h += `<div><span class="tag">${esc(c.key)} · ${esc(fd.evidence_class)}</span> ${esc(fd.claim)} ${fd.source_urls.map((u) => `<a href="${esc(u)}" target="_blank" rel="noopener noreferrer">source</a>`).join(" ")}</div>`;
      if (msg.preview) h += previewHtml(msg.preview);
      if (f.warnings?.length) h += `<p class="warn">${f.warnings.map(esc).join("<br>")}</p>`;
      panel(h); break;
    }
    case "preview": panel(previewHtml(msg.preview)); break;
    case "revision": panel(msg.result.refused ? `<p class="miss">${esc(msg.result.refused)}</p>` : `<p><span class="tag">revision ${msg.result.revision}</span> ${esc(msg.result.label)}</p>` + previewHtml(msg.result.preview)); break;
    case "market_comparison": {
      const r = msg.result; if (r.refused) { panel(`<p class="miss">${esc(r.refused)}</p>`); break; }
      let h = `<p><span class="tag">revealed after seal</span> ${esc(r.market)} · prices: ${esc(r.price_source)} ${esc(r.captured_at)}</p><p><small>${esc(r.reference_note)}</small></p><h3>Diski 9 model</h3>${table(r.diski9_model || [], ["outcome", "probability", "odds", "market_probability", "edge_pp", "ev"])}`;
      h += r.lucy_adjusted ? `<h3>Lucy's adjusted view</h3>${table(r.lucy_adjusted, ["outcome", "probability", "odds", "market_probability", "edge_pp", "ev"])}<p><small>${esc(r.lucy_note)}</small></p>` : `<p><small>Lucy's view is unadjusted.</small></p>`;
      panel(h); break;
    }
    case "term_prompt": $("next").disabled = false; panel(`<p>Phrase ${msg.index + 1} of ${msg.total}. Read aloud naturally:</p><p class="phrase">${esc(msg.phrase)}</p>`); break;
    case "term_result": addMsg(`Heard (${msg.completed_by})`, msg.heard, "user").innerHTML += " " + msg.results.map(([t, h]) => `<span class="${h ? "hit" : "miss"}">[${esc(t)}]</span>`).join(" "); break;
    case "term_done": panel(`<p class="hit">Term test complete. Results are in local/metrics-*.jsonl (hit/miss only).</p>`); break;
    case "session_end": panel(`<p class="warn">Session ended: ${esc(msg.reason)}</p>`); break;
  }
  usage();
}
function factHtml(r) {
  if (!r || r.refused) return `<p class="miss">${esc(r?.refused)}</p>`;
  let h = `<p><span class="tag">fact check</span> <span class="tag">${esc(r.status)}</span>${r.reused ? ' <span class="tag">reused</span>' : ""}</p><p><b>${esc(r.question)}</b></p><p>${esc(r.answer)}</p>`;
  if (r.as_of) h += `<p><small>As of ${esc(r.as_of)}</small></p>`;
  for (const s of r.sources || []) h += `<div><a href="${esc(s.url)}" target="_blank" rel="noopener noreferrer">${esc(s.title || s.url)}</a> <small>${esc(s.date || "date not stated")}</small></div>`;
  if (r.conflicts) h += `<p class="warn">Conflicting sources: ${esc(r.conflicts)}</p>`;
  return h;
}
function previewHtml(p) {
  if (!p || p.refused) return `<p class="miss">${esc(p?.refused)}</p>`;
  const eg = p.estimated_goals;
  const rows = Object.keys(p.revised).map((k) => ({ outcome: k, start: p.start[k], revised: p.revised[k], fair_odds: p.fair_odds[k] }));
  return `<h3>Preview</h3><p>Estimated goals: ${eg.start.home} → <b>${eg.final.home}</b> v ${eg.start.away} → <b>${eg.final.away}</b></p>${table(rows, ["outcome", "start", "revised", "fair_odds"])}`;
}

async function start() {
  const sel = $("mode").value;
  const mode = sel.startsWith("terms") ? "terms" : "lucy";
  const keyterms = sel === "terms" ? "0" : "1";
  $("connect").disabled = true; status("Requesting token...");
  const r = await fetch(`/token?mode=${mode}&keyterms=${keyterms}`, { method: "POST" });
  if (!r.ok) { status(`Refused: ${(await r.text()).slice(0, 200)}`); $("connect").disabled = false; return; }
  const { url, token } = await r.json();
  room = new LK.Room({ adaptiveStream: true, dynacast: true });
  room.on(LK.RoomEvent.TrackSubscribed, (track) => { if (track.kind === "audio") document.body.appendChild(track.attach()); });
  room.on(LK.RoomEvent.ParticipantConnected, (p) => { if (p.isAgent || p.identity.startsWith("agent")) { agentId = p.identity; status("Lucy joined"); } });
  room.on(LK.RoomEvent.Disconnected, () => { status("Disconnected"); setConnected(false); });
  room.on(LK.RoomEvent.Reconnecting, () => status("Reconnecting..."));
  room.on(LK.RoomEvent.Reconnected, () => status("Reconnected"));
  room.registerTextStreamHandler("lk.transcription", async (reader, info) => {
    // One message per speech SEGMENT. LiveKit sends each interim user transcript as a new
    // stream (new stream id) carrying the same lk.segment_id, so keying by stream id made
    // every interim update a duplicate line (Test 5 run 2). Each stream carries the whole
    // current text, so it replaces the segment's provisional message.
    const fromAgent = info.identity !== room.localParticipant.identity;
    const attrs = reader.info.attributes || {};
    const key = transcriptKey(info.identity, attrs["lk.segment_id"], reader.info.id);
    const final = attrs["lk.transcription_final"] === "true";
    let text = ""; let el = interim.get(key);
    for await (const chunk of reader) {
      text += chunk;
      if (!el) { el = addMsg(fromAgent ? "Lucy" : "You", "", fromAgent ? "" : "user"); interim.set(key, el); }
      el.innerHTML = `<b>${fromAgent ? "Lucy" : "You"}:</b> ${esc(text)}`;
      el.classList.toggle("provisional", !final && !fromAgent);
    }
    if (el && final) { el.classList.remove("provisional"); interim.delete(key); }
  });
  room.registerTextStreamHandler("lucy.panel", async (reader) => { renderPanel(JSON.parse(await reader.readAll())); });
  await room.connect(url, token);
  for (const p of room.remoteParticipants.values()) agentId = agentId || p.identity;
  const wantAudio = sel !== "chat";
  if (wantAudio) await room.localParticipant.setMicrophoneEnabled(true);
  audioOn = wantAudio; setConnected(true);
  if (!wantAudio) setTimeout(() => setMode(false), 1500);
  $("next").hidden = !sel.startsWith("terms");
  status(`Connected (${sel})`); usage();
}
async function setMode(audio) {
  audioOn = audio;
  await room.localParticipant.setMicrophoneEnabled(audio);
  if (agentId) {
    try { await room.localParticipant.performRpc({ destinationIdentity: agentId, method: "lucy.set_mode", payload: JSON.stringify({ audio }) }); }
    catch (e) { status(`Mode switch failed: ${e.message}`); }
  }
  $("toggle").textContent = audio ? "Switch to Chat" : "Switch to Talk";
  $("mute").disabled = !audio;
}
function setConnected(on) {
  for (const id of ["toggle", "mute", "end", "chat", "send"]) $(id).disabled = !on;
  $("connect").disabled = on;
  if (!on && typeof LAT !== "undefined") { LAT.mic = null; LAT.agent = null; LAT.turns = 0; }
  if (!on) $("next").disabled = true;
  if (on) { $("toggle").textContent = audioOn ? "Switch to Chat" : "Switch to Talk"; $("mute").disabled = !audioOn; }
}
$("connect").onclick = () => start().catch((e) => { status(`Error: ${e.message}`); $("connect").disabled = false; });
$("toggle").onclick = () => setMode(!audioOn);
$("mute").onclick = async () => { const on = room.localParticipant.isMicrophoneEnabled; await room.localParticipant.setMicrophoneEnabled(!on); $("mute").textContent = on ? "Unmute mic" : "Mute mic"; };
$("next").onclick = async () => {
  if (!room || !agentId) return;
  $("next").disabled = true;  // re-enabled when the next phrase is shown
  try {
    const r = JSON.parse(await room.localParticipant.performRpc({ destinationIdentity: agentId, method: "lucy.term_next", payload: "{}" }));
    if (!r.accepted) { status(`Next ignored: ${r.reason}`); $("next").disabled = false; }
  } catch (e) { status(`Next failed: ${e.message}`); $("next").disabled = false; }
};
$("end").onclick = async () => { await room?.disconnect(); setConnected(false); };
$("chatform").onsubmit = async (e) => {
  e.preventDefault(); const t = $("chat").value.trim(); if (!t || !room) return;
  $("chat").value = ""; addMsg("You", t, "user");
  await room.localParticipant.sendText(t, { topic: "lk.chat" });
};
usage();

/* Browser-side latency (what you actually hear): energy detection on the local mic and
   on Lucy's received audio. Numbers only are sent to the local server (/metrics).
   Use a headset: speaker echo into the mic would confuse the detector. */
/* Browser-side latency v2 (Test 5 run 1 review).
   - Echo guard: on laptop speakers the mic hears Lucy. Mic energy only counts as the
     user while Lucy is silent (plus a 300 ms tail); a barge-in during her speech needs
     energy well above the threshold for 200 ms, so echo alone does not count.
   - Cold/warm: the first measured turn of a connection is labelled cold.
   - Audio condition (headset/speakers) is sent with every measurement. */
const LAT = { thr: 0.02, userSpeaking: false, userQuietSince: null, userStoppedAt: null,
  agentAudible: false, agentQuietSince: null, agentQuietAt: -1e9, interruptAt: null,
  bargeLoudSince: null, turns: 0, ctx: null, mic: null, agent: null };
function rms(an, buf) { an.getFloatTimeDomainData(buf); let s = 0; for (const v of buf) s += v * v; return Math.sqrt(s / buf.length); }
function analyser(track) {
  LAT.ctx = LAT.ctx || new AudioContext();
  const src = LAT.ctx.createMediaStreamSource(new MediaStream([track]));
  const an = LAT.ctx.createAnalyser(); an.fftSize = 1024; src.connect(an);
  return { an, buf: new Float32Array(an.fftSize) };
}
function audioCond() { return ($("cond") && $("cond").value) || "speakers"; }
function sendMetric(body) {
  body.mode = audioCond();
  fetch("/metrics", { method: "POST", body: JSON.stringify(body) }).catch(() => {});
}
function latencyTick() {
  const now = performance.now();
  if (LAT.mic && audioOn) {
    const level = rms(LAT.mic.an, LAT.mic.buf);
    const echoWindow = LAT.agentAudible || now - LAT.agentQuietAt < 300;
    if (echoWindow) {
      // barge-in: clearly louder than echo, sustained 200 ms
      if (level > LAT.thr * 3) {
        LAT.bargeLoudSince = LAT.bargeLoudSince ?? now;
        if (LAT.agentAudible && !LAT.interruptAt && now - LAT.bargeLoudSince >= 200) {
          LAT.interruptAt = LAT.bargeLoudSince; LAT.userSpeaking = true;
        }
      } else LAT.bargeLoudSince = null;
    } else if (level > LAT.thr) {
      LAT.userSpeaking = true; LAT.userQuietSince = null; LAT.userStoppedAt = null;
    } else if (LAT.userSpeaking) {
      LAT.userQuietSince = LAT.userQuietSince ?? now;
      if (now - LAT.userQuietSince > 400) { LAT.userSpeaking = false; LAT.userStoppedAt = LAT.userQuietSince; }
    }
  }
  if (LAT.agent) {
    const loud = rms(LAT.agent.an, LAT.agent.buf) > LAT.thr / 2;
    if (loud && !LAT.agentAudible) {
      LAT.agentAudible = true; LAT.agentQuietSince = null;
      if (LAT.userStoppedAt) {
        const s = (now - LAT.userStoppedAt) / 1000;
        if (s < 15) { LAT.turns += 1; sendMetric({ event: "browser_turn", first_audio_s: s, label: LAT.turns === 1 ? "cold" : "warm" }); }
        else sendMetric({ event: "browser_turn_long", first_audio_s: s });  // kept apart, never pooled
        LAT.userStoppedAt = null;
      }
    } else if (!loud && LAT.agentAudible) {
      LAT.agentQuietSince = LAT.agentQuietSince ?? now;
      if (now - LAT.agentQuietSince > 250) {
        LAT.agentAudible = false; LAT.agentQuietAt = LAT.agentQuietSince; LAT.bargeLoudSince = null;
        if (LAT.interruptAt) { sendMetric({ event: "browser_interruption", stop_s: (LAT.agentQuietSince - LAT.interruptAt) / 1000 }); LAT.interruptAt = null; }
      }
    } else if (loud) LAT.agentQuietSince = null;
  }
}
setInterval(latencyTick, 20);
function attachLatency() {
  if (!room) return;
  const pub = room.localParticipant.getTrackPublication(LK.Track.Source.Microphone);
  if (pub?.track && !LAT.mic) LAT.mic = analyser(pub.track.mediaStreamTrack);
  for (const p of room.remoteParticipants.values()) for (const t of p.audioTrackPublications.values())
    if (t.track && !LAT.agent) LAT.agent = analyser(t.track.mediaStreamTrack);
  LAT.ctx?.resume();
}
setInterval(attachLatency, 1000);
