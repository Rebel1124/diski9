# CP9.6 Match Lab usability: assessment and proposed layout

Date: 10 December 2026. Status: **proposal for owner review; not implemented.**
Wireframes: `wireframes/matchlab_tabs.html` (interactive; open in a browser) and
`wireframes/wf_<tab>_<1280|390>.png` (four tabs at desktop and phone width). Numbers in the
wireframes are illustrative.

## 1. Assessment of the current Match Lab

Measured on the current page (Liverpool v Chelsea, synthetic store):

| Measure | Desktop 1280 px | Phone 390 px |
|---|---|---|
| Page height | about 3,500 px | about 5,200 px |
| Expandable sections in the page | 27 `<details>` (14 section-level, plus "i" popovers) | same |
| Places the same match probabilities appear | 4 (baseline bars, D comparison, value check, model v market) | same |

The main issues:

1. **One long page in the wrong order.** Sections A–D, then Power & Tempo, then the bookmaker
   card. The Identify material (Power & Tempo) arrives after the adjustments and value check,
   so the page does not follow Identify → Investigate → Evaluate → Decide.
2. **Too many accordions.** Form, head-to-head, positions, the Match Context adjustment and the
   four factor categories are all closed by default, and the explanations ("How it's
   calculated", "All markets", "What is EV?", "Understanding Model Probabilities", "What do
   model, market, edge and EV mean?") add more. Nothing is lost, but it is easy to get lost.
3. **Adjustments are hidden.** You must open each of five sections to enter a value, and the
   effect appears much further down (section D).
4. **Repetition.** Model v market appears twice ("Your value check" in Match analysis and
   "Model vs market" in the bookmaker card). Similar caution paragraphs appear in A, B, C and D.
5. **No anchor while scrolling.** Once you scroll past the header you lose the match, the
   estimated goals and your adjusted view.

## 2. Recommended information architecture

**Four persistent tabs within the selected match, using the Training Ground framework**:
Identify · Investigate · Evaluate · Decide. Users can move between tabs freely; this is not
a wizard. A small "Next →" link at the end of each tab suggests the natural order without
enforcing it.

Above the tabs, always visible:
- the match header, freshness chips and the market selector (1X2 / BTTS / O/U 2.5), as now;
- a **compact sticky strip**: model estimated goals, your view (highlighted when adjusted) and
  the selected market's three probabilities. Wherever you are, you can see the effect of your
  adjustments.

| Tab | Contents (all visible by default unless stated) |
|---|---|
| **Identify**: understand the matchup | Model estimate (estimated goals tiles + market probability bars); Power & Tempo team cards and "How they compare"; league scatter and last-five charts side by side; Average goals per match; league table (top rows shown, full table behind one "Show all teams" disclosure). |
| **Investigate**: research the football | Recent form, league positions and head-to-head as three visible panels (no accordions); the market's recent BTTS / Over 2.5 record when that market is selected; one double-counting note; the **Lucy research panel** (entitled users only; see §5). |
| **Evaluate**: form your own view | The **adjustment grid** (§4) on the left; **Your view** on the right: your estimated goals against the model, and Model / Yours / Change for all markets. Reset to model. On phones the panels stack. |
| **Decide**: compare with the market | One consolidated table for the selected market: Outcome · Model · Yours · Market · Odds · Your edge · Your EV (merges "Your value check" and "Model vs market"); one line of bookmaker provenance; a short "What this means" with **"Making no selection is always a valid decision"**; the existing Weekly Challenge selection panel when the match is in the open challenge. |

Explanations: one "i" popover per concept; the longer explainers move to the Training Ground
(links), which removes 4 of the remaining dropdowns.

Result: from 14 section-level expanders to **1** (full league table), with about 13 short "i"
popovers. Each tab fits roughly one desktop screen.

**Why tabs rather than a compact single page:** a single page still needs the user to scroll
past research to reach the adjustments, and grouping by purpose is exactly what users are
taught in the Training Ground. Tabs also give the Lucy workspace a natural home (Investigate)
without lengthening the page. The cost is that content in other tabs is out of sight; the
sticky strip addresses that for the numbers that matter.

## 3. Behaviour and state

- **Rendering:** all four tabs are rendered with the match, and the tab bar only shows and
  hides them in the browser (a clientside class switch, like the history chart switch). Every
  existing input, store and callback keeps working unchanged. Switching tabs makes no server
  call.
- **Persistence:** the selected tab is remembered in session storage and kept when the market
  changes or you switch fixtures (Identify by default for a newly opened match). The optional
  `&tab=` URL parameter supports deep links (e.g. from the Weekly Challenge to Decide).
- **Adjustments:** unchanged. They live in the existing per-match `lab-store` session state, so
  they persist across tabs, fixture switches and reloads exactly as now. Reset behaviour is
  unchanged.
- **Charts in hidden tabs** are resized when their tab opens (the same fix used for the phone
  history switch).
- **States A/B/C:** unchanged rules. State B shows the market-implied starting point in
  Identify; State C shows the qualitative explanation, and Evaluate shows "Adjustments need a
  model baseline" as now. Decide shows the market only where there is no model.

## 4. Adjustment input layout

The current mechanism is already **one value per team per category**: Match Context
(±1.00) and four categories (±2.00), in steps of 0.05, plus a manual adjustment that is set by
typing your final estimated goals. The factor lists inside each category are guidance only;
they have no inputs. The proposed grid therefore uses the existing values directly; it adds
**no new calculation and no second source of truth**:

| Category | Home | Away |
|---|---|---|
| Match context ⓘ (±1.00) | stepper | stepper |
| Squad & Availability ⓘ | stepper | stepper |
| Fitness & Scheduling ⓘ | stepper | stepper |
| Tactics & Management ⓘ | stepper | stepper |
| Match Conditions & Motivation ⓘ | stepper | stepper |
| **Your estimated goals** (manual) | number | number |

- Each stepper is the existing number input (`−` / `+` change it by 0.05, or you can type a
  value), with the same ids, limits, rounding and validation.
- ⓘ shows the category's factor list and guidance (today's accordion text) as a popover.
- Non-zero values are highlighted; Reset clears everything as now.
- The per-category sliders are dropped from the grid (number steppers only). The final-estimate
  sliders in section D are replaced by the "Your estimated goals" row. **Decision for the
  owner:** keep a slider for the final estimate on desktop if preferred (low effort either way).
- Double-counting protection is unchanged: the same caution text, shown once under the grid,
  and the same breakdown arithmetic (baseline + context + categories + manual).

## 5. Lucy workspace

- **Investigate** hosts the Lucy research panel: start research for this match; then Lucy's
  findings, with sources, as suggestions. It is visible only to entitled users (owner now,
  beta later) and hidden for everyone else. Guests and ordinary users see no change.
- Lucy never writes adjustments. A finding can at most offer "Review in Evaluate", which
  switches tab; the user enters any value in the grid (collaborative judgement and revision
  approval are planned for CP9.7, as already decided).
- The conversational presenter interface (CP9.6-E) can open alongside the tabs as a side panel
  on desktop and a full-screen sheet on phones, so the analysis stays in place. Its detailed
  design belongs to CP9.6-E.
- Lucy keeps full access to the technical detail removed from the page (raw ratings,
  movement decomposition, exact Tempo effects) through her existing tools.

## 6. Risks and affected functionality

| Area | Risk | Mitigation |
|---|---|---|
| Positional layout tests (`test_match_lab`, `test_detail_layout`, `test_match_context`, `test_app`) | Many assert the current A–D order and card positions; they will need rewriting. | Rewrite them around tab membership rather than position; part of the estimate. |
| Adjustment callbacks (ML-01 ordering gate, merged edits, Your View preservation) | Removing category sliders changes the inputs of `adjust`. | Keep ids for the number inputs; remove slider inputs carefully; existing ML-01 and delayed-response browser tests must pass unchanged. |
| Your View persistence and Weekly Challenge adoption | Read the same state; should be unaffected. | Existing Your View and challenge journey tests. |
| Charts in hidden tabs | Zero-size render. | Resize on tab open; browser test at 3 widths. |
| Weekly Challenge panel placement | Moves into Decide. | Existing challenge Match Lab journeys updated for the tab. |
| Accessibility | Tabs must work with the keyboard and screen readers. | Standard `role="tablist"` / `tab` / `tabpanel`, arrow keys, visible focus. |

No change to Goal Model 1.1, Engine 3.1.0, Power & Tempo methodology, probabilities,
adjustment limits, State A/B/C permissions, market and EV calculations, persistence or
financial controls.

## 7. Revised implementation estimate

| Work | Days |
|---|---|
| Tab shell, sticky strip, tab state (session, URL), chart resize | 0.5–1 |
| Identify assembly (reuse existing components) | 0.5 |
| Investigate panels without accordions; Lucy panel placeholder | 0.5–1 |
| Evaluate: adjustment grid, Your view panel, callback changes | 1–1.5 |
| Decide: consolidated table, provenance line, challenge panel | 0.5–1 |
| Explainer consolidation (popovers and Training Ground links) | 0.5 |
| Tests (rewrite positional tests, browser journeys at 3 widths), screenshots, report | 1.5–2 |
| **Total** | **5–7.5 engineering days** |

Proportionate testing as before: focused unit tests, browser checks at 390 / 768 / 1280 px and
the existing journeys; integrated CI stays at CP9.6-F.
