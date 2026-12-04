# ذاكرة المشروع (Project Memory)

## نبذة سريعة
- **اسم المشروع:** 
- **الهدف الأساسي:** 
- **بيئة العمل الحالية:** 

## قرارات معمارية تم حسمها
- تقسيم البوابات إلى خطوات واضحة: فحص، موافقة، تنفيذ مقيّد.
- حفظ ملفات التذكير والذاكرة داخل مجلد المهارة بدلاً من جذر المشروع.

## أمور مستبعدة أو غير مرغوبة (لا تقترحها مجدداً)
- عدم تثبيت Hooks تغيّر إعدادات النظام تلقائياً.
- عدم تنفيذ أوامر شل غير مصرّح بها أو خارج قائمة التطوير المعروفة.

## ملخص آخر جلسة (Handover)
- **آخر ما أُنجز:** 
- **الخطوة التالية:** 

## تحديث مسجل (2026-11-24)
- **الحالة:** تمت إضافة ملفات ذاكرة مهارة `unlazy-safe` وتحديث `ai_service` إلى الإصدار `1.7` (المرجع: `8741bbe`).

## تصحيحات المستودع المعتمدة (2026-11-24)
- **المستودع الصحيح:** `fefeana/FMStar-` (بشرطة في النهاية).
- **المفاتيح:** الاعتماد على مفاتيح OmniRoute المخزنة في السيرفر مباشرة دون تكرارها في GitHub Secrets.
- **مسار التشغيل:** `.github/workflows/fmstar-remote.yml` يمرر أوامر `/fmstar` من القضية `#5` إلى السيرفر.

## المرحلة B — المخطط المعماري (2026-11-24)
- **الحالة:** تم إنشاء ملف `FMSTAR_ARCHITECTURE.md` واعتماد خطة الملفات التدريجية قبل تعديل الكود الفعلي.
- **الخطوة التالية:** البدء بتنفيذ خطوات خطة الملفات واحدة تلو الأخرى حسب الأولوية.

## ميزات الاستوديو المتكاملة (2026-11-24)
- **الهدف:** إضافة السرعة، التحديث، التعلم التلقائي، والشفاء الذاتي ليعمل الاستوديو بسلاسة واحترافية.
- **التنفيذ:** إضافة `fmstarStudioEngine` في `index.html` مع كاش سريع مؤقت، إعادة محاولة ذكية، وتبديل تلقائي بين المسارات عند تعثر أحدها.

## تحديث مسجل (2026-11-24)
- **الحالة:** اكتملت بوابة `/api/v1/studio/generate` و`/api/v1/tasks` وضبط CORS لـ `https://fefeana.github.io`، وتوثيق النشر المجاني ومتغيرات البيئة (`DEPLOYMENT_NO_CARD.md`, `ENVIRONMENT_VARIABLES.md`)، واختبارات `tests/test_fmstar_studio.py` (5/5 ناجحة)، وربط `fmstarGenerateAndPreview` بـ `fmstarStudioEngine` (المرجع: `dd16e59`).
- **الواجهة والربط البعيد:** تم ربط أزرار التوليد والمعاينة والتنزيل في `index.html` عبر `fmstarWireStudioUI`، وتحديث `.github/workflows/fmstar-remote.yml` لـ `fefeana/FMStar-` (بتمرير آمن عبر `env` و`jq`)، وإضافة أداة الفحص الحي `scripts/check_omniroute_live.py`.

## تحديث مسجل (2026-11-24)
- **الحالة:** تم تفعيل القضية `#3` (`FMStar Remote Control`) في `fefeana/FMStar-` وربطها بـ `.github/workflows/fmstar-remote.yml` (المرجع: `e3eb3b4`)، واكتمل تشغيل `/fmstar` عبر GitHub Actions بنجاح (`conclusion: success`، رقم التشغيل `45532803950`).

## تحديث ختامي (2026-11-24)
- **الحالة:** تم توحيد نشر GitHub Pages عبر `.github/workflows/pages.yml` (مع إزالة `deploy.yml` المكرر)، وربط أزرار التوليد الإضافية في `index.html` بـ `fmstarGenerateAndPreview` عبر `fmstarBindAllStudioButtons`، والتحقق الحي عبر `scripts/check_omniroute_live.py` واختبارات الوحدة.

## تحديث مسجل (2026-11-24)
- **الحالة:** تمت إضافة إعدادات خدمة `MCP` وربط النسر / `AI Superstars` صراحة في `render.yaml` (`MCP_ENABLED`, `MCP_EAGLE_SUPERSTARS`, `MCP_SERVER_URL`) مع الحفاظ على `sync: false` للقيم الحساسة.

## تحديث مسجل (2026-11-26)
- **الحالة:** اعتماد الرابط `https://fmstar-ai-studio.onrender.com` في `index.html` و`scripts/check_omniroute_live.py` و`.github/workflows/fmstar-remote.yml` و`ALLOWED_ORIGINS`، ومزامنة `backend/server_3000.py` مع `server_3000.py` الجذري لتفعيل `/api/v1/studio/generate`، وإضافة زر الصورة المرجعية (`#fmstar-ref-image-input`) في `index.html`.

## ربط الوكلاء المتعددين (Claude + Gemini + ChatGPT)
- التوجيه: الاعتماد على جسر `scripts/ai_bridge.py` و`scripts/cli_anything_bridge.sh` (`CLI-Anything` / `OmniRoute` / مفاتيح البيئة / السقوط المرن `studio-local`) للربط المجاني المباشر دون إيقاف الخادم عند غياب مفاتيح API الخارجية أو أدوات CLI داخل المشروع.
- التحسينات والإصلاحات المنفذة (`2026-12-03`): ربط `/api/v1/bridge/run` و`/api/v1/bridge/status` و`/api/v1/bridge/audit` في `server_3000.py` ومزامنتها مع `backend/server_3000.py`، وإضافة محدد الوكيل `#fmstar-agent-select` في `index.html` مع منع الازدواج على `#generateBtn` ومنع تخزين الاستجابات المتدهورة في الكاش، وإغلاق ثغرة Path Traversal في `/api/creations/batch-download` وتحصين `Content-Length` وحساب إزاحات `export-pdf` ديناميكياً.

## اعتماد اسم المستودع الصافي (2026-12-04)
- المستودع: `fefeana/FMStar-`.

