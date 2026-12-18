#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
if [ ! -f .venv/bin/python ]; then
  echo 'Run bash install_mac.sh first.' >&2
  exit 1
fi
exec .venv/bin/python -m streamlit run app.py
