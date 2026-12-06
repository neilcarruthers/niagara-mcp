#!/usr/bin/env bash
# niagara-mcp setup for Linux and macOS: creates .venv, installs pinned packages,
# creates config.yaml from the example and runs the offline checks.
#   ./setup.sh [path-to-python]
set -euo pipefail
cd "$(dirname "$0")"

PY="${1:-python3}"
"$PY" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)' \
  || { echo "Python 3.11 or newer is required." >&2; exit 1; }

if [ ! -x .venv/bin/python ]; then
  echo "Creating virtual environment in .venv ..."
  "$PY" -m venv .venv
fi
.venv/bin/python -m pip install --upgrade pip --quiet
echo "Installing packages (a few minutes the first time) ..."
.venv/bin/python -m pip install -r requirements.txt --quiet

mkdir -p data logs
if [ ! -f config.yaml ]; then
  cp config.example.yaml config.yaml
  echo
  echo "Created config.yaml. Open it and set the values marked CHANGE ME."
fi

echo
echo "Running offline checks ..."
.venv/bin/python tests/unit_checks.py | tail -n 1
echo
echo "Setup finished. Next: edit config.yaml, then run"
echo "  .venv/bin/python bacnet_client.py whois"
