# FMStar — دليل Claude Code

## المشروع
منصة توليد محتوى عربي (شعر، نص، أغاني، فيديو) عبر OmniRoute.

## البنية
- worker/index.js — Cloudflare Worker (API)
- wrangler.toml — الإعدادات
- index.html — الواجهة (GitHub Pages)
- worker/ — كود الـ Worker

## المتغيرات البيئية (Cloudflare)
- SUPABASE_URL (Variable)
- SUPABASE_SERVICE_KEY (Secret)
- OMNIROUTE_URL (Variable)
- OMNIROUTE_API_KEY (Secret)
- HF_SPACE_URL (Variable — placeholder)
- VIBEVOICE_SPACE_URL (Variable — placeholder)
- FMSTAR_KV (KV Binding)

## المسارات (Endpoints)
- GET /health — فحص الصحة
- POST /api/v1/studio/generate — توليد
- GET /api/v1/tasks/:id — حالة المهمة
- POST /api/v1/bridge/run — alias
- POST /api/generate — legacy

## أوامر الاختبار
```sh
curl https://fmstar-claude.samanatalie3.workers.dev/health
```

## قواعد
- لا مفاتيح في الكود أبداً.
- OmniRoute هو بوابة الذكاء الاصطناعي الوحيدة؛ لا تستدعِ Gemini أو Claude مباشرة.
- كل commit على main فقط.
- النشر تلقائي عبر Workers Builds.
- HF Space وVibeVoice placeholders مؤقتة حتى اعتماد تكامل فيديو فعلي.
