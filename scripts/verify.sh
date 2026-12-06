#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
python_command="${LIMITDESK_PYTHON:-python3}"
"$python_command" -m pytest -q
NEXT_TELEMETRY_DISABLED=1 pnpm --dir web build
"$python_command" -m scripts.smoke
if [[ "${LIMITDESK_BROWSER:-0}" == "1" ]]; then
  pnpm --dir web test
fi
