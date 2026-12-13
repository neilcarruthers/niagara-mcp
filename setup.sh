#!/usr/bin/env bash
# niagara-mcp setup for Linux and macOS: creates .venv, installs pinned packages,
# installs this folder as an editable package, creates config.yaml from the example and runs the offline checks.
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
# Editable install of this folder: adds the niagara-mcp commands to .venv. The pinned packages are already in.
.venv/bin/python -m pip install -e . --no-deps --quiet

mkdir -p data logs

echo
echo "Running offline checks ..."
.venv/bin/python tests/unit_checks.py | tail -n 1
echo
if [ ! -f config.yaml ]; then
  # Finds the JACE, writes config.yaml, offers to add the server to Claude Desktop, then runs doctor.
  .venv/bin/python niagara_setup.py init || true
else
  echo "config.yaml already exists; checking it. (Run '.venv/bin/python niagara_setup.py init' to start over.)"
  .venv/bin/python niagara_setup.py doctor || true
fi
echo
echo "Run '.venv/bin/python niagara_setup.py doctor' any time to check the setup again."
