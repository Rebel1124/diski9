# CP9.7 current-assessment live rehearsal: post-session check (owner Mac; read-only). Run after Ctrl-C and reconcile:
# bash docs/architecture/phase9_cp97/ca_checks/carv.sh
bash <<'CARV'
set -Eeuo pipefail
trap 'echo "CARV-FAILED at line $LINENO (nothing was changed)"' ERR
FIX=1557519; ROUND="dev-w51-synthetic-odds"; CT=diski9-postgres-1; AUTHORISED=7; REASSESS=2
SEALED=2c17383b1d0c0a1bf9ad5dfc5d699800415e0812e0d6793ed02cf42574c67249
S3B="2026-12-14 10:37:12+00"; BEFORE_S3B=1.023722; PROGRAMME_MAX=5.5675; AUTHORISED_CODE=fd706e9
fail() { echo "CARV-FAILED: $*"; exit 1; }
cd "$HOME/Desktop/diski9-p9" 2>/dev/null || fail "worktree ~/Desktop/diski9-p9 not found"
[ "$(docker inspect -f '{{.State.Running}}' "$CT" 2>/dev/null || true)" = "true" ] || fail "container $CT is not running"
Q() { docker exec -e PGOPTIONS="-c default_transaction_read_only=on" "$CT" \
      psql -U diski9 -d diski9_phase9 -X -v ON_ERROR_STOP=1 -P pager=off "$@"; }
V() { Q -At -c "$1"; }
[ "$(V 'SHOW transaction_read_only')" = "on" ] || fail "session is not read-only"
OWNER=$(V "SELECT string_agg(DISTINCT r.user_id::text, ',') FROM app.user_roles r
           JOIN app.entitlement_grants g ON g.user_id = r.user_id
          WHERE r.role = 'owner' AND g.feature_key = 'lucy.research' AND g.revoked_at IS NULL")
case "$OWNER" in ""|*,*) fail "expected exactly one owner account";; esac
M=$(ls -1 "$HOME/Diski9-Phase9-eval/lucy-live"/session-*.json 2>/dev/null | sort | tail -1 || true)
[ -n "$M" ] || fail "no session record found"
T1=$(uv run --no-sync python -c 'import json,sys; print(json.load(open(sys.argv[1]))["started_at"])' "$M")
[ "$(V "SELECT '$T1'::timestamptz > '2026-12-15 07:00:00+00'")" = "t" ] || fail "latest session record is not the rehearsal"
W="user_id = '$OWNER'"
echo "OK  read-only; one owner; rehearsal started $T1 ($(basename "$M"))"

echo "=== 1. nothing left running; switches never persisted ==="
P=$( { pgrep -f 'diski9[.]lucy[.](live_session|worker)|bin/diski9 serve' || true; } | wc -l | tr -d ' ')
echo "$( [ "$P" = "0" ] && echo PASS || echo CHECK )  running launcher, web or worker processes: $P (expect 0)"
for f in "$HOME/Desktop/diski9/.env" "$HOME/Desktop/diski9-p9/.env" "$HOME/.config/diski9/phase9-appdb.env"; do
  if [ -f "$f" ]; then
    n=$(grep -cE '^[[:space:]]*(export[[:space:]]+)?(DISKI9_LUCY_YOUR_VIEW_APPLY|DISKI9_SHOW_DEVELOPMENT_ROUNDS)[[:space:]]*=' "$f" || true)
    echo "$( [ "$n" = "0" ] && echo PASS || echo CHECK )  $f: $n switch lines (expect 0)"
  fi
done

echo "=== 2. messages, reassessments and spend (allowance: $AUTHORISED messages, $REASSESS reassessments) ==="
uv run --no-sync python -m diski9.lucy.live_session account --session "$M" --authorised "$AUTHORISED" \
  || echo "CHECK conversation accounting needs a look (above)"
Q -c "SELECT j.seq, j.kind, j.actor, j.created_at
        FROM match_research.judgement_rounds j JOIN match_research.judgement_threads t ON t.id = j.thread_id
        JOIN match_research.runs r ON r.id = t.run_id
       WHERE t.$W AND r.fixture_id = $FIX AND j.created_at >= '$T1' ORDER BY j.seq;"
V "SELECT CASE WHEN count(*) <= $REASSESS THEN 'PASS  ' || count(*) || ' reassessments (at most $REASSESS)'
               ELSE 'CHECK ' || count(*) || ' reassessments (more than $REASSESS)' END
     FROM match_research.judgement_rounds j JOIN match_research.judgement_threads t ON t.id = j.thread_id
    WHERE t.$W AND j.kind = 'assessment' AND j.created_at >= '$T1';"
V "SELECT 'INFO  acceptances recorded: ' || count(*) FILTER (WHERE j.kind = 'agreement')
          || '; withdrawn: ' || count(*) FILTER (WHERE j.kind = 'agreement_withdrawn')
     FROM match_research.judgement_rounds j JOIN match_research.judgement_threads t ON t.id = j.thread_id
    WHERE t.$W AND j.created_at >= '$T1';"
V "SELECT CASE WHEN count(*) = 0 THEN 'PASS  no unsettled lookup reservations'
               ELSE 'CHECK ' || count(*) || ' unsettled lookup reservations' END
     FROM match_research.usage_ledger r WHERE r.$W AND r.operation = 'lookup'
      AND r.units->>'kind' = 'reservation'
      AND NOT EXISTS (SELECT 1 FROM match_research.usage_ledger s WHERE s.$W
                       AND s.units->>'kind' = 'settlement' AND s.units->>'lookup_id' = r.units->>'lookup_id');"
Q -c "SELECT round(coalesce(sum(cap_relevant_usd), 0)::numeric, 6) AS session_usd,
             (SELECT round(sum(cap_relevant_usd)::numeric, 6) FROM match_research.usage_ledger
               WHERE $W AND at >= date_trunc('month', now())) AS month_to_date_usd
        FROM match_research.usage_ledger WHERE $W AND at >= '$T1';"

V "SELECT CASE WHEN coalesce(sum(cap_relevant_usd), 0) <= 3 THEN 'PASS  session spend within the US\$3 cap'
               ELSE 'CHECK session spend above the US\$3 cap' END FROM match_research.usage_ledger WHERE $W AND at >= '$T1';"
V "SELECT 'INFO  programme US\$' || round($BEFORE_S3B + coalesce(sum(cap_relevant_usd), 0), 6) || ' of US\$$PROGRAMME_MAX'
     FROM match_research.usage_ledger WHERE $W AND at >= '$S3B';"
L=$(V "SELECT count(*) FROM match_research.usage_ledger WHERE $W AND operation = 'lookup'
         AND units->>'kind' = 'reservation' AND at >= date_trunc('day', now() AT TIME ZONE 'UTC') AT TIME ZONE 'UTC';")
echo "INFO  daily allowance: $L of 40 lookups used today (UTC)"
V "SELECT CASE WHEN count(*) FILTER (WHERE units->>'activity' = 'fact_check') <= 1 THEN 'PASS  fact checks: ' || count(*) FILTER (WHERE units->>'activity' = 'fact_check') || ' (at most 1)'
               ELSE 'CHECK more than one fact check' END
     FROM match_research.usage_ledger WHERE $W AND at >= '$T1' AND operation = 'lookup' AND units->>'kind' = 'reservation';"

echo "=== 3. Lucy's assessment moved only by acceptance; research and revisions unchanged ==="
V "SELECT CASE WHEN count(*) = 1 AND bool_and(record_hash = '$SEALED')
          THEN 'PASS  sealed research unchanged' ELSE 'CHECK sealed research' END
     FROM match_research.runs WHERE $W AND fixture_id = $FIX;"
V "SELECT CASE WHEN count(*) = 0 THEN 'PASS  no research run and no revision created in this session'
               ELSE 'CHECK ' || count(*) || ' research runs or revisions created' END
     FROM (SELECT requested_at FROM match_research.runs WHERE $W AND requested_at >= '$T1'
           UNION ALL SELECT v.created_at FROM match_research.revisions v JOIN match_research.runs r ON r.id = v.run_id
            WHERE r.$W AND v.created_at >= '$T1') z;"

echo "=== 4. Your View: changed only by the owner's own Apply ==="
Q -c "SELECT fixture_id, context_kind, version, updated_at, state
        FROM app.your_view_adjustments WHERE $W AND fixture_id = $FIX ORDER BY context_kind;"
V "SELECT 'INFO  Your View rows updated in this session: ' || coalesce(string_agg(fixture_id || ' v' || version, ', '), 'none')
          || ' (expect ' || $FIX || ' v3 after the owner-sourced Apply, nothing else)'
     FROM app.your_view_adjustments WHERE $W AND updated_at >= '$T1';"
V "SELECT CASE WHEN count(*) = 0 THEN 'PASS  no application row (owner-sourced values record none; Lucy-sourced would)'
               ELSE 'INFO  ' || count(*) || ' application rows: ' || string_agg(source_kind || ' ' || version_before || '->' || version_after, ', ') END
     FROM match_research.your_view_applications WHERE $W AND created_at >= '$T1';"
Q -c "SELECT status, count(*) FROM match_research.your_view_proposals
       WHERE $W AND updated_at >= '$T1' GROUP BY status ORDER BY status;"

echo "=== 5. portfolio untouched (Lucy is read-only) ==="
V "SELECT CASE WHEN count(*) = 0 THEN 'PASS  no submission or draft change in this session'
               ELSE 'CHECK portfolio changed in this session' END
     FROM (SELECT submitted_at AS t FROM app.submissions WHERE $W AND submitted_at >= '$T1'
           UNION ALL SELECT updated_at FROM app.portfolio_drafts WHERE $W AND updated_at >= '$T1') z;"
echo "=== CARV-DONE (read-only; nothing was changed) ==="
CARV
