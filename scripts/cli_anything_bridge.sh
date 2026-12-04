#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
export OMNIROUTE_BASE_URL="${OMNIROUTE_BASE_URL:-http://localhost:20128}"

echo "Project root: ${PROJECT_ROOT}"
echo "OmniRoute URL: ${OMNIROUTE_BASE_URL}"

if [ "$#" -eq 0 ]; then
  python3 "${PROJECT_ROOT}/scripts/ai_bridge.py" --health
elif [ "$1" = "--run" ] && [ "$#" -eq 1 ]; then
  python3 "${PROJECT_ROOT}/scripts/ai_bridge.py" --run "فحص جسر CLI-Anything"
else
  python3 "${PROJECT_ROOT}/scripts/ai_bridge.py" "$@"
fi

