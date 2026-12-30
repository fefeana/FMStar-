# CLI-Anything مع FMStar

هذا الدليل يوضح إعداد CLI-Anything للعمل على مستودع `fefeana/FMStar-` مع احترام الفرع `main` وقواعد السلامة.

## الإعداد
1. ثبّت CLI-Anything بالطريقة الرسمية المناسبة لإصدار الأداة لديك.
2. افتح جذر المستودع `FMStar-`.
3. راجع `.cli-anything/config.yaml` وتأكد أن متغيرات البيئة المطلوبة متاحة في جلسة الطرفية.
4. لا تنسخ مفاتيح API إلى ملفات المشروع أو سجل Git.

## أوامر المشروع المعرفة في الإعداد

### الفحص
```bash
curl -s https://fmstar-claude.samanatalie3.workers.dev/health
curl -s https://omniroute-1fuz.onrender.com/v1/models
git status
git log --oneline -5
```

### النشر
النشر الإنتاجي المعتمد يتم تلقائياً بواسطة Cloudflare Workers Builds عند تحديث `main`. أمر empty commit التالي مجرد trigger لإعادة البناء عند الحاجة:
```bash
git commit --allow-empty -m "chore: trigger rebuild"
git push origin main
```

## قواعد الأمان
- لا تستخدم `rm -rf` أو `git push --force` أو أوامر حذف جداول قاعدة البيانات.
- اطلب تأكيداً بشرياً قبل deploy أو drop أو delete.
- راجع diff و`git status` قبل كل commit.
- لا تُشغّل أوامر غير مدرجة في الإعداد دون مراجعة.
- OmniRoute هي بوابة LLM الوحيدة؛ لا تضف مفاتيح مزودين آخرين إلى Worker.

## حدود هذا الملف
`config.yaml` هو ملف إعداد وصفي للمشروع. لا يضمن وحده أن CLI-Anything يفرض allow/deny أو يسجل audit log؛ ذلك يعتمد على إصدار CLI-Anything والـ runner الذي يقرأ هذا المخطط. اختبر دعم هذه المفاتيح في الأداة قبل الاعتماد عليها كحاجز أمني. استخدم صلاحيات نظام التشغيل ومراجعة بشرية كطبقة حماية فعلية.
