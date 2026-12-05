# Phase 9 integration of the accepted Phase 8 baseline

Register: P9-INTEG-P8 (5 Dec 2026). Phase 8 was formally accepted and closed at
`801c125` (P8-CLOSE; closing CI 207). `main` was fast-forwarded to it, and it was merged
into `feature/phase-9-lucy` with a normal merge (`f389e3b`). Every Phase 9 commit and
acceptance record is preserved.

## Merge

**Textual conflicts.** There was one, in the import block of `app/lab.py`. Phase 9 had
moved the Match Lab constants to `match_research.framework`; Phase 8 had added
`matchup` and `FIXTURE_CHANGE_NOTE`. Both sides were kept. `app/lab_context.py` merged
automatically.

**Migrations.** Both chains stay linear:

* Football store: `0004` → `0005` (`fixture_versions`, Phase 8).
* App: `app_0012` → `app_0013` (match research, Phase 9).

No migration was added, and no grant changed.

**Read-only football tools.** The tools only `SELECT`. They read the new
`fixture_versions` table through the same read-only engine and have no write
permission. Synthetic stores are built at head (0005).

## Semantic review (no textual conflict, behaviour checked)

| Area | Finding | Action |
|---|---|---|
| Research input (`football_tools.research_input`) | read the cached payload without checking which matchup it was computed for; State B from the fresh-only live fit without the Option 1B identity window | **temporary Lucy boundary** (below) |
| Research baseline stamp contract (`match_research.contracts`) | State A provenance requires exactly `version\|fixture\|home\|away` | unchanged; no marker is added to research stamps (boundary keeps them to fixtures whose identity never changed) |
| Research reuse / input fingerprints | the fingerprint covers team names, so a different pairing never matches; a return to an earlier pairing could | covered by the boundary (late-start identities refused) |
| Seals and revisions | sealed stamps and fingerprints keep their original contracts | untouched; no identity added retrospectively |
| Owner tools `_stamp_info` | displayed the whole method field | the method without the matchup marker; the marker reported apart |
| Owner comparisons (`compare.py`) | exact stamp equality between research and edition stamps | unchanged: a marked edition stamp never equals an unmarked research stamp (conservative) |
| Trusted post-seal comparisons | unaffected (no stamp parsing) | none |
| European research switches (CP4C) | Phase 9 football-tools tests used the Champions League as the hidden competition; CP4C enabled it | tests set their precondition explicitly (switch off in those modules only); the production switch is unchanged and still tested |
| Weekly Challenge exclusions, role/entitlement enforcement, app_0013, dependencies, CI | no interaction | none |

## Temporary Lucy compatibility boundary (until CP9.5-D)

`research_context` now refuses in two cases. It never falls back.

* **Stale cached baseline.** If the cached payload was computed for a matchup the fixture
  no longer has, the result is `baseline_invalid`. This follows the existing
  invalid-baseline handling.
* **Late-starting identity.** If the fixture's identity history starts late (teams, home
  and away order, competition or season changed, or changed before migration 0005), the
  result is `matchup_unverified`, with the cause. This is a refusal, not State C, so
  there is no research input and nothing to reuse.

Fixtures whose identity never changed are unaffected. Lucy therefore never treats
historical State B as fresh, never manufactures State C, never uses or reuses an
incompatible matchup's baseline, and has no identity mechanism of her own. The
shared `db.fixture_history` / `diski9.matchup` rule is the only one. CP9.5-D replaces
the refusal with matchup-verified historical inputs (`phase9_cp95d_plan.md`).

## Tests

* New: `tests/test_phase9_identity_boundary.py` (4).
* Amended (precondition only): `tests/test_football_tools.py`,
  `tests/test_football_tools_isolation.py`.

## Acceptance (P9-ACCEPT-INTEG)

The owner formally accepted this integration on 5 Dec 2026: CI 207 as the Phase 8
closing baseline and CI 208 (4,015 passed) as the integrated Phase 9 baseline, together
with the corrections and the temporary boundary above. CP9.5-D, which replaces that
boundary, is authorised.

## Boundary replaced by CP9.5-D (P9-CP95D-IDENT)

The temporary refusal of late-starting identities is replaced by the permanent
identity-aware research contract (`phase9_cp95d_historical_research.md`). A stale cached
baseline (another matchup or an earlier period of the same pairing) is still
`baseline_invalid`; prices that cannot be attributed to the current pairing are
`matchup_unverified`.
