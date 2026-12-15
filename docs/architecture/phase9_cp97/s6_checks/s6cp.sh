# S6 continuation pre-session check (owner Mac; read-only; nothing is changed).
# Run: bash docs/architecture/phase9_cp97/s6_checks/s6cp.sh
bash <<'S6CP'
set -Eeuo pipefail
trap 'echo "S6CP-FAILED at line $LINENO (nothing was changed)"' ERR
FIX=1557519; ROUND="dev-w51-synthetic-odds"; CT=diski9-postgres-1; NEED=7
ACCEPTED=afa96f5; BEFORE_S6R=74a80a4
SEALED=2c17383b1d0c0a1bf9ad5dfc5d699800415e0812e0d6793ed02cf42574c67249
S6_START="2026-12-15 00:37:17+00"; S6_MARKER="session-20261215T003717Z.json"
KEYS="1600405|1X2|HOME,1600404|1X2|HOME,1600407|OU25|UNDER_2_5,1600408|OU25|UNDER_2_5,1557518|BTTS|BTTS_YES,1557522|BTTS|BTTS_YES,1557524|BTTS|BTTS_YES,1600402|1X2|DRAW,1600403|1X2|DRAW"
fail() { echo "S6CP-FAILED: $*"; exit 1; }
ok() { echo "$( [ "$1" = "1" ] && echo PASS || echo CHECK )  $2"; }
cd "$HOME/Desktop/diski9-p9" 2>/dev/null || fail "worktree ~/Desktop/diski9-p9 not found"

echo "=== 1. repository ==="
echo "INFO  HEAD $(git rev-parse --short HEAD) on $(git rev-parse --abbrev-ref HEAD); working tree $( [ -z "$(git status --porcelain --untracked-files=no)" ] && echo clean || echo CHANGED )"
ok "$(git diff --quiet "$ACCEPTED" HEAD -- src && echo 1 || echo 0)" "application code identical to $ACCEPTED (accepted S6-R b7fe078 + the accounting session bound)"
CH=$(git diff --name-only "$BEFORE_S6R" HEAD -- pyproject.toml uv.lock migrations_app migrations | wc -l | tr -d ' ')
ok "$( [ "$CH" = "0" ] && echo 1 || echo 0)" "no dependency or migration change since $BEFORE_S6R ($CH files)"
ok "$(grep -q 'def since(self, mark' src/diski9/lucy/sessions.py && grep -q 'session.thread(fixture_id).marks' src/diski9/lucy/challenges.py && echo 1 || echo 0)" "S6-R persistence fix and window-independent retry guard present"

echo "=== 2. processes and ports ==="
P=$( { pgrep -f 'diski9[.]lucy[.](live_session|worker)|bin/diski9 serve' || true; } | wc -l | tr -d ' ')
ok "$( [ "$P" = "0" ] && echo 1 || echo 0)" "running launcher, web or worker processes: $P (expect 0)"
for port in 8050 8081; do
  U=$( { lsof -nP -iTCP:$port -sTCP:LISTEN 2>/dev/null || true; } | tail -n +2 | wc -l | tr -d ' ')
  ok "$( [ "$U" = "0" ] && echo 1 || echo 0)" "port $port free ($U listeners)"
done

echo "=== 3. database and session-only switches ==="
[ "$(docker inspect -f '{{.State.Running}}' "$CT" 2>/dev/null || true)" = "true" ] || fail "container $CT is not running"
Q() { docker exec -e PGOPTIONS="-c default_transaction_read_only=on" "$CT" \
      psql -U diski9 -d diski9_phase9 -X -v ON_ERROR_STOP=1 -P pager=off "$@"; }
V() { Q -At -c "$1"; }
[ "$(V 'SELECT current_database()')" = "diski9_phase9" ] || fail "not the evaluation database"
[ "$(V 'SHOW transaction_read_only')" = "on" ] || fail "session is not read-only"
ok 1 "read-only connection to diski9_phase9"
for f in "$HOME/Desktop/diski9/.env" "$HOME/Desktop/diski9-p9/.env" "$HOME/.config/diski9/phase9-appdb.env"; do
  if [ -f "$f" ]; then
    n=$(grep -cE '^[[:space:]]*(export[[:space:]]+)?(DISKI9_LUCY_YOUR_VIEW_APPLY|DISKI9_SHOW_DEVELOPMENT_ROUNDS)[[:space:]]*=' "$f" || true)
    ok "$( [ "$n" = "0" ] && echo 1 || echo 0)" "$f: $n persisted switch lines (expect 0; switches are session-only)"
  fi
done
OWNER=$(V "SELECT string_agg(DISTINCT r.user_id::text, ',') FROM app.user_roles r
           JOIN app.entitlement_grants g ON g.user_id = r.user_id
          WHERE r.role = 'owner' AND g.feature_key = 'lucy.research' AND g.revoked_at IS NULL")
case "$OWNER" in ""|*,*) fail "expected exactly one owner account";; esac
W="user_id = '$OWNER'"

echo "=== 4. carried state ==="
V "SELECT CASE WHEN count(*) = 1 AND bool_and(record_hash = '$SEALED')
          THEN 'PASS  sealed research unchanged (2c17383b...c67249)' ELSE 'CHECK sealed research' END
     FROM match_research.runs WHERE $W AND fixture_id = $FIX;"
V "WITH s AS (SELECT state, version FROM app.your_view_adjustments
               WHERE $W AND fixture_id = $FIX AND context_kind = 'live'),
        v AS (SELECT c.key AS cat, x.key AS side, x.value::numeric AS val
                FROM s, jsonb_each(s.state->'cats') c, jsonb_each_text(c.value) x)
   SELECT CASE WHEN (SELECT version FROM s) = 1
                AND (SELECT val FROM v WHERE cat = 'squad' AND side = 'away') = 0.10
                AND (SELECT count(*) FROM v WHERE NOT (cat = 'squad' AND side = 'away') AND val <> 0) = 0
          THEN 'PASS  Your View version 1: squad away +0.10, every other category 0'
          ELSE 'CHECK Your View' END;"
V "SELECT CASE WHEN count(*) = 1 AND bool_and(j.kind = 'argument') AND bool_and(j.content->>'id' = 'A1')
          THEN 'PASS  one round: the S2 argument A1, still unanswered' ELSE 'CHECK judgement rounds' END
     FROM match_research.judgement_rounds j JOIN match_research.judgement_threads t ON t.id = j.thread_id
     JOIN match_research.runs r ON r.id = t.run_id WHERE t.$W AND r.fixture_id = $FIX;"
GOT=$(V "SELECT string_agg(ss.fixture_id || '|' || ss.market || '|' || ss.outcome, ',' ORDER BY ss.position)
           || ' ' || string_agg(ss.bucket, '' ORDER BY ss.position) || ' v' || max(s.version) || ' ' || max(e.state)
           FROM app.rounds r JOIN app.entries e ON e.round_id = r.id AND e.$W
           JOIN app.submissions s ON s.id = e.current_submission_id
           JOIN app.submission_selections ss ON ss.submission_id = s.id WHERE r.code = '$ROUND';")
ok "$( [ "$GOT" = "$KEYS AAAABBBCC v1 confirmed" ] && echo 1 || echo 0)" "confirmed portfolio unchanged (9 selections AAAABBBCC, submission version 1)"
V "SELECT CASE WHEN count(*) = 0 THEN 'PASS  no Your View application recorded since S6 started'
               ELSE 'CHECK ' || count(*) || ' Your View applications since S6' END
     FROM match_research.your_view_applications WHERE $W AND created_at >= '$S6_START';"

echo "=== 5. ledger, allowance and headroom ==="
V "SELECT CASE WHEN count(*) = 0 THEN 'PASS  no unsettled lookup reservations'
               ELSE 'CHECK ' || count(*) || ' unsettled lookup reservations' END
     FROM match_research.usage_ledger r WHERE r.$W AND r.operation = 'lookup'
      AND r.units->>'kind' = 'reservation'
      AND NOT EXISTS (SELECT 1 FROM match_research.usage_ledger s WHERE s.$W
                       AND s.units->>'kind' = 'settlement' AND s.units->>'lookup_id' = r.units->>'lookup_id');"
V "SELECT CASE WHEN count(*) = 0 THEN 'PASS  no research running' ELSE 'CHECK research running' END
     FROM match_research.runs WHERE $W AND status IN ('queued', 'running');"
MTD=$(V "SELECT round(coalesce(sum(cap_relevant_usd), 0)::numeric, 6) FROM match_research.usage_ledger
          WHERE $W AND at >= date_trunc('month', now());")
V "SELECT CASE WHEN $MTD + 1.12 <= 16 THEN 'PASS  month to date US\$' || $MTD || ' (expect about 12.088684); at the US\$1.12 worst case '
                    || ($MTD + 1.12) || ', below the US\$16 review point and the US\$20 ceiling'
               ELSE 'CHECK month to date US\$' || $MTD || ' leaves too little headroom' END;"
L=$(V "SELECT count(*) FROM match_research.usage_ledger WHERE $W AND operation = 'lookup'
         AND units->>'kind' = 'reservation' AND at >= date_trunc('day', now() AT TIME ZONE 'UTC') AT TIME ZONE 'UTC';")
ok "$( [ $((40 - L)) -ge "$NEED" ] && echo 1 || echo 0)" "daily allowance: $L of 40 lookups used today (UTC); the continuation needs up to $NEED (5 messages + 2 reassessments)"

echo "=== 6. conversation history at the 80-turn boundary ==="
V "SELECT CASE WHEN count(*) = 80 THEN 'PASS  80 saved turns for $FIX this research week (the S6 boundary, intact)'
               ELSE 'CHECK ' || count(*) || ' saved turns for $FIX this week (expected 80)' END
     FROM match_research.conversation_turns
    WHERE $W AND fixture_id = $FIX AND week_start = match_research.current_research_week_start();"
V "SELECT CASE WHEN count(*) = 4 THEN 'PASS  the 4 rows S6 saved (messages 1-2 and replies) are intact'
               ELSE 'CHECK ' || count(*) || ' rows saved since S6 started (expected 4)' END
     FROM match_research.conversation_turns WHERE $W AND created_at >= '$S6_START';"
V "SELECT 'INFO  recorded-attempt notices kept for the retry guard: ' || count(*)
     FROM match_research.conversation_turns
    WHERE $W AND fixture_id = $FIX AND role = 'notice' AND week_start = match_research.current_research_week_start()
      AND EXISTS (SELECT 1 FROM jsonb_array_elements_text(checked) c WHERE c LIKE 'diagnostic:argument:%');"

echo "=== 7. S6 historical accounting (kept as lost; never reclassified) ==="
M6="$HOME/Diski9-Phase9-eval/lucy-live/$S6_MARKER"
[ -f "$M6" ] || fail "S6 session record $M6 not found"
uv run --no-sync python -m diski9.lucy.live_session account --session "$M6" --authorised 7 \
  || echo "INFO  (expected for S6: the 3 historical lost exchanges are reported above, unchanged)"
echo "=== S6CP-DONE (read-only; nothing was changed) ==="
S6CP
