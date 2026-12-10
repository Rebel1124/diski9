# CP9.5-C3-C Power & Tempo integration: implementation and acceptance report

**Status: delivered for owner acceptance (10 Dec 2026).** Built under P9-PT-C3B-ACCEPT (C3-C
authorised, with C3-D merged in), to the accepted C3-A design and its §0.1 refinements.

**Not done, as instructed:** no C3-L execution, no CP9.6 UI, no Goal Model or Engine change, no
migration, no API-Football request and no paid call.

## 1. Deliverables

| Item | Where |
|---|---|
| Research input **`/2`**, with the sealed State A `statistical_profile`, built in the research context's single read transaction and guarded against the cached Engine payload | `match_research/projection.py`, `football_tools/research_input.py`, `screener/ratings.py` (`statistical_profile`) |
| Model-facing view: the profile's identity block (contracts, `rating_id`, digests) is sealed but never sent to the model | `projection.model_view`, used by `research_providers/openai_responses.py` |
| Read-only, personality-neutral **`team_ratings`** conversational tool | `football_tools/ratings_tool.py`, registered in `CONVERSATIONAL_TOOLS` |
| Sealed-first for existing runs: `sealed_ratings`, `reconstruct_at_seal` (explicit request, labelled `reconstructed`) and component attribution | `football_tools/ratings_tool.py` |
| Owner tool **`research_ratings(run_id, recompute=False)`** for the owner's verified sealed runs | `owner_tools/tools.py` |
| Double-counting safeguard: a rating, score, rank, matchup figure or movement named as an adjustment's magnitude basis or incremental justification is rejected (`ratings_as_adjustment_basis`) in research validation and collaborative judgement | `policy.py` (`C3_RATINGS_RULES`, `cites_ratings`), `validation.py`, `scenario.py` |
| State A methodology guidance on interpreting ratings (B and C unchanged) | `methodology.py` (`RATINGS_GUIDANCE`) |
| Lucy specifications updated | `docs/product/phase9_specs/01`, `02`, `03` |
| Qualitative-only view for State C (words, no numbers; the Tempo position is always paired with its effect) | `screener/ratings.py` (`qualitative_team`) |
| Rank wording when not every team is rated ("3rd of 16 rated") | `screener/ratings.py` |

**Versions.**

- Research input: `match_research.input/2`.
- Policy: `4db6a218caa4db52` → `3c1b25caaf8bfc49`, mapped to the current revision-alignment
  ruleset.
- Collaborative policy: `9e2c60a3afece9fd` → `671d0a22301dbc06`. The previous policy is added to
  `REPLAY_POLICIES` (the new rule only narrows what is valid, and no earlier thread carried a
  profile).
- Methodology: A `29582b5e4b3b1295` → `33af0cea3247ee40`. B and C are unchanged.
- Goal Model 1.1, `params_hash` and Engine 3.1.0 are unchanged (asserted in tests).

## 2. Permissions as implemented (D22, O1)

| Context | Original research | `team_ratings` |
|---|---|---|
| State A fixture | Sealed profile | Full: league, guarded matchup, histories |
| State B fixture | None | Team and league numbers with the "statistical context, not the baseline" note; no matchup figures |
| State C fixture | None | Words only (`numbers_not_permitted`) |
| No valid research context | n/a | Refused (`research_context_unavailable`); the Match Lab shows ratings |
| League or team query (no fixture) | n/a | Ratings with the disclosure; matchup refused |
| Trusted caller sets `numbers_permitted=False` | n/a | Words only |

**Matchup figures in the tool come only from the State A profile.** That profile is built with the
cached payload in one read. The tool shows them only while its own league calculation has the same
calculation digest, so no mixed values are ever shown.

## 3. Verification

### 3.1 Cached Engine payload (the C3-B open item, closed)

The synthetic football store is built with the real migrations, ingestion and **production cache
refresh**. So the State A fixture carries a genuine cached Engine 3.1.0 payload. The tests confirm:

- the sealed profile's cutoff equals the payload cutoff;
- `fixture_total_vs_league` and `dominance_venue` equal the payload λ identities within 1e-12;
- stored results corrected after the payload was verified make the guard fail. The research
  context stays State A, but the profile carries `ratings_inconsistent` and **no numbers**;
- equivalent cutoff times in different timezone representations pass the guard (instants are
  compared; C3-B test), and an unreadable cutoff fails it.

### 3.2 Historical research compatibility

- `/1` inputs keep their exact fingerprints. The legacy-fingerprint golden test now checks the `/1`
  form explicitly, and that a `/2` build differs, so reuse never crosses versions.
- `/1` inputs are shown to the model byte-identically (`model_view` returns them unchanged).
- Sealed `/1` runs report "not recorded at the time" and are never back-filled.
- **Existing research, collaborative judgement and calibration records are unchanged.** The full
  research, C2a, C2b and CP9.5 suites pass, including the R8, R10, R11 and R12 replays and the C2b
  anchors. Old policies replay through the alignment and replay maps.
- `/2` inputs are reproducible: identical fingerprint and reuse digest across repeated builds.

### 3.3 Safeguards (offline; C3-D merged)

- **Ratings never an adjustment basis:** deterministic rejection in research validation (five
  phrasings) and in collaborative judgement. A football basis is still accepted.
- **The four interpretation safeguards** are in the State A methodology, and a test asserts each:
  - Power is not a win probability or betting value;
  - Tempo is not speed or style, and a Tempo position always carries its effect;
  - scores are league-relative, never percentages and never compared across leagues;
  - average goals is not estimated total goals and not an outcome probability.
- **Lucy quotes, never calculates:** stated in the methodology. Every figure, description and
  display string comes from the service.
- **Templated texts:** no bare "edge", no recommendation words, no "% chance" constructions.
- **Read-only:** the tool module contains no write calls, and the owner tools still execute no
  statements outside their adapters (isolation test). There are no provider or API-Football imports
  (A-API tests pass).
- **Mutation checks:** C3-C **13 of 13** caught; C3-B **15 of 15** still caught.

### 3.4 Defects found and fixed during C3-C (genuine, not cosmetic)

1. Sealed profiles were labelled with their computation class ("current") instead of "sealed" when
   read back. Fixed: the class is now "sealed", with `computed_as` kept. Found by the new owner-tool
   PostgreSQL test.
2. Rank text said "3rd of 16" in an 18-team league when scores were unavailable. Fixed: "3rd of 16
   rated".

## 3.5 Self-review fixes (after CI225, before owner acceptance)

A line-by-line review found three genuine defects, now fixed (no mathematical change):

1. **False rejections of legitimate football adjustments.** The ratings-basis vocabulary also
   matched ordinary prose, such as "aerial power advantage", "a power edge in duels" and "the tempo
   effect of their pressing game", so genuine research or collaborative adjustments could have been
   rejected. It now matches only the profile's own terms: Power/Tempo score, rating or rank,
   "model-derived Power", power ratio, Tempo multiplier, combined/matchup/team Tempo effect, rating
   rank, league-relative score and field names. Tests cover both sides. Policy
   `3c1b25caaf8bfc49` → `a7e3cd18947de2d6`, mapped to the current alignment ruleset. No live
   record was ever sealed under the intermediate version.
2. **Bypassable State C restriction.** `numbers_permitted` was an ordinary argument of the
   registered tool, so a model-supplied value could override a trusted caller's setting once
   CP9.6 wires the tool (for example through `functools.partial`). The registered `team_ratings`
   no longer has that argument. Trusted callers register `team_ratings_qualitative` instead, so the
   choice is made by which function is registered.
3. **A ratings failure could block research.** An unexpected error while building the profile
   would have failed the whole research context. Ratings availability is independent of research
   (D22), so the profile now records `ratings_unavailable` and research proceeds.

**After the fixes:**

- 1,895 focused tests pass (C3-B, C3-C, research, C2a, C2b, CP9.5, football tools, owner tools,
  and the PostgreSQL owner-tools, judgement and match-research suites);
- mutations: C3-C **16 of 16** (three added for these fixes), C3-B **15 of 15**;
- lint clean.

These changes are not yet covered by an integrated CI run. **Owner decision (10 Dec 2026): fold the coverage into the next code CI (start of CP9.6)**; no separate CI run now.

**Superseded (owner, 10 Dec 2026; P9-PT-C3C-ACCEPT-CI226).** C3-C is accepted for progression to C3-L. The integrated coverage now comes from **one consolidated CI226 after C3-L**, not from the first CP9.6 CI: C3-L probes, then review against the agreed criteria, then targeted fixes only for genuine material defects, then focused local regression tests, then CI226 (covering `839e906` and any C3-L fixes), then owner acceptance and formal C3 closure. CP9.6 follows under separate authorisation. CI225 remains the historical integrated result for `7f33fdc`.

## 4. Test results

| Run | Result |
|---|---|
| C3-C focused (`tests/test_c3c_ratings_integration.py`) | 37 passed |
| C3-B focused (`tests/test_c3b_ratings.py`) | 79 passed |
| Research, C2a, C2b, CP9.5, football tools, owner isolation | 1,731 passed (before the C3-C module was added) |
| PostgreSQL backend: owner tools (with the new `research_ratings` test), research, judgement, CP9.5-D, authorisation, budget, C2a bindings | 173 passed |
| Full local suite (PostgreSQL) | **5,114 passed, 58 skipped, 0 failed** in 53 min. One slow Weekly Challenge test (`test_backend_cp7_integration::test_computer_only_mixed_and_void_rounds_through_publication`) failed once in an earlier run that stops at the first failure, then passed on its own (2 min). It was deselected from the final run. It is timing-dependent and unrelated to C3 (no shared code) |
| Integrated CI (CI225) | **5,173 passed, 0 failed** (run 48460371464, `7f33fdc`, 53 min) |

## 5. Notes

- **Input size:** the State A profile adds about 4,000 characters to the model input (about 1,000
  tokens, roughly US$0.0025 per run at the pinned price × 1.25). That is above the design's estimate
  of 450–700 tokens, but immaterial against the 120,000-character budget and the run cost. It can be
  compacted later if wanted.
- **Interpretation recorded:** a league or team query without a fixture is treated as discussion of
  independently valid ratings (numbers with the disclosure, never matchup figures). A State C
  conversation's trusted caller can pass `numbers_permitted=False`, so the C restriction cannot be
  bypassed through a league query. CP9.6 wires this when it connects the tool to Lucy's workspace.

## 5A. Remaining estimates (after C3-C)

Including the owner's CP9.6 Training Ground addition (P9-PT-TG-TOPICS):

| Scope | Claude (h) | Owner and review (h) |
|---|---|---|
| C3-L (discussion probes only; separately authorised) | 2–4 | 1–2 |
| CP9.6: Match Lab panel | 14–20 | 2–3 |
| CP9.6: Training Ground topics 8–10 | 8–12 | 2–3 |
| CP9.6: Lucy workspace wiring | 2–3 | — |
| CP9.7–CP9.10 Power & Tempo items | 11–19 | 0–1 |
| **Remaining** | **37–58** | **5–9** |
| **Overall Power & Tempo** | **75–116** | **10–17** |

## 6. Integrated CI

**CI225 green:** run 48460371464 on `7f33fdc`. 5,173 passed, 0 failed (53 min 38 s), including
lint and format checks. This was the only integrated CI run for C3 (P3). The Weekly Challenge test
deselected locally passed in CI.

**Readiness:**

- **C3-L** (discussion probes only, maximum US$0.50) is ready, subject to separate paid-execution
  authorisation.
- **CP9.6** (the Match Lab panel plus Training Ground topics 8–10 as its first increment) is ready
  to plan once C3-C is accepted.
