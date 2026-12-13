/* Diski 9 client-side helpers (no framework). */
window.dccFunctions = window.dccFunctions || {};

/* Probability threshold: the exact value above the slider thumb. */
window.dccFunctions.thresholdLabel = function (value) {
  return value <= 0 ? "Any" : Math.round(value) + "%";
};

/* Estimated-goal boxes are text inputs (so they can show 1.60, not 1.6). Arrow keys
   still step them like number inputs: 0.01 for final estimates, 0.05 for category
   adjustments. Values are validated on the server. */
document.addEventListener("keydown", function (e) {
  const el = e.target;
  if (!(el instanceof HTMLInputElement)) return;
  const box = el.closest(".goal-input");  // Dash 4 puts the className on a wrapper
  if (!box || (e.key !== "ArrowUp" && e.key !== "ArrowDown")) return;
  const step = box.classList.contains("step-005") ? 0.05 : 0.01;
  const current = parseFloat((el.value || "0").replace(",", ".")) || 0;
  let next = Math.round((current + (e.key === "ArrowUp" ? step : -step)) * 100) / 100;
  const min = box.classList.contains("allow-negative") ? -10 : 0;
  next = Math.min(10, Math.max(min, next));
  const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value").set;
  setter.call(el, next.toFixed(2));
  el.dispatchEvent(new Event("input", { bubbles: true }));
  e.preventDefault();
});

/* Full-value tooltips for filter values that must be truncated on narrow screens. */
(function () {
  function label() {
    document.querySelectorAll(".filters .dash-dropdown").forEach(function (el) {
      const items = [...el.querySelectorAll(".dash-dropdown-value-item")].map(function (i) {
        return i.innerText.trim(); }).filter(Boolean);
      const v = el.querySelector(".dash-dropdown-value");
      const text = items.length > 1 ? items.join(", ") : (v ? v.innerText.trim() : "");
      if (text && el.getAttribute("title") !== text) { el.setAttribute("title", text); }
    });
    document.querySelectorAll(".filters .dates input").forEach(function (el) {
      if (el.value && el.getAttribute("title") !== el.value) { el.setAttribute("title", el.value); }
    });
  }
  new MutationObserver(label).observe(document.documentElement, { childList: true, subtree: true, characterData: true });
  document.addEventListener("DOMContentLoaded", label);
})();

/* Scenario A3: educational term popovers (``.term-info``). Native <details> keeps mouse,
   keyboard (Tab, Enter/Space) and touch working without hover. When one opens it is
   positioned in the viewport (fixed, clamped to 12 px margins) so it is never clipped
   by a scrolling table or the screen edge; only one is open at a time; Escape or a tap
   outside closes it and returns focus to its icon. CP9.6: the Model Signal pills on the
   outcome cards (``.ch-sig``) share this behaviour. */
(function () {
  const MARGIN = 12;
  const SEL = "details.term-info, details.ch-sig";
  const OPEN = "details.term-info[open], details.ch-sig[open]";
  function place(d) {
    const pop = d.querySelector(":scope > .info-pop");
    const btn = d.querySelector(":scope > summary");
    if (!pop || !btn) return;
    pop.style.position = "fixed";
    const w = Math.min(320, window.innerWidth - 2 * MARGIN);
    pop.style.width = w + "px";
    const r = btn.getBoundingClientRect();
    let left = Math.min(Math.max(MARGIN, r.left - 8), window.innerWidth - w - MARGIN);
    let top = r.bottom + 6;
    pop.style.left = left + "px";
    pop.style.top = top + "px";
    pop.style.right = "auto";
    const h = pop.getBoundingClientRect().height;
    if (top + h > window.innerHeight - MARGIN && r.top - 6 - h > MARGIN) {
      pop.style.top = (r.top - 6 - h) + "px";  // not enough room below: open above
    }
  }
  function closeAll(except) {
    document.querySelectorAll(OPEN).forEach(function (d) {
      if (d !== except) d.open = false;
    });
  }
  document.addEventListener("toggle", function (e) {
    const d = e.target;
    if (!(d instanceof HTMLDetailsElement) || !d.matches(SEL)) return;
    if (d.open) { closeAll(d); place(d); }
  }, true);
  document.addEventListener("keydown", function (e) {
    if (e.key !== "Escape") return;
    const d = document.querySelector(OPEN);
    if (!d) return;
    d.open = false;
    const s = d.querySelector(":scope > summary");
    if (s) s.focus();
  });
  document.addEventListener("click", function (e) {
    if (!e.target.closest || e.target.closest(SEL)) return;
    closeAll(null);
  });
  function reflow() {
    document.querySelectorAll(OPEN).forEach(place);
  }
  window.addEventListener("resize", reflow);
  window.addEventListener("scroll", reflow, true);
})();

/* CP9.6 enhancement F: "What could change this?" in Lucy's recommendation is a native
   <details> (mouse, keyboard and touch work without this script). It stays open until
   dismissed: its own summary, a click or tap outside it, or Escape, which also returns
   focus to its summary when focus was inside. Display only: nothing is sent and no Dash
   callback listens to it. */
(function () {
  const SEL = "details.lucy-wcc[open]";
  document.addEventListener("keydown", function (e) {
    if (e.key !== "Escape") return;
    const open = document.querySelectorAll(SEL);
    if (!open.length) return;
    const active = document.activeElement;
    open.forEach(function (d) {
      const inside = active && d.contains(active);
      d.open = false;
      const s = d.querySelector(":scope > summary");
      if (inside && s) s.focus();
    });
  });
  document.addEventListener("click", function (e) {
    const t = e.target;
    document.querySelectorAll(SEL).forEach(function (d) {
      if (!(t instanceof Node) || !d.contains(t)) d.open = false;
    });
  });
})();

/* CP9.6 enhancement J: a message held while a match loads. Send stays held (nothing is
   dispatched against a match that is still loading) and says so in the composer; when the
   match is ready the notice says so, and nothing is ever sent automatically. If the match
   changes while a message is held, the text stays in the box, the notice names the new
   match and a deliberate Send is required. Text is only ever set as plain text (Dash
   children strings), never as HTML. While loading, Send is marked aria-disabled. */
(function () {
  let held = null;  // {w, fid, label, changed}
  function setNote(w, text) {
    if (!window.dash_clientside || !window.dash_clientside.set_props) return;
    try { window.dash_clientside.set_props({type: "lucy-hold", w: w}, {children: text}); }
    catch (e) { /* that view is not on screen */ }
  }
  function chipLabel(fid) {
    const el = document.querySelector('[data-lucy-fixture="' + fid + '"]');
    return el ? el.textContent.trim() : null;
  }
  function waiting() {
    const name = held.label || "the selected match";
    return (held.changed ? "You changed match to " + name + ". " : "") +
      "Waiting for " + name + " to finish loading. Your message hasn't been sent; " +
      "press Send when it's ready.";
  }
  window.diski9LucyHold = {
    /* Send or Enter pressed with text while a match loads: hold it and say so */
    hold: function (w) {
      const shown = window.__lucyCtxShown;
      const fid = window.__lucyCtxWant !== undefined ? window.__lucyCtxWant
                                                     : (shown ? shown.f : null);
      const label = window.__lucyWantLabel || null;
      const changed = !!(held && held.w === w && held.changed);
      held = {w: w, fid: fid, label: label, changed: changed};
      setNote(w, waiting());
    },
    /* the match in context is changing (picker, an earlier match, Ask Lucy) */
    changing: function (fid, label) {
      if (!held || fid === held.fid) return;
      held.fid = fid; held.label = label || null; held.changed = true;
      setNote(held.w, waiting());
    },
    /* the requested match is drawn: say it is ready; never send */
    ready: function (fid) {
      if (!held) return;
      if (fid !== held.fid) { held.changed = true; held.fid = fid; held.label = null; }
      const name = chipLabel(fid) || held.label || "The selected match";
      held.label = name;
      setNote(held.w, held.changed
        ? "You changed match to " + name + ". Your message hasn't been sent; press Send " +
          "to ask about " + name + "."
        : name + " is ready. Press Send.");
    },
    /* the owner sent a message from this composer: the held state ends */
    sent: function (w) {
      if (held && held.w === w) { held = null; }
      setNote(w, "");
    },
    state: function () { return held ? Object.assign({}, held) : null; }
  };
  function sync() {
    const on = document.body && document.body.dataset.lucyLoading === "1";
    document.querySelectorAll(".lucy-send").forEach(function (b) {
      if (on) { b.setAttribute("aria-disabled", "true"); }
      else { b.removeAttribute("aria-disabled"); }
    });
  }
  function watch() {
    new MutationObserver(sync).observe(document.body,
      {attributes: true, attributeFilter: ["data-lucy-loading"]});
    sync();
  }
  if (document.body) { watch(); } else { document.addEventListener("DOMContentLoaded", watch); }
})();

/* Training Ground (CP3B-1): open the topic card a link points to (/learn#tg-...).
   Works for direct loads, in-page chip links and dcc.Link navigation (no hashchange). */
(function () {
  let done = "";
  function openTarget() {
    const h = window.location.hash;
    if (!h || h.indexOf("#tg-") !== 0) { done = ""; return; }
    if (h === done) return;
    const el = document.getElementById(h.slice(1));
    if (!el) return;
    // a topic card, or an anchor inside one (e.g. #tg-tempo within Power & Tempo):
    // open the card and any expander around the anchor; a level heading just scrolls
    for (let d = el.closest("details"); d; d = d.parentElement && d.parentElement.closest("details")) {
      d.open = true;
    }
    el.scrollIntoView({ block: "start" });
    done = h;
  }
  window.addEventListener("hashchange", function () { done = ""; openTarget(); });
  window.addEventListener("popstate", function () { done = ""; setTimeout(openTarget, 0); });
  new MutationObserver(openTarget).observe(document.documentElement,
                                           { childList: true, subtree: true });
})();

/* Phase 8 CP6.2: Escape dismisses an open celebration card (the same action as its
   Dismiss button, so it is acknowledged through the server). Focus is never moved. */
document.addEventListener("keydown", function (e) {
  if (e.key !== "Escape" || e.defaultPrevented) return;
  const card = document.querySelector(".cel-card");
  const btn = document.getElementById("cel-dismiss");
  if (card && btn && card.getClientRects().length) btn.click();  // fixed: no offsetParent
});

/* Phase 8 CP7.2: a confirmed portfolio opened from a leaderboard name is brought into
   view. The wrapper appears only after an explicit selection (the slot is empty when a
   leaderboard loads), and each selection replaces it with a new element, so each one
   scrolls once. Reduced-motion preferences get an instant jump instead of smooth motion. */
(function () {
  let shown = null;
  function reveal() {
    const el = document.querySelector(".lb-pf-result");
    if (!el || el === shown) return;
    shown = el;
    const reduce = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    el.scrollIntoView({ behavior: reduce ? "auto" : "smooth", block: "start" });
  }
  new MutationObserver(reveal).observe(document.documentElement, { childList: true, subtree: true });
})();

/* CP9.6-B/C: Plotly charts inside a collapsed <details> are laid out at a default width
   while hidden. When any <details> opens, ask the responsive charts inside it to resize
   to their real container ('toggle' does not bubble, so listen in the capture phase). */
document.addEventListener("toggle", function (e) {
  const d = e.target;
  if (!d.open || !window.Plotly || !d.querySelectorAll) return;
  d.querySelectorAll(".js-plotly-plot").forEach(function (g) {
    try { window.Plotly.Plots.resize(g); } catch (err) { /* chart not ready yet */ }
  });
}, true);

// CP9.6-B/C: arrow keys move between the Match Lab stage tabs (standard tablist keys).
document.addEventListener('keydown', function (e) {
  const tab = e.target.closest && e.target.closest('.lab-tabs [role="tab"]');
  if (!tab || !['ArrowRight', 'ArrowLeft', 'Home', 'End'].includes(e.key)) { return; }
  const tabs = Array.from(tab.parentElement.querySelectorAll('[role="tab"]'));
  let i = tabs.indexOf(tab);
  if (e.key === 'ArrowRight') { i = (i + 1) % tabs.length; }
  else if (e.key === 'ArrowLeft') { i = (i - 1 + tabs.length) % tabs.length; }
  else if (e.key === 'Home') { i = 0; } else { i = tabs.length - 1; }
  e.preventDefault();
  tabs[i].focus();
  tabs[i].click();
});

/* CP9.6-D: Lucy's conversations follow the newest message (workspace and dock). */
(function () {
  function follow(box) { box.scrollTop = box.scrollHeight; }
  const seen = new WeakSet();
  new MutationObserver(function () {
    document.querySelectorAll(".lucy-transcript").forEach(function (box) {
      if (!seen.has(box)) {
        seen.add(box);
        new MutationObserver(function () { follow(box); }).observe(box, { childList: true });
        follow(box);
      }
    });
  }).observe(document.documentElement, { childList: true, subtree: true });
})();

// CP9.6 (CI 229): warn before leaving the page while selection changes are still being
// applied (the queue lives in this page only). The status callback sets the flag.
window.addEventListener("beforeunload", function (e) {
  if (window.__d9Pending) {
    e.preventDefault();
    e.returnValue = "";
  }
});
