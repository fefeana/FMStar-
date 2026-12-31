#!/usr/bin/env bash
set -euo pipefail
if [ -f .env.agents ]; then set -a; source .env.agents; set +a; fi
export OMNIROUTE_URL="${OMNIROUTE_URL:-https://omniroute-1fuz.onrender.com}"
export ANTHROPIC_BASE_URL="${OMNIROUTE_URL}/v1"
export ANTHROPIC_AUTH_TOKEN="${OMNIROUTE_API_KEY:-no-key}"
export GOOGLE_GEMINI_BASE_URL="${OMNIROUTE_URL}/v1"
export GOOGLE_GEMINI_API_KEY="${OMNIROUTE_API_KEY:-no-key}"
case "${1:-help}" in
  claude)  shift; exec claude "$@" ;;
  gemini)  shift; exec gemini "$@" ;;
  health)  curl -sSf "${OMNIROUTE_URL}/v1/models" | head -20 ;;
  status)  curl -sSf "https://fmstar-claude.samanatalie3.workers.dev/health" ;;
  deploy)  git commit --allow-empty -m "chore: rebuild" && git push origin main ;;
  *) echo "Usage: $0 {claude|gemini|health|status|deploy}"; exit 1 ;;
esac
