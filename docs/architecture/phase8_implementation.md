

### 15.88 CP6.2 formally accepted (owner, 1 Dec 2026)

Following independent GitHub review of `e549a993e7bd12262e94298a75d612b6c969ca44` and the updated screenshots, the owner accepted CP6.2. The celebration card's visual design is final: the single-milestone presentation (highest newly reached, authoritative championship recency on ties), consistent announcements, acknowledgement of every pending milestone through the unchanged signed token, the desktop and mobile layouts, and every previously approved presentation, placement and acknowledgement decision, with the reported 87 focused tests. No further visual or functional enhancement is requested.

### 15.89 CP6.3 final verification (1 Dec 2026; awaiting independent review and owner acceptance)

**Open Portfolio Build in a real browser (the CP6.2 limitation, resolved).** `test_celebration_never_interrupts_an_open_portfolio_build` extends the existing browser journey (same disposable database, accounts and sessions): after the first journey, an open development round is published through the real services, so Home becomes Portfolio Build. Two further synthetic accounts with genuinely pending celebrations:
- **`pbuild`:** Home in Portfolio Build shows no card; nine selections are made, Review & Submit opens, the entry is confirmed ("You're in! Your entry has been confirmed.") and the modal closed, with no card at any step; on the Leaderboard the pending card appears (so suppression acknowledged nothing); Dismiss; after reload, no card.
- **`pbuild2`:** a card shown on the Leaderboard is hidden on entering Portfolio Build, shown again on My Challenge, and still pending after a reload (hiding never acknowledges).

**Integrated CP6 coverage (CP6.0–CP6.2, no duplicate tests added).**

| Requirement | Evidence |
|---|---|
| Four types (points, badges, level, milestones) | `test_celebrations.py`, `test_backend_cp6_celebrations.py`, `test_cp6_celebration_ui.py`, browser journey |
| Consolidated card | UI tests; browser (all four types, three widths) |
| Signed token authenticity, participant and stream binding | unit and PostgreSQL (edited, foreign, cross-stream, unsigned tokens refused; §15.84) |
| Participant and stream isolation | PostgreSQL (streams, privacy); browser (account change) |
| Per-round badge acknowledgement (4C) | unit and PostgreSQL |
| Monotonic and concurrent acknowledgement | unit (merge); PostgreSQL (two devices, simultaneous first evaluation and acknowledgement) |
| Corrections, retractions, under review (including aggregates) | PostgreSQL (before and after acknowledgement, reopened round, unchanged republication) |
| Existing-account baseline, new-account behaviour | PostgreSQL; migration test |
| Badge eligibility independent of points and assignment | unit and PostgreSQL (§15.84) |
| Single milestone | UI tests; browser (one row, all acknowledged, no later card; §15.87) |
| Dismiss, close, Escape, View in My Challenge | browser (Dismiss, Escape, View); UI (close shares the acknowledgement callback) |
| Refresh before and after acknowledgement; other device | browser |
| Failed acknowledgement | integration (UI test, honest note, no false success) |
| Guests; account change | browser |
| Responsive placement, reduced motion, no overflow, navigation usable | browser at 390 / 768 / 1280 |
| Portfolio Build, review and confirmation suppression | browser (this section) |
| Migration, privileges, backup and restore | `test_backend_migrations.py`, `test_backend_upgrade_paths.py`, `test_backend_supabase_db.py`; privilege matrix and dump/restore (§15.84) |

**Limitations (all accepted MVP limitations; no unresolved defect).**
- Existing accounts: results published between release and an account's next visit are absorbed silently (CP6.0 decision 5).
- Hard account deletion awaits the D-36 workflow; the table cascades with the account.
- Rotating the application secret invalidates open cards' tokens; they reappear with a fresh token.
- Tokens do not expire; a replay acknowledges only what it presented.
- The PostgreSQL zero-point badge case is covered by the unit test (synthetic offers make every badge a recovery).
- The failed-acknowledgement path is verified at integration level, not in the browser.
- During an open challenge Home is Portfolio Build, so the card appears on the fallback pages (accepted decision 2).

**Pre-CI verification.** The full non-backend suite plus the CP6, migrations, upgrade paths, R2 migration, Supabase privileges, achievements and CP5 milestones suites: **1,985 passed**; both CP6 browser tests passed (journey and open Portfolio Build). Repository-wide `ruff check .` and `ruff format --check .` pass.

**Expected full-suite count.** CI 193 collected 2,966. CP6 adds 36 (`test_celebrations.py`) + 19 (`test_backend_cp6_celebrations.py`) + 31 (`test_cp6_celebration_ui.py`) + 2 (`test_backend_cp6_celebration_browser.py`) = 88; the CP6.1 migration-head and privilege changes edit existing tests. **Expected: 3,054**, matching local collection.
