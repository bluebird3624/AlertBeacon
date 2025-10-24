#!/usr/bin/env bash
set -e
# Wrapper to run AlertBeacon using the project's venv if present.
# This script lives in `scripts/` and discovers project root as its parent.

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
VENV_DIR="$PROJECT_DIR/venv"

cd "$PROJECT_DIR" || exit 1

# Activate venv if present
if [ -n "$VENV_DIR" ] && [ -f "$VENV_DIR/bin/activate" ]; then
  # shellcheck disable=SC1091
  . "$VENV_DIR/bin/activate"
fi

# Export unbuffered output so logs are flushed
export PYTHONUNBUFFERED=1

exec python3 "$PROJECT_DIR/main.py"
