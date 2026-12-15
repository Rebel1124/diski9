# S6 post-session check (owner Mac, read-only transaction; nothing is changed). Run: bash docs/architecture/phase9_cp97/s6_checks/s6v.sh
bash <<'S6V'
set -Eeuo pipefail
trap 'echo "S6V-FAILED at line $LINENO (nothing was changed)"' ERR
FIX=1557519; ROUND="dev-w51-synthetic-odds"; CT=diski9-postgres-1
fail() { echo "S6V-FAILED: $*"; exit 1; }
cd "$HOME/Desktop/diski9-p9" 2>/dev/null || fail "worktree ~/Desktop/diski9-p9 not found"
[ "$(docker inspect -f '{{.State.Running}}' "$CT" 2>/dev/null || true)" = "true" ] || fail "container $CT is not running"
Q() { docker exec -e PGOPTIONS="-c default_transaction_read_only=on" "$CT" \
      psql -U diski9 -d diski9_phase9 -X -v ON_ERROR_STOP=1 -P pager=off "$@"; }
V() { Q -At -c "$1"; }
[ "$(V 'SELECT current_database()')" = "diski9_phase9" ] || fail "not the evaluation database"
[ "$(V 'SHOW transaction_read_only')" = "on" ] || fail "session is not read-only"
OWNER=$(V "SELECT string_agg(DISTINCT r.user_id::text, ',') FROM app.user_roles r
           JOIN app.entitlement_grants g ON g.user_id = r.user_id
          WHERE r.role = 'owner' AND g.feature_key = 'lucy.research' AND g.revoked_at IS NULL")
case "$OWNER" in ""|*,*) fail "expected exactly one owner account";; esac
M=$(ls -1 "$HOME/Diski9-Phase9-eval/lucy-live"/session-*.json 2>/dev/null | sort | tail -1 || true)
[ -n "$M" ] || fail "no session record found"
T1=$(uv run --no-sync python -c 'import json,sys; print(json.load(open(sys.argv[1]))["started_at"])' "$M")
MO=$(uv run --no-sync python -c 'import json,sys; print(json.load(open(sys.argv[1]))["owner"])' "$M")
[ "$MO" = "$OWNER" ] || fail "session record owner differs from the database owner"
[ "$(V "SELECT '$T1'::timestamptz > '2026-12-14 17:50:00+00'")" = "t" ] || fail "latest session record is not after S5"
AUTHORISED=${S6_AUTHORISED:-7}; SEALED=2c17383b1d0c0a1bf9ad5dfc5d699800415e0812e0d6793ed02cf42574c67249
SQLDIR="$HOME/Desktop/diski9-p9/docs/architecture/phase9_cp97/s6_checks"
[ -f "$SQLDIR/a1_answered.sql" ] || fail "missing $SQLDIR/a1_answered.sql (update the worktree first)"
W="user_id = '$OWNER'"
echo "OK  read-only; one owner; session started $T1 ($(basename "$M"))"

echo "=== 1. session switches never persisted; nothing still running ==="
for f in "$HOME/Desktop/diski9/.env" "$HOME/Desktop/diski9-p9/.env" "$HOME/.config/diski9/phase9-appdb.env"; do
  if [ -f "$f" ]; then
    n=$(grep -cE '^[[:space:]]*(export[[:space:]]+)?(DISKI9_LUCY_YOUR_VIEW_APPLY|DISKI9_SHOW_DEVELOPMENT_ROUNDS)[[:space:]]*=' "$f" || true)
    echo "$( [ "$n" = "0" ] && echo PASS || echo CHECK )  $f: $n switch lines (expect 0)"
  fi
done
P=$( { pgrep -f 'diski9[.]lucy[.](live_session|worker)|bin/diski9 serve' || true; } | wc -l | tr -d ' ')
echo "$( [ "$P" = "0" ] && echo PASS || echo CHECK )  running launcher, web or worker processes: $P (expect 0)"

echo "=== 2. Your View applications in this session (expect 1, 1 -> 2: an approved revision or a collaborative judgement) ==="
Q -c "SELECT id, fixture_id, source_kind, run_id, thread_id IS NOT NULL AS has_thread, revision_seq,
             superseded_original_acknowledged AS superseded_ack, exceptional_acknowledged AS exceptional_ack,
             version_before, version_after, outcome, nonce ~ '^[0-9a-f]{32}$' AS nonce_ok,
             preview_hash ~ '^[0-9a-f]{64}$' AS preview_ok, record_hash ~ '^[0-9a-f]{64}$' AS record_ok, created_at
        FROM match_research.your_view_applications WHERE $W AND created_at >= '$T1' ORDER BY id;"
Q -c "SELECT id, jsonb_pretty(slots) AS slots FROM match_research.your_view_applications
       WHERE $W AND created_at >= '$T1' ORDER BY id;"
# S6C correction (owner-approved 15 Dec 2026): a valid application is EITHER an approved
# research revision (revision_seq set, no thread, the revision approved on this sealed run)
# OR a collaborative judgement (thread on this sealed run, no revision). Every integrity
# check applies to both; anything else is a CHECK.
V "SELECT CASE WHEN count(*) = 1 AND bool_and(a.fixture_id = $FIX AND a.version_before = 1
                 AND a.version_after = 2 AND a.outcome = 'applied' AND r.record_hash = '$SEALED'
                 AND r.$W AND r.fixture_id = $FIX
                 AND ((a.source_kind = 'revision' AND a.revision_seq IS NOT NULL AND a.thread_id IS NULL
                       AND v.decision = 'approved' AND v.decided_at <= a.created_at)
                   OR (a.source_kind = 'judgement' AND a.thread_id IS NOT NULL
                       AND t.run_id = a.run_id AND t.$W)))
          THEN 'PASS  one application, 1 -> 2, source ' || min(a.source_kind)
               || CASE WHEN min(a.source_kind) = 'revision'
                       THEN ' (approved revision ' || min(a.revision_seq) || ' of the sealed run; no thread)'
                       ELSE ' (collaborative judgement; thread on the sealed run)' END
          WHEN count(*) = 0 THEN 'NONE  no Your View application in this session (acceptance needs one)'
          ELSE 'CHECK application record (source, revision, thread or sealed run)' END
     FROM match_research.your_view_applications a
     JOIN match_research.runs r ON r.id = a.run_id
     LEFT JOIN match_research.revisions v ON v.run_id = a.run_id AND v.seq = a.revision_seq
     LEFT JOIN match_research.judgement_threads t ON t.id = a.thread_id
    WHERE a.$W AND a.created_at >= '$T1';"
V "SELECT CASE WHEN (SELECT count(*) FROM match_research.your_view_applications WHERE $W AND created_at >= '$T1') = 0
               THEN 'N/A   no application, so no thread to check'
               WHEN count(*) = 0 THEN 'PASS  no application names a thread on another run'
               ELSE 'CHECK thread/run mismatch' END
     FROM match_research.your_view_applications a JOIN match_research.judgement_threads t ON t.id = a.thread_id
    WHERE a.$W AND a.created_at >= '$T1' AND t.run_id <> a.run_id;"
V "SELECT CASE WHEN count(*) = 0 THEN 'PASS  record hashes verify (canonical content unchanged)'
               ELSE 'CHECK ' || count(*) || ' application record hashes do not verify' END
     FROM match_research.your_view_applications a
    WHERE a.$W AND a.created_at >= '$T1'
      AND a.record_hash <> encode(sha256(convert_to(match_research.your_view_application_canonical(a), 'UTF8')), 'hex');"

echo "=== 3. saved Your View for $FIX now (compare with the slots above and the S3b values) ==="
Q -c "SELECT fixture_id, context_kind, version, updated_at, state
        FROM app.your_view_adjustments WHERE $W AND fixture_id = $FIX ORDER BY context_kind;"
V "SELECT CASE WHEN a.version_after = v.version THEN 'PASS  saved version equals the application version_after'
               ELSE 'CHECK saved version ' || v.version || ' vs application ' || a.version_after END
     FROM match_research.your_view_applications a
     JOIN app.your_view_adjustments v ON v.user_id = a.user_id AND v.fixture_id = a.fixture_id
      AND v.context_kind = a.context_kind
    WHERE a.$W AND a.created_at >= '$T1' ORDER BY a.id DESC LIMIT 1;"
Q -c "SELECT fixture_id, context_kind, version, updated_at FROM app.your_view_adjustments
       WHERE $W AND updated_at >= '$T1' ORDER BY updated_at;"
Q -c "SELECT status, count(*) FROM match_research.your_view_proposals
       WHERE $W AND updated_at >= '$T1' GROUP BY status ORDER BY status;"

echo "=== 4. sealed research unchanged; no new research ==="
V "SELECT CASE WHEN count(*) = 1 AND bool_and(record_hash = '2c17383b1d0c0a1bf9ad5dfc5d699800415e0812e0d6793ed02cf42574c67249')
          THEN 'PASS  sealed research record hash unchanged (2c17383b...c67249)' ELSE 'CHECK sealed research' END
     FROM match_research.runs WHERE $W AND fixture_id = $FIX;"
Q -c "SELECT id, status, outcome_kind, record_hash, completed_at, revealed_at
        FROM match_research.runs WHERE $W AND fixture_id = $FIX ORDER BY requested_at;"
V "SELECT CASE WHEN count(*) = 0 THEN 'PASS  no research run started in this session'
               ELSE 'CHECK ' || count(*) || ' research runs started' END
     FROM match_research.runs WHERE $W AND requested_at >= '$T1';"
Q -c "SELECT count(*) AS revisions_created_in_session FROM match_research.revisions v
        JOIN match_research.runs r ON r.id = v.run_id
       WHERE r.$W AND v.created_at >= '$T1';"

echo "=== 5. judgement rounds added in this session (kinds only) and the waiting point ==="
Q -c "SELECT j.seq, j.kind, j.actor, j.content->>'argument_id' AS answers, j.created_at
        FROM match_research.judgement_rounds j JOIN match_research.judgement_threads t ON t.id = j.thread_id
        JOIN match_research.runs r ON r.id = t.run_id
       WHERE t.$W AND r.fixture_id = $FIX AND j.created_at >= '$T1' ORDER BY j.seq;"
# scoped to this owner, match, sealed run, point and session (corrects the S5V false PASS)
docker exec -i -e PGOPTIONS="-c default_transaction_read_only=on" "$CT" \
  psql -U diski9 -d diski9_phase9 -X -v ON_ERROR_STOP=1 -At -v owner="$OWNER" -v fixture="$FIX" \
  -v sealed="$SEALED" -v point=A1 -v since="$T1" -f - < "$SQLDIR/a1_answered.sql"

echo "=== 6. messages: authorised allowance and duplicate dispatch ==="
Q -c "SELECT role, count(*) FROM match_research.conversation_turns
       WHERE $W AND created_at >= '$T1' GROUP BY role ORDER BY role;"
# S6-R: charged conversation exchanges come from the ledger (matched to saved exchanges by
# lookup id, or by time before S6-R), never from saved turns alone; refused sends from the
# worker log. A CHECK here never stops the script (it reports, nothing else).
uv run --no-sync python -m diski9.lucy.live_session account --session "$M" \
  --authorised "$AUTHORISED" || echo "CHECK conversation accounting needs a look (above)"
V "SELECT CASE WHEN count(*) = 0 THEN 'PASS  no owner message stored twice'
               ELSE 'CHECK ' || count(*) || ' owner messages stored more than once' END
     FROM (SELECT md5(body) FROM match_research.conversation_turns
            WHERE $W AND role = 'owner' AND created_at >= '$T1' GROUP BY 1 HAVING count(*) > 1) z;"

echo "=== 7. portfolio untouched by the session (Lucy is read-only) ==="
Q -c "SELECT e.state, e.version AS entry_version, s.id AS submission, s.version, s.submitted_at,
             (SELECT pd.updated_at FROM app.portfolio_drafts pd WHERE pd.$W AND pd.round_id = r.id) AS draft_updated
        FROM app.entries e JOIN app.rounds r ON r.id = e.round_id
        LEFT JOIN app.submissions s ON s.id = e.current_submission_id
       WHERE e.$W AND r.code = '$ROUND';"
V "SELECT CASE WHEN count(*) = 0 THEN 'PASS  no submission or draft change in this session'
               ELSE 'CHECK portfolio changed in this session' END
     FROM (SELECT submitted_at AS t FROM app.submissions WHERE $W AND submitted_at >= '$T1'
           UNION ALL SELECT updated_at FROM app.portfolio_drafts WHERE $W AND updated_at >= '$T1') z;"

echo "=== 8. audit records in this session ==="
Q -c "SELECT CASE WHEN actor_user_id = '$OWNER' THEN 'owner' WHEN actor_user_id IS NULL THEN 'system'
                  ELSE 'OTHER' END AS actor, actor_role, action, target_type, count(*)
        FROM app.audit_log WHERE at >= '$T1' GROUP BY 1,2,3,4 ORDER BY 1,3;"

echo "=== 9. ledger ==="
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
L=$(V "SELECT count(*) FROM match_research.usage_ledger WHERE $W AND operation = 'lookup'
         AND units->>'kind' = 'reservation' AND at >= date_trunc('day', now() AT TIME ZONE 'UTC') AT TIME ZONE 'UTC';")
echo "INFO  application daily allowance (dev profile): $L of 40 lookups used today (UTC); separate from the $AUTHORISED authorised messages"
echo "=== S6V-DONE (read-only; nothing was changed) ==="
S6V
