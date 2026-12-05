# Phase 8 Option 1B: baseline retention, fixture versions and actionability

Register: P8-OPT1B-DESIGN (owner decisions), P8-OPT1B (implementation). An owner-approved
refinement of CP4R/CP4C. It **supersedes the CP4C blanket `fixture_changed` retirement**
(P8-CP4R-INTEGRITY, correction 2). The CP4R and CP4B acceptance records and CI run 205
remain valid evidence for the earlier baseline and are not rewritten.

## Principle

A reliable market-implied estimate (State B) is retained through:

* temporal expiry (fresh to historical, unchanged from CP4R);
* kick-off changes;
* venue changes;
* round-name, status-wording and other cosmetic changes.

There are two conditions:

* **The matchup identity must be verified.** A baseline from one matchup is never reused
  for another.
* **Prices observed before a recorded fixture change are not actionable.** They give no
  current edge, EV, ranking, shortlist or new Weekly Challenge eligibility until a
  retrieval is made after the change.

Stale does not mean the market moved. Retaining an estimate does not mean the prices are
still current or accurate.

## Fixture versions (migration 0005)

`fixture_versions` is append-only. Its columns:

* id
* fixture_id
* recorded_at
* origin
* competition_id
* season
* home_team_id
* away_team_id
* kickoff_utc
* venue_id
* venue_name
* status_short
* content_hash

It has an index on `(fixture_id, id)`. UPDATE and DELETE abort.

* **Written by database triggers.** Rows are written in the same statement as every fixture
  insert (`insert`) and every update that changes the provider content hash (`change`).
  As a result:
  * a fixture can never change without its version;
  * a failed version write fails the fixture write;
  * a failed fixture write leaves no version;
  * a rollback removes both.

  `store_fixtures` itself needed no code change. Routine unchanged retrievals are already
  skipped by it, and the update trigger requires a changed hash, so repeated ingestion
  writes nothing.
* **Ordering.** Versions are ordered by `(recorded_at, id)`. Ids only grow, and SQLite has a
  single writer, so ties and concurrent writes are unambiguous.
* **`recorded_at`.** This is the fixture's `updated_at`: when Diski 9 stored the details. It
  is not when the real-world change happened, was announced, or reached bookmakers or
  the market.
* **Competition and season are included.** A reassignment, or a reused fixture id, is
  therefore a different matchup.
* **Venue name is included alongside the venue id.** This lets a venue change be named even
  when the provider gives no id.

**Initialisation is truthful; nothing is fabricated.** The migration adds one row per
existing fixture:

* **`migration_unchanged`, at `first_seen_at`.** Used when the row was never rewritten. The
  current details held throughout the fixture's stored life.
* **`migration_changed`, at `updated_at`.** Used when the fixture changed at least once. The
  details are known only from that last change. Earlier observations are never assigned to
  the current teams; they are `matchup_unverified`.

Verified on disposable copies (originals checksummed and unchanged):

| Store | Fixtures | migration_unchanged | migration_changed | Upgrade time | fixtures rows | Other tables | Re-run |
|---|---|---|---|---|---|---|---|
| CP4B real copy | 8,888 | 8,888 | 0 | 0.10 s | byte-identical | counts unchanged | no-op |
| Domestic refresh copy | 8,430 | 8,381 | 49 | 0.08 s | byte-identical | counts unchanged | no-op |

* In the domestic refresh copy, all 49 `migration_changed` fixtures are finished matches.
* None of the 230 upcoming fixtures with odds across the two copies is unverifiable.
* Downgrade to 0004 drops the triggers and the table; the recorded history is lost.

## Matchup identity (`db/fixture_history.py`)

**Identity.** The identity is `(competition, season, home team, away team)`. A home/away
reversal is a different identity.

**When the identity starts.** `identity_since()` gives the start of the latest unbroken run
of versions with the current identity:

* It is `None` when the identity held for the fixture's whole stored life (the run reaches an
  `insert` or `migration_unchanged` version).
* A return to an earlier configuration never bridges the different identity in between, so
  observations from the intervening matchup are never combined with it.

**Which observations count.** The resolver uses only retrievals made **strictly after**
`identity_since`. Every observation behind the fit must lie in that run: the oldest
contributing observation of each market used is checked, not merely the latest retrieval.
This applies to fresh and historical fits alike.

**Quote episodes.** A quote episode that spans a version boundary contributes only through
a retrieval made after the boundary. Such a retrieval genuinely re-observed the price:
every retrieval of a fixture ends the quotes absent from it. A first-seen time before the
boundary never makes the earlier snapshot eligible. This is tested.

**When identity cannot be established.** The result is `matchup_unverified`, an explicit
State C reason, distinct from:

* `no_odds`;
* `no_reliable_fit`;
* `history_uncertain`;
* `search_limit`.

Its diagnostics give the cause: `identity_changed` or `history_unrecorded`. New qualifying
observations restore availability.

**Your View.** A fit's input identity normally ignores the matchup, so existing stamps are
unchanged. When the identity history does not start at the fixture's first sighting, the
identity also includes the matchup tag (`FixtureHistory.identity_tag`):

* Equal numbers from a different matchup get a different input identity and Your View stamp.
* The stamp format is unchanged.
* ~~A saved view then follows the existing R3 path: the saved absolute estimate is kept, and
  an explicit resave is required.~~ **Superseded by P8-IDENT**
  (`phase8_identity_architecture.md`): a saved view of another or an unverifiable matchup
  is kept but never applied or re-expressed. State A and State B Your View context stamps
  carry a readable matchup marker when the identity history starts late.
* Numerical equality never establishes identity.

## Retention, disclosure and the resolver

The order is unchanged:

1. State A (the Goal Model) has priority.
2. A reliable fresh State B, with verified identity.
3. The most recent reconstructable historical State B, with verified identity.
4. State C, with a reason.

**Unchanged:**

* the scheduled-status and kick-off gates;
* both 24-hour rules;
* the three independent groups;
* fit quality;
* the 500-snapshot bound;
* the uncertainty and search-limit diagnostics;
* no look-ahead.

**Disclosure.** When the fixture changed (as recorded, no later than now) at or after the
oldest observation behind the fit, the result carries:

* `fixture_changed`;
* `change_recorded_at`;
* `changed_fields` (`kickoff`, `venue`), given only where the recorded versions establish
  the change, and `None` otherwise.

The disclosure is computed on every call, outside the search cache.

**Cache key.** The key now holds:

* fixture;
* latest retrieval;
* kick-off;
* identity start;
* count of retrievals before the identity;
* identity tag;
* limit;
* rules;
* methodology.

## Current market actionability (owner decision 2)

`display_consensus` flags a displayed market `pre_change` when its oldest contributing
observation was made at or before the fixture's last recorded change. An observation at the
same instant counts as before it. The flagged market:

* keeps its freshness status and stays visible;
* is not `actionable` (fresh and not `pre_change`).

Prices re-observed by a retrieval after the change are actionable again. A consensus with
any pre-change source is not actionable, so one newer retrieval does not clear older
sources.

| Consumer | Option 1B behaviour |
|---|---|
| Screener edge, EV, value ranking | `market_value(fresh_only)` requires `actionable`; value cell "Fixture changed · Not ranked" (disclosure in its tooltip) |
| Minimum Market Probability filter | requires `actionable` |
| Match Lab model vs market, Your value check | still shown, as for stale prices, with "observed before the fixture details last changed; indicative only" |
| Bookmaker card | unchanged prices and freshness; gold disclosure line |
| `challenge_consensus` / round sheet (new editions) | pre-change markets are not eligible (exclusion `observed_before_fixture_change`) until a retrieval after the change |
| Frozen editions, confirmed submissions, results | untouched (no code path writes them) |
| CP4B fresh-only gate (`DisplayedMarket.challenge_eligible`, `research/european_validation.py`) | unchanged |

Temporal freshness is not redefined.

## Presentation

* **Starting point.** The gold note "Fixture details have changed since these prices were
  observed. The market may not reflect the latest circumstances." When the change is
  established, it reads instead "The kick-off time has changed…", "The venue has changed…"
  or "The kick-off time and venue have changed…".
* **"Prices behind this estimate".** Shows when Diski 9 recorded the change, with the caveat
  that this is not necessarily when it happened or when bookmakers knew.
* No new status system and no new colours.

## Performance and storage (CP4B real copy)

* **Display consensus.** 143 fixtures took 380 ms, against 337 ms without the version check:
  about 0.3 ms per fixture. The version check is one indexed query of about 0.2 ms.
* **`fixture_history.load`.** About 0.24 ms.
* **Resolver.** Uncached: median 3.4 ms, p95 34 ms. Cached: median 3.4 ms, p95 6.4 ms.
  These are comparable with CP4R.
* **Storage.** About 1.96 MB for 8,888 versions including the index, roughly 220 bytes per
  row. Steady-state growth is one row per fixture insert or content change.

## Limitations

* **Pre-migration history.** Fixtures that changed before the migration have unverifiable
  matchup identity before their last change. This is conservative.
* **When a change is recorded.** A change is recorded when Diski 9 ingests it. Prices
  observed after the real change but before ingestion count as the earlier version.
  Observations between the real change and its recording cannot be distinguished.
* **Actionability.** Actionability is conservative after any content change, including
  cosmetic changes and score or status corrections, until the next retrieval. The owner
  accepted this.
* **State A stamps.** ~~These do not carry matchup identity.~~ Superseded by P8-IDENT:
  they carry the shared matchup marker when the identity history starts late.

## Phase 9 (CP9.5-D) carry-forward

Recorded in P9-CP95D-OPT1B.

* Lucy's historical State B input should carry:
  * the verified matchup identity;
  * `identity_since`;
  * the observation window;
  * `fixture_changed`, `change_recorded_at` and `changed_fields`;
  * the separation of freshness from actionability.
* Recorded change times are when Diski 9 learned of a change. They are never proof of when
  the market became aware of it.
* No raw prices, bookmakers, EV or edge enter original research.
