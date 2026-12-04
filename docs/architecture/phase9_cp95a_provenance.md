# Phase 9 CP9.5-A: State A Goal Model provenance

Status: **formally accepted (owner, 4 Dec 2026, P9-CP95A-FINAL-ACCEPT)**; implementation
commit `057d24c` (authorised 4 Dec 2026, D-5-1 as refined; P9-CP95-GMV-PROVENANCE). Full
integrated CI is deferred to the end of CP9.5-B and will cover CP9.5-A and CP9.5-B. Starting point `7b1d480`; migration head `app_0013`
unchanged. CP9.5-B and CP9.5-C are not started.

## 1. Findings

**Authoritative source.** Every cached Engine payload's Goal Model block records
`model.goal_model_version` and `params_hash`, written when the estimate was calculated
(`screener/goal_model.py`, `MODEL_INFO` and `fixture_estimate`), stored in
`screener_results.payload` and already read by `screener/forecasts.py`. This identifies the
model that actually produced the estimate, unlike the application constant.

**Four different identifiers.**

| Identifier | What it identifies | Sealed in a research run? |
|---|---|---|
| Goal Model version (`1.1`) | the statistical model | State A from CP9.5-A |
| Goal Model `params_hash` (`d85a3cea30e6bc9d`) | a SHA-256 prefix of the `GoalModelParams` dataclass (`k_s`, `k_t`, `team_min`, `competition_min`) | State A from CP9.5-A |
| Engine version (`3.1.0`) | the screener cache bundle (Goal Model 1.1 probabilities plus form and context) | no (internal tool provenance) |
| `methodology_version` / `policy_version` | the research methodology text / validation policy | yes (unchanged) |

**Parameter identity.**

* The version does **not** technically determine the parameter hash. The code documents the
  invariant ("never change these in place: a new parameter set is a new model version"),
  but before CP9.5-A only the 1.0 hash was pinned by a test. A payload could therefore carry
  version `1.1` with a different hash if the invariant were broken. CP9.5-A now pins
  `params_hash() == "d85a3cea30e6bc9d"` for 1.1 (test), and the builder refuses any payload
  whose hash differs.
* The parameter hash covers the parameter dataclass only, not the formulas. It is
  parameter identity, not a proof of complete code identity; formula changes rely on the
  version invariant.
* The authoritative expected hash is `goal_model.params_hash()` of the current parameters
  (code), used together with the current `GOAL_MODEL_VERSION`.
* **Frozen editions do not record the parameter hash.** `round_snapshots.params_hash`
  exists but is never written (`snapshots.store_snapshot` does not pass it), so every
  edition has `NULL`. Edition and Your View stamps (`version|fixture|home|away`) identify
  the model version, fixture and rounded goals only, not the complete parameter
  configuration.

**Conclusion.** Equal recorded stamps establish verified *recorded-stamp* identity, not
verified full model-configuration identity. The comparison contract therefore reports both
separately (section 3). No schema, stamp or edition change was needed.

## 2. Baseline provenance contract

* `Baseline` gains two optional fields, **State A only**: `model_version` and
  `model_params_hash`. Both or neither; version `^[0-9]+(\.[0-9]+){0,3}$`; hash 16
  lowercase hex characters; when present, `stamp` must be
  `"{model_version}|{fixture}|{home}|{away}"` with the baseline's own rounded goals. Invalid
  provenance is rejected, never corrected.
* **Builder** (`football_tools/research_input.py`, `model_provenance`): for a State A
  starting point it reads the version and hash from the cached payload and requires them to
  be well formed **and** equal to the current `GOAL_MODEL_VERSION` and `params_hash()`.
  Otherwise the result is `unavailable`, reason `baseline_invalid`, condition `invalid`
  (the existing CP9.4-A path): no fallback to State B or C, no refresh, ingestion or
  provider call. Stale statistics remain a separate, usable condition. The recorded stamp
  equals the Match Lab's own live model-context stamp (parity test).
* **Seal.** The run record's baseline includes `model_version` and `model_params_hash` only
  when present (the CP9.4-A observation-window pattern); State A runs now also record their
  stamp. Tampering with either field breaks the seal (tested).
* **Research input and fingerprint unchanged.** `research_view()` is an allowlist; the
  provenance and stamp never reach the research model. Pinned fingerprints pass unchanged.
* **Persistence.** `match_research.runs.baseline` is a JSONB object; the repository reads the
  optional keys. **No migration.**
* **Legacy records** (all State A runs sealed before CP9.5-A) keep their canonical record
  shape (`stamp: null`, no provenance keys), their hashes and verification. Nothing is
  rewritten, backfilled or resealed.

## 3. Owner-tool compatibility contract (CP9.4-C, narrowly extended)

Research baseline (from `compare_with_research`):

| Run | `identity` | `stamp` | Other fields |
|---|---|---|---|
| New State A | `recorded` | the sealed stamp | `goal_model_version_at_research`, `model_params_hash` |
| Legacy State A | `unverified` | `null` | `goal_model_version_at_research: null` (`not_recorded_in_sealed_run`); `descriptive_stamp` (current version, labelled) |
| State B | `recorded` | the sealed fit stamp | unchanged |

Each comparison now adds, beside the existing `baseline_matches_edition`,
`baseline_match_status` and `starting_goals_equal`:

* `identity_scope` - `recorded_stamp` when a verified match or mismatch is reported (State
  A: Goal Model version, fixture and rounded goals; State B: the fit identity), else null;
* `model_configuration_match` / `model_configuration_status` - for State A, whether the
  research parameter hash equals the edition's: `verified_same_parameters`,
  `verified_different_parameters`, `edition_parameters_not_recorded` (every current
  edition), `research_parameters_not_recorded` (legacy runs), `not_applicable` (State B),
  `unknown` (no edition baseline).

Rules:

* `baseline_matches_edition` is true only for equal recorded stamps and false for different
  recorded stamps; it stays null when identity cannot be verified (legacy State A, missing
  baselines). Numerical equality never verifies identity.
* When both parameter hashes are recorded and differ, the result is a verified mismatch even
  if the stamps are equal (no false positive).
* A recorded-stamp match against an edition without a parameter hash carries the note that
  full model configuration is not verified; it is never described as full identity.
* State B and `owner_baseline_matches_edition` behaviour, the numerical review, attribution,
  revisions, ownership, execution-context and read-only safeguards are unchanged;
  `application_supported` stays false.

## 4. Examples (from the tests)

* **New State A run vs an edition with the same version and rounded goals.**
  `identity: recorded`, `baseline_matches_edition: true`, `verified_match`,
  `identity_scope: recorded_stamp`, `model_configuration_status:
  edition_parameters_not_recorded`, configuration note, drift 0, `application_supported:
  false`.
* **New run vs an edition with different goals.** `false`, `verified_mismatch`,
  `starting_goals_equal: false`.
* **Simulated upgrade.** Run sealed with 1.1; edition frozen under 1.2 with equal rounded
  goals: `goal_model_version_at_research` stays `1.1`; stamps `1.1|…` vs `1.2|…`;
  `verified_mismatch` with `starting_goals_equal: true`. After the upgrade the cached 1.1
  estimate is refused for new research (`baseline_invalid`).
* **Same version, different parameters** (pure test, edition hash recorded):
  `verified_different_parameters`, `baseline_matches_edition: false` despite equal stamps.
* **Same version, same parameters** (pure test): `verified_same_parameters`, full
  configuration identity.
* **Legacy State A run.** Unchanged CP9.4-C behaviour: `unverified`, `null`,
  `unverified_numerically_equal` / `different`, `research_parameters_not_recorded`.

## 5. Tests

* `tests/test_match_research_provenance.py` (19): provenance from the payload; values are the
  payload's, not the constants'; seven invalid-provenance cases (missing block, version or
  hash; malformed version or hash; older version; same version with other parameters) all
  `baseline_invalid` without fallback; simulated upgrade refusal; strict helper; States B and
  C carry none; contract validation; unchanged research projection; sealing and tampering of
  each field; legacy canonical shape; revision chain; pinned parameter hashes.
* `tests/test_owner_tools_isolation.py` (+9): configuration contract (recorded-stamp match
  without edition parameters, same version with different or same parameters, recorded
  mismatch, status matrix, legacy unchanged).
* `tests/backend/test_backend_owner_tools.py` (+3, 3 kept as legacy-run tests):
  PostgreSQL round-trip, record shape and verification for new and legacy runs, revisions,
  research input free of provenance; verified recorded-stamp match; verified mismatches
  including the simulated upgrade.
* `tests/test_football_tools.py`: the Match Lab parity test now checks the recorded research
  stamp equals `lab.model_context` for States A and B.

## 6. Carry-forwards

* **D-5-9 research reuse (P9-CP95-REUSE-PROVENANCE):** input-fingerprint equality alone is
  insufficient; reuse eligibility must also compare the sealed baseline provenance
  (State A version, parameter hash and stamp; State B fit stamp). No reuse is implemented.
* **CP9.7:** application compatibility may rely on verified recorded-stamp identity for new
  runs, but a verified recorded-stamp match is not verified full model-configuration
  identity: consumers must read `identity_scope` and `model_configuration_status`, never
  `baseline_matches_edition` or `verified_match` alone. **P9-CP97-EDITION-PARAMS:** CP9.7
  planning must investigate populating the existing `round_snapshots.params_hash` for newly
  published editions (authoritative provenance at publication, immutable snapshot and
  edition rules, backward compatibility, application requirements, whether the field
  suffices without a migration). No historical edition is populated retrospectively; no
  publication, stamp-format or edition-contract change is authorised now.
* **Version discipline:** any change to Goal Model parameters or formulas requires an
  appropriate Goal Model version change; the parameter hash does not identify formula
  changes.

## 7. Acceptance

Formally accepted by the owner on 4 Dec 2026 (P9-CP95A-FINAL-ACCEPT): implementation
`057d24c`, the targeted test results in section 5 and the limitations above. No migration;
`application_supported` remains false.
