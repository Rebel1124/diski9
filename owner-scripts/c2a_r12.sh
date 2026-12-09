#!/bin/zsh
# C2a R12 investigation (optional, materiality-driven weather): streamlined owner procedure (pinned to 1b21cb0, the CI224 commit).
# Usage:  zsh c2a_r12.sh preflight   |   zsh c2a_r12.sh run
# preflight: local checks, one dashboard input block, the read-only runner preflight with the live
#            provider reconciliation. No paid call.
# run:       the same, then the authorisation phrase, then ONE investigation (fixture 1557515,
#            US$0.775 reserved), then the post-run reading and the evidence check. One attempt only.
# Financial gates read the ledger at run time (P9-C2-RECONCILE): no earlier run's figures are pinned.
emulate zsh; setopt no_err_exit pipefail; unsetopt allexport
MODE="${1:-}"; case "$MODE" in preflight|run) ;; *) echo "usage: zsh c2a_r12.sh preflight|run"; exit 2;; esac
HEAD_SHA="1b21cb08a4185aebb2aa953986671d5b38adddcc"; CODE_SHA="1b21cb08a4185aebb2aa953986671d5b38adddcc"  # CI224
FP="sha256:31d28f44efae"; LEDGER="pg:7709758415108948006/diski9_phase9"
FIXTURE=1557515; CONFIRM="Manchester City v Chelsea"
STAMP="1.1|1557515|1.83|1.14"; BFP="bfp1:199fe627ff66f920aa255df80b1fac0e3f8bea97e715a37cbb44ac1409a05811"
DEADLINE=1797010200  # 2026-12-11T17:30:00Z (19:30 SAST), as for R9-R11
EV="$HOME/Diski9-Phase9-eval"; WT="$HOME/Desktop/diski9-p9"; EVALDIR="$EV/football"
STORE="$EVALDIR/cycle-B/diski9-phase9-eval.sqlite"
STORE_SHA="91d014c75886d66faa7ebc706ab3e69567a9c77da67bb2221be8ae90fea87a1e"
OUT="$EV/c2a-output-r12"; MK="$EV/r12-attempt-marker"
KF="$HOME/.config/diski9/lucy-spike.env"; CF="$HOME/.config/diski9/phase9-appdb.env"
OL="$EV/appdb/post/owners-g4-20261206T132344Z.txt"
TS="$(date -u +%Y%m%dT%H%M%SZ)"; CONSOLE="$EV/r12-console-$MODE-$TS.txt"
MAN="$EV/r12-preserved-$TS.sha256"
stop() { echo "R12-NOT-READY: $1 (nothing paid)"; exit 1; }
[ -d "$EV" ] && [ ! -L "$EV" ] || stop "$EV missing"
( umask 077; set -o noclobber; : > "$CONSOLE" ) || stop "console record exists"
exec > >(tee -a "$CONSOLE") 2>&1
echo "R12 $MODE started $(date -u +%Y-%m-%dT%H:%M:%SZ) | console ${CONSOLE#$HOME/}"
unset DISKI9_DATABASE_URL DISKI9_APP_DATABASE_URL DISKI9_APP_ENVIRONMENT DISKI9_API_FOOTBALL_KEY \
  DISKI9_API_FOOTBALL_BASE_URL OPENAI_API_KEY OPENAI_BASE_URL OPENAI_ORG_ID OPENAI_PROJECT_ID \
  LUCY_RESEARCH_ENABLED LUCY_MONTHLY_BUDGET_USD LUCY_DAILY_FACT_CHECKS
[ "$(date -u +%s)" -lt "$DEADLINE" ] || stop "past the 2026-12-11T17:30:00Z deadline"

# 1. code
cd "$WT" && [ "$(git rev-parse --show-toplevel)" = "$(pwd -P)" ] || stop "worktree $WT"
[ -z "$(git status --porcelain)" ] || stop "working tree not clean"
[ "$(git rev-parse --abbrev-ref HEAD)" = "feature/phase-9-lucy" ] || stop "branch"
[ "$(git rev-parse HEAD)" = "$HEAD_SHA" ] || stop "HEAD is not $HEAD_SHA (run: git pull --ff-only)"
[ ! -e .env ] && [ ! -L .env ] || stop ".env present in the worktree"
git diff --quiet "$CODE_SHA" HEAD -- src tests pyproject.toml uv.lock || stop "code differs from the CI224 commit $CODE_SHA"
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
for d in r5-attempt-marker r7-attempt-marker r8-attempt-marker r9-attempt-marker r10-attempt-marker \
         r11-attempt-marker c2a-output c2a-output-r7 c2a-output-r8 c2a-output-r9 c2a-output-r10 \
         c2a-output-r11 c2b-output c2b-output-final c2b-output-final2; do
  [ -d "$EV/$d" ] && [ ! -L "$EV/$d" ] || stop "earlier evidence directory $d missing"
done
[ -d "$EV/c2b-output-final3" ] && echo "C2b final-3 suite output present (C2b ran first)" \
  || echo "NOTE: no C2b final output yet; the agreed order is C2b first (not a financial dependency)"
if [ "$MODE" = run ] && { [ -e "$OUT" ] || [ -L "$OUT" ] || [ -e "$MK" ] || [ -L "$MK" ]; }; then
  stop "R12 output or attempt marker exists: the single R12 attempt has been used"; fi
echo "FILES-OK (credential, connection, sealed store $STORE_SHA, owner $OWNER_ID, R5-R11 and C2b evidence present)"

# 3. one dashboard input block (OpenAI Diski9-Lucy project)
echo ""; echo "=== DASHBOARD INPUT (OpenAI Diski9-Lucy project; no screenshots) ==="
read -r "MTD?Month-to-date spend in USD: "
read -r "LIMIT?Project monthly budget limit in USD (expected 15): "
read -r "OTHER?Any usage other than the Diski9 runs (R7-R11, C2b)? Type NONE or describe it: "
[[ "$MTD" =~ '^[0-9]{1,4}(\.[0-9]{1,6})?$' ]] && [[ "$LIMIT" =~ '^[0-9]{1,4}(\.[0-9]{1,6})?$' ]] || stop "malformed amounts"
OTHER_ARG="$( [ "$OTHER" = "NONE" ] && echo none || echo reported )"

runner() {  # $1 = preflight|run, further args passed through
  ( unset OPENAI_API_KEY DISKI9_APP_DATABASE_URL DISKI9_APP_ENVIRONMENT
    { set -a && . "$CF" > /dev/null 2>&1 && set +a; } || exit 95
    [[ -o allexport ]] && exit 96
    [ -n "$DISKI9_APP_DATABASE_URL" ] || exit 97
    uv run --no-sync python -I -c 'import os, sys; from sqlalchemy.engine import make_url; u = make_url(os.environ["DISKI9_APP_DATABASE_URL"]); sys.exit(0 if (u.database == "diski9_phase9" and u.get_backend_name() == "postgresql") else 1)' > /dev/null 2>&1 || exit 97
    DISKI9_DATABASE_URL="sqlite:///$STORE" DISKI9_API_FOOTBALL_BASE_URL="http""://127.0.0.1:9/" \
    DISKI9_API_FOOTBALL_REQUEST_BUDGET=0 DISKI9_API_FOOTBALL_MAX_RETRIES=0 \
    LUCY_RESEARCH_ENABLED=1 LUCY_MONTHLY_BUDGET_USD=10 \
    caffeinate -i -s uv run --no-sync python -m diski9.research_eval.c2a "$@" \
      --owner-user-id "$OWNER_ID" --fixture-id "$FIXTURE" --approved-reservation-usd 0.775 \
      --provider-month-to-date-usd "$MTD" --provider-limit-usd "$LIMIT" \
      --other-project-usage "$OTHER_ARG" --credentials-file "$KF" )
}

# 4. runner preflight (read-only; includes the live provider reconciliation)
PF="$EV/preflight-r12-$TS.json"
( umask 077; set -o noclobber; runner preflight > "$PF" ); PRC=$?
uv run --no-sync python -I - "$PF" "$FP" "$LEDGER" "$STAMP" "$BFP" <<'PY'
import json, sys
path, fp, ledger, stamp, bfp = sys.argv[1:6]
try:
    d = json.load(open(path))
except Exception as exc:  # noqa: BLE001
    print("PREFLIGHT OUTPUT UNREADABLE:", type(exc).__name__); sys.exit(1)
for c in d["checks"]:
    print(("OK    " if c["ok"] else "FAIL  ") + c["name"] + (f"  [{c['detail']}]" if c["detail"] else ""))
r = d["facts"].get("provider_reconciliation") or {}
print("Live reconciliation:", r.get("result") or "NOT EVALUATED")
print("  provider increase", r.get("provider_increase_usd"), "<= ledger increase", r.get("ledger_increase_usd"),
      "| unobserved buffer", r.get("unobserved_buffer_usd"), "| ledger", r.get("ledger_cap_relevant_usd"))
v = d["facts"].get("values_for_run") or {}
want = {"--expected-credential-fingerprint": fp, "--expected-ledger-identity": ledger,
        "--expected-baseline-stamp": stamp, "--expected-baseline-fingerprint": bfp}
bad = [k for k, x in want.items() if v.get(k) != x]
print("values for run:", "as reviewed for R9-R11" if not bad else f"DIFFER: {bad}")
sys.exit(0 if (d.get("ready") and r.get("ok") and not bad) else 3)
PY
VRC=$?
[ "$PRC" = "0" ] && [ "$VRC" = "0" ] || stop "preflight not ready (runner $PRC, checks $VRC); see FAIL lines and $PF"
echo "R12-PREFLIGHT-READY ($PF, sha256 $(shasum -a 256 "$PF" | cut -d' ' -f1))"
[ "$MODE" = preflight ] && { echo "Preflight complete. Nothing paid. Send the console record for review."; exit 0; }

# 5. evidence manifest, authorisation and the single attempt
( umask 077; set -o noclobber
  find "$EV" -maxdepth 2 -type f ! -name "r12-*" ! -name "preflight-r12-*" ! -name ".DS_Store" \
    ! -path "$OUT/*" -print0 \
    | sort -z | xargs -0 shasum -a 256 > "$MAN" ) || stop "evidence manifest could not be written"
echo "EVIDENCE MANIFEST: $(wc -l < "$MAN" | tr -d ' ') files (${MAN#$HOME/})"
echo ""; echo "Approved: ONE investigation of $CONFIRM, US\$0.775 reserved (expected about US\$0.45)."
read -r "AUTH?Type exactly RUN R12 to start, anything else to stop: "
[ "$AUTH" = "RUN R12" ] || stop "not authorised"
mkdir -m 700 "$MK" 2>/dev/null || stop "attempt marker could not be acquired"
( umask 077; set -o noclobber; echo "R12 ATTEMPT CONSUMED $(date -u +%Y-%m-%dT%H:%M:%SZ) | fixture $FIXTURE | preflight $(shasum -a 256 "$PF" | cut -d' ' -f1)" > "$MK/attempt.txt" )
echo "ATTEMPT CONSUMED; INVESTIGATION STARTED $(date -u +%Y-%m-%dT%H:%M:%SZ)"
runner run --confirm "$CONFIRM" --expected-credential-fingerprint "$FP" --expected-ledger-identity "$LEDGER" \
  --expected-baseline-stamp "$STAMP" --expected-baseline-fingerprint "$BFP" --out-dir "$OUT"
RC=$?; echo "INVESTIGATION FINISHED $(date -u +%Y-%m-%dT%H:%M:%SZ) exit $RC"

# 6. summary, evidence check and the immediate post-run reading (recorded, not enforced)
uv run --no-sync python -I - "$OUT/c2a-fixture$FIXTURE.json" <<'PY'
import json, sys
try:
    r = json.load(open(sys.argv[1]))
except Exception as exc:  # noqa: BLE001
    print("REPORT MISSING OR UNREADABLE:", type(exc).__name__); sys.exit(0)
o, c = r.get("outcome") or {}, r.get("cost") or {}
print("outcome:", o.get("run_status"), o.get("outcome_kind"), "| reasons", o.get("validation_reasons"))
rc = o.get("recovery")
print("recovery:", "none" if not rc else f"{rc.get('status')} | repairs {rc.get('repairs')} | effects removed "
      f"{rc.get('removed_effects')} | evidence excluded {rc.get('excluded_evidence')} | refusal {rc.get('refusal')}")
print("cost: estimated", c.get("estimated_provider_usd"), "| cap-relevant", c.get("cap_relevant_usd"),
      "| ledger rows", c.get("ledger_rows"))
dg = r.get("original_response_diagnostic") or {}
print("original response:", dg.get("file") if dg.get("written") else f"not written ({dg.get('reason')})")
ok = o.get("outcome_kind") == "proposal_accepted"
print("END-TO-END:", "SUCCESS (accepted" + (", recovered and fully validated)" if rc else ")") if ok
      else "NOT ACCEPTED (see reasons; review before anything further)")
PY
shasum -a 256 -c --quiet "$MAN" && echo "EVIDENCE PRESERVED: every earlier file unchanged" || echo "PROBLEM: an earlier evidence file changed"
[ "$(shasum -a 256 "$STORE" | cut -d' ' -f1)" = "$STORE_SHA" ] && echo "SEALED STORE UNCHANGED" || echo "PROBLEM: the sealed store changed"
read -r "POST?OpenAI month-to-date spend now, in USD (it may lag): "
echo "POST-RUN PROVIDER READING: $POST (pre-run $MTD)"
ls -l "$OUT" "$MK" 2>/dev/null
shasum -a 256 "$OUT"/* "$PF" "$MK/attempt.txt" "$MAN" "$CONSOLE" 2>/dev/null
echo "Send $OUT/c2a-fixture$FIXTURE.json, $OUT/c2a-fixture$FIXTURE.md and this console record for review."
echo "The original-response file (if any) is a private diagnostic: share it only if you choose to."
