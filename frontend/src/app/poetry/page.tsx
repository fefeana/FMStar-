'use client';
import { useState } from 'react';

export default function PoetryPage() {
  const [topic, setTopic] = useState('');
  const [meter, setMeter] = useState('الطويل');
  const [rhyme, setRhyme] = useState('مرفوعة (الراء)');
  const [poem, setPoem] = useState('');
  const [provider, setProvider] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  const generatePoem = async () => {
    if (!topic.trim()) {
      setError('اكتب فكرة القصيدة أولاً.');
      return;
    }

    setLoading(true);
    setError('');
    setPoem('');
    setProvider('');

    const apiBase = (process.env.NEXT_PUBLIC_FMSTAR_API_BASE_URL || '').replace(/\\/+$/, '');
    try {
      const response = await fetch(`${apiBase}/api/v1/studio/generate`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          prompt: `اكتب قصيدة أصلية عن: ${topic.trim()}\\nالبحر الشعري المطلوب: ${meter}.\\nالقافية: ${rhyme}.`,
          mode: 'قصيدة',
          tool: 'قصيدة',
          agent: 'auto',
        }),
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok || data.ok !== true || data.degraded) {
        throw new Error(data.note || data.error || 'لم يتوفر مزود إنتاج حي. لم نعرض نصاً تجريبياً على أنه قصيدة مولدة.');
      }
      const generated = data.preview || data.result || '';
      if (!generated.trim()) throw new Error('لم يرجع المزود نصاً صالحاً.');
      setPoem(generated);
      setProvider(data.provider || '');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'تعذر الاتصال بمحرك الشعر.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-neutral-950 text-white p-6 md:p-12">
      <div className="max-w-3xl mx-auto space-y-6">
        <h1 className="text-3xl font-bold text-amber-400 flex items-center gap-2">
          🖋️ قسم الشعر والأدب الموزون
        </h1>
        <p className="text-neutral-400">
          يرسل فكرة القصيدة إلى بوابة FMStar وOmniRoute؛ لا يعرض قصيدة ثابتة عند تعطل المزود.
        </p>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div>
            <label className="block text-sm text-neutral-400 mb-1">اختر البحر الشعري:</label>
            <select
              value={meter}
              onChange={(e) => setMeter(e.target.value)}
              className="w-full p-3 rounded-xl bg-neutral-900 border border-neutral-800 text-white focus:border-amber-500"
            >
              <option value="الطويل">بحر الطويل</option>
              <option value="الكامل">بحر الكامل</option>
              <option value="البسيط">بحر البسيط</option>
              <option value="الخفيف">بحر الخفيف</option>
            </select>
          </div>
          <div>
            <label className="block text-sm text-neutral-400 mb-1">نوع القافية:</label>
            <input
              type="text"
              value={rhyme}
              onChange={(e) => setRhyme(e.target.value)}
              className="w-full p-3 rounded-xl bg-neutral-900 border border-neutral-800 text-white focus:border-amber-500"
            />
          </div>
        </div>

        <textarea
          value={topic}
          onChange={(e) => setTopic(e.target.value)}
          placeholder="اكتب فكرة القصيدة هنا..."
          className="w-full h-32 p-4 rounded-xl bg-neutral-900 border border-neutral-800 text-white focus:border-amber-500"
        />

        <button
          onClick={generatePoem}
          disabled={loading || !topic.trim()}
          className="w-full py-3 rounded-xl bg-amber-500 text-neutral-950 font-bold hover:bg-amber-400 transition disabled:opacity-50"
        >
          {loading ? 'يتصل بمحرك الشعر...' : 'توليد القصيدة ✨'}
        </button>

        {error && (
          <div role="alert" className="p-4 rounded-xl bg-red-950/40 border border-red-500/30 text-red-200">
            {error}
          </div>
        )}

        {poem && (
          <div className="p-6 rounded-xl bg-neutral-900 border border-amber-500/30 whitespace-pre-line text-lg text-amber-100 font-serif">
            {poem}
            {provider && <p className="mt-4 text-xs text-neutral-400">المحرك: {provider}</p>}
          </div>
        )}
      </div>
    </div>
  );
}
