# ملف مهام بناء مشروع FMStar

## 1. الجسر والربط الأساسي
- [x] تجهيز جسر الربط (`scripts/ai_bridge.py` و`scripts/cli_anything_bridge.sh`) مع دعم السقوط المرن (`studio-local`) وOmniRoute / متغيرات البيئة
- [x] الدفع إلى مستودع `fefeana/FMStar-` على فرع `main` (Commit `56E326F` وPR #4 `daff00b`)
- [ ] التحقق من اتصال `scripts/check_omniroute_live.py` واستقرار نقطة الفحص `/api/v1/health` *(نقطة `/api/v1/health` مستقرة وتعمل؛ يتبقى فقط تحديث `OMNIROUTE_API_KEY` في لوحة Render لأن `omniroute-1fuz.onrender.com` يعيد `HTTP 401`)*
- [x] توحيد أمر البدء بين `render.yaml` و`Dockerfile` و`Procfile` بدون تعارض (`python3 server_3000.py` على Python `3.11`)

## 2. الواجهة والتشغيل
- [x] ربط الواجهة الأمامية بالخادم عبر `API_BASE_URL` واضح بدل المسارات النسبية فقط (`index.html` و`agent_chat.html` عبر `window.API_BASE_URL` / `window.FMSTAR_API_BASE_URL` و`fmstarApiUrl`)
- [x] إتاحة معاينة النتائج داخل الاستوديو قبل التنزيل (`#fmstar-live-preview` للنص ومشغّل `<audio controls>` للصوت قبل تفعيل التنزيل)

## 3. الميزات والأمان والرفع النهائي
- [x] استكمال مسارات التوليد الصوتية والنصية وربطها بالجسر والمزودين (`POST /api/v1/audio/generate` وربط `studio-audio-bridge.js` وإصلاح مسار الحفظ النسبي في `song_engine.py`)
- [x] التأكد من خلو الكود من أي أسرار ثابتة مكشوفة واعتماد متغيرات البيئة فقط (إزالة القيمة الافتراضية الثابتة في `backend/fmstar_cloud.py` وتطبيق `secrets.compare_digest` وتقييد CORS وتنظيف القيم الافتراضية)
- [x] اختبار المسارات الرئيسية وحفظ ورفع التحديثات إلى فرع `main` في `fefeana/FMStar-`
