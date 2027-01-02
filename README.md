# FMStar

منصة لإنشاء محتوى عربي: شعر، نصوص، كلمات أغانٍ، وتجارب فيديو. الواجهة منشورة عبر GitHub Pages، وواجهة API تعمل على Cloudflare Workers.

## البنية الحالية
- `index.html`: واجهة FMStar.
- `worker/index.js`: API على Cloudflare Workers.
- **OmniRoute**: بوابة الذكاء الاصطناعي الوحيدة لمهام النص والشعر والأغاني.
- **Supabase**: تخزين مهام التوليد في `fmstar_tasks`.
- **Cloudflare KV**: rate limiting عبر `FMSTAR_KV`.
- **خط إنتاج الفيلم**: تمت إضافة طابور مهام دائم في Supabase، عامل إنتاج متسلسل في Render، توليد مشهد لكل لقطة في السيناريو عبر OmniRoute، توليد موسيقى وكلمات أصلية، تنزيل الأصول، توحيد المشاهد بواسطة FFmpeg، دمج الصوت، فحص فك ترميز MP4، ورفعه إلى Supabase Storage برابط موقّع لمدة 7 أيام. يحتاج التشغيل إلى تطبيق migration وضبط الأسرار والمتغيرات الموضحة أدناه.
- **AI Studio Orchestrator v1**: مخطط المخرج الإبداعي، ذاكرة الاستمرارية في KV، مراحل الإنتاج، وفحص أولي لبيانات ملفات الوسائط.

## روابط التشغيل
- Worker Health: https://fmstar-claude.samanatalie3.workers.dev/health
- OmniRoute Models: https://omniroute-1fuz.onrender.com/v1/models
- GitHub Pages: https://fefeana.github.io/FMStar-/

## التطوير مع الوكلاء

### Claude Code
ثبّت Claude Code وسجّل الدخول وفق تعليماته الرسمية، ثم من جذر المستودع:
```bash
cd FMStar-
claude
```
يقرأ Claude تعليمات المشروع من `.claude/CLAUDE.md`، وأوامر المشروع من `.claude/commands/`. إعداد MCP المشترك في `.mcp.json`.

### Gemini CLI
ثبّت Gemini CLI وسجّل الدخول، ثم:
```bash
cd FMStar-
gemini
```
إعدادات MCP الخاصة به في `.gemini/settings.json`، وتعليمات المشروع في `GEMINI.md`.

### CLI-Anything
ثبّت الأداة بإتباع وثائق إصدارها، ثم من جذر المستودع:
```bash
cd FMStar-
cli-anything run
```
راجع `.cli-anything/config.yaml` و`.cli-anything/README.md`. دعم مخطط الأوامر وسياسات allow/deny يعتمد على إصدار CLI-Anything والـ runner المستخدم؛ لا تعتبر ملف YAML وحده حاجزاً أمنياً.

### Google Antigravity IDE
افتح مجلد المستودع `FMStar-` في Antigravity IDE. مرجع إعداد المشروع موجود في `.antigravity/project.json`.

### أوامر مختصرة اختيارية (Shell aliases)
أضف الأسطر التالية إلى ملف إعداد shell لديك إذا رغبت:
```bash
alias fmstar-health='curl -fsS https://fmstar-claude.samanatalie3.workers.dev/health'
alias fmstar-omni='curl -fsS https://omniroute-1fuz.onrender.com/v1/models'
alias fmstar-log='git log --oneline -5'
```

## MCP Servers
ملف `.mcp.json` يعرّف Cloudflare وGitHub وSupabase وFilesystem. خادم GitHub يستخدم endpoint الرسمي المستضاف `https://api.githubcopilot.com/mcp` بدلاً من حزمة npm القديمة المتوقفة. ضع القيم في متغيرات بيئة جهازك فقط:
- `CLOUDFLARE_API_TOKEN`
- `GITHUB_PERSONAL_ACCESS_TOKEN`
- `SUPABASE_ACCESS_TOKEN`

Supabase MCP مضبوط على المشروع الحالي وبوضع read-only كبداية. راجع صلاحيات كل خادم قبل تفعيل عمليات الكتابة. لا تحفظ الرموز في المستودع.

## متغيرات Cloudflare
**Cloudflare Worker variables:** `SUPABASE_URL`, `SUPABASE_PUBLISHABLE_KEY` (public), `OMNIROUTE_URL`, `OMNIROUTE_MUSIC_MODEL`, `OMNIROUTE_VIDEO_MODEL`, `FMSTAR_RENDER_URL` (actual Render backend URL). يمكن أن تكون القيم نموذجاً مفعّلاً أو اسم combo مُعدّاً داخل OmniRoute؛ كتالوجا الموسيقى والفيديو يُقرآن من OmniRoute للتحقق. لا تختاري مزوداً مدفوعاً لمجرد ظهوره في أمثلة الوثائق.

**Cloudflare Worker secrets:** `SUPABASE_SERVICE_KEY`, `OMNIROUTE_API_KEY`, `FMSTAR_RENDER_TOKEN`.

**Render backend variables/secrets:** `SUPABASE_URL`, `SUPABASE_SERVICE_KEY`, `FMSTAR_RENDER_TOKEN`, `OMNIROUTE_BASE_URL`, `OMNIROUTE_API_KEY`, `OMNIROUTE_MUSIC_MODEL`, `OMNIROUTE_VIDEO_MODEL`, `SUPABASE_FILM_BUCKET=fmstar-videos`.

**KV Binding:** `FMSTAR_KV`.

**Database setup:** Review and manually apply `supabase/migrations/202701020001_fmstar_film_jobs.sql` before submitting a full-film job.

## API سريع
إنشاء مهمة شعر:
```bash
curl -X POST https://fmstar-claude.samanatalie3.workers.dev/api/v1/studio/generate \
  -H "Content-Type: application/json" \
  -d '{"tool":"poetry","prompt":"اكتب قصيدة عن الأمل","dialect":"الفصحى","verses":4}'
```
يُرجع الطلب HTTP 202 مع `task_id`. استخدم `GET /api/v1/tasks/<task_id>` لمتابعة الحالة والنتيجة.

المسارات:
- `GET /health`
- `POST /api/v1/studio/plan` — إنشاء الخطة الإبداعية.
- `POST /api/v1/studio/music` — طلب توليد موسيقى فعلية.
- `POST /api/v1/studio/video` — طلب توليد لقطة فيديو فعلية.
- `GET /api/v1/studio/media/:id` — قراءة حالة الطلب المخزنة.
- `GET /api/v1/studio/capabilities` — فحص كتالوج OmniRoute وحالة إعداد نماذج الوسائط.
- `POST /api/v1/studio/generate`
- `GET /api/v1/tasks/:id`
- `POST /api/v1/bridge/run`
- `POST /api/generate` (legacy)

## قواعد المساهمة والأمان
1. كل commit على `main` فقط.
2. لا مفاتيح أو tokens أو ملفات `.env` في Git.
3. OmniRoute هو بوابة LLM الوحيدة؛ لا تضف استدعاء Gemini/Claude مباشر إلى Worker.
4. لا تستخدم `git push --force` أو أوامر حذف جماعي أو إسقاط جداول.
5. Workers Builds ينشر تلقائياً من `main`; تحقق من نتيجة البناء و`/health` بعد كل تغيير.
6. لا تعتبر placeholder الفيديو تكاملاً حقيقياً.

## 📌 For AI Agents
اقرأ `PROJECT_STATE.md` أولاً قبل أي مهمة.

## 🧪 Local Agents (للكمبيوتر)
- `scripts/agents.sh` — تشغيل Claude/Gemini عبر OmniRoute
- `scripts/orchestrate.py` — Orchestration
- `.env.agents.example` — الإعدادات
