#!/usr/bin/env bash
# Create the spike's isolated virtualenv in spikes/lucy/.venv (git-ignored).
# Does not touch the application's pyproject.toml, uv.lock or .venv.
set -euo pipefail
cd "$(dirname "$0")/.."
if command -v uv >/dev/null 2>&1; then
  uv venv --python 3.12 .venv
  uv pip install --python .venv/bin/python -r requirements.txt
else
  python3.12 -m venv .venv
  .venv/bin/pip install -r requirements.txt
fi
echo "Spike virtualenv ready: $(pwd)/.venv"
echo "Optional (VAD and turn-detector model files for the live voice tests; no credentials):"
echo "  .venv/bin/python -m livekit.agents download-files"
