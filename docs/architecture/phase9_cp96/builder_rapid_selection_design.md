# Weekly Challenge builder: rapid selections lost (correction design)

**Status: approved with refinements (11 Dec 2026) and implemented; see §10.** Found by CI 229
(`test_phase8_cp2a.py::test_browser_builder_with_missing_models`, total `8/9`); report
§17, register `P9-CP96-F-CI229`. Evidence script:
`docs/architecture/phase9_cp96/evidence/builder_rapid_tap_probe.py`.

## 1. Root cause and affected code paths

Every builder action goes through one server callback, `challenge/callbacks.py::reduce`.
It is triggered by the action buttons (`pick`, `remove`, `labpick`, `labremove`,
`labreplace`, `confirmreplace`, `clear`, `submit`, `nav`, `mode`, flash and withdraw
buttons, `reload`, `retry`), reads the working state from the `ch-session` store
(`State`) and writes the new state back to the same store (read, modify, write).

The browser sends `ch-session` as it is **when the tap is sent**. A tap made before the
previous tap's response has arrived therefore carries the state without the previous
pick, and its response replaces it. Measured with only the selection callback slowed:

| Selection callback | Gap between taps | Final total |
|---|---|---|
| 0.4 s | 900 ms (each tap after the previous response) | 9/9 |
| 0.4 s | 300 ms | 1/9, last pick only |
| 0.2 s | 400 ms (the existing test's pattern) | 9/9 |
| 0.5 s | 400 ms (the existing test's pattern) | 1/9, last pick only |
| none | 0 or 150 ms | 9/9 |

Consequences by user:
- **Guests and the demonstration round:** earlier picks disappear without any message.
- **Signed-in participants in a live round** (`account_action` → `persist.save_selections`):
  the stale request carries an old draft version, so the save fails with
  `VersionConflict`. The participant sees "changed in another tab or on another device",
  which is wrong, and the latest change is not saved until they reload.

The existing browser test's `waitForLoadState('networkidle')` returns at once after the
first page load, so its pause between taps is a fixed 400 ms. Its assertion is correct.

## 2. Recommended solution: sequential action queue

Two parts, both inside the existing Dash app; no new dependency, migration or store
beyond two small in-memory `dcc.Store`s.

**A. Record every tap in the browser, immediately.** A clientside callback (runs in the
browser, no network) listens to the same action buttons as `reduce` today and appends
each new click to an in-memory queue, `ch-intents`:
`{"seq": n, "items": [{"seq", "t", "k"/"to"/"m"/"i"}], "seen": {button id: n_clicks}}`.
It compares each button's `n_clicks` with the last value it saw, so two taps that Dash
delivers together, and a double tap on one button, are each recorded. A re-rendered
button (count back to 0) records nothing. Items already applied are pruned.

**B. Apply the queue on the server, one request at a time.** `reduce` is triggered by
`ch-intents` instead of the buttons, and applies every item with `seq` above the
session's `applied` mark, in order, through the existing `account_action` (unchanged
rules, validation, authorisation and persistence). It then records the new `applied`
mark. Requests are serialised with the ML-01 gate already used by Match Lab
(`app.py:1094`): a clientside callback writes a token when `ch-session` changes, and
that token is an input of `reduce`, so Dash holds a new request until the previous
response has been applied. Each request therefore starts from the current state, and
there is no stale overwrite and no out-of-order response.

Why both parts are needed (tested 11 Dec 2026, reverted): **the gate alone made things
worse (0/9).** Dash merges the held taps into one trigger carrying several buttons; the
current code cannot tell which was tapped and refuses the batch, and a merged trigger
keeps neither tap order nor repeated taps. The queue makes merging harmless, because a
merged trigger only says "the queue changed" and every tap is already in it.

## 3. Alternatives considered

| Approach | Verdict |
|---|---|
| Gate only (ML-01 pattern as is) | Rejected: tested, 0/9 (merged taps refused) |
| Disable the controls while an update is outstanding (clientside "busy" state) | Rejected as primary: simplest, but taps during the busy period are dropped (visibly, not silently) and the builder feels slow on mobile. Kept in reserve if the queue cannot be made reliable |
| Immediate browser-side selection updates, server syncs later | Rejected: needs eligibility, bucket, cutoff and completion rules duplicated in JavaScript; two rule sets would drift; server validation would still have to reconcile rejections |
| Server-side merge (apply each pick as a delta to the stored draft) | Rejected: only signed-in users have a server draft; guests and the demonstration round keep state in the tab |
| Sequential queue + gate (recommended) | Rules stay on the server only; every tap kept in order; reuses an existing, tested pattern |

## 4. Files and components to change

- `src/diski9/app/app.py`: two in-memory stores beside `ch-session`: `ch-intents`, and
  `ch-gate`, the gate token.
- `src/diski9/app/challenge/callbacks.py`:
  - the capture clientside callback;
  - the gate clientside callback;
  - `reduce` triggered by `ch-intents` and the gate;
  - a small pure function `apply_intents(service, state, items, ...)` that loops over
    the items with the existing `account_action`. Flashes are combined so that a
    rejected item is always reported.
- `src/diski9/app/challenge/components.py` and `assets/style.css`: an "Updating…"
  marker in the tracker while items are queued, exposed as `data-pending` for tests.
  The layout is otherwise unchanged.
- Tests: a new `tests/test_builder_rapid_selection.py`; a narrow change to the existing
  test (§7).
- Docs: this record, report §17 follow-up, register row.

Not changed: `apply_action` and every engine rule, `persist` (drafts, versions,
confirmation, withdrawal), the services, the database, scoring and round rules, and the
page layouts.

## 5. Expected user experience

- Users tap as fast as they like. Each pick appears as its response arrives, in the order
  tapped, and nothing is lost.
- While picks are being applied, the tracker shows a small "Updating…" marker, which
  disappears when everything is applied. Nothing is disabled.
- A pick the rules refuse (bucket full, match taken, cutoff passed, ineligible) shows the
  same message as today. When several items are applied together, every refused item is
  reported, not only the last.
- Submit, review and replace confirmation taps are queued behind earlier picks, so they
  act on the complete portfolio.
- Signed-in participants no longer see the false "another tab" conflict when tapping
  quickly. Genuine conflicts from another device still show as today.

## 6. Impact on safeguards and persistence

- **Rules, validation, authorisation:** unchanged. Every item goes through
  `account_action` → `apply_action` on the server, exactly as one tap does today.
- **Toggle semantics:** tapping a selected outcome still removes it, and a double tap
  still adds then removes, because each tap is its own item.
- **Drafts:** each selection item is saved as today. The version carried forward is the
  one just saved, because requests are serialised.
- **Submission integrity:** submit is applied after all earlier queued items, with the
  review digests the participant saw (existing `reviewed` state).
- **Failure:**
  - **One item fails:** a server exception is caught for that item, reported ("That
    change could not be applied; please try again") and marked applied, so it is never
    retried silently. Later items still apply.
  - **A whole request fails** (for example, the network): `applied` does not advance,
    the marker stays on, and the next tap or a reload of the stage retries the
    unapplied items in order.
- **Persistence of the queue:** in memory only. Taps made in the instant before a page
  reload may be lost (§9).

## 7. Targeted verification plan

New `tests/test_builder_rapid_selection.py`:

1. **Reproduction before the fix (negative control):** with the server's selection
   callback slowed, the new browser test fails at the current head. I'll record the
   failure, then apply the fix.
2. **Rapid picks:** nine valid picks keep 9/9 with:
   - (a) 300 ms taps and a 400 ms callback;
   - (b) the existing 400 ms pattern and a 500 ms callback;
   - (c) 100 ms taps and an 800 ms callback.
3. Rapid add/remove/replace sequences: final selections equal the sequence's expected
   result.
4. Double tap on one outcome: added then removed. A pick beyond a full bucket is refused
   with its message, and the others are kept.
5. Submit tapped immediately after the ninth pick in the demonstration round: confirmed
   with all nine.
6. Signed-in draft: a rapid sequence saved with no conflict, and the stored draft equals
   the screen after reload. This uses the existing PostgreSQL backend fixtures for
   `account_action`.
7. Failure recovery: one callback request returns 500. The failure is reported, nothing
   is silently dropped, and the next tap applies the queued items.
8. Unit tests for `apply_intents`:
   - order and idempotence (already-applied items skipped);
   - every rejection reported;
   - one failing item isolated.
9. Existing builder regression modules: `test_challenge_ui*`, `test_phase8_cp2a`,
   R4/R5 builder journeys, `test_cp3a*`, `test_cp96_matchlab_stages`, and the account
   and draft backend tests.
10. Mutations:
    - remove the gate (stale overwrites return);
    - apply only the last queued item;
    - drop the `seen` counter so merged taps are lost.

    Each must make a test fail.

**Existing test:** its taps, timing and assertion (`9/9`, no errors, no overflow) stay.
One change: it reads the total once `data-pending` is `0`, instead of 400 ms after the
last tap. This waits for the outcome of all nine taps, not between taps, so rapid
interaction is still exercised. A lost pick would still settle below 9/9 and fail.
Without that wait, a correct build on a slow runner could read the total before the
ninth response and fail spuriously.

The slowed-callback browser tests become the durable reproduction; the probe script in
`evidence/` remains as the original record.

## 8. Estimated effort

| Item | Estimate |
|---|---|
| Implementation (two clientside callbacks, `reduce` change, `apply_intents`, marker) | 3–5 h |
| Tests (browser with slowed server, unit, PostgreSQL draft, failure) and mutations | 4–6 h |
| Builder regression and Lucy targeted suites, lint | about 1 h |
| Docs | about 1 h |

Then one integrated CI covering the Lucy and builder corrections (about 70 min).

## 9. Residual risks and limitations

- **Dash behaviour:** relies on the renderer holding a callback whose input is pending,
  as ML-01 already does. A Dash upgrade could change this; the slowed-server tests would
  detect it.
- **Order within one instant:** two taps that land in the same browser event cycle are
  recorded in button order, not tap order. This only matters if both compete for the
  same bucket or match, and the refusal message then names the one refused.
- **Reload during pending updates:** taps from the last instant before a page reload may
  not be applied. The marker shows they were pending.
- **Responsiveness:** picks appear at server pace. A slow server means each pick shows
  later, but none is lost. Optimistic display was rejected (§3).
- **Scope:** the Match Lab selection buttons share `reduce`, so they gain the same
  protection. No other part of Phase 8 is touched.

## 10. Implementation (approved with refinements, 11 Dec 2026)

**Code:**
- `src/diski9/app/challenge/action_queue.py` (new): capture, gate and status scripts;
  `apply_intents`, `pending_items`, `combine`, `review_blocked`.
- `challenge/callbacks.py`: wiring; `reduce` and `refresh_stage`.
- `app.py`: two in-memory stores, the drawn marker, the status line and its timer.
- `assets/style.css`, `assets/diski9.js`: status pill, hiding "Saved", Review and
  Submit waiting, leave-page warning.

**Owner refinements and how they were met:**

1. **Recovery must not blindly replay unknown outcomes.** Every tap is recorded as an
   **idempotent operation** decided in the browser from what the participant sees:
   "add" or "remove", never "toggle". Replaying a processed operation is a no-op, so
   recovery cannot duplicate or reverse a selection. The four cases:

   | Case | Outcome |
   |---|---|
   | Not dispatched, or failed before processing | Stays queued: the status line explains after 10 s and offers "Try again"; the next tap also applies it |
   | Explicitly rejected by the rules | Reported with the rule's message and marked done; never retried |
   | Outcome unknown (processed, response lost) | Re-applied idempotently from the last acknowledged state, which converges on the intended selection |
   | Partial batch, response lost | Same as unknown |

   - **Signed-in:** the draft is authoritative. A replayed save from the same tab
     overwrites only this tab's own earlier save (`save_decision`). A save from another
     tab or device is still reported as a conflict, with "Load latest saved portfolio".
   - **Guests and the demonstration round:** the server keeps no state, so the tab's
     last acknowledged state is authoritative and a lost response changed nothing.
   - **Feedback:** the status line never stays without explanation; after 10 s it says
     the changes are not yet confirmed and offers "Try again". No database idempotency
     table was added.
2. **Review, submission and replacement.**
   - Selection controls stay live while changes are pending.
   - Review and Submit are dimmed on screen while changes are pending.
   - The server refuses Review and Submit when the portfolio changed in the same request
     (`review_blocked`). A queued tap is never auto-submitted, because Submit is not a
     queued operation.
   - Ordinary same-match replacement (`labreplace`, `confirmreplace`) is a queued
     selection operation. Confirming or replacing a submitted entry stays on the
     existing direct, reviewed and digest-checked path.
3. **Capture and ordering.**
   - **Dash does not merge distinct sequential taps before the capture:** the browser
     tests record zero merged capture calls in every slowed scenario.
   - If a merge or a double tap does reach one call, the click-count comparison records
     each tap, in button order (Node-run unit test).
   - The server never writes the queue. The browser prunes only what the acknowledged
     `applied` mark covers, so a stale acknowledgement cannot drop a newer tap.
   - Each operation carries its mode and round and is refused, with a message, in any
     other.
4. **Reload and navigation.**
   - A leave-page warning (`beforeunload`) appears while changes are pending.
   - "Saved to your account" is hidden while changes are pending.
   - Sequence numbers continue after a reload, from the session's `applied` mark.
   - Draft restoration is unchanged.

**One behaviour found and corrected during testing:** drawing the "Try again" button
triggered the reducer, which retried automatically, and redrawing it on every tick
flooded requests. Now:
- queued operations are applied only on a new tap, after a response (gate), or on a
  real "Try again" click;
- the status line redraws only when its state changes.

**Verification:** see report §18.
