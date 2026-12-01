# Phase 8 CP5.1 — Championship Milestones design and leaderboard assessment

**Status:** accepted by the owner on 1 Dec 2026, revised to three milestones (§1); implemented in CP5.2/CP5.3. The original four-milestone proposal is kept below where it explains the design.

**Research:** [`../research/championship_milestones.md`](../research/championship_milestones.md) (CP5.0).

**Mock-ups:** the owner reviewed illustrative static mock-ups of the earlier four-milestone proposal on 1 Dec 2026; they are not kept in the repository. Screenshots of the implemented three-milestone design are in [`cp5_design/`](cp5_design/) (CP5.3).

## 1. Approved definition (owner, 1 Dec 2026, final)

| Milestone | Points (inclusive) | Name |
|---|---|---|
| I | 150 | Terrace Thinker |
| II | 300 | Stadium Strategist |
| III | 500 | Touchline Tactician |

**Decision history (same day):**
1. The research recommended four milestones (150 / 300 / 500 / 750: Selection Sorcerer, Matchday Magician, Wonder Wizard, Master Mystic).
2. The owner adopted three football-themed milestones at 200 / 400 / 600.
3. The owner then lowered them to 150 / 300 / 500, with the same names, to make them more attainable for occasional participants and those joining midway.

**Rationale:** three milestones, football-themed names, a progression from accessible to challenging to exceptional, and a cleaner three-marker track on mobile.

**Starting title:** below 150 points the participant carries the default title **Armchair Analyst** (owner, 1 Dec 2026). It is shown muted, is not a milestone or achievement, and is versioned with the definition.

| Points | Display title |
|---|---|
| 0–149 | Armchair Analyst (starting title, muted) |
| 150–299 | Terrace Thinker (Milestone I, gold) |
| 300–499 | Stadium Strategist (Milestone II, gold) |
| 500+ | Touchline Tactician (Milestone III, gold) |

**Attainment:** simulated rates are in the research report (§5.2).

Milestones are personal, per championship and private. They award nothing.

## 2. Calculation and versioning (CP5.2)

**One pure module, `src/diski9/challenge/milestones.py`**, next to `challenge/scoring.py`. It has no database access, cache or new dependency.

```python
@dataclass(frozen=True)
class Milestone:
    numeral: str
    points: int
    name: str


@dataclass(frozen=True)
class Definition:
    version: str
    effective_from: date
    milestones: tuple[Milestone, ...]


DEFINITIONS = (
    Definition(
        "milestones-v1",
        date.min,
        (
            Milestone("I", 150, "Terrace Thinker"),
            Milestone("II", 300, "Stadium Strategist"),
            Milestone("III", 500, "Touchline Tactician"),
        ),
    ),
)


def definition_for(start_date: date) -> Definition: ...  # latest effective_from <= start_date
def progress(points: int, start_date: date) -> Progress: ...  # reached, next, remaining
```

- **Version key:** `app.championships.start_date`. It is NOT NULL, set at creation from the first associated round's SAST publication date (CH-03), and immutable: the `app_0007` guard trigger rejects any update that changes it.
- **Coverage:** v1 takes effect from `date.min`, so it covers every existing and future championship start date by construction, without depending on data in any database. A future v2 is a new tuple entry with a later effective date. It applies only to championships starting on or after that date, so historical recognition never changes.
- **The whole definition is versioned:** thresholds, names and numerals. The lookup also refuses a definition list that is empty or out of date order, so a bad configuration can never silently pick the wrong set.
- **Points source:** always the authoritative published standings, never recomputed.
  - Current card: `leaderboards.championship_board().me.points` and `.start_date`, both already returned.
  - History: `challenge_history.my_statistics().standings`. The only change is adding `c.start_date` to its existing `_standings` query and to the `ChampionshipStanding` dataclass.
- **Corrections:** a correction creates a new standings version, so the next render recalculates with the same championship's definition. Milestones can rise or fall, as approved.
- **Same logic everywhere:** the Current card and History both call the same `progress()` function.
- **No changes to:** tables, migrations, scheduled jobs, admin configuration, the achievements engine, scoring, rankings or rewards.

## 3. UI design (CP5.3)

### 3.1 My Challenge → Current: the championship card

A compact component sits below the existing "Your championship" box inside the same card (`.me-champ`). See the mock-ups.
- **Header row:**
  - Left: an amber award icon (the existing `award` icon) with the highest milestone reached and its numeral.
  - Right: the next milestone and the points still needed.
- **Track:** a thin bar from 0 to 500, filled in brand amber in proportion to the points and visually capped at 500. Actual points are never altered. Three markers at 150, 300 and 500, positioned proportionally, are labelled "I 150", "II 300" and "III 500".
- **Accessibility:** achieved milestones don't rely on colour alone.
  - Reached markers are filled and carry a check mark; unreached markers are hollow outlines.
  - The track has a text label, for example "225 of 500 milestone points; Terrace Thinker reached; next Stadium Strategist at 300".
- **Points are not repeated:** the existing box already shows "#4 · 360 pts · …".
- **Colours:** only the existing brand amber, surface, border and muted tokens. No new colours, no animation.
- **Size:** about 12 lines of markup and about 25 CSS rules. No new icons, page, tab or navigation.

| State | What it shows |
|---|---|
| Upcoming (no championship yet) | No milestone component and no empty track; the existing "first championship begins…" message. |
| Active, zero points or no ranked round | Muted icon and title "Armchair Analyst" (no numeral), next "Terrace Thinker at 150 · 150 points to go", empty track. |
| Below 150 (e.g. 90) | As above, with a partial fill and "60 points to go". |
| Exactly on a threshold (300) | "Stadium Strategist · Milestone II"; next "Touchline Tactician at 500 · 200 points to go". |
| Between milestones (225) | "Terrace Thinker · Milestone I"; next "Stadium Strategist at 300 · 75 points to go". |
| 500 or more | "Touchline Tactician · Milestone III", "All three milestones reached", full track. |
| Completed championship | Highest milestone and "Final milestone for this championship", with no "next" line. With none reached: "Armchair Analyst" and "No milestone in this championship". |
| Under review | The existing "(last published)" title, plus a muted note "Based on the last published standings." |
| Corrected | Recalculated from the corrected standings, with no separate badge. The existing correction disclosures on the Leaderboard already explain the change. |

**Tone:** no countdowns, reminders, missed-round prompts or "keep going" messages. "Points to go" states a fact only.

### 3.2 My Challenge → History

Each existing per-championship standings line gains its display title: the milestone reached, with the amber icon, or the muted starting title "Armchair Analyst". For example:

```
Championship Oct-26 #4 · 520 pts · Completed · [award] Touchline Tactician
```

The milestone uses that championship's own definition. It needs no new section, table column or chart.

### 3.3 Not in scope

No milestones on the Leaderboard, Home, Rewards or weekly results, and no notifications.

## 4. Cumulative leaderboard: impact assessment (read-only)

**Finding: the user-facing app has no cumulative or overall leaderboard.**

- **Leaderboard page, live mode** (`app/challenge/leaderboards_ui.py::page`): one segmented control with exactly two options, **Weekly** and **Championship**, plus a stream selector and a round or championship selector. The Championship selector lists the current championship and previous ones, which is the retained "previous championship standings".
- **Leaderboard page, demo/prototype mode** (`pages.py::demo_leaderboards`): "This week" and "Championship" only.
- **Services** (`backend/services/leaderboards.py`): `weekly_board`, `championship_board` and `championship_list`. There is no cross-championship or all-time board.
- **Text, tests and documents:** none of the app's text, the tests, the PRD, the decisions register or the backlog mentions an "overall", "cumulative", "all-time", "season" or "lifetime" leaderboard. The only cross-championship views are **personal**:
  - My Challenge → History "All championships": the viewer's own statistics, standings lines and an allocation and return chart;
  - the Rewards and Achievements lifetime counts.

  Both are explicitly retained.

**Consequences:**
- No module, callback, selector, query, test or instructional text needs removing or changing. The Leaderboard page already has the intended layout, so no redesign is needed.
- Weekly and championship scoring, history, statistics, achievements, lifecycle, corrections, authentication and stream isolation are unaffected, because nothing changes.
- **Recommended documentation:** record the owner decision ("the ten-round championship is the premier longer-term competition; no cumulative leaderboard will be introduced") in the decisions register, so that a future enhancement does not add one. That takes about 10 minutes.
- **If something else was meant:** if the owner had a specific view in mind, for example the History "All championships" scope or the previous-championship options in the Championship selector, that needs a separate decision. Both are currently specified as retained.

## 5. Affected files (CP5.2–CP5.4)

| File | Change |
|---|---|
| `src/diski9/challenge/milestones.py` | **New:** definitions, `definition_for`, `progress` (about 60 lines). |
| `src/diski9/backend/services/challenge_history.py` | `ChampionshipStanding.start_date`, plus one column in `_standings`. |
| `src/diski9/app/challenge/pages.py` | The championship card renders the milestone component (about 25 lines; a helper could live in `components.py`). |
| `src/diski9/app/challenge/history_ui.py` | `summary`: a milestone chip on each standings line. |
| `src/diski9/app/assets/style.css` | About 25 `.ms-*` rules using existing tokens. |
| Tests | New `tests/test_milestones.py` and UI tests; PostgreSQL additions next to `tests/backend/test_backend_stage_e_history.py`. |
| Documents | Record §15.74 onward, the decisions register (P8-CP5 rows plus "no cumulative leaderboard"), the evidence map row, and a one-line "How points work" mention (§7, optional). |

**No callbacks change:** the Current card and History are already re-rendered from the read services. There is no database, migration, scheduler, provider, hosting or switch change.

## 6. Testing approach

- **Unit tests (CP5.2):**
  - boundaries 0, 149, 150, 151, 299, 300, 301, 499, 500, 501 and 1,500 (the maximum);
  - names and numerals;
  - next and remaining points, and the all-reached state;
  - version selection before, on and after an effective date, using a test-only second definition;
  - v1 covers any start date, and an empty or unordered definition list is refused;
  - determinism.
- **UI unit tests (CP5.3):** each state in §3.1 renders the expected text and classes; the History chip and "No milestone"; no milestone component in the upcoming state. Same pattern as `test_achievements_ui.py`.
- **PostgreSQL integration (CP5.4), using the existing championship helpers:**
  - points come from published standings;
  - a correction moves a participant across a threshold, in both directions, including in a completed championship;
  - the next championship starts with no milestone while the previous one keeps its own in History;
  - a participant joining midway;
  - beta and development stream isolation and privacy, since milestones appear only in the viewer's own views.
- **Browser (CP5.4):**
  - My Challenge at 390, 768 and 1280 px with no horizontal scroll, with screenshots for owner visual acceptance;
  - the existing Current, History and Leaderboard browser journeys rerun unchanged.
- **Regression:** the championship, leaderboard, history, achievements, R5 and CP3A-5 suites, then the intermediate full CI.
- **Expected CI count:** 2,864 + 13 CP5.0 research tests + about 25–35 CP5 tests. The exact count is given at CP5.4.

## 7. Owner decisions (1 Dec 2026)

1. **Icon:** the existing `award` icon for all three milestones, with numerals I–III.
2. **Explanation:** one sentence in the Leaderboard's "How points work": "Championship milestones are personal achievements shown in My Challenge. They do not award additional points or affect rankings."
3. **Cumulative leaderboard:** no removal is required (§4). The decision is recorded in the register (P8-CP5-LB).
4. **Upcoming state:** no component and no empty track.

## 8. Remaining effort

| Checkpoint | Hours |
|---|---|
| CP5.2 module, history field, unit tests | 1–1.5 |
| CP5.3 card component, History chip, CSS, UI tests | 1.5–2 |
| CP5.3 cumulative leaderboard removal | 0 (nothing to remove); decision record about 0.2 |
| CP5.4 PostgreSQL integration, browser screenshots, regression, documents | 2–3 |
| Intermediate full CI and report | about 1 (about 45 minutes of runtime) |
| **Total** | **about 5.5–7.5**, excluding owner reviews |

Completing CP5 today and running the intermediate CI tomorrow morning is realistic, subject to timely owner reviews at each STOP.
