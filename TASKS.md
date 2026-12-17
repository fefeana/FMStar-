# ملف مهام بناء مشروع FMStar

## 1. الجسر والربط الأساسي
- [x] تجهيز جسر الربط (`scripts/ai_bridge.py` و`scripts/cli_anything_bridge.sh`) مع دعم السقوط المرن (`studio-local`) وOmniRoute / متغيرات البيئة
- [x] الدفع إلى مستودع `fefeana/FMStar-` على فرع `main` (Commit `56E326F`)
- [ ] التحقق من اتصال `scripts/check_omniroute_live.py` واستقرار نقطة الفحص `/api/v1/health` *(نقطة `/api/v1/health` مستقرة؛ يتبقى تحديث `OMNIROUTE_API_KEY` في Render لأن `omniroute-1fuz.onrender.com` يعيد `HTTP 401`)*
- [x] توحيد أمر البدء بين `render.yaml` و`Dockerfile` و`Procfile` بدون تعارض (`python3 server_3000.py` على Python `3.11`)

## 2. الواجهة والتشغيل
- [x] ربط الواجهة الأمامية بالخادم عبر `API_BASE_URL` واضح بدل المسارات النسبية فقط *(مُنفّذ في `FMStar--v2` عبر `FMSTAR_API_BASE_URL` و`fmstarApiUrl` في `index.html` و`API_BASE` في `agent_chat.html`)*
- [x] إتاحة معاينة النتائج داخل الاستوديو قبل التنزيل *(مُنفّذ في `FMStar--v2` داخل `index.html` للمعاينة النصية والصوتية قبل التنزيل)*

## 3. الميزات والأمان والرفع النهائي
- [ ] استكمال مسارات التوليد الصوتية والنصية وربطها بالجسر والمزودين *(مسار `/api/v1/studio/generate` مربوط بـ OmniRoot/OmniRoute، بينما `song_engine.py` و`poetry_engine.py` يُعيدان `None` عمداً دون صوت وهمي، ولم يُنقل `/api/v1/audio/generate` أو `studio-audio-bridge.js` إلى `FMStar--v2`)*
- [x] التأكد من خلو الكود من أي أسرار ثابتة مكشوفة واعتماد متغيرات البيئة فقط (إزالة القيمة الافتراضية الثابتة في `backend/fmstar_cloud.py` وتطبيق `secrets.compare_digest` وتقييد CORS وتنظيف القيم الافتراضية في `app.py` و`backend/app.py`)
- [ ] اختبار المسارات الرئيسية وحفظ ورفع التحديثات إلى فرع `FMStar--v2` في `fefeana/FMStar-` *(تحديث `tests/test_fmstar_studio.py` مؤجّل للمراجعة، ولا تعديل على `main`)*
