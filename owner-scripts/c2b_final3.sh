#!/bin/zsh
# C2b FINAL-3 paid suite (simplified implementation): streamlined owner procedure (pinned to 1b21cb0, the CI224 commit).
# Usage:  zsh c2b_final3.sh preflight   |   zsh c2b_final3.sh run
# preflight: local checks, one dashboard input block, the read-only runner preflight. No paid call.
# run:       the same, then the authorisation phrase, then the single suite run (16 assessments,
#            at most US$1.36 reserved), then the post-run dashboard reading. One report folder.
emulate zsh; setopt no_err_exit pipefail; unsetopt allexport
MODE="${1:-}"; case "$MODE" in preflight|run) ;; *) echo "usage: zsh c2b_final3.sh preflight|run"; exit 2;; esac
HEAD_SHA="1b21cb08a4185aebb2aa953986671d5b38adddcc"; CODE_SHA="1b21cb08a4185aebb2aa953986671d5b38adddcc"  # CI224
R8_SHA="5e6f72b0c9be54c2cd1ef5f9787567102cabcf730c144a59168e57cfba8bb540"
FP="sha256:31d28f44efae"; LEDGER="pg:7709758415108948006/diski9_phase9"
EV="$HOME/Diski9-Phase9-eval"; WT="$HOME/Desktop/diski9-p9"
ANCHOR="$EV/c2a-output-r8/c2a-fixture1557515.json"; OUT="$EV/c2b-output-final3"
KF="$HOME/.config/diski9/lucy-spike.env"; CF="$HOME/.config/diski9/phase9-appdb.env"
OL="$EV/appdb/post/owners-g4-20261206T132344Z.txt"
TS="$(date -u +%Y%m%dT%H%M%SZ)"; CONSOLE="$EV/c2b-final3-console-$MODE-$TS.txt"
stop() { echo "C2B-NOT-READY: $1 (nothing paid)"; exit 1; }
[ -d "$EV" ] && [ ! -L "$EV" ] || stop "$EV missing"
( umask 077; set -o noclobber; : > "$CONSOLE" ) || stop "console record exists"
exec > >(tee -a "$CONSOLE") 2>&1
echo "C2b $MODE started $(date -u +%Y-%m-%dT%H:%M:%SZ) | console ${CONSOLE#$HOME/}"
unset DISKI9_DATABASE_URL DISKI9_APP_DATABASE_URL DISKI9_APP_ENVIRONMENT DISKI9_API_FOOTBALL_KEY \
  DISKI9_API_FOOTBALL_BASE_URL OPENAI_API_KEY OPENAI_BASE_URL OPENAI_ORG_ID OPENAI_PROJECT_ID \
  LUCY_RESEARCH_ENABLED LUCY_MONTHLY_BUDGET_USD LUCY_DAILY_FACT_CHECKS

# 1. code
cd "$WT" && [ "$(git rev-parse --show-toplevel)" = "$(pwd -P)" ] || stop "worktree $WT"
[ -z "$(git status --porcelain)" ] || stop "working tree not clean"
[ "$(git rev-parse --abbrev-ref HEAD)" = "feature/phase-9-lucy" ] || stop "branch"
[ "$(git rev-parse HEAD)" = "$HEAD_SHA" ] || stop "HEAD is not $HEAD_SHA (run: git pull --ff-only)"
[ ! -e .env ] && [ ! -L .env ] || stop ".env present in the worktree"
git diff --quiet "$CODE_SHA" HEAD -- src tests pyproject.toml uv.lock || stop "code differs from the CI224 commit $CODE_SHA"
echo "CODE-OK $(git log --oneline -1)"

# 2. files (values never shown)
[ -f "$KF" ] && [ ! -L "$KF" ] && [ "$(ls -l "$KF" | cut -c1-10)" = "-rw-------" ] \
  && [ "$(grep -cE '^(export )?OPENAI_API_KEY=' "$KF")" = "1" ] || stop "credential file"
[ -f "$CF" ] && [ ! -L "$CF" ] && [ "$(ls -l "$CF" | cut -c1-10)" = "-rw-------" ] || stop "connection file"
[ -f "$ANCHOR" ] && [ ! -L "$ANCHOR" ] && [ "$(shasum -a 256 "$ANCHOR" | cut -d' ' -f1)" = "$R8_SHA" ] \
  || stop "R8 report missing or checksum differs"
[ -f "$OL" ] && [ "$(grep -c ' | Rebel_1124 | ' "$OL")" = "1" ] || stop "owner listing"
OWNER_ID="$(grep ' | Rebel_1124 | ' "$OL" | cut -d' ' -f1)"
[[ "$OWNER_ID" =~ '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$' ]] || stop "owner id"
[ -d "$EV/c2b-output-final2" ] && [ ! -L "$EV/c2b-output-final2" ] || stop "accepted C2b final-2 evidence missing"
if [ "$MODE" = run ] && { [ -e "$OUT" ] || [ -L "$OUT" ]; }; then stop "$OUT exists: the suite has already been started"; fi
echo "FILES-OK (credential, connection, R8 anchor $R8_SHA, owner $OWNER_ID)"

# 3. one dashboard input block (OpenAI Diski9-Lucy project)
echo ""; echo "=== DASHBOARD INPUT (OpenAI Diski9-Lucy project; no screenshots) ==="
read -r "MTD?Month-to-date spend in USD (for example 4.18): "
read -r "LIMIT?Project monthly budget limit in USD (expected 15): "
read -r "OTHER?Any usage other than the Diski9 runs (R7-R11, C2b)? Type NONE or describe it: "
[[ "$MTD" =~ '^[0-9]{1,4}(\.[0-9]{1,6})?$' ]] && [[ "$LIMIT" =~ '^[0-9]{1,4}(\.[0-9]{1,6})?$' ]] || stop "malformed amounts"
OTHER_ARG="$( [ "$OTHER" = "NONE" ] && echo none || echo reported )"

runner() {  # $1 = preflight|run, further args passed through
  ( unset OPENAI_API_KEY DISKI9_APP_DATABASE_URL DISKI9_APP_ENVIRONMENT
    { set -a && . "$CF" > /dev/null 2>&1 && set +a; } || exit 95
    [ -n "$DISKI9_APP_DATABASE_URL" ] || exit 97
    DISKI9_API_FOOTBALL_BASE_URL="http""://127.0.0.1:9/" LUCY_RESEARCH_ENABLED=1 LUCY_MONTHLY_BUDGET_USD=10 \
    caffeinate -i -s uv run --no-sync python -m diski9.research_eval.c2b_run "$@" \
      --owner-user-id "$OWNER_ID" --anchor-report "$ANCHOR" --approved-total-usd 1.36 \
      --provider-month-to-date-usd "$MTD" --provider-limit-usd "$LIMIT" \
      --project-other-usage "$OTHER_ARG" --credentials-file "$KF" --out-dir "$OUT" )
}

# 4. runner preflight (read-only)
PF="$EV/c2b-final3-preflight-$TS.json"
( umask 077; runner preflight > "$PF" ); PRC=$?
uv run --no-sync python -I - "$PF" <<'PY'
import json, sys
d = json.load(open(sys.argv[1]))
for c in d["checks"]:
    print(("OK    " if c["ok"] else "FAIL  ") + c["name"] + (f"  [{c['detail']}]" if c["detail"] else ""))
r = d["facts"].get("prior_reconciliation") or {}
print("Live reconciliation:", r.get("result"))
print("  provider increase", r.get("provider_increase_usd"), "<= ledger increase", r.get("ledger_increase_usd"),
      "| unobserved buffer", r.get("unobserved_buffer_usd"), "| ledger", r.get("ledger_cap_relevant_usd"))
print("values for run:", d["facts"].get("values_for_run"))
PY
[ "$PRC" = "0" ] || stop "preflight not ready (exit $PRC); see FAIL lines and $PF"
grep -q "\"--expected-credential-fingerprint\": \"$FP\"" "$PF" && grep -q "\"--expected-ledger-identity\": \"$LEDGER\"" "$PF" \
  || stop "credential fingerprint or ledger identity differs from R8"
echo "C2B-PREFLIGHT-READY ($PF)"
[ "$MODE" = preflight ] && { echo "Preflight complete. Nothing paid. Send the console record for review."; exit 0; }

# 5. authorisation and the single run
echo ""; echo "Approved: 16 assessments, at most US\$1.36 reserved (expected about US\$0.25)."
read -r "AUTH?Type exactly RUN C2B SUITE to start, anything else to stop: "
[ "$AUTH" = "RUN C2B SUITE" ] || stop "not authorised"
echo "SUITE STARTED $(date -u +%Y-%m-%dT%H:%M:%SZ)"
runner run --confirm "RUN C2B SUITE" --expected-credential-fingerprint "$FP" --expected-ledger-identity "$LEDGER"
RC=$?; echo "SUITE FINISHED $(date -u +%Y-%m-%dT%H:%M:%SZ) exit $RC"

# 6. immediate post-run provider reading (recorded, not enforced)
read -r "POST?OpenAI month-to-date spend now, in USD (it may lag): "
echo "POST-RUN PROVIDER READING: $POST (pre-run $MTD)"
ls -l "$OUT" 2>/dev/null
shasum -a 256 "$OUT"/c2b-suite.json "$OUT"/c2b-suite.md "$PF" "$CONSOLE" 2>/dev/null
echo "Send $OUT/c2b-suite.json, $OUT/c2b-suite.md and this console record for review."
