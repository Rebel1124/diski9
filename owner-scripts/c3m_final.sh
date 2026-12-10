#!/bin/zsh
# C3-M final calibration (probe set v2: 10 probes, 3 with a follow-up turn; P9-C3M-COMMS): owner procedure (pinned to 0229c69; code 7921918, CI226).
# Usage:  zsh c3m_final.sh preflight
#         zsh c3m_final.sh run <plan digest from the reviewed preflight, e.g. c3lp:0123456789abcdef>
# preflight: local checks, one dashboard input block, the read-only runner preflight (ledger, owner,
#            live provider reconciliation, and the 13 planned calls chosen from the sealed Cycle B
#            store). No paid call.
# run:       the same, then the authorisation phrase, then the 13 calls once (at most US$0.455
#            reserved, owner cap US$0.50), then the post-run dashboard reading. One report folder.
# No API-Football request, store refresh or research investigation is possible from this procedure.
# Daily lookup limit 100 for this process only (owner decision P9-PT-LOOKUP-LIMIT-DEV); all financial limits unchanged.
emulate zsh; setopt no_err_exit pipefail; unsetopt allexport
MODE="${1:-}"; PLAN="${2:-}"
case "$MODE" in preflight) ;; run) [[ "$PLAN" =~ '^c3lp:[0-9a-f]{16}$' ]] || { echo "usage: zsh c3m_final.sh run c3lp:<16 hex>"; exit 2; } ;;
  *) echo "usage: zsh c3m_final.sh preflight | run c3lp:<digest>"; exit 2;; esac
HEAD_SHA="0229c69d931fd1b49960fa668c2fa3280bcadab1"; CODE_SHA="7921918676034d0e45c9bc0381dabbc246e01547"
FP="sha256:31d28f44efae"; LEDGER="pg:7709758415108948006/diski9_phase9"
EV="$HOME/Diski9-Phase9-eval"; WT="$HOME/Desktop/diski9-p9"
STORE="$EV/football/cycle-B/diski9-phase9-eval.sqlite"
STORE_SHA="91d014c75886d66faa7ebc706ab3e69567a9c77da67bb2221be8ae90fea87a1e"
OUT="$EV/c3m-output"
KF="$HOME/.config/diski9/lucy-spike.env"; CF="$HOME/.config/diski9/phase9-appdb.env"
OL="$EV/appdb/post/owners-g4-20261206T132344Z.txt"
TS="$(date -u +%Y%m%dT%H%M%SZ)"; CONSOLE="$EV/c3m-console-$MODE-$TS.txt"
stop() { echo "C3L-NOT-READY: $1 (nothing paid)"; exit 1; }
[ -d "$EV" ] && [ ! -L "$EV" ] || stop "$EV missing"
( umask 077; set -o noclobber; : > "$CONSOLE" ) || stop "console record exists"
exec > >(tee -a "$CONSOLE") 2>&1
echo "C3-M final $MODE started $(date -u +%Y-%m-%dT%H:%M:%SZ) | console ${CONSOLE#$HOME/}"
unset DISKI9_DATABASE_URL DISKI9_APP_DATABASE_URL DISKI9_APP_ENVIRONMENT DISKI9_API_FOOTBALL_KEY \
  DISKI9_API_FOOTBALL_BASE_URL OPENAI_API_KEY OPENAI_BASE_URL OPENAI_ORG_ID OPENAI_PROJECT_ID \
  LUCY_RESEARCH_ENABLED LUCY_MONTHLY_BUDGET_USD LUCY_DAILY_FACT_CHECKS

# 1. code
cd "$WT" && [ "$(git rev-parse --show-toplevel)" = "$(pwd -P)" ] || stop "worktree $WT"
[ -z "$(git status --porcelain)" ] || stop "working tree not clean"
[ "$(git rev-parse --abbrev-ref HEAD)" = "feature/phase-9-lucy" ] || stop "branch"
[ "$(git rev-parse HEAD)" = "$HEAD_SHA" ] || stop "HEAD is not $HEAD_SHA (run: git pull --ff-only)"
[ ! -e .env ] && [ ! -L .env ] || stop ".env present in the worktree"
git diff --quiet "$CODE_SHA" HEAD -- src tests pyproject.toml uv.lock || stop "code differs from $CODE_SHA"
echo "CODE-OK $(git log --oneline -1)"

# 2. files and the sealed football store (values never shown; nothing refreshed)
[ -f "$KF" ] && [ ! -L "$KF" ] && [ "$(ls -l "$KF" | cut -c1-10)" = "-rw-------" ] \
  && [ "$(grep -cE '^(export )?OPENAI_API_KEY=' "$KF")" = "1" ] || stop "credential file"
[ -f "$CF" ] && [ ! -L "$CF" ] && [ "$(ls -l "$CF" | cut -c1-10)" = "-rw-------" ] || stop "connection file"
[ -f "$STORE" ] && [ ! -L "$STORE" ] && [ "$(ls -l "$STORE" | cut -c1-10)" = "-r--------" ] \
  && [ ! -e "$STORE-wal" ] && [ ! -e "$STORE-shm" ] && [ ! -e "$STORE-journal" ] \
  && [ "$(shasum -a 256 "$STORE" | cut -d' ' -f1)" = "$STORE_SHA" ] || stop "sealed Cycle B store changed or missing"
[ -f "$OL" ] && [ "$(grep -c ' | Rebel_1124 | ' "$OL")" = "1" ] || stop "owner listing"
OWNER_ID="$(grep ' | Rebel_1124 | ' "$OL" | cut -d' ' -f1)"
[[ "$OWNER_ID" =~ '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$' ]] || stop "owner id"
if [ "$MODE" = run ] && { [ -e "$OUT" ] || [ -L "$OUT" ]; }; then stop "$OUT exists: the probes have already been started"; fi
echo "FILES-OK (credential, connection, sealed store $STORE_SHA, owner $OWNER_ID)"

# 3. one dashboard input block (OpenAI Diski9-Lucy project)
echo ""; echo "=== DASHBOARD INPUT (OpenAI Diski9-Lucy project; no screenshots) ==="
read -r "MTD?Month-to-date spend in USD: "
read -r "LIMIT?Project monthly budget limit in USD (expected 15): "
read -r "OTHER?Any usage other than the Diski9 runs? Type NONE or describe it: "
[[ "$MTD" =~ '^[0-9]{1,4}(\.[0-9]{1,6})?$' ]] && [[ "$LIMIT" =~ '^[0-9]{1,4}(\.[0-9]{1,6})?$' ]] || stop "malformed amounts"
OTHER_ARG="$( [ "$OTHER" = "NONE" ] && echo none || echo reported )"

runner() {  # $1 = preflight|run, further args passed through
  ( unset OPENAI_API_KEY DISKI9_APP_DATABASE_URL DISKI9_APP_ENVIRONMENT
    { set -a && . "$CF" > /dev/null 2>&1 && set +a; } || exit 95
    [[ -o allexport ]] && exit 96
    [ -n "$DISKI9_APP_DATABASE_URL" ] || exit 97
    DISKI9_DATABASE_URL="sqlite:///$STORE" DISKI9_API_FOOTBALL_BASE_URL="http""://127.0.0.1:9/" \
    DISKI9_API_FOOTBALL_REQUEST_BUDGET=0 DISKI9_API_FOOTBALL_MAX_RETRIES=0 \
    LUCY_RESEARCH_ENABLED=1 LUCY_MONTHLY_BUDGET_USD=10 LUCY_DAILY_FACT_CHECKS=100 \
    caffeinate -i -s uv run --no-sync python -m diski9.research_eval.c3l_run "$@" \
      --owner-user-id "$OWNER_ID" --approved-total-usd 0.50 \
      --provider-month-to-date-usd "$MTD" --provider-limit-usd "$LIMIT" \
      --project-other-usage "$OTHER_ARG" --credentials-file "$KF" --out-dir "$OUT" --probe-set v2 )
}

# 4. runner preflight (read-only)
PF="$EV/c3m-preflight-$TS.json"
( umask 077; set -o noclobber; runner preflight > "$PF" ); PRC=$?
uv run --no-sync python -I - "$PF" "$FP" "$LEDGER" "$PLAN" <<'PY'
import json, sys
path, fp, ledger, plan = sys.argv[1:5]
try:
    d = json.load(open(path))
except Exception as exc:  # noqa: BLE001
    print("PREFLIGHT OUTPUT UNREADABLE:", type(exc).__name__); sys.exit(1)
for c in d["checks"]:
    print(("OK    " if c["ok"] else "FAIL  ") + c["name"] + (f"  [{c['detail']}]" if c["detail"] else ""))
r = d["facts"].get("prior_reconciliation") or {}
print("Live reconciliation:", r.get("result") or "NOT EVALUATED")
print("  provider increase", r.get("provider_increase_usd"), "<= ledger increase", r.get("ledger_increase_usd"),
      "| ledger", r.get("ledger_cap_relevant_usd"))
for p in d["facts"].get("probes") or ():
    print(f"  probe {p['number']:>2}: {p['message']}")
v = d["facts"].get("values_for_run") or {}
print("PLAN DIGEST:", v.get("--expected-plan-digest"))
bad = [k for k, x in {"--expected-credential-fingerprint": fp, "--expected-ledger-identity": ledger}.items()
       if v.get(k) != x]
if plan and v.get("--expected-plan-digest") != plan:
    bad.append("--expected-plan-digest (the probe plan changed since the reviewed preflight)")
print("values for run:", "as reviewed" if not bad else f"DIFFER: {bad}")
sys.exit(0 if (d.get("ready") and not bad) else 3)
PY
VRC=$?
[ "$PRC" = "0" ] && [ "$VRC" = "0" ] || stop "preflight not ready (runner $PRC, checks $VRC); see FAIL lines and $PF"
echo "C3L-PREFLIGHT-READY ($PF)"
[ "$MODE" = preflight ] && { echo "Preflight complete. Nothing paid. Send this console record for review."; exit 0; }

# 5. authorisation and the single run
echo ""; echo "Approved: 10 probes (13 calls), at most US\$0.455 reserved (cap US\$0.50); settled at usage, expected about US\$0.07."
read -r "AUTH?Type exactly RUN C3L PROBES to start, anything else to stop: "
[ "$AUTH" = "RUN C3L PROBES" ] || stop "not authorised"
echo "PROBES STARTED $(date -u +%Y-%m-%dT%H:%M:%SZ)"
runner run --confirm "RUN C3L PROBES" --expected-credential-fingerprint "$FP" \
  --expected-ledger-identity "$LEDGER" --expected-plan-digest "$PLAN"
RC=$?; echo "PROBES FINISHED $(date -u +%Y-%m-%dT%H:%M:%SZ) exit $RC"

# 6. immediate post-run provider reading (recorded, not enforced)
read -r "POST?OpenAI month-to-date spend now, in USD (it may lag): "
echo "POST-RUN PROVIDER READING: $POST (pre-run $MTD)"
ls -l "$OUT" 2>/dev/null
shasum -a 256 "$OUT"/c3l-probes.json "$OUT"/c3l-probes.md "$PF" "$CONSOLE" 2>/dev/null
echo "Send $OUT/c3l-probes.json, $OUT/c3l-probes.md and this console record for review."
