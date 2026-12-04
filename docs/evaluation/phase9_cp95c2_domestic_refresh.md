# CP9.5-C2 domestic football refresh and CP9.5-A stamp correction (4 Dec 2026)

Owner-authorised, one-time operational refresh of the English Premier League (39) and
the South African Premier Soccer League (288) into a **disposable** football store, to
enable State A live evaluation before the European validation; and the narrow CP9.5-A
provenance correction found by the refreshed survey. Live research is **not** approved
by this record. The one-time API-Football authorisation is exhausted.

## 1. Controlled refresh (P9-CP95C2-REFRESH)

| Item | Result |
|---|---|
| Authorisation | One-time owner exception; standing prohibition on user-initiated API-Football calls unchanged |
| Code | Accepted Phase 8 pipeline, `80e3144` (worktree without `.env`) |
| Store | New disposable copy of `/home/user/diski9/data/diski9.sqlite` made with the SQLite backup API from a read-only connection (integrity `ok`, table counts identical); kept outside Git in the session scratch area |
| Commands | `ingest-fixtures --competitions 39 288 --seasons 2026`; `sync-standings --competitions 39 288`; `screener-refresh --competitions 39 288 --days 21` (each with `--database-url` of the copy, path verified first) |
| Request ceiling | Existing per-client cap `DISKI9_API_FOOTBALL_REQUEST_BUDGET` (checked before every send, counts retries): 2, 2, 0; `DISKI9_API_FOOTBALL_MAX_RETRIES=0`; calculation with the provider URL pointed at an unused local port |
| **API-Football requests** | **4: fixtures 2, standings 2, calculation 0.** No errors, retries, extra pages or additional requests; **no odds collection** |
| Original store | sha256 `7ced92d2…88249` before and after; inode, size and mtime unchanged; WAL empty |
| New results | EPL **30** newly completed (latest 3 Dec 20:00 UTC; all 20 teams 13 played; standings consistent); PSL **8** (latest 4 Dec 17:30 UTC; 7 matches postponed 4 Nov and one abandoned 29 Nov remain without result; uneven 9-11 played) |
| Standings | Retrieved 4 Dec 19:51:04 UTC (provider update 3 Dec EPL, 4 Dec 00:00 PSL - PSL standings predate that evening's match) |
| Estimates | **53** (EPL 30, PSL 23), Goal Model **1.1**, parameter hash **`d85a3cea30e6bc9d`**, engine **3.1.0**, provenance recorded, calculated 4 Dec 19:51:12 UTC |
| Survey (before correction) | 42 State A, **11 incorrectly refused** (`baseline_invalid`, section 3), 0 State B, 0 State C |
| European switches | Both `research_enabled=False`; no European data touched |
| Final store | sha256 `202d3b8b…1137e8`, read-only (mode 444, rollback journal) |

**Cache retirement side effect (accepted, no change authorised).** `screener-refresh`
always runs `retire_other_versions`, which supersedes every active cache row of an older
engine version **in every competition**, even when the calculation is restricted to
selected competitions. In the disposable store it superseded **188** engine-3.0.0 rows
of the other six competitions (plus 56 older EPL/PSL rows). Only `superseded_at` changed
(all 750 other-competition cache rows otherwise identical); other-competition forecasts,
fixtures and standings unchanged; the original store unchanged. Those baselines (Goal
Model 1.0) were already ineligible; they now read `statistics_not_cached` instead of
`baseline_invalid`.

## 2. Evaluation sequence (P9-CP95C2-SPLIT, agreed in principle)

Part 1 (refreshed domestic data): 5 State A investigations, 4 fact-checks. Part 2
(subsequent eligible data, separate approvals): 4 State B, 3 State C, 4 fact-checks.
Total unchanged (12 investigations, 8 fact-checks). The US$10 ceiling and US$8 stop
remain provisional and unauthorised. A domestic refresh is not expected to yield State B
or C (every domestic fixture with a cached estimate has a Goal Model estimate); European
enablement is not assumed to supply them either. The first State A investigation keeps
its individual approval and STOP.

## 3. CP9.5-A stamp correction (P9-CP95A-STAMP-FIX)

**Root cause.** `Baseline.from_starting_point` builds the canonical stamp
`version|fixture|home|away` with each goal written to two decimals (as
`lab.model_context` and Your View do: `1.40`). `Baseline._check_model_provenance`
compared the stamp parts with `str(Decimal)` of the rounded goals, which drops trailing
zeros (`1.4`). Every valid State A baseline with a rounded goal ending in 0 was refused
(path: `research_input.prepare_research` -> `Baseline.from_starting_point` ->
`__post_init__` -> `_check_model_provenance`; the PostgreSQL reload `_baseline` uses the
same check). Conversely the non-canonical stamp `...|1.4|...` was accepted.

**Correction (`278cc44`).** One canonical formatter, `contracts.stamp_goals`, used both
to build and to check the stamp goals: a finite `Decimal` already rounded to 0.01,
written with two decimals; anything else returns None and is refused. No tolerance or
rounding in the check. Constructed stamps are identical to before for every value
0.00-99.99; the stamp format, sealed contract, canonical fingerprint, persistence,
records, digests, revision chains, owner-tool comparison semantics, legacy records and
State B/C behaviour are unchanged. Version, parameter hash, numeric fixture identity and
exact canonical goals are still required.

**Tests.** `tests/test_match_research_provenance_canonical.py` (30): before the
correction 22 fail and 8 pass; after it all 30 pass. Affected suites (provenance,
contracts, states, window, schedule, validation, lifecycle, football tools, Match Lab,
owner-tool isolation, research service, reuse freshness, budget/workers, evaluation,
SDK offline, Your View persistence): 648 passed locally. **Full integrated CI run #204
(ID 47414418045) on `278cc44`: 3,914 collected, 3,914 passed, 0 failed, 0 skipped, 0
errors** (test step 54 min 57 s; job 20:02:12-20:58:14 UTC; GitHub-hosted ubuntu-24.04
runner, AVX512F). +30 since run #203 (exactly the new regression file). Real PostgreSQL
(including 80 backend research, owner-tool and budget tests), real Supabase Auth,
browser tests (49) and the 6 pinned-SDK offline tests ran; 75-minute limit unchanged.
Owner review and acceptance of the correction are pending.

**Limitation (unchanged behaviour, recorded).** The contract requires the stamp's
fixture part to be numeric but does not compare it with the research context's fixture;
the stamp is always built from the fixture being prepared, and owner-tool identity
compares whole stamps. A cross-check would be a separate change.

## 4. Survey after the correction (read-only)

Store sha256 `202d3b8b…1137e8` before and after (20:01:35-20:01:39 UTC).

| | Count |
|---|---|
| Upcoming research-visible fixtures | 616 (617 earlier; Sheffield Utd v West Ham kicked off at 20:00 UTC) |
| State A | **53** (EPL 30, PSL 23) |
| State B / C | 0 / 0 |
| Not cached | 563 (564 earlier; same kickoff) |
| `baseline_invalid` | **0** |

All 11 previously refused baselines are now State A (Goal Model 1.1, `d85a3cea30e6bc9d`,
cutoff 4 Dec 19:51:12 UTC):

| Fixture | Match | Kickoff (SAST) | Goals | Canonical stamp |
|---|---|---|---|---|
| 1557500 | Chelsea v Liverpool | Sat 5 Dec 14:30 | 1.40 - 1.41 | `1.1\|1557500\|1.40\|1.41` |
| 1600390 | Milford FC v Kaizer Chiefs | Sat 5 Dec 15:30 | 1.27 - 1.00 | `1.1\|1600390\|1.27\|1.00` |
| 1557503 | Manchester United v Coventry | Sat 5 Dec 17:00 | 1.54 - 1.30 | `1.1\|1557503\|1.54\|1.30` |
| 1557505 | Nottingham Forest v Brighton | Sat 5 Dec 19:30 | 1.12 - 1.60 | `1.1\|1557505\|1.12\|1.60` |
| 1600391 | Siwelele v Durban City | Sun 6 Dec 15:30 | 1.18 - 1.10 | `1.1\|1600391\|1.18\|1.10` |
| 1557501 | Everton v Fulham | Sun 6 Dec 16:00 | 1.50 - 1.14 | `1.1\|1557501\|1.50\|1.14` |
| 1557515 | Manchester City v Chelsea | Sat 12 Dec 19:30 | 1.90 - 1.11 | `1.1\|1557515\|1.90\|1.11` |
| 1600398 | Stellenbosch v Milford FC | Tue 15 Dec 19:30 | 1.12 - 1.10 | `1.1\|1600398\|1.12\|1.10` |
| 1600400 | Polokwane City v Golden Arrows | Wed 16 Dec 18:00 | 1.20 - 0.97 | `1.1\|1600400\|1.20\|0.97` |
| 1600403 | Sekhukhune United v Golden Arrows | Sat 19 Dec 15:30 | 1.30 - 0.86 | `1.1\|1600403\|1.30\|0.86` |
| 1557524 | Manchester City v Hull City | Sat 19 Dec 17:00 | 1.71 - 1.10 | `1.1\|1557524\|1.71\|1.10` |

Only fixtures of 5-6 December are suitable for evaluation from this snapshot.

## 5. Freshness distinction (P9-FRESHNESS-DISTINCTION, carried forward)

Model provenance (which model and parameters produced the estimate), calculation
freshness (no same-competition fixture change after the estimate was verified; the
survey's "current") and underlying data freshness (how recent and complete the stored
results are) are different properties. The survey label reflects only the second. CP9.6
presentation and CP9.10 acceptance must show them separately. No freshness policy is
introduced now. The disposable store is a static snapshot for the 5-6 December
matchday; beyond it, STOP for owner direction (no automatic refresh).
