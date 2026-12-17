// studio-audio-bridge.js
// وحدة ربط خفيفة ومستقلة للاستوديو والإنتاج الصوتي على الجوال

export async function generateStudioAudio({
  endpoint,
  text,
  moods = [],
  voice = "warm_baritone",
  speed = 1.0,
  timeoutMs = 45000
}) {
  const cleanText = (text || "").trim();
  const cleanUrl = (endpoint || "").trim();

  if (!cleanText) {
    throw new Error("يرجى إدخال نص أو فكرة قبل التوليد.");
  }

  if (!cleanUrl) {
    throw new Error("يرجى تحديد رابط نقطة التوليد (Endpoint) أولاً.");
  }

  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);

  try {
    const response = await fetch(cleanUrl, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "Accept": "audio/*, application/json"
      },
      signal: controller.signal,
      body: JSON.stringify({
        text: cleanText,
        moods,
        voice,
        speed,
        source: "star-fm-studio"
      })
    });

    if (!response.ok) {
      const errText = await response.text().catch(() => "");
      throw new Error(`فشل الطلب من الخادم (${response.status})${errText ? `: ${errText.slice(0, 120)}` : ""}`);
    }

    const contentType = (response.headers.get("content-type") || "").toLowerCase();

    // إذا أعاد الخادم رابط صوتي داخل JSON
    if (contentType.includes("application/json")) {
      const data = await response.json();
      const audioUrl = data.audio_url || data.url || data.output_url;
      if (!audioUrl) {
        throw new Error("استجابة الخادم لا تحتوي على رابط ملف صوتي صالح.");
      }
      return { audioUrl, isObjectUrl: false, raw: data };
    }

    // إذا أعاد الخادم ملفاً صوتياً مباشراً (WAV / MP3 / OGG)
    const blob = await response.blob();
    if (!blob || blob.size === 0) {
      throw new Error("تم استلام ملف صوتي فارغ.");
    }

    const audioUrl = URL.createObjectURL(blob);
    return { audioUrl, isObjectUrl: true, blob };
  } catch (error) {
    if (error.name === "AbortError") {
      throw new Error("انتهت مهلة التوليد؛ جرّب نصاً أقصر أو تحقق من جاهزية الخدمة.");
    }
    throw error;
  } finally {
    clearTimeout(timer);
  }
}
