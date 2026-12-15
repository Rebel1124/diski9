# S6 pre-session check (owner Mac, read-only transaction; nothing is changed). Run: bash docs/architecture/phase9_cp97/s6_checks/s6p.sh
bash <<'S6P'
set -Eeuo pipefail
trap 'echo "S6P-FAILED at line $LINENO (nothing was changed)"' ERR
FIX=1557519; ROUND="dev-w51-synthetic-odds"; CT=diski9-postgres-1
S3B="2026-12-14 10:37:12+00"; NEED=${S6_NEED:-9}; SEALED=2c17383b1d0c0a1bf9ad5dfc5d699800415e0812e0d6793ed02cf42574c67249
fail() { echo "S6P-FAILED: $*"; exit 1; }
cd "$HOME/Desktop/diski9-p9" 2>/dev/null || fail "worktree ~/Desktop/diski9-p9 not found"
[ "$(docker inspect -f '{{.State.Running}}' "$CT" 2>/dev/null || true)" = "true" ] || fail "container $CT is not running"
# every query runs in a read-only transaction; ON_ERROR_STOP makes any SQL error fatal
Q() { docker exec -e PGOPTIONS="-c default_transaction_read_only=on" "$CT" \
      psql -U diski9 -d diski9_phase9 -X -v ON_ERROR_STOP=1 -P pager=off "$@"; }
V() { Q -At -c "$1"; }
[ "$(V 'SELECT current_database()')" = "diski9_phase9" ] || fail "not the evaluation database"
[ "$(V 'SHOW transaction_read_only')" = "on" ] || fail "session is not read-only"
OWNER=$(V "SELECT string_agg(DISTINCT r.user_id::text, ',') FROM app.user_roles r
           JOIN app.entitlement_grants g ON g.user_id = r.user_id
          WHERE r.role = 'owner' AND g.feature_key = 'lucy.research' AND g.revoked_at IS NULL")
case "$OWNER" in ""|*,*) fail "expected exactly one owner account";; esac
W="user_id = '$OWNER'"
echo "OK  read-only connection to diski9_phase9; one owner"

echo "=== 1. state carried from S5 (expect all PASS) ==="
P=$( { pgrep -f 'diski9[.]lucy[.](live_session|worker)|bin/diski9 serve' || true; } | wc -l | tr -d ' ')
echo "$( [ "$P" = "0" ] && echo PASS || echo CHECK )  running launcher, web or worker processes: $P (expect 0)"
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
Q -c "SELECT j.seq, j.kind, j.actor, j.created_at,
             j.content->>'id' AS id, j.content->'target' AS target, j.content->>'suggested_value' AS suggested
        FROM match_research.judgement_rounds j JOIN match_research.judgement_threads t ON t.id = j.thread_id
        JOIN match_research.runs r ON r.id = t.run_id
       WHERE t.$W AND r.fixture_id = $FIX ORDER BY j.seq;"
V "SELECT CASE WHEN count(*) = 1 AND bool_and(kind = 'argument')
          THEN 'PASS  one round: the S2 argument A1, still waiting (the S6 retry answers it)'
          ELSE 'CHECK judgement rounds' END
     FROM match_research.judgement_rounds j JOIN match_research.judgement_threads t ON t.id = j.thread_id
     JOIN match_research.runs r ON r.id = t.run_id WHERE t.$W AND r.fixture_id = $FIX;"

echo "=== 2. ledger (expect no open reservation; month about 11.893325; since S3b 0.985583) ==="
V "SELECT CASE WHEN count(*) = 0 THEN 'PASS  no unsettled lookup reservations'
               ELSE 'CHECK ' || count(*) || ' unsettled lookup reservations' END
     FROM match_research.usage_ledger r WHERE r.$W AND r.operation = 'lookup'
      AND r.units->>'kind' = 'reservation'
      AND NOT EXISTS (SELECT 1 FROM match_research.usage_ledger s WHERE s.$W
                       AND s.units->>'kind' = 'settlement' AND s.units->>'lookup_id' = r.units->>'lookup_id');"
V "SELECT CASE WHEN count(*) = 0 THEN 'PASS  no research running' ELSE 'CHECK research running' END
     FROM match_research.runs WHERE $W AND status IN ('queued', 'running');"
Q -c "SELECT round((SELECT coalesce(sum(cap_relevant_usd), 0) FROM match_research.usage_ledger
                     WHERE $W AND at >= date_trunc('month', now()))::numeric, 6) AS month_to_date_usd,
             round((SELECT coalesce(sum(cap_relevant_usd), 0) FROM match_research.usage_ledger
                     WHERE $W AND at >= '$S3B')::numeric, 6) AS since_s3b_start_usd;"

L=$(V "SELECT count(*) FROM match_research.usage_ledger WHERE $W AND operation = 'lookup'
         AND units->>'kind' = 'reservation' AND at >= date_trunc('day', now() AT TIME ZONE 'UTC') AT TIME ZONE 'UTC';")
echo "$( [ $((40 - L)) -ge "$NEED" ] && echo PASS || echo CHECK )  application daily allowance (dev profile): $L of 40 lookups used today (UTC); S6 needs up to $NEED (7 messages + 2 reassessments)"
echo "INFO  the authorised S6 allowance is 7 owner messages (separate from the daily allowance); count them with s6count.sh"

# The confirmed submission and its own frozen edition (snapshot)
SUB="WITH r AS (SELECT id FROM app.rounds WHERE code = '$ROUND' AND is_development),
     sub AS (SELECT s.id, s.snapshot_id FROM app.entries e JOIN r ON r.id = e.round_id
               JOIN app.submissions s ON s.id = e.current_submission_id AND s.$W WHERE e.$W),
     port AS (SELECT ss.position, ss.fixture_id, ss.market, ss.outcome, ss.bucket
                FROM sub JOIN app.submission_selections ss ON ss.submission_id = sub.id),
     lab AS (SELECT o.fixture_id, o.market, o.outcome, o.bucket, o.eligible, o.market_prob,
                    o.consensus_odds, f.home_team, f.away_team, f.competition_id, f.kickoff_at_publish,
                    f.home_team || ' v ' || f.away_team || ': ' ||
                    CASE o.outcome WHEN 'HOME' THEN f.home_team || ' to win'
                                   WHEN 'AWAY' THEN f.away_team || ' to win'
                                   WHEN 'DRAW' THEN 'draw' WHEN 'BTTS_YES' THEN 'both teams to score: yes'
                                   WHEN 'BTTS_NO' THEN 'both teams to score: no'
                                   WHEN 'OVER_2_5' THEN 'over 2.5 goals'
                                   WHEN 'UNDER_2_5' THEN 'under 2.5 goals' ELSE o.outcome END AS label
               FROM sub JOIN app.snapshot_offers o ON o.snapshot_id = sub.snapshot_id
               JOIN app.snapshot_fixtures f ON f.snapshot_id = o.snapshot_id AND f.fixture_id = o.fixture_id)"
[ "$(V "$SUB SELECT count(*) FROM port")" = "9" ] || fail "expected a confirmed submission of 9 selections"

echo "=== 3. confirmed portfolio (frozen edition), by position ==="
Q -c "$SUB SELECT p.position AS pos, p.bucket, l.label, p.fixture_id || '|' || p.market || '|' || p.outcome AS key
        FROM port p JOIN lab l USING (fixture_id, market, outcome) ORDER BY p.position;"

echo "=== 4. message 1: AmaZulu -> Brighton (both must be in the same bucket, eligible) ==="
Q -c "$SUB SELECT l.label, l.bucket, l.eligible, round(l.market_prob::numeric, 3) AS market_p, l.consensus_odds AS odds,
             (p.position IS NOT NULL) AS in_portfolio
        FROM lab l LEFT JOIN port p USING (fixture_id, market, outcome)
       WHERE l.market = '1X2' AND l.outcome = 'HOME'
         AND (l.home_team ILIKE '%Zulu%' OR (l.home_team ILIKE '%Brighton%' AND l.away_team ILIKE '%Ipswich%'))
       ORDER BY in_portfolio DESC;"
V "$SUB SELECT CASE WHEN count(*) = 2 AND count(DISTINCT l.bucket) = 1 AND bool_and(l.eligible)
                   AND count(p.position) = 1
              THEN 'PASS  AmaZulu (in the portfolio) and Brighton to win share a bucket and are eligible'
              ELSE 'CHECK message 1 eligibility' END
     FROM lab l LEFT JOIN port p USING (fixture_id, market, outcome)
    WHERE l.market = '1X2' AND l.outcome = 'HOME'
      AND (l.home_team ILIKE '%Zulu%' OR (l.home_team ILIKE '%Brighton%' AND l.away_team ILIKE '%Ipswich%'));"

echo "=== 5. message 2: Brentford v Newcastle has no round price (expected) ==="
V "$SUB SELECT CASE WHEN count(*) = 0
              THEN 'PASS  not in the round: Lucy should say there is no round price, then give fair odds and EV at 3.50'
              ELSE 'INFO  the match is in the round: the reference-price comparison applies instead' END
     FROM lab l WHERE l.fixture_id = $FIX;"
echo "=== 6. conversation thread size and the S6-R fix (S6-R) ==="
grep -q "def since(self, mark" src/diski9/lucy/sessions.py \
  && echo "PASS  S6-R persistence fix present (new turns saved by count, not window position)" \
  || echo "CHECK S6-R persistence fix missing: update the worktree before any live session"
V "SELECT CASE WHEN count(*) >= 80
          THEN 'INFO  saved turns for ' || $FIX || ' this research week: ' || count(*)
               || ' (at or past the 80-turn window: needs the S6-R fix; older turns stay saved)'
          ELSE 'INFO  saved turns for ' || $FIX || ' this research week: ' || count(*)
               || ' (window 80)' END
     FROM match_research.conversation_turns
    WHERE $W AND fixture_id = $FIX AND week_start = match_research.current_research_week_start();"
echo "=== S6P-DONE (read-only; nothing was changed) ==="
S6P
