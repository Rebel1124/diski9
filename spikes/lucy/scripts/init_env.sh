#!/usr/bin/env bash
# Create the Lucy spike credential file OUTSIDE every Git worktree.
#
#   ~/.config/diski9/        mode 700 (your user only)
#   ~/.config/diski9/lucy-spike.env   mode 600, empty template
#
# Never overwrites an existing file. Never prints credential values.
# Override the location only for testing: LUCY_ENV_FILE=/path/to/file.
set -euo pipefail
umask 077

ENV_FILE="${LUCY_ENV_FILE:-$HOME/.config/diski9/lucy-spike.env}"
ENV_DIR="$(dirname "$ENV_FILE")"

# Refuse a location inside any Git worktree (checked before creating anything).
probe="$ENV_DIR"
while [ ! -d "$probe" ]; do probe="$(dirname "$probe")"; done
if git -C "$probe" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  echo "REFUSED: $ENV_DIR is inside a Git worktree. Choose a location outside every repository." >&2
  exit 2
fi

mkdir -p "$ENV_DIR"
chmod 700 "$ENV_DIR"

if [ -e "$ENV_FILE" ]; then
  chmod 600 "$ENV_FILE"
  echo "EXISTS (not overwritten): $ENV_FILE"
else
  # noclobber: fail rather than overwrite if the file appears concurrently.
  set -o noclobber
  cat > "$ENV_FILE" <<'TEMPLATE'
# Diski 9 - Lucy feasibility spike credentials (CP9.1(b)).
# Keep this file outside every Git worktree. Never paste these values into chat.
# Do NOT add any API-Football key or Diski 9 database credential here:
# the spike refuses to start if one is present.

# OpenAI
OPENAI_API_KEY=

# LiveKit
LIVEKIT_URL=
LIVEKIT_API_KEY=
LIVEKIT_API_SECRET=

# Deepgram
DEEPGRAM_API_KEY=

# Cartesia
CARTESIA_API_KEY=
TEMPLATE
  set +o noclobber
  chmod 600 "$ENV_FILE"
  echo "CREATED: $ENV_FILE"
fi

# Report permissions only (portable across macOS and Linux).
if stat -f '%Lp' "$ENV_DIR" >/dev/null 2>&1; then
  echo "directory mode: $(stat -f '%Lp' "$ENV_DIR")  file mode: $(stat -f '%Lp' "$ENV_FILE")"
else
  echo "directory mode: $(stat -c '%a' "$ENV_DIR")  file mode: $(stat -c '%a' "$ENV_FILE")"
fi
