#!/bin/sh
# First run installs what it needs into the .venv folder.
cd "$(dirname "$0")" || exit 1
if ! cmp -s requirements.txt .venv/ready; then
  rm -rf .venv
  python3 -m venv .venv || { echo "Install Python first: sudo apt install python3-venv"; exit 1; }
  .venv/bin/pip install -q -r requirements.txt && cp requirements.txt .venv/ready || exit 1
fi
exec .venv/bin/python run.py "$@"
