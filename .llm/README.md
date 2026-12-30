# FMStar LLM Layer

طبقة تنظيم إعدادات OmniRoute وقوالب prompts للاستخدام من أدوات التطوير. هذه الملفات لا تنفذ طلبات الشبكة وحدها؛ التنفيذ الفعلي في Cloudflare Worker عبر `callOmniRoute`.

## المزود الافتراضي
`.llm/providers.json` يعرّف OmniRoute كمزود وحيد:
- Base URL من `OMNIROUTE_URL`.
- Bearer token من `OMNIROUTE_API_KEY`.
- النموذج `auto`.
- المسار `/v1/chat/completions`.

تبقى placeholders كما هي في Git. لا تضع قيمة فعلية أو تنسخ ملف أسرار إلى المستودع.

## قوالب جاهزة
- `prompts/poem-ar.md`: قصيدة عربية مع اللهجة وعدد الأبيات.
- `prompts/song-ar.md`: كلمات أغنية مع بنية المقاطع واللازمة.
- `prompts/text-ar.md`: نص عربي عام مع نوع النص والجمهور والطول.

استبدل متغيرات القالب مثل `{{prompt}}` و`{{dialect}}` قبل إرسال النص إلى API.

## طلب API متوافق مع Worker
```bash
curl -X POST https://fmstar-claude.samanatalie3.workers.dev/api/v1/studio/generate \
  -H "Content-Type: application/json" \
  -d '{"tool":"poetry","prompt":"الأمل","dialect":"الفصحى","verses":4}'
```
يرجع Worker قبول المهمة ورقم `task_id` (HTTP 202). اقرأ النتيجة من `GET /api/v1/tasks/<task_id>`.

## حدود الطبقة
- لا يوجد هنا SDK أو عميل HTTP مستقل.
- لا تستخدم هذا الملف لتجاوز Worker أو استدعاء مزود ذكاء اصطناعي مباشر.
- OmniRoute هو المسار الموحد للمهام النصية؛ مسار الفيديو منفصل حالياً وHF placeholder.
