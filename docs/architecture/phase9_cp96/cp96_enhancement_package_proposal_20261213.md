# CP9.6 consolidated enhancement package: dependency review and implementation proposal

**Date:** 13 December 2026.
**Status:** proposal for owner review. Nothing is implemented. Authorised by the owner on 13 Dec 2026 for read-only investigation, planning and documentation only (register P9-CP96-ENH-PLAN).
**Baseline:** `feature/phase-9-lucy` at `5b5f93f` (Stage 3 formally closed; CI 240 green at `41a88c3`).
**Mockups:** [`wireframes/enhancement_package_mockups.html`](wireframes/enhancement_package_mockups.html), with renders at 1280 px and 390 px (`wireframes/enh_mockups_1280.png`, `wireframes/enh_mockups_390.png`). They use the application's colour tokens; the data in them is invented.

The package has eleven workstreams, A–K, using the owner's lettering. Model Signal (K) stays a distinct workstream with its own acceptance criteria. All file references are to `src/diski9/` unless stated otherwise.

---

## 0. Summary

- **Feasibility:** every workstream can be delivered as **presentation, Lucy-tool and Lucy-instruction changes** only. None needs:
  - a Goal Model, Power & Tempo, market, selection, scoring or financial change;
  - a database migration;
  - an API-Football request;
  - a paid call.
- **Form Score has no substantive mathematical dependency** (§D). It feeds nothing: not the Goal Model, forecasts, ranking, buckets, eligibility, scoring, fingerprints or sealed research input. It is safe to retire from active use.
  - The only coupling is architectural: it sits inside the cached screener payload, whose hash is versioned. The proposal therefore retires it from **display and Lucy only**, leaving the engine payload untouched, so no `ENGINE_VERSION` bump and no recomputation of cached rows are needed.
- **League Outcome Statistics (A) are already calculated.** The home, draw and away frequencies are computed today over exactly the same matches as goals per match (`screener/goal_model.py:200-213`, cached at `goal_model.py:323`), but never displayed. A is a presentation and tool change.
- **Model Signal (K): the 11 Dec design is still valid against the current code**, with one presentation constraint and one numerical point for decision:
  - the outcome card is an HTML `button`, so the keyboard and touch explanation must be a separate control beside it, not inside it;
  - exact decimal boundaries are not exactly representable in binary floating point (§K3).
- **"Match 1557515" (G) has an established cause.** This week's list takes names only from *upcoming* fixtures, so a match that has kicked off or finished loses its name. The names are already in the local football store.
- **Estimated effort:** about **38–55 hours** in total, including shared regression, browser checks and documentation, with one integrated CI (§6).
- **Owner decisions:** ten are listed in §7. Each has a recommendation, and none blocks the plan.

---

## 1. Reconciliation of requirements

Sources:
- the owner instruction of 13 Dec 2026;
- register P9-CP96-LOS (12 Dec), P9-CP96-POST-S3-ENH, P9-CP96-S3-CORRECT and P9-CP96-S3-CLOSED;
- the Model Signal research, clarifications and final design decisions of 11 Dec 2026 (session record; not previously written to the register, so recorded now as P9-MSIG-DESIGN);
- the Stage 3 live findings.

| Item | Earlier record | 13 Dec instruction | Reconciled position |
|---|---|---|---|
| A. League Outcome Statistics | P9-CP96-LOS: home/draw/away %, completed match count, compact horizontal bar beside the Match Lab league goals statistics; Lucy read-only access; 3.5–7 h | Same, with no lookahead and sample size | As recorded; bar plus figures (§A). |
| B. Probabilities card | POST-S3-ENH (2): Lucy interface only; Match Lab and the Home screener keep odds | Same | As recorded. |
| C. Open in Match Lab | POST-S3-ENH (3); navigation check passed (S3-CORRECT) | Same order of elements | As recorded; one hard-coded caption must change (§C). |
| D. Form Score | POST-S3-ENH (5): remove the score out of 5 **and the league-average score** from active displays and Lucy's active tools; no replacement rating; no deletion or migration unless separately approved | Same, plus a full dependency review | As recorded (§D). The dependency review is in §D. |
| E. Streaks | POST-S3-ENH (5): "X consecutive wins" (muted green) or "X consecutive losses" (**muted coral**) in Match Lab Recent Form; no unbeaten, winless or draw indicators; no screener flags | "Won last 3" (green) or "Lost last 3" (**muted reddish**) | **The 13 Dec wording supersedes the earlier wording.** Losses use a muted red, **not coral**, so they stay clearly distinct from the coral Model Signal (§2.2). The exclusions are kept. |
| F. Prose and citations | POST-S3-ENH; S3-CORRECT additions (no "E7" in conversation; citation fix resolves mobile overflow) | Same, and covers the recommendation, "What could change this", findings and replies | As recorded (§F). |
| G. Fixture names | S3-CORRECT addition | Root cause, no API-Football | Cause established (§G). |
| H. Mobile overflow | S3-CORRECT addition | Defensive wrapping across components | §H. |
| I. Zero adjustments | S3-CORRECT addition | "0.00 xG"; no negative zero | §I. |
| J. Send held while loading | S3-CORRECT limitation | Four states | §J. |
| K. Model Signal | 11 Dec: rule, placement on Home and Match Lab cards, complete High Risk retirement, wording, zero handling, 7–12 h | Incorporated into this package | As decided on 11 Dec (§K). K4 figures reconciled exactly (§K4). |

**Kept from the 11 Dec Model Signal decisions** (still valid; restated so that nothing is lost):
- Model Signal is never shown in the selection tracker or final review.
- It never changes because of Your View or Lucy.
- The rule stays outside the competition configuration fingerprint.
- There is no market-level de-duplication.
- High Risk retirement covers Home cards, Match Lab cards, the tracker, the final review and Training Ground references.
- The underdog caveat goes with the warning panel; this was accepted.
- No replacement risk warning.
- Indicative reviews after about 3–4 weeks (frequency and usefulness) and about 8–12 weeks (calibration), subject to data. They remain future research and are outside this package.
- The tendency for the model to rate favourites lower than the market stays a future research topic. No Match Lab explainer is added.

---

## 2. Architecture and shared components

### 2.1 Affected components

| Component | Workstreams | Nature |
|---|---|---|
| `app/power_tempo.py` (Identify, "Average goals per match") | A | add a results bar beneath the goals sentence |
| `screener/ratings.py` `league_ratings` | A | add home/draw/away frequencies under a **new sibling key**, never inside the `display` block that the sealed research profile copies |
| `app/lab.py` `form_context`, `_recent_summary`; `app/views.py` form helpers; `style.css` | D, E | "Recent form (Diski Form Score)" becomes "Recent results", with streak pills |
| new pure module `screener/streaks.py` (or `football_tools/streaks.py`) | E | streak function, shared by Match Lab and Lucy |
| `football_tools/form_tool.py`, `lucy/registry.py`, `lucy/assistant.py` | A, D, E, F | Lucy's tools and instructions |
| `football_tools/ratings_tool.py` | A | league outcome frequencies beside the league goal rates |
| `app/lucy_reference.py` (`probabilities_block`, `probabilities_card`) and `style.css` | B | Probabilities card |
| `app/lucy_ui.py` (Talking About; This week's matches; send guard) | C, G, J | layout, labels, notice |
| `app/lucy_markdown.py`, `app/lucy_research_ui.py`, `style.css` | F, H, I | link rendering, wrapping, zero format |
| `lucy/challenges.py`, `lucy/owner_scenario.py` (`_xg`) | I | zero format for future text |
| `challenge/guidance.py`, `app/challenge/components.py`, `app/challenge/pages.py`, `app/education.py`, `style.css` | K | High Risk retired; Model Signal added |

**Shared work:**
- D and E change the same Match Lab card and the same Lucy tool (`recent_form`).
- A and E both add descriptive fields to Lucy's read-only tools.
- F and H are one rendering change.
- B, C, G, J and F all touch the Lucy workspace and share one browser test harness.
- K and the responsive checks share the existing three-width, mouse-keyboard-touch harness in `tests/test_a3_guidance_browser.py`.

### 2.2 Indicator colours (one system, distinct meanings)

| Indicator | Where | Colour | Text, never colour alone |
|---|---|---|---|
| Winning streak | Match Lab Investigate, Recent results row | muted green, from the existing `--win` (#3fb950): tint 13%, text #7ee08f | "Won last N" |
| Losing streak | same row | muted red, from the existing `--loss` (#f85149): tint 12%, text #ff9a93 | "Lost last N" |
| Model Signal | Home and Match Lab outcome cards only | new muted coral token `--signal` (#f4a08a text, rgba(240,128,104,.14) tint, .55 line) | "Model Signal", plus a dot icon |

**How they stay distinguishable:**
- The streak pills and Model Signal **never appear in the same component**: team rows versus outcome cards.
- Each has its own words.
- The coral is visibly warmer than the loss red and distinct from the Challenger amber (#f2b84b) and the away-outcome amber (#e5ae52).
- Lucy's negative-adjustment heading colour (#f0857a) is used only inside Lucy's research panel, never next to outcome cards.

### 2.3 Lucy tools, schemas, instructions and research context

| Change | Workstream | Paid-path impact |
|---|---|---|
| `recent_form`: drop the Form Score, league-average score and form difference; keep results in order, the match list, W/D/L, goals for and against; add `streak` per team. The tool name is unchanged, so stored replies still read naturally. | D, E | Conversation tool output only. No sealed input changes. |
| `team_ratings`: add `league_outcomes` (home/draw/away %, matches, as-of) beside `league_rates` | A | Same. The sealed-first path is verified during implementation; if the sealed profile is served, the frequencies come from the same cutoff and are labelled as context. |
| `WORKSPACE_RULES` (`assistant.py:40-47`) and the `recent_form` description (`registry.py:326-333`) | D, E | Instruction text. Keeps "recent results are not Power", the double-counting rule and "never an automatic adjustment"; adds "a streak describes the past, not the next result". |
| Workspace rule on prose: name sources in words; never write evidence numbers (E7), internal fixture ids or raw URLs; links only as `[source name](url)` | F | Instruction text for the conversation model only. |
| **Unchanged:** research methodology, C2a/C2b prompts, validators, bands, limits, the sealed research input `/1` and `/2`, budgets and ceilings | — | — |

**Historical compatibility:**
- Sealed research inputs contain the form *window* (W/D/L, goals for and against, count), not the score. They are untouched.
- Stored conversations hold reply text only. An older reply that mentions a Form Score stays as written.
- Old `screener_results` rows keep their form columns.
- Research modules and their tests (`research/form_*.py`, `test_diski_form_score.py` and others) are historical research and are kept.

### 2.4 Implications for CP9.7 and CP9.8

- **CP9.7 (Your View integration):**
  - Model Signal deliberately ignores Your View, so the two coexist without coupling.
  - Retiring the Form Score removes one ambiguous number Lucy might otherwise carry into Your View discussions.
  - League outcomes and streaks are context, never inputs to Your View.
  - Nothing here pre-empts CP9.7's design.
- **CP9.8 (voice):**
  - Prose without raw links, evidence numbers or fixture ids reads more naturally aloud.
  - "Won last 4" is speakable.
  - Model Signal and the Probabilities card are visual only.
  - Nothing here constrains voice.

---

## A. League Outcome Statistics

**Existing conventions** (`screener/ratings.py:481-536`; `goal_model.league_rates` and `league_frequencies` at 190-213):
- only the fixture's competition and season;
- only completed matches (FT/AET/PEN with a score), eligible under `stats_exclusion_reason` (postponed, cancelled, abandoned, awarded, void and play-off fixtures excluded);
- neutral venues excluded;
- kickoff before the cutoff `min(as_of, kickoff)` (`engine.py:559`), so there is **no lookahead**;
- minimum 20 matches (`COMPETITION_MIN`).

**Proposal:**
- Compute `league_frequencies(current)` on **the same `current` list** that produces the goals-per-match figure, so the two always describe the same matches.
- Store it in `league_ratings` under a new sibling key (`outcomes`).
- Show it in the existing "Average goals per match" expander, under the home and away goals sentence (mockup A):
  - a "Results this season" heading;
  - a three-segment bar in the existing outcome colours (`--out-home`, `--out-draw`, `--out-away`);
  - a legend reading "Home win 44% · Draw 26% · Away win 30% · 152 matches".
- The bar's accessible label gives counts: "67 home wins, 39 draws, 46 away wins, from 152 matches".
- Percentages are whole numbers. If rounding makes them total 99 or 101, the counts in the label remain exact. No rebalancing.
- **Below 20 matches** the bar is replaced by "Not enough completed league matches yet (n of 20)", the same convention as the goals figure.
- **UEFA competitions:** the Power & Tempo card is hidden today (`power_tempo.py:116`), so no outcome statistics are shown there either.
- **Caption:** "Descriptive league context, not a probability for this match."
- **Lucy:** `team_ratings` returns the same figures with the match count and as-of. The instruction is to use them as league context only, never as a probability or an adjustment.
- **Not touched:** the separate BTTS/Over 2.5 league baseline in Investigate (minimum 30) is not changed and not merged.

---

## B. Probabilities card (Lucy Match Reference)

**Current** (`app/lucy_reference.py:233-348`):
- Columns: model, Lucy's view, "Market", "Odds".
- Lucy's column is blue through `.ref-table .col-lucy` (`style.css:2637`).
- No column widths are set; alignment comes from `table.grid .num` (right-aligned).

**Proposal:**
- Title "Probabilities".
- Remove the Odds column (`ODDS_NOTE` goes with it).
- `table-layout: fixed`, with a `colgroup` of outcome 34% and three numeric columns at 22% each.
- Headings and values centred; outcome labels left-aligned.
- One font size, weight and foreground colour (`--text`). The `.col-lucy` colour rule is dropped.
- Numbers formatted to one decimal place, as today.

**Kept:**
- the view switching and its labels: "Lucy's research", "Discussed view", "If scenario" and "Your scenario (not endorsed by Lucy)", with the view badge and the endorsed-versus-scenario distinction;
- the State B fitted-row caveat;
- the "a proposal only" line;
- the market freshness line (`views.freshness_text`).

**Footnotes** are simplified to at most two short lines.

**Unchanged:** odds data, market calculations and the Match Lab and Home screener odds.

**Tests to update:**
- `test_cp96d_lucy_ui.py:195,211-217`
- `test_cp96e_research.py:267,276,459`
- `test_cp96s3_collab.py:267-274`
- `test_cp96s3.py:660-680,735-745`

---

## C. Open in Match Lab

**Current:** a plain `dcc.Link` to `/lab?fixture=<id>&ctx=research`, last in the card (`lucy_ui.py:536-542`).

**Proposal** (mockup C):
- Move it directly under the "Talking about" heading.
- Full width, `--accent-dim` tint, a new `--accent-line` border token (replacing the ad hoc `rgba(45,212,191,.38)`), teal text, the Match Lab icon (`tactics`, as in the Match Lab page header) and a right arrow.
- Hover, focus-visible and disabled states (disabled when no match is selected).

The rest of the order is as specified. Navigation is unchanged, and the navbar link keeps its own behaviour.

**Also changes:**
- the hard-coded caption "(Open in Match Lab above)" at `lucy_reference.py:403`;
- the test at `tests/test_cp96d_lucy_ui.py:149`.

---

## D. Form Score: dependency findings and retirement

### D1. Calculation

`screener/calc.py:45-166`, "Model D", 0 to 5:
- Window: the last **8** eligible league matches of the same competition and season before the cutoff (`engine.py:83, 418-431`); no lookahead.
- Points part: 2.5·P/(3N).
- Goal-difference part: 2.5·(clip(GD, ±1.8N) + 1.8N)/(3.6N).
- No recency or venue weighting. Calculated with exact fractions, then rounded half-up to 2 decimal places.
- **The order of results is ignored.** WWWWLLLL and LLLLWWWW both score 2.85.
- **Short windows overstate it.** A single 1–0 win scores 4.44, the same as eight 1–0 wins.

This confirms the owner's concern: a higher score need not mean better current form.

Derived from it: the league-average Form Score (`form_benchmark`, `engine.py:434-489`), a display-only venue score (494-519) and the Form Difference (612-614).

### D2. Dependencies

| Class | Findings |
|---|---|
| **Substantive mathematical** | **None.** The Goal Model does not use form; `tests/test_match_lab.py:189-196` asserts this. Forecasts, ranking, filters, buckets, eligibility, selection, scoring, odds, value and fingerprints have no references to it. `research/form_adjust.py`, `form_blend.py`, `form_models.py` and `form_score_comparison.py` are research only, imported by `scripts/` and tests. |
| **Architectural (not mathematical)** | The engine payload stores `teams.*.form.{score,display,breakdown,venue_context}` and `match_result.{home_form,away_form,form_difference,league_benchmark}`. `screener/cache.py:29-36` copies three of them into DB columns that nothing reads. `inputs_hash` covers the whole payload, so **removing the fields would require an `ENGINE_VERSION` bump**, retiring cached rows and changing the `calc_version` recorded on new entries. `screener/sanity.py` (an offline script) checks the 0–5 bounds. |
| **Active presentation** (to retire) | Match Lab Investigate, the first card, "Recent form (Diski Form Score)": `lab.py:1038-1066, 1087`; `views.py` `FORM_TOOLTIP` 40-47, `form_comparison` 227-238, `form_tile` 240-270, the league-average block 272-318, venue context 321-359, `benchmark_explanation` 819-855, the form wording in `calculation_section` 856-866, `form_breakdown_table` 883-935; CSS `style.css` 330-344, 442-446, 546-558. `views.analysis_card` (139-186) is dead code. Home, Lucy's Match Reference and Training Ground show no score. |
| **Active Lucy** (to retire) | `football_tools/form_tool.py` (notes 24-40; `form_score` 50; difference 84; league average 85-93); `lucy/registry.py` 34, 47, 326-333; `lucy/assistant.py:40-47`. |
| **Historical, to keep** | Old `screener_results` rows and their columns; sealed research inputs `/1` and `/2` (these contain the form window, **not** the score); `docs/historical_sanity_check.json`, `docs/methodology_comparison.json`, `docs/research/*`; the research modules and their tests; `form_score_comparison.write_csv`, used by about 12 research scripts. |

### D3. Proposed retirement (recommended option D-1)

- **Match Lab:**
  - the card becomes **"Recent results"** (mockup D+E);
  - each team row shows the existing W/D/L chips (most recent first), a streak pill when one applies, and a short factual line: "Last 6 league matches: W1 D1 L4 · scored 5, conceded 11 · 17th";
  - the match list (date, opponent, venue, score) stays one click deeper, unchanged;
  - removed: the score tiles, the league-average Form Score, the venue score, the calculation table, the tooltip and the form wording in the 1X2 calculation text, plus their CSS. The dead `analysis_card` and its two tests are removed (optional).
- **Lucy:** `recent_form` returns facts only (§2.3). The instructions drop the Form Score and keep the separation between recent results, Power and what the model already includes.
- **Engine and cache unchanged:** the screener engine keeps calculating its payload as today. The fields become dormant, with no `ENGINE_VERSION` bump, no cache recomputation and no DB change. A comment in `engine.py` records the retirement. Removing the dormant fields can be a later maintenance item, with its own version bump, if the owner wishes.
- **Option D-2 (not recommended now):** also remove the fields from the engine payload in this package. It would mean an engine version bump, recomputing all cached screener rows, a new `calc_version` on entries and about 3–5 hours more testing, for no user-visible benefit.
- **Docs:** README and the screener methodology get a short "retired from active use (13 Dec 2026)" note. The historical research documents are left as they are.

---

## E. Winning and losing streaks

**Rule:**
- Over consecutive completed, eligible league matches of the fixture's competition and season, most recent first, as of the same cutoff as the rest of the Match Lab payload: count the leading run of W or of L.
- A draw, or the start of the season window, ends the run.
- Show it only when the run is **3 or more**.
- The true length is shown, not capped.
- Postponed, abandoned, awarded and void matches never enter the window, so they neither count nor break a run, consistent with the league statistics. Cup and European matches are not league matches and are excluded.
- **No carry-over across seasons:** a run that started last season is shown only from this season's matches. The label then says what the history establishes ("Won last 3" after three matches this season).

**Source:** a pure function `streak(results) -> ("won" | "lost", n) | None`, fed from `store.team_window(..., n=all, competition, season, cutoff)`, the call `ratings.py:491` already makes. That avoids the 8-match cap of the cached sequence, and the cached sequence's leading part must agree with it (asserted in tests).

**Wording:** "Won last N" or "Lost last N". No "in form", "hot", "slump" or arrows; no draw, unbeaten or winless indicators; no screener flags.

**Placement and style:**
- A pill directly after each team's result chips in Match Lab Investigate "Recent results" (mockup D+E), coloured as in §2.2.
- On phones the pill wraps under the chips; it never truncates.
- The accessible label says the same words, with "most recent league matches".

**Insufficient data:**
- fewer than 3 completed league matches: no pill, and the row says "N league matches so far";
- no matches: "No league matches yet" (existing text).

**Lucy:**
- `recent_form` adds `streak: {kind, length, matches_considered, as_of}` per team, or `null`.
- Instruction: mention a streak as a fact where relevant; it describes the past, not the next result; never an automatic adjustment; the model's season record already reflects these results (double-counting rule).

---

## F. Research prose and citations (with H)

**Current:**
- Chat replies use the Stage 2 renderer `app/lucy_markdown.py`. It builds Dash components and supports paragraphs, lists, bold and italic. **Links stay literal**, so `[BBC](https://…?utm_source=…)` shows as raw text.
- Research text (summary, reason, "What could change this", findings) is plain escaped text.
- Nothing uses `dangerously_allow_html`, `dcc.Markdown` or `innerHTML`.
- Evidence numbers (E7) are written by the **research model** because the methodology tells it to cite evidence ids. They sit inside sealed research text.
- The conversation model sees the fixture id and fact-check URLs in its context, so it sometimes repeats them.

**Presentation layer** (applies to all affected text, sealed records unchanged):
1. **Links:** `[text](url)` and bare URLs become `html.A` components. Rules:
   - only http and https; anything else renders as plain text;
   - tracking parameters (`utm_*`, `fbclid`, `gclid`, `mc_*`, `ref_src`) are removed **from the displayed link only**;
   - `target="_blank"` and `rel="noopener noreferrer nofollow"`;
   - visible text is the link text, or the site name for a bare URL (e.g. "bbc.co.uk"). A full URL is never visible text.

   Escaping stays with React; no HTML is ever interpreted.
2. **Evidence numbers in research text:** inline references such as `(E7)` or `E7, E9` become small "source" chips that link to that evidence entry in the findings view (title gives the source name and date). Unknown numbers stay as plain text. Traceability is preserved, and the stored text, ids and hashes are untouched.
3. **Internal fixture ids:** "fixture 1557512" or "match 1557512" for the **current** fixture's id is shown as the fixture label. Any other number is left alone.
4. **Wrapping (H):** `overflow-wrap: anywhere` on `.lucy-text`, `.lucy-md`, `.lucy-f-summary`, `.lucy-f-why`, `.lucy-f-unc` and `.lucy-f-evidence`, plus `min-width: 0` on the `.lucy-body` flex child. Long generated text then wraps instead of widening the page.

**Instruction changes** (conversation model only, for future replies): name sources in words, use a link only as `[source name](url)`, and never write evidence numbers, internal ids or raw URLs.

**Not changed:**
- the research methodology. Its citation requirement keeps E-numbers in sealed research for traceability; presentation item 2 handles their display;
- sealed records and stored URLs.

**Security:** the only new surface is the link `href`.
- It is allow-listed to http(s) and parsed with `urllib.parse`.
- Dash 4.5.0 (installed) is expected to reject `javascript:` hrefs as well; this is not relied on and is confirmed by test.
- Tests include `javascript:`, `data:`, `vbscript:`, mixed case, encoded and protocol-relative URLs, nested brackets and HTML in link text.

---

## G. "Match 1557515" in This week's matches

**Root cause:** `lucy_ui.py:606-609,621` builds team-name labels only from `upcoming_fixtures()` (`lucy/context.py:100`; `resolve.py:194-208`). That list keeps a fixture only if it has not kicked off, is within 60 days, is not final and is among the first 40 by kickoff. A match discussed or researched earlier in the week that has since kicked off or finished drops out, and `week_matches()` (`lucy/service.py:111-142`) and the `app_0015` turns carry ids only. The label therefore falls back to "Match <id>". The conversation and research are intact; only the label is missing.

**Fix:**
- For ids not in the upcoming list, look them up by id in the local football store's `fixtures` and team names (the existing `resolve._fixture_label`, `resolve.py:183`).
- If that fails, use the saved research input's `fixture.home_team/away_team`.
- Only if both are missing, show "Match no longer listed (ref 1557515)".
- No API-Football request and no change to access to existing conversations or research.
- Finished matches get a muted "played" tag.

---

## H. Mobile presentation

Covered by the F wrapping rules, plus checks at 390, 768 and 1280 px on:
- Lucy's research and conversation (with a long URL, a long unbroken token and a long source name);
- the Match Reference;
- the Probabilities card;
- the Open in Match Lab button;
- League Outcome Statistics;
- streak pills (wrapping under the chips);
- Model Signal (pill and explanation inside the viewport).

**Acceptance:** `document.scrollingElement.scrollWidth <= innerWidth` on each page and state, and no clipped text. Desktop layouts are compared with before-and-after screenshots.

---

## I. Zero adjustments

**Formatters:**
- `app/lucy_research_ui.py:230-241` (`_effect_words`; ± for exactly 0; sign chosen before rounding, so 0.004 shows as "+0.00");
- `:381` (`:+.2f` can produce "−0.00");
- `lucy/challenges.py:110-111` and `lucy/owner_scenario.py:95-96` (± on Decimal).

**Fix:** one shared helper.
- Round to 2 decimal places first.
- If the rounded value is zero, show "0.00 xG" with no sign. Otherwise use an explicit "+" or "−".
- This matches the Match Lab convention (`lab.py:554-561`).

**Scope:**
- Display text only, applying to future text. `challenges.py` text also frames the reassessment argument; a zero there now reads "0.00 xG".
- Values, validation and stored records are unchanged.
- `tests/test_cp96s2r.py:377`, which pins "±0.00", is updated.

---

## J. Message-loading feedback

**Current:** while a change of match is loading (`body[data-lucy-loading="1"]`), `SEND_JS` (`lucy_ui.py:1041-1042`) silently ignores Send and Enter. The text is kept.

**Proposal** (mockup J):
- Keep the hold, which correctly prevents dispatch against the wrong match. Show a status line in the composer: "Waiting for <match> to finish loading. Your message hasn't been sent; press Send when it's ready."
- While loading, the Send button is visibly disabled (`aria-disabled`).
- When the match arrives, the notice changes to "<match> is ready. Press Send." **No automatic sending**: not a retry, and never a dispatch the owner did not make.

**The four states:**
- **waiting:** this new notice;
- **processing:** the pending bubble and "Thinking…" (unchanged);
- **not sent:** text returned to the box with the reason (unchanged, including the timed-out session notice from S3-CORRECT, which still says nothing was charged, as established for that refusal);
- **failed after sending:** "may have reached Lucy", with no charge claim (unchanged).

**Duplicate prevention, match binding and the session-expiry correction are unchanged.** One reviewed residual, with no change proposed: the live path sends the fixture id without the match generation. A switch A→B→A therefore cannot be told apart from staying on A. The message still goes to the match on screen, so there is no wrong-match risk.

---

## K. Model Signal

### K1. Purpose

As in the owner's instruction: a descriptive screening and investigation aid for Identify and Investigate. It is not a recommendation, not positive expected value, not proof that the model is correct and not evidence that the market is wrong.

### K2. High Risk retirement (verified against the current code)

| Remove | Location |
|---|---|
| Card tag and tooltip suffix | `app/challenge/components.py`: import :10, `high_risk()` :376-381, tooltip in `outcome_state` :411-412, `.ch-risk-tag` :484-492 |
| Tracker and both final-review panels | `app/challenge/pages.py`: import :19, `risk_panel` :1145-1152, uses :1028, :1895, :2046 |
| Text | `app/education.py`: :3 and :150-216 (`UNDERDOG_*`, `underdog_panel`) |
| Rule | `challenge/guidance.py` (the whole module is the rule) |
| CSS | `style.css` :1582, :1603-1611 |
| Training Ground | one code comment only (`training.py:38`); no user-facing text |
| Tests | `tests/test_a3_guidance.py` :24-26, :95-99, :152-186, :208-281 (keep the glossary, term and fingerprint tests); `tests/test_a3_guidance_browser.py` :165-189, :300, :338-340 |

**Verified:** nothing in eligibility, scoring, settlement, snapshots, fingerprints or the database uses High Risk. The A3 configuration fingerprint test (`91dba48a002a`) must still pass unchanged.

**Left alone:** the CP3B-0 research constant (`tools/research/cp3b0/diversification.py:68`), computer-opponent personalities (`opponents.py:112,114`) and the leakage pattern (`leakage.py:57`).

**Preserved:** general probability and risk education, responsible-play messaging and functional validation warnings.

### K3. Rule and numerical handling

- **Inputs:** `ChallengeOutcome.model_probability` (the unadjusted Goal Model value, or `None` in State C) and `ChallengeOutcome.market_probability` (the margin-adjusted consensus, `roundsheet.py:390`), both full precision, as each card already receives them. Your View arrives as a separate argument and is never read.
- **Qualifies when:** the outcome is eligible (bucket set) and `abs(model − market) >= max(0.10, 0.20 × market)`, with market > 0 and both values finite and in [0, 1].
  - A **zero market** never qualifies; such outcomes are also never eligible.
  - A **zero model** probability is valid under the contract (`structured.py:131-139`) and is evaluated.
  - **Missing, NaN or infinite** values never qualify; validation already rejects NaN and infinity before a card exists.
- **Direction:** "higher" if model > market, otherwise "lower".
- **Inclusive boundary under floating point (decision 3):**
  - Exact decimal boundaries are not representable in binary: `0.6 − 0.5` evaluates to `0.09999999999999998`, so a literal-boundary case fails a naive `>=`.
  - Recommendation: compare with a tolerance of `1e-9`, i.e. `diff >= threshold − 1e-9`. That is far below display precision (0.1 pp) and below the closest real margin in the research sample (0.024 pp), so it changes no realistic outcome while honouring "inclusive".
- **Updates:** the signal is computed at render from the current snapshot. A new price edition, or a model change, re-renders both views with new inputs. Nothing is stored.
- **Placement:** a new pure module, `challenge/signal.py`, outside the configuration fingerprint, replacing `guidance.py`.

### K4. Research reconciliation

Recomputed today from the saved research data (`msig/outcomes.json`; configuration `a3-432-v1`; 75 fixtures; 525 outcomes, 516 eligible):
- **46 flags, 8.91%** of eligible outcomes;
- 27 distinct markets in **25 fixtures**;
- **23 higher, 23 lower**.

This matches the owner's figures exactly. The research did not establish predictive accuracy, profitability or model superiority. Longer-term evaluation remains future research.

### K5. Presentation (mockup K)

- **Where:** Home (`fixture_card` → `outcome_button`) and Match Lab outcome cards (`integration.lab_panel` → `outcome_button`, competitive matches only). These are the only two callers of the shared card. Not shown in the tracker, final review, Lucy's Match Reference or any other component.
- **Control:**
  - The card is an HTML `button`, so the explanation cannot sit inside it: interactive content inside a button is invalid, and a tap would also toggle the selection.
  - When a card qualifies, it is wrapped in a positioned container holding the card plus a separate small **"Model Signal" pill**, which sits on the card's top-right edge without moving the odds.
  - On narrow phone cards the pill must not cover the odds (a browser acceptance check at 390 px; the mockup shows the pill close to them, so it may sit a few pixels higher or to the left of the odds).
  - The pill is a native `<details>`/`<summary>`, the same pattern as the existing `education.info` popover, so mouse, keyboard (Tab, Enter, Escape) and touch work without new JavaScript. The minimum touch target is 24 px.
- **Explanation:** the owner's two direction-aware sentences, verbatim.
- **Card accessibility:** the card's `title` and accessible name gain "Model Signal: the Diski 9 model is materially higher (lower) than the market", where High Risk text was before.
- **Visual:**
  - one coral treatment for both directions;
  - no arrows;
  - bucket colours and the card layout unchanged.
- **Blocked but eligible cards** (match already picked, bucket full, closed, locked): **recommended to show the signal (decision 2).** It describes the outcome, not the portfolio state.
- **Wording near existing copy:** Power & Tempo text says ratings are "not a betting/selection signal" (`training_pt.py:148,479`; `data.py:122`). That stays correct, and the Model Signal explanation does not conflict with it.
- **Lucy:** not exposed to Lucy in this package. Lucy already sees both probabilities.

### K6. Architecture confirmed

The 11 Dec assessment holds against the current code:
- pure function, outside the configuration fingerprint;
- every input already on the card;
- no storage, migration, provider call or API-Football request.

Changes since 11 Dec (rolling editions, closed or ineligible information cards with no outcome buttons, Match Lab replace mode, two final-review variants) are all covered by the same two call sites.

**Tests to check:**
- `test_playtest_refinement.py:97-109`
- `test_config_version_guard.py:268`
- `test_challenge_a3.py:291`
- `test_challenge_ui.py:699`
- `backend/test_backend_phase8_r4ab_browser.py:125-128` (assumes grid children are the cards; it must accept the wrapper)
- `backend/test_backend_phase8_cp3a5.py:598,687`
- `test_builder_rapid_selection.py`
- `test_cp96_matchlab_stages.py:126`

---

## 3. Risks and safeguards

| Risk | Mitigation |
|---|---|
| Sealed research changes through new fields | New data only under new sibling keys (`league_ratings.outcomes`, tool outputs). **Golden test:** `research_input` `/1` and `/2` and the statistical profile are byte-identical before and after, for synthetic and stored fixtures; integrity hashes recomputed and compared. |
| Screener cache invalidation | D-1 leaves the engine payload unchanged. **Guard test:** `ENGINE_VERSION` unchanged. |
| Configuration fingerprint | Model Signal and High Risk are outside it. The pinned fingerprint test passes unchanged. |
| Selection, eligibility, scoring | The Model Signal wrapper is presentational. The card's id, callbacks and `refresh_buttons` targets are unchanged. Tests assert identical eligibility, bucket and selection behaviour with and without signals. |
| Link injection | §F allow-list and adversarial tests. No raw HTML anywhere. |
| Wrong-fixture dispatch | J keeps the hold and adds no automatic send. The existing context check and refusal (`context_changed`) are unchanged. |
| Duplicate dispatch | Unchanged send locking. The notice is display only. |
| Financial safeguards | Untouched: no budget, ledger, reservation, ceiling or limit code changes. Instruction changes alter only wording rules. |
| Model behaviour after instruction changes | Lucy's adherence (no E-numbers, streak framing, no Form Score) is model behaviour. Offline tests cover the instruction text and the demo model; presentation items 1–3 in §F act as a safety net. |
| Historical display | Old conversations and research remain readable; G improves their labels. |
| Browser test fragility | Reuse the existing harnesses; update pinned strings deliberately and list them in the implementation report. |

**Not required:** migrations, external API requests and paid live validation (§5).

---

## 4. Implementation sequence (one development cycle, one integrated CI)

1. **Shared foundations:**
   - tokens (`--accent-line`, `--signal-*`, streak tokens);
   - the shared zero-format helper (I);
   - the wrapping rules (H);
   - the pure streak function (E);
   - the pure Model Signal function (K3).

   Unit tests with each.
2. **Match Lab data and presentation:**
   - A (league outcomes in `league_ratings` and the Identify bar);
   - D-1 and E together (the "Recent results" card).
3. **Lucy tools and instructions:** `recent_form` and `team_ratings` changes (A, D, E); `WORKSPACE_RULES` and the registry descriptions (D, E, F).
4. **Lucy workspace presentation:**
   - B (Probabilities card);
   - C (button);
   - G (labels);
   - J (loading notice);
   - F rendering (links, evidence chips, fixture ids).
5. **Model Signal workstream (K):**
   - High Risk retirement;
   - signal module;
   - card wrapper and `<details>` pill;
   - Home and Match Lab;
   - its own acceptance checklist and register entry.
6. **Integrated verification:**
   - targeted suites;
   - golden sealed-input and hash checks;
   - Lucy, C2b, research, challenge and Match Lab regressions;
   - browser checks at 390, 768 and 1280 px;
   - lint and format;
   - documentation (implementation note, register rows, retirement notes).
7. **One push and one integrated CI.** Report, then stop for owner acceptance.

There are no intermediate checkpoints unless a step finds a material problem, which would be reported before continuing.

---

## 5. Testing and acceptance strategy

**A.**
- Frequencies equal the counts over exactly the matches behind the goals figure (same `current`).
- Exclusions: postponed, abandoned, awarded and void matches; play-offs; neutral venues; other competitions and seasons.
- A cutoff exactly at a kickoff excludes that match.
- Below 20 matches, the "not enough" message.
- UEFA hidden.
- Rounding: counts are exact in the accessible label.
- Lucy's tool returns the same figures as the display.

**B.**
- Columns are exactly model, view and market; no Odds column.
- Equal widths and centring, by computed style in the browser.
- No `.col-lucy` colour.
- All five views and their labels preserved, across all three markets.
- Freshness line present.
- Desktop and phone.

**C.**
- Order of elements as specified.
- Link target as before.
- Navbar independent.
- Keyboard focus and disabled state.
- Updated caption.

**D.**
- No Form Score, league-average score, venue score or form difference in any active page or Lucy tool output; Lucy's instructions contain no "Form Score".
- Results sequence, match list, W/D/L and goals preserved and identical to the payload.
- Goal Model, Power & Tempo, probabilities and the engine payload hash unchanged (`ENGINE_VERSION` guard).
- Historical research modules and tests still pass.
- An old payload with form fields still renders.

**E.**
- Streaks of 2 (none), 3 and longer (true length beyond 8).
- Draw interruption, alternation, all draws.
- Fewer than 3 matches; season start; no cross-season carry.
- Cutoff boundary.
- Postponed or abandoned matches inside a run.
- Consistent with the cached sequence prefix.
- Match Lab and Lucy agree.
- Pill wording and colour, phone wrapping.

**F/H.**
- Links render as anchors with http(s) only, tracking parameters stripped, `rel` set.
- Adversarial inputs render as text.
- `(E7)` becomes a chip linked to the right evidence entry, and unknown ids stay text.
- Current-fixture id replaced; other numbers untouched.
- Sealed records byte-identical after rendering.
- No horizontal scroll at 390 px with long URLs and tokens.
- Instruction text asserts the prose rules.

**G.**
- A kicked-off or finished match keeps its team names (store lookup).
- Research-input fallback.
- Final fallback wording.
- No network.
- Opening the match still loads its conversation.

**I.**
- 0, −0.0, ±0.004 and ±0.005 boundaries; positive and negative values.
- All four formatters.
- No "±" and no "−0.00" anywhere.

**J.**
- While loading: Send and Enter hold the text, the notice shows, nothing is dispatched (no worker turn, no reservation).
- After load: notice changes, no automatic send.
- A match switched during the hold: the notice names the new match, and the eventual send carries the new context.
- The existing expired, refused, failed and context-changed paths are unchanged; the S3-CORRECT browser journey is re-run.

**K.**
- Boundaries:
  - exactly 10 pp at market 0.30 and 0.50 (inclusive with tolerance);
  - 9.99 pp;
  - exactly 20% at market 0.70 (14 pp) and 0.90 (18 pp), with values just above and below;
  - only-absolute and only-relative cases;
  - both directions.
- Full precision versus rounded display (a case that rounds across the threshold).
- Edge inputs: zero market (no signal), zero model (evaluated), `None` model (State C), out-of-range and non-finite inputs (rejected upstream; defensively no signal), ineligible outcomes.
- **K4 reproduction:** the saved research rows give 46, 25 fixtures and 23/23.
- Price-edition update flips the signal on and off.
- Your View changes never alter it.
- Home and Match Lab identical.
- Tracker and final review show no signal and no High Risk.
- No High Risk text anywhere active.
- Eligibility, scoring, fingerprint and functional warnings unchanged.
- Keyboard and touch open and close; mobile viewport containment.

**Shared regression:** the Lucy, C2b, research, challenge, Match Lab and screener suites; the sealed-input golden and hash comparison; the S3-CORRECT tests; lint and format.

**Integrated CI:** one run after all local suites pass. Following the established practice, a red CI is reported with evidence before any change or rerun.

**Live validation: not proposed.** Every change is deterministic presentation or tool output, covered offline end to end. The instruction changes affect model wording only. If the owner wishes, a natural first observation can be folded into the first CP9.7 live session rather than a separate paid run.

---

## 6. Development effort

| Workstream | Implementation (h) | Testing and acceptance (h) | Notes |
|---|---|---|---|
| A. League Outcome Statistics | 1.5–2.5 | 1–1.5 | data already computed; within the earlier 3.5–7 h estimate |
| B. Probabilities card | 1.5–2 | 1–1.5 | several pinned tests |
| C. Open in Match Lab | 0.75–1 | 0.5 | |
| D. Form Score retirement (D-1) | 3–4.5 | 2–3 | shares the card and Lucy tool with E |
| E. Streaks | 2–3 | 1.5–2 | pure function; shares with D |
| F + H. Prose, citations, wrapping | 4–5.5 | 2–3 | adversarial link tests |
| G. Fixture names | 1–1.5 | 0.5–1 | |
| I. Zero format | 0.5–1 | 0.5 | |
| J. Loading feedback | 1.5–2 | 1–1.5 | reuses the S3-CORRECT browser harness |
| **K. Model Signal + High Risk retirement** | **4.5–6** | **3–4** | the earlier 7–12 h estimate is now 7.5–10 h: sharing tokens, the browser harness and regression saves about 1–2 h; the button-wrapper accessibility adds about 1 h |
| Shared: integrated regression, three-width browser pass, sealed golden checks, docs and register, one CI | — | 4–6 | shared once instead of per item |
| **Total** | **20–29** | **17–25** | **about 38–55 h** (essential scope) |

**Optional, not in the total:**
- D-2 engine payload removal: +3–5 h.
- Removing the dead `analysis_card`: about 0.25 h.
- Lucy access to Model Signal: deferred.

**Uncertainties:**
- the number of pinned UI strings in older browser tests (the main source of variance);
- the `team_ratings` sealed-first path for A;
- grid-layout tests affected by the card wrapper.

**Where duplicated effort is avoided:**
- D with E;
- A with E in the Lucy tools;
- F with H;
- one browser harness;
- one golden integrity check;
- one CI.

---

## 7. Owner decisions requested

| # | Decision | Recommendation |
|---|---|---|
| 1 | Form Score retirement depth | **D-1:** retire from display and Lucy; engine payload unchanged and dormant; no version bump. D-2 is a later maintenance option. |
| 2 | Model Signal on eligible but blocked cards (picked match, full bucket, closed, locked) | **Show:** it describes the outcome, not the portfolio state. |
| 3 | Inclusive boundary under floating point | **Tolerance of 1e-9** (`diff >= threshold − 1e-9`). |
| 4 | Model Signal control | **A separate pill on the card's top-right edge, with a native `<details>` explanation** (mockup K); the odds stay in place. |
| 5 | Streak data source | **Full season window from the store** (true length; no 8-match cap). |
| 6 | Held send while loading | **Hold with a notice; no automatic send** after loading. |
| 7 | Streak wording and colours | "Won last N" (muted green) / "Lost last N" (**muted red, not coral**), superseding the earlier "X consecutive wins / losses" record. |
| 8 | Tracking parameters | **Strip from displayed links only**; stored URLs unchanged. |
| 9 | League Outcome Statistics minimum | **20 matches**, the goals-per-match convention (the BTTS/Over 2.5 baseline's 30 stays separate). |
| 10 | Evidence numbers in sealed research text | **Render as linked "source" chips** (traceable), not removed, and not changed in the methodology. |

**Essential versus optional:**
- **Essential:** everything in §A–K above, with the recommendations as listed.
- **Optional:** D-2, removing the dead `analysis_card`, and Lucy access to Model Signal.

**Not authorised:** implementation, paid or live calls, API-Football requests, migrations, deployment, CP9.7 and CP9.8.

## 8. Revised development sequence (owner, 13 Dec 2026)

1. Formally close CP9.6 Stage 3 (done: P9-CP96-S3-CLOSED).
2. Consolidated dependency review and proposal, including Model Signal (this document).
3. Owner approval of the consolidated proposal.
4. Implementation of the approved package.
5. Targeted testing, regression and integrated acceptance (one CI).
6. Formal CP9.6 closure, including Model Signal.
7. Update the Master Roadmap and Chat Handover documents.
8. CP9.7: Your View integration.
9. CP9.8: voice.

Model Signal is no longer a separate checkpoint after CP9.6 closure.

---

## 9. Owner approval and clarifications (13 Dec 2026)

**The owner formally approved the proposal, covering all eleven workstreams A–K including Model Signal, and authorised implementation of the essential package** (register P9-CP96-ENH-APPROVED). The 38–55 h estimate is accepted as a planning estimate.

**All ten §7 decisions accepted, with these clarifications:**
1. **D-1.** Retire the Form Score, league-average score, venue score and form differences from active presentation and from Lucy's tools and instructions. The engine payload and cached data stay as they are: no `ENGINE_VERSION` bump and no recomputation. Document the retained fields as dormant legacy data.
2. **Blocked but eligible cards** show Model Signal. All selection restrictions and eligibility safeguards stay enforced.
3. **The 1e-9 tolerance** applies only to the threshold comparison, never to probability validity or eligibility checks.
4. **The coral pill** is a separate control. Opening or closing its explanation never selects or deselects the outcome.
5. **Full-season streak window, no 8-match cap.** Season, competition, eligibility and cutoff conventions apply. Never state an exact full streak length where incomplete historical coverage prevents it from being established.
6. **Held message:** clear feedback, no automatic dispatch after loading.
7. **Streak labels:** "Won last N" (muted green) and "Lost last N" (muted red). No unbeaten, winless or draw indicators.
8. **Tracking parameters:** only known tracking parameters are removed, and only from presented links. Functional query parameters are kept; stored URLs and sealed records are unchanged.
9. **League Outcome Statistics minimum:** 20 matches. Other sample thresholds are unchanged.
10. **Evidence references:** rendered as linked "source" references in sealed research presentation. The identifiers, associations, records and hashes are unchanged.

**Design refinements:**
- **Recent Results:**
  - add a small "Most recent first" caption;
  - keep the expandable match list;
  - keep the visible results window and the full-season streak visibly distinct, so a streak can be longer than the results shown.
- **League Statistics:**
  - the section heading becomes "League Statistics", holding the goals-per-match description, the home/draw/away bar and the sample size;
  - both sets of figures use the same eligible matches and cutoff;
  - Lucy has the same read-only figures, subject to the existing state and context safeguards;
  - on the sealed-first path, the figures must match the sealed context and cutoff, and must never mix later results into an earlier research context.
- **Probabilities card:** three genuinely equal columns, symmetric spacing, centred headings and values, and the standard foreground colour in all three markets. View labels, scenario distinctions and freshness disclosures are kept.
- **Open in Match Lab:** as proposed. Dedicated navigation and the independent navbar behaviour are preserved.
- **Model Signal:**
  - the pill never obscures the odds, the outcome label or the bucket information, especially at phone width;
  - the explanation works by keyboard, mouse and touch without triggering selection;
  - the wording, threshold and inputs are as approved;
  - it is not shown in the tracker or final review;
  - High Risk retirement is completed, with general risk education and functional safeguards preserved.
- **Citations:**
  - only recognised evidence references are transformed; unrelated numbers and text are untouched;
  - rendering is safe, with defensive wrapping and the existing traceability.
- **New in F: "What could change this?"**
  - The standalone paragraph between Lucy's recommendation card and the Match Reference moves into an accessible click-to-open popover inside the recommendation card, placed immediately above the gold invitation. It is collapsed by default and labelled "What could change this?" with a small information icon in secondary text.
  - **Interaction:**
    - opens by mouse, keyboard or touch;
    - links stay usable;
    - stays open until dismissed (close, outside click or Escape);
    - accessible focus handling;
    - fits the viewport, with internal vertical scrolling and wrapping;
    - no horizontal overflow.
  - **Content:**
    - the full content is preserved and rendered with the F improvements;
    - nothing is summarised or truncated;
    - material warnings that must stay visible remain visible.
  - **Layout:**
    - the standalone paragraph is removed;
    - the sentence "The resulting estimated goals and probabilities are in the Match Reference below." is kept;
    - the same treatment applies wherever the component appears in saved research views.
  - Presentation only.
- **Held message, fixture change:** if the selected match changes while a message is held, the retained message is never reinterpreted or dispatched against the new match. The text is kept, the change of context is stated, and a deliberate send against the newly selected match is required. The owner always knows which match the message goes with.
- **G, H and I:** approved as proposed.

**Not authorised:**
- D-2 payload removal, an `ENGINE_VERSION` bump or recomputation;
- unrelated dead-component cleanup;
- Lucy access to Model Signal;
- further Model Signal calibration or research infrastructure;
- new indicators or composite form ratings;
- paid research, live AI calls, fact-checks, API-Football requests, migrations and deployments;
- any change to:
  - the Goal Model, Power & Tempo, market and odds calculations;
  - the research methodology, sealed records and hashes;
  - eligibility and scoring, portfolio construction and Your View;
  - configuration fingerprints, authorisation, financial safeguards and spending limits;
- CP9.7 and CP9.8.

**Process:**
- Implement in the approved sequence without intermediate checkpoints.
- Stop and report if a material architectural, mathematical, security or integrity issue appears.
- One integrated CI after the targeted and regression suites. A red CI is reported with evidence before any further change or run.
- Then a consolidated completion report, and stop for owner acceptance. CP9.6 is not closed until the owner accepts.
