# CP9.7 current-assessment FINAL live rehearsal (R2): pre-session check (owner Mac; read-only; nothing is changed).
# Run: bash docs/architecture/phase9_cp97/ca_checks/carp.sh
bash <<'CARP'
set -Eeuo pipefail
trap 'echo "CARP-FAILED at line $LINENO (nothing was changed)"' ERR
FIX=1557519; ROUND="dev-w51-synthetic-odds"; CT=diski9-postgres-1; NEED=7; ENVELOPE=1.09
BEFORE_S6R=74a80a4
SEALED=2c17383b1d0c0a1bf9ad5dfc5d699800415e0812e0d6793ed02cf42574c67249
S3B="2026-12-14 10:37:12+00"; BEFORE_S3B=1.023722; PROGRAMME_MAX=5.5675; AUTHORISED_CODE=eb82ac9
KEYS="1600405|1X2|HOME,1600404|1X2|HOME,1600407|OU25|UNDER_2_5,1600408|OU25|UNDER_2_5,1557518|BTTS|BTTS_YES,1557522|BTTS|BTTS_YES,1557524|BTTS|BTTS_YES,1600402|1X2|DRAW,1600403|1X2|DRAW"
fail() { echo "CARP-FAILED: $*"; exit 1; }
ok() { echo "$( [ "$1" = "1" ] && echo PASS || echo CHECK )  $2"; }
cd "$HOME/Desktop/diski9-p9" 2>/dev/null || fail "worktree ~/Desktop/diski9-p9 not found"

echo "=== 1. repository ==="
git fetch -q origin feature/phase-9-lucy || fail "could not fetch feature/phase-9-lucy"
ok "$( [ "$(git rev-parse HEAD)" = "$(git rev-parse FETCH_HEAD)" ] && echo 1 || echo 0)" "HEAD $(git rev-parse --short HEAD) is the pushed feature/phase-9-lucy (run: git pull --ff-only)"
ok "$(git diff --quiet "$AUTHORISED_CODE" HEAD -- src pyproject.toml uv.lock migrations_app migrations && echo 1 || echo 0)" "application code, dependencies and migrations identical to the authorised $AUTHORISED_CODE"
ok "$( [ -z "$(git status --porcelain --untracked-files=no)" ] && echo 1 || echo 0)" "working tree clean"
CH=$(git diff --name-only "$BEFORE_S6R" HEAD -- pyproject.toml uv.lock migrations_app migrations | wc -l | tr -d ' ')
ok "$( [ "$CH" = "0" ] && echo 1 || echo 0)" "no dependency or migration change since $BEFORE_S6R ($CH files)"
ok "$(grep -q 'HISTORY_NOTE' src/diski9/app/lucy_research_ui.py && grep -q 'def standing' src/diski9/app/lucy_reference.py && grep -q 'ACCEPTED_ACK' src/diski9/app/lucy_your_view_ui.py && echo 1 || echo 0)" "current-assessment refinements present"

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

echo "=== 4. starting state for Newcastle (fixture $FIX) ==="
V "SELECT CASE WHEN count(*) = 1 AND bool_and(record_hash = '$SEALED')
          THEN 'PASS  sealed research unchanged (2c17383b...c67249)' ELSE 'CHECK sealed research' END
     FROM match_research.runs WHERE $W AND fixture_id = $FIX;"
V "SELECT CASE WHEN count(*) FILTER (WHERE v.decision = 'approved') = 1 AND count(*) FILTER (WHERE v.decision IS NULL) = 0
          THEN 'PASS  one approved revision (Lucy''s anchor: Newcastle squad away +0.05), none pending'
          ELSE 'CHECK revisions' END
     FROM match_research.revisions v JOIN match_research.runs r ON r.id = v.run_id WHERE r.$W AND r.fixture_id = $FIX;"
V "WITH s AS (SELECT state, version FROM app.your_view_adjustments
               WHERE $W AND fixture_id = $FIX AND context_kind = 'live'),
        v AS (SELECT c.key AS cat, x.key AS side, x.value::numeric AS val
                FROM s, jsonb_each(s.state->'cats') c, jsonb_each_text(c.value) x)
   SELECT 'INFO  Your View version ' || coalesce((SELECT version FROM s)::text, 'none') || '; non-zero: '
          || coalesce((SELECT string_agg(cat || ' ' || side || ' ' || val, ', ') FROM v WHERE val <> 0), 'none')
          || ' (expect version 3: squad away 0.05, fitness home 0.05)';"
V "SELECT 'INFO  judgement rounds this research week: ' || coalesce(string_agg(kind || ' ' || n, ', '), 'none')
     FROM (SELECT j.kind, count(*) n FROM match_research.judgement_rounds j
             JOIN match_research.judgement_threads t ON t.id = j.thread_id
             JOIN match_research.runs r ON r.id = t.run_id
            WHERE t.$W AND r.fixture_id = $FIX GROUP BY j.kind ORDER BY j.kind) z;"
GOT=$(V "SELECT string_agg(ss.fixture_id || '|' || ss.market || '|' || ss.outcome, ',' ORDER BY ss.position)
           || ' ' || string_agg(ss.bucket, '' ORDER BY ss.position) || ' v' || max(s.version) || ' ' || max(e.state)
           FROM app.rounds r JOIN app.entries e ON e.round_id = r.id AND e.$W
           JOIN app.submissions s ON s.id = e.current_submission_id
           JOIN app.submission_selections ss ON ss.submission_id = s.id WHERE r.code = '$ROUND';")
ok "$( [ "$GOT" = "$KEYS AAAABBBCC v1 confirmed" ] && echo 1 || echo 0)" "confirmed portfolio unchanged (9 selections, submission version 1)"
V "SELECT 'INFO  saved conversation turns for $FIX this research week: ' || count(*)
     FROM match_research.conversation_turns
    WHERE $W AND fixture_id = $FIX AND week_start = match_research.current_research_week_start();"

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
V "SELECT CASE WHEN $MTD + $ENVELOPE <= 16 THEN 'PASS  month to date US\$' || $MTD || ' (expect about 12.626522); at the US\$$ENVELOPE worst case '
                    || ($MTD + $ENVELOPE) || ', below the US\$16 review point and the US\$20 ceiling'
               ELSE 'CHECK month to date US\$' || $MTD || ' leaves too little headroom' END;"
PROG=$(V "SELECT round($BEFORE_S3B + coalesce(sum(cap_relevant_usd), 0), 6) FROM match_research.usage_ledger WHERE $W AND at >= '$S3B';")
V "SELECT CASE WHEN $PROG + $ENVELOPE <= $PROGRAMME_MAX THEN 'PASS  programme US\$' || $PROG || ' of US\$$PROGRAMME_MAX (expect about 2.742502); at the US\$$ENVELOPE worst case ' || ($PROG + $ENVELOPE)
               ELSE 'CHECK programme US\$' || $PROG || ' leaves too little room for US\$$ENVELOPE' END;"
L=$(V "SELECT count(*) FROM match_research.usage_ledger WHERE $W AND operation = 'lookup'
         AND units->>'kind' = 'reservation' AND at >= date_trunc('day', now() AT TIME ZONE 'UTC') AT TIME ZONE 'UTC';")
ok "$( [ $((40 - L)) -ge "$NEED" ] && echo 1 || echo 0)" "daily allowance: $L of 40 lookups used today (UTC); the rehearsal needs up to $NEED (4 messages, 2 reassessments, 1 fact check)"
echo "=== CARP-DONE (read-only; nothing was changed). Next: live_session preflight (no --your-view-apply: Your View stays read-only) ==="
CARP
