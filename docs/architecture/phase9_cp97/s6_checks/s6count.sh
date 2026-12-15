# S6 message counter (owner Mac, read-only; run in a SECOND terminal while the session is open).
# Run: bash docs/architecture/phase9_cp97/s6_checks/s6count.sh
bash <<'S6C'
set -Eeuo pipefail
trap 'echo "S6C-FAILED at line $LINENO (nothing was changed)"' ERR
CT=diski9-postgres-1; AUTHORISED=${S6_AUTHORISED:-7}
fail() { echo "S6C-FAILED: $*"; exit 1; }
Q() { docker exec -e PGOPTIONS="-c default_transaction_read_only=on" "$CT" \
      psql -U diski9 -d diski9_phase9 -X -v ON_ERROR_STOP=1 -At -c "$1"; }
[ "$(Q 'SHOW transaction_read_only')" = "on" ] || fail "session is not read-only"
OWNER=$(Q "SELECT string_agg(DISTINCT r.user_id::text, ',') FROM app.user_roles r
           JOIN app.entitlement_grants g ON g.user_id = r.user_id
          WHERE r.role = 'owner' AND g.feature_key = 'lucy.research' AND g.revoked_at IS NULL")
case "$OWNER" in ""|*,*) fail "expected exactly one owner account";; esac
M=$(ls -1 "$HOME/Diski9-Phase9-eval/lucy-live"/session-*.json 2>/dev/null | sort | tail -1 || true)
[ -n "$M" ] || fail "no session record found"
T1=$(cd "$HOME/Desktop/diski9-p9" && uv run --no-sync python -c 'import json,sys; print(json.load(open(sys.argv[1]))["started_at"])' "$M")
L=$(Q "SELECT count(*) FROM match_research.usage_ledger WHERE user_id = '$OWNER' AND operation = 'lookup'
        AND units->>'kind' = 'reservation' AND at >= date_trunc('day', now() AT TIME ZONE 'UTC') AT TIME ZONE 'UTC'")
USD=$(Q "SELECT round(coalesce(sum(cap_relevant_usd), 0)::numeric, 4) FROM match_research.usage_ledger
          WHERE user_id = '$OWNER' AND at >= '$T1'")
# S6-R: messages are counted from the ledger's charged conversation lookups (whether or
# not the exchange was saved), with refused sends from the worker log
(cd "$HOME/Desktop/diski9-p9" && uv run --no-sync python -m diski9.lucy.live_session account \
   --session "$M" --authorised "$AUTHORISED") || echo "CHECK conversation accounting needs a look (above)"
echo "Application daily allowance: $L of 40 lookups used today (UTC)"
echo "Settled spend this session so far: US\$$USD (open reservations not included)"
S6C
