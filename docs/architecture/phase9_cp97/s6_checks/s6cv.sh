# S6 continuation post-session check (owner Mac; read-only). Run after Ctrl-C and reconcile:
# bash docs/architecture/phase9_cp97/s6_checks/s6cv.sh
bash <<'S6CV'
set -Eeuo pipefail
trap 'echo "S6CV-FAILED at line $LINENO (nothing was changed)"' ERR
cd "$HOME/Desktop/diski9-p9" 2>/dev/null || { echo "S6CV-FAILED: worktree not found"; exit 1; }
S6_MARKER="$HOME/Diski9-Phase9-eval/lucy-live/session-20261215T003717Z.json"
M=$(ls -1 "$HOME/Diski9-Phase9-eval/lucy-live"/session-*.json | sort | tail -1)
[ "$M" != "$S6_MARKER" ] || { echo "S6CV-FAILED: the latest session record is still S6 (no continuation found)"; exit 1; }
echo "=== A. continuation: the full post-session check (5 messages authorised) ==="
S6_AUTHORISED=5 bash docs/architecture/phase9_cp97/s6_checks/s6v.sh
echo "=== B. continuation: new exchanges by lookup id (expect every one saved, matched by lookup id) ==="
uv run --no-sync python -m diski9.lucy.live_session account --session "$M" --authorised 5 \
  || echo "CHECK continuation accounting needs a look (above)"
echo "=== D. connection renewal evidence (worker log; counts only, no content) ==="
LOG="${M%.json}-worker.log"
if [ -f "$LOG" ]; then
  J=$(grep -c '"received job request"' "$LOG" || true)
  R=$(grep -c 'a message was refused before any turn' "$LOG" || true)
  echo "INFO  rooms dispatched: $J; sends refused before any turn (expired): $R"
  if [ "$J" -gt 1 ] && [ "$R" = "0" ]; then
    echo "INFO  $((J - 1)) fresh session(s) with no expiry refusal: renewal exercised live (or a page reload; check the times)"
  elif [ "$J" -le 1 ]; then
    echo "INFO  renewal NOT exercised live (one room; validated offline only)"
  else
    echo "CHECK an expiry refusal occurred: investigate before any further message"
  fi
  echo "INFO  exchanges saved: $(grep -c 'lucy exchange saved' "$LOG" || true); NOT saved: $(grep -c 'lucy exchange NOT saved' "$LOG" || true)"
else
  echo "CHECK worker log $LOG not found"
fi
echo "=== C. S6 (historical; separate and unchanged: 5 charged, 2 saved, 3 lost) ==="
uv run --no-sync python -m diski9.lucy.live_session account --session "$S6_MARKER" --authorised 7 \
  || echo "INFO  the 3 historical lost S6 exchanges, unchanged (not this session's)"
echo "=== S6CV-DONE (read-only; nothing was changed) ==="
S6CV
