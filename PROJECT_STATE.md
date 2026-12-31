# FMStar — Project State (Memory File)

## 🎯 الهدف
منصة توليد محتوى عربي (شعر/أغاني/فيديو) — مجانية

## 🧭 المعمارية
User → GitHub Pages → Cloudflare Worker → OmniRoute → AI Provider
                    ↓              ↓
                KV (rate)    Supabase (tasks)

## 🔗 الروابط
- GitHub: https://github.com/fefeana/FMStar-
- Worker: https://fmstar-claude.samanatalie3.workers.dev
- OmniRoute: https://omniroute-1fuz.onrender.com
- Frontend: https://fefeana.github.io/FMStar-/
- Supabase: https://aweubakanfgmmbrcedir.supabase.co

## 📂 الملفات الأساسية
- worker/index.js — Worker (OmniRoute + Supabase + KV)
- wrangler.toml — الإعدادات (KV + vars + observability)
- index.html — الواجهة
- PROJECT_STATE.md — هذا الملف

## 🔑 المتغيرات (Cloudflare)
Secrets: SUPABASE_SERVICE_KEY, OMNIROUTE_API_KEY
Variables: SUPABASE_URL, OMNIROUTE_URL, HF_SPACE_URL=placeholder, VIBEVOICE_SPACE_URL=placeholder
Binding: FMSTAR_KV → FMSTAR-KV → id d6fc367f93e848c09a895b367f4001b3

## 🎯 المسارات
- GET  /health
- POST /api/v1/studio/generate
- GET  /api/v1/tasks/:id
- POST /api/v1/bridge/run
- POST /api/generate

## 🚧 الحالة
- ✅ Worker code موجود في المستودع
- ✅ إعدادات KV وSupabase معرفة في wrangler.toml (هذا لا يثبت اتصال الموارد الحي)
- ⚠️ /health تعذر الوصول إليه سابقاً مع NXDOMAIN؛ لم يُثبت نجاح الفحص الحي
- ℹ️ آخر رأس main تم التحقق منه عند إعداد هذا الملف: 8526e37ec6ea3321dda798cb8d013d322b2c199e

## 📜 قواعد
1. لا مفاتيح في الكود
2. كل commit على main
3. Workers Builds ينشر تلقائياً
4. لا تبدأ من الصفر — راجع الحالة أولاً

## 👤 المستخدم
- تلفون فقط (لا Terminal)
- يستخدم ChatGPT للتنفيذ

## 🚀 التالي
1. حل /health
2. اختبار OmniRoute
3. أول قصيدة عربية
