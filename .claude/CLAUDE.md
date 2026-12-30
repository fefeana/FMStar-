# FMStar — دليل Claude Code

## 1. تعريف المشروع
FMStar منصة لإنشاء محتوى عربي: شعر، نصوص، كلمات أغانٍ، وطلبات فيديو. المستودع: `fefeana/FMStar-`، والفرع المعتمد `main`.

## 2. المعمارية الحالية
- **Frontend:** `index.html` منشور عبر GitHub Pages.
- **API:** `worker/index.js` يعمل على Cloudflare Workers.
- **LLM Gateway:** OmniRoute هو بوابة الذكاء الاصطناعي الوحيدة للنص والشعر والأغاني عبر `POST /v1/chat/completions` مع `model: "auto"`.
- **Database:** Supabase REST API لتخزين المهام ونتائجها في جدول `fmstar_tasks`.
- **Rate limit:** Cloudflare KV عبر binding باسم `FMSTAR_KV`.
- **Video:** مسار HF Space موجود، لكن عنوانه placeholder حتى إعداد مزود فيديو فعلي. لا تدّعِ أن توليد الفيديو يعمل قبل اختباره.

## 3. المسارات الفعلية في Worker

| Method | Path | الوظيفة |
|---|---|---|
| GET | `/health` | حالة إعدادات Worker دون كشف الأسرار |
| POST | `/api/v1/studio/generate` | إنشاء مهمة توليد؛ يعيد HTTP 202 و`task_id` |
| GET | `/api/v1/tasks/:id` | قراءة حالة المهمة ونتيجتها |
| POST | `/api/v1/bridge/run` | alias لمسار التوليد |
| POST | `/api/generate` | مسار legacy للتوليد |

### مثال طلب توليد
```json
{
  "tool": "poetry",
  "prompt": "اكتب قصيدة عن الأمل",
  "dialect": "الفصحى",
  "verses": 4
}
```

### شكل الاستجابة الأولية
```json
{
  "ok": true,
  "task_id": "<uuid>",
  "status": "pending",
  "tool": "poetry",
  "message": "Task accepted"
}
```

استعلم عن النتيجة باستخدام `GET /api/v1/tasks/<task_id>`. الحالات المتوقعة تتضمن `pending` و`processing` و`done` و`failed`.

## 4. إعدادات البيئة

### Cloudflare Variables
- `SUPABASE_URL`
- `OMNIROUTE_URL`
- `HF_SPACE_URL` — placeholder حتى إعداد فيديو حقيقي.

### Cloudflare Secrets
- `SUPABASE_SERVICE_KEY`
- `OMNIROUTE_API_KEY`
- `HF_TOKEN` — فقط إذا كان HF Space الخاص يتطلب مصادقة.

### Bindings
- `FMSTAR_KV` — Cloudflare KV namespace.

لا تضع القيم الفعلية أو ملفات `.env` أو رموز الوصول في Git. استخدم متغيرات بيئة الجهاز محلياً وCloudflare Secrets للإنتاج.

## 5. التشغيل والاختبار والنشر
```bash
# تشغيل Claude Code داخل جذر المستودع
claude

# فحص Worker
curl -fsS https://fmstar-claude.samanatalie3.workers.dev/health

# فحص قائمة نماذج OmniRoute (قد يتطلب Authorization حسب إعداد الخادم)
curl -fsS https://omniroute-1fuz.onrender.com/v1/models

# النشر المعتمد: Workers Builds يتابع main تلقائياً
git push origin main
```

لا تستخدم `wrangler deploy` كمسار نشر بديل إلا إذا تقرر ذلك صراحةً؛ المسار المعتمد هو Workers Builds المرتبط بـ `main`.

## 6. قرارات معمارية ملزمة
1. OmniRoute هو بوابة LLM الوحيدة؛ لا تضف استدعاءات مباشرة إلى Gemini أو Claude داخل Worker.
2. لا تخترع مسارات أو نماذج أو صيغ API غير موثقة؛ افحص العقد الفعلي أولاً.
3. لا تحوّل placeholder الفيديو إلى ادعاء تكامل فعلي.
4. لا تغيّر الواجهة أو ملفات النشر عند العمل على إعدادات الوكلاء.

## 7. قواعد العمل
- لا مفاتيح أو أسرار في الكود أو commits.
- كل commit على `main` فقط، برسالة واضحة ومحددة.
- النشر تلقائي عبر Workers Builds.
- افحص `git status` وdiff قبل الالتزام.
- لا تستخدم force push أو reset --hard أو حذفاً جماعياً.
- حافظ على الملفات القائمة؛ لا تستبدل ملفات خارج نطاق المهمة.

## 8. مهام متكررة
- **إضافة tool:** حدّث التحقق من tool، وبناء prompt عند الحاجة، ومعالجة النتيجة، ثم أضف اختباراً موثقاً.
- **إصلاح route:** راجع routing في `worker/index.js`، وطرق HTTP، والتحقق من المدخلات، وشكل الاستجابة، ثم اختبر المسار.
- **النشر:** نفّذ فحوصات محلية، commit على `main`، ثم راقب Workers Builds وافحص `/health`.
- **تعديل MCP:** حدّث `.mcp.json` مع إبقاء القيم الحساسة placeholders فقط.
