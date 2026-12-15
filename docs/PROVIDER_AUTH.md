# مصادقة مزودي FMStar

## قاعدة الأمان
كل مفاتيح الوصول والرموز تبقى في متغيرات بيئة الخادم فقط. لا ترسلها إلى المتصفح، ولا تحفظها في Git، ولا تعرضها في health/status أو السجلات.

## موفرو MCP المعتمدون
| المزود | عنوان MCP | متغير السر في بيئة الخادم | نوع المصادقة |
|---|---|---|---|
| Munsit | https://mcp.munsit.com/mcp | FMSTAR_MUNSIT_MCP_ACCESS_TOKEN | OAuth Bearer access token |
| Video Render | https://video-render.regiq.in/api/mcp | FMSTAR_VIDEO_RENDER_TOKEN | Bearer token من لوحة المزود |

يقبل resolver نطاقات Munsit الرسمية فقط، ونطاق Video Render المحدد فقط، ويرفض HTTP العام أو تغيير المضيف. يمكن تغيير URL فقط داخل قائمة النطاقات المسموحة.

## حالة OAuth في Munsit
Munsit يطلب OAuth وموافقة المستخدم. طبقة المصادقة الحالية تقرأ access token من secret store في الخادم فقط، لكنها لا تنفذ بعد تدفق OAuth التفاعلي أو refresh-token rotation. لا تعتبر Munsit متصلاً حتى يتوفر access token صحيح ويجتاز طلب MCP فعلياً. لا تطلب من المستخدم إرسال token في المحادثة.

التخزين الدائم والآمن لرموز OAuth يتطلب ربط Supabase Auth/قاعدة البيانات أولاً. مخطط Supabase الحالي موجود في المستودع فقط ولم يطبق على مشروع حي؛ لا نكتب رموز OAuth في ملفات Render أو SQLite لأن نظام الملفات هناك مؤقت.

## إعداد بوابة OmniRoot / OmniRoute
الأسماء القياسية الجديدة هي OMNIROOT_BASE_URL وOMNIROOT_API_KEY وOMNIROOT_MODEL.
تقبل طبقة الخادم الأسماء القديمة OMNIROUTE_BASE_URL وOMNIROUTE_API_KEY وOMNIROUTE_MODEL
للتوافق مع خدمات Render الحالية، وتُعطى الأولوية للأسماء OMNIROOT_* عند وجود الاسمين.
يمكن كذلك استخدام OMNIROUTE_CLOUD_URL كاسم قديم لعنوان البوابة فقط.
يجب ضبط هذه المتغيرات في بيئة خدمة FMStar الخلفية، لا في الواجهة الأمامية.
عنوان الخدمة المعروف حالياً هو https://omniroute-1fuz.onrender.com؛ أضف /v1 فقط إذا كان
هذا هو مسار API الذي تتطلبه نسخة البوابة المنشورة.

## حالة الجاهزية
- OmniRoute: يستخدم OMNIROOT_BASE_URL وOMNIROOT_API_KEY في بيئة الخادم، مع دعم الأسماء القديمة للتوافق.
- Munsit: غير متصل حتى OAuth access token وموافقة الحساب.
- Video Render: غير متصل حتى token من لوحة المزود.
- Context7 و21st وGoogle Developer Knowledge أدوات تطوير وتوثيق، وليست محركات إنتاج فيديو.
- Strix أداة فحص أمان؛ لا تمنحها صلاحيات أو أهداف خارج نطاق FMStar.

## متغيرات بيئة إضافية
- FMSTAR_MUNSIT_MCP_URL (اختياري، يجب أن يبقى ضمن نطاقات Munsit الرسمية).
- FMSTAR_MUNSIT_MCP_ACCESS_TOKEN (سر خادمي، OAuth access token).
- FMSTAR_VIDEO_RENDER_MCP_URL (اختياري، ضمن مضيف Video Render المعتمد).
- FMSTAR_VIDEO_RENDER_TOKEN (سر خادمي).
- FMSTAR_FFMPEG_BIN وFMSTAR_FFPROBE_BIN (اختياريان لتحديد مسارات الأدوات).
- FMSTAR_ENABLE_LOCAL_MEDIA_RENDER=true لتفعيل رندر FFmpeg على عامل وسائط مخصص أو بيئة محلية فقط. الافتراضي false لحماية خدمة Render Free الخفيفة من مهام الفيديو الثقيلة.

## MP4 المحلي الاحتياطي
مسار FFmpeg يقبل صورة PNG/JPEG/WebP حتى 5 MiB، وينشئ مقطع H.264 عمودياً 1080×1920 بحركة كاميرا بطيئة. هذا ملف MP4 فعلي، لكنه ليس تحريكاً توليدياً للشخصيات ولا يحتوي على صوت. يجب أن يعمل FFmpeg وffprobe على عامل الوسائط. لا تشغل أعمال فيديو ثقيلة داخل خدمة Render Free إذا تجاوزت مواردها.
