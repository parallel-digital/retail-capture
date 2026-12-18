#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
if ! command -v python3.11 >/dev/null 2>&1; then
  echo 'Python 3.11 is required. Install it from https://<scrubbed-url-domain>/downloads/ and rerun.' >&2
  exit 1
fi
EDGE='/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge'
if [ ! -x "$EDGE" ]; then
  echo 'Microsoft Edge is required in /Applications. Install it and rerun.' >&2
  exit 1
fi
python3.11 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m playwright install chromium
.venv/bin/python mac_setup.py
printf '\nInstalled. Launch with: bash run_mac.sh\n'
