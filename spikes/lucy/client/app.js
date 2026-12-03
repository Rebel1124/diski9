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
function panel(html) { $("panel").innerHTML = html; $("panel").scrollTop = 0; }
async function usage() {
  try { const u = await (await fetch("/usage")).json();
    $("usage").textContent = `Local estimate: $${u.committed_usd_estimate.toFixed(2)} of $${u.local_stop_usd.toFixed(2)} stop ($${u.spike_cap_usd} cap) · Cartesia credits used ${u.cartesia_free_credits_used} · Deepgram ${u.deepgram_minutes} min · searches ${u.openai_web_search_calls}`;
  } catch (e) { /* ignore */ }
}

function table(rows, cols) {
  return `<table><tr>${cols.map((c) => `<th>${esc(c)}</th>`).join("")}</tr>${rows.map((r) => `<tr>${cols.map((c) => `<td>${esc(typeof r[c] === "number" ? (Math.abs(r[c]) < 1 && c !== "odds" ? r[c].toFixed(3) : r[c]) : r[c])}</td>`).join("")}</tr>`).join("")}</table>`;
}

function renderPanel(msg) {
  switch (msg.type) {
    case "research_progress": panel(`<p class="warn">Research in progress: ${esc(msg.progress)}</p>`); break;
    case "research_cancelled": panel(`<p class="warn">Research cancelled.</p>`); break;
    case "research_failed": panel(`<p class="miss">Research failed: ${esc(msg.status?.error)}</p>`); break;
    case "research_findings": {
      const f = msg.findings, a = f.assessment;
      let h = `<p><span class="tag">run ${esc(f.run_id)}</span> <span class="tag">${f.sealed ? "sealed" : "draft"}</span>`;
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
    case "term_prompt": panel(`<p>Phrase ${msg.index + 1} of ${msg.total}. Read aloud naturally:</p><p class="phrase">${esc(msg.phrase)}</p>`); break;
    case "term_result": addMsg("Heard", msg.heard, "user").innerHTML += " " + msg.results.map(([t, h]) => `<span class="${h ? "hit" : "miss"}">[${esc(t)}]</span>`).join(" "); break;
    case "term_done": panel(`<p class="hit">Term test complete. Results are in local/metrics-*.jsonl (hit/miss only).</p>`); break;
    case "session_end": panel(`<p class="warn">Session ended: ${esc(msg.reason)}</p>`); break;
  }
  usage();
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
    const fromAgent = info.identity !== room.localParticipant.identity;
    const id = reader.info.id; const final = reader.info.attributes?.["lk.transcription_final"] === "true";
    let text = ""; let el = interim.get(id);
    for await (const chunk of reader) {
      text += chunk;
      if (!el) { el = addMsg(fromAgent ? "Lucy" : "You", "", fromAgent ? "" : "user"); interim.set(id, el); }
      el.innerHTML = `<b>${fromAgent ? "Lucy" : "You"}:</b> ${esc(text)}`;
    }
    if (final || fromAgent) interim.delete(id);
  });
  room.registerTextStreamHandler("lucy.panel", async (reader) => { renderPanel(JSON.parse(await reader.readAll())); });
  await room.connect(url, token);
  for (const p of room.remoteParticipants.values()) agentId = agentId || p.identity;
  const wantAudio = sel !== "chat";
  if (wantAudio) await room.localParticipant.setMicrophoneEnabled(true);
  audioOn = wantAudio; setConnected(true);
  if (!wantAudio) setTimeout(() => setMode(false), 1500);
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
  if (on) { $("toggle").textContent = audioOn ? "Switch to Chat" : "Switch to Talk"; $("mute").disabled = !audioOn; }
}
$("connect").onclick = () => start().catch((e) => { status(`Error: ${e.message}`); $("connect").disabled = false; });
$("toggle").onclick = () => setMode(!audioOn);
$("mute").onclick = async () => { const on = room.localParticipant.isMicrophoneEnabled; await room.localParticipant.setMicrophoneEnabled(!on); $("mute").textContent = on ? "Unmute mic" : "Mute mic"; };
$("end").onclick = async () => { await room?.disconnect(); setConnected(false); };
$("chatform").onsubmit = async (e) => {
  e.preventDefault(); const t = $("chat").value.trim(); if (!t || !room) return;
  $("chat").value = ""; addMsg("You", t, "user");
  await room.localParticipant.sendText(t, { topic: "lk.chat" });
};
usage();
