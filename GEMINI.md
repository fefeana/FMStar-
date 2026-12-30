# FMStar — دليل Gemini CLI

## المشروع والمعمارية
FMStar منصة محتوى عربي. المستودع `fefeana/FMStar-` والفرع المعتمد `main`.
- الواجهة: `index.html` عبر GitHub Pages.
- API: `worker/index.js` على Cloudflare Workers.
- LLM: OmniRoute هو البوابة الوحيدة للنص والشعر والأغاني عبر `/v1/chat/completions` وmodel=`auto`.
- التخزين: Supabase REST API في جدول `fmstar_tasks`.
- تحديد المعدل: Cloudflare KV binding باسم `FMSTAR_KV`.
- الفيديو: HF Space placeholder حالياً؛ لا تفترض أن الفيديو الفعلي متاح.

## المسارات الفعلية
| Method | Path | الاستخدام |
|---|---|---|
| GET | `/health` | فحص إعداد Worker |
| POST | `/api/v1/studio/generate` | إنشاء مهمة (HTTP 202) |
| GET | `/api/v1/tasks/:id` | قراءة الحالة والنتيجة |
| POST | `/api/v1/bridge/run` | alias للتوليد |
| POST | `/api/generate` | legacy |

طلب اختبار:
```bash
curl -X POST https://fmstar-claude.samanatalie3.workers.dev/api/v1/studio/generate \
  -H "Content-Type: application/json" \
  -d '{"tool":"poetry","prompt":"اكتب قصيدة عن الأمل","dialect":"الفصحى","verses":4}'
```
تُعيد الواجهة الأولية `ok` و`task_id` والحالة؛ استعلم بعدها من `/api/v1/tasks/<task_id>`.

## MCP
- إعداد Claude Code المشترك موجود في جذر المشروع: `.mcp.json`.
- إعداد Gemini CLI المحلي للمشروع موجود في `.gemini/settings.json` ويحتوي تعريفات `mcpServers` مباشرة، لأن Gemini CLI يتوقع كائن خوادم وليس مسار ملف كنص.
- المتغيرات الحساسة تُمرر من بيئة الجهاز ولا تُكتب في Git.

## المتغيرات
Cloudflare Variables: `SUPABASE_URL`, `OMNIROUTE_URL`, `HF_SPACE_URL` (placeholder).
Cloudflare Secrets: `SUPABASE_SERVICE_KEY`, `OMNIROUTE_API_KEY`, و`HF_TOKEN` عند الحاجة.
Binding: `FMSTAR_KV`.

## أوامر CLI مفيدة
```bash
gemini
gemini mcp list
curl -fsS https://fmstar-claude.samanatalie3.workers.dev/health
curl -fsS https://omniroute-1fuz.onrender.com/v1/models
git status
git push origin main
```

## قواعد التطوير والأمان
1. لا تضف Gemini أو Claude كمزود مباشر في Worker؛ OmniRoute وحده.
2. لا تضع API keys أو tokens أو ملفات `.env` في المستودع.
3. لا تخترع endpoints أو صيغة API؛ اقرأ كود Worker والوثائق أولاً.
4. كل commit على `main` فقط، ولا تستخدم force push أو destructive reset.
5. Workers Builds ينشر تلقائياً من `main`; لا تفترض نجاح النشر حتى تتحقق من الحالة.
6. حافظ على `worker/index.js` و`wrangler.toml` و`index.html` ما لم تكن المهمة تطلب تعديلها صراحةً.
