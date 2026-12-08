#!/usr/bin/env bash
# Safe branch push helper. Authentication must already be configured with gh or git.
set -euo pipefail

TARGET_BRANCH="${1:-FMStar--v2}"
if [[ "$TARGET_BRANCH" != "FMStar--v2" ]]; then
  echo "رفض الرفع: هذا المستودع يعتمد FMStar--v2 للتطوير؛ main محمي من هذا السكربت."
  exit 1
fi

if ! git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  echo "Run this script from inside the FMStar Git working tree."
  exit 1
fi

CURRENT_BRANCH="$(git branch --show-current)"
if [[ "$CURRENT_BRANCH" != "$TARGET_BRANCH" ]]; then
  echo "رفض الرفع: الفرع الحالي ($CURRENT_BRANCH) لا يطابق الفرع المطلوب ($TARGET_BRANCH)."
  exit 1
fi

if ! git diff --cached --quiet; then
  echo "هناك تغييرات staged غير ملتزمة. أنشئ commit وراجعه أولاً."
  exit 1
fi

echo "Pushing the existing HEAD to origin/$TARGET_BRANCH (no token arguments, no auto-commit)."
git push origin "HEAD:$TARGET_BRANCH"
