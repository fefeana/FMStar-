---
description: اختبار قصيدة عربية عبر API
---
curl -X POST https://fmstar-claude.samanatalie3.workers.dev/api/v1/studio/generate \
  -H "Content-Type: application/json" \
  -d '{"tool":"poetry","prompt":"اكتب قصيدة عن الأمل","dialect":"الفصحى","verses":4}'
