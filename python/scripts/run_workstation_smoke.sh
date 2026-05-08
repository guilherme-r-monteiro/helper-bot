#!/usr/bin/env bash
# Helper to launch the 6-006c continuous-loop smoke run on a remote
# workstation under nohup so it survives ssh disconnects.
#
# Usage (from this laptop):
#   ssh gpu-host 'bash -s' < python/scripts/run_workstation_smoke.sh
set -euo pipefail

REPO_DIR="${REPO_DIR:-/root/helper-bot}"
PYDIR="$REPO_DIR/python"
CONFIG="${CONFIG:-configs/train.alphazero.continuous-smoke.yaml}"
SEED="${SEED:-11}"
LOG_DIR="$PYDIR/runs/continuous-smoke"
LOG_FILE="$LOG_DIR/launch-$(date -u +%Y%m%dT%H%M%SZ).log"
mkdir -p "$LOG_DIR"

export PATH="$HOME/.pyenv/bin:$HOME/.local/bin:$PATH"
eval "$(pyenv init -)"
export NVM_DIR="$HOME/.nvm"
# shellcheck disable=SC1091
. "$NVM_DIR/nvm.sh"
nvm use --silent 22 || true

cd "$PYDIR"

echo "[launch] CONFIG=$CONFIG SEED=$SEED" | tee "$LOG_FILE"
echo "[launch] python=$(uv run python --version 2>&1)" | tee -a "$LOG_FILE"
echo "[launch] node=$(node --version)" | tee -a "$LOG_FILE"
echo "[launch] cuda=$(uv run python -c 'import torch; print(torch.cuda.is_available(), torch.cuda.get_device_name(0) if torch.cuda.is_available() else None)' 2>&1)" | tee -a "$LOG_FILE"

nohup uv run helperbot train --config "$CONFIG" --seed "$SEED" \
  >>"$LOG_FILE" 2>&1 &
PID=$!
echo "$PID" > "$LOG_DIR/launch.pid"
echo "[launch] pid=$PID log=$LOG_FILE" | tee -a "$LOG_FILE"
disown
