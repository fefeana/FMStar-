(function () {
  "use strict";
  const api = (path) => (typeof window.fmstarApiUrl === "function" ? window.fmstarApiUrl(path) : path);
  const statusNode = document.getElementById("fmstarAudioProviderStatus");

  function setStatus(message, good) {
    if (!statusNode) return;
    statusNode.textContent = message;
    statusNode.className = good
      ? "text-[10px] text-cyan-200 mb-3"
      : "text-[10px] text-amber-200 mb-3";
  }

  async function loadEngineStatus() {
    try {
      const response = await fetch(api("/api/v1/audio/status"), { credentials: "same-origin" });
      const data = await response.json();
      if (!response.ok || data.ok !== true) throw new Error("status unavailable");
      const p = data.providers || {};
      const speech = p.speech || {};
      const vibe = speech.vibevoice || {};
      const video = p.video || {};
      const music = p.music || {};
      const sfx = p.sound_effects || {};
      const labels = [
        "التخطيط: عبر بوابة الذكاء الاصطناعي",
        "الفيديو: " + (video.configured ? "عنوان العامل مضبوط — يحتاج اختبار تشغيل" : "غير مربوط"),
        "الكلام VibeVoice: " + (vibe.configured ? "عنوان المحرك مضبوط — يحتاج اختبار" : "غير مربوط"),
        "الموسيقى: " + (music.configured ? "عنوان المزود مضبوط — مسار التوليد غير مثبت" : "غير مربوط"),
        "المؤثرات: " + (sfx.configured ? "عنوان المزود مضبوط — مسار التوليد غير مثبت" : "غير مربوط")
      ];
      setStatus(labels.join(" • "), Boolean(vibe.configured || video.configured));
      window.fmstarEngineConfig = { speech: vibe, video, music, sound_effects: sfx };
      document.dispatchEvent(new CustomEvent("fmstar:engine-status", { detail: window.fmstarEngineConfig }));
    } catch (_) {
      setStatus("تعذر قراءة حالة محركات التنفيذ من الخادم.", false);
    }
  }

  function attachSpeechAction(resultBox) {
    const output = resultBox.querySelector(".fmstar-output-text");
    if (!output || resultBox.querySelector("[data-fmstar-speech-action]")) return;
    const config = window.fmstarEngineConfig || {};
    const speech = config.speech || {};
    if (!speech.configured) return;

    const languageSelect = document.getElementById("fmstarSpeechLanguage");
    const language = languageSelect ? String(languageSelect.value || "") : "";
    const engineSelect = document.getElementById("fmstarSpeechEngine");
    const selectedEngine = engineSelect ? String(engineSelect.value || "auto") : "auto";
    const button = document.createElement("button");
    button.type = "button";
    button.dataset.fmstarSpeechAction = "1";
    button.className = "mt-4 w-full rounded-xl border border-cyan-300/40 bg-cyan-300/10 px-4 py-3 text-sm font-bold text-cyan-100";
    button.textContent = "إنشاء تعليق صوتي من النص";
    if (selectedEngine === "elevenlabs") {
      button.disabled = true;
      button.title = "مسار ElevenLabs غير موصول بهذا الزر بعد.";
      button.textContent = "مسار ElevenLabs غير موصول بعد";
      button.classList.add("opacity-60", "cursor-not-allowed");
    } else if (language.toLowerCase().startsWith("ar") || speech.arabic_supported === false) {
      button.disabled = true;
      button.title = "محرك VibeVoice الحالي لا يعلن دعماً للعربية.";
      button.textContent = "التعليق الصوتي العربي غير مدعوم بهذا المحرك حالياً";
      button.classList.add("opacity-60", "cursor-not-allowed");
    } else {
      button.addEventListener("click", async () => {
        const text = String(output.textContent || "").trim();
        if (!text) return;
        if (text.length > 12000) {
          button.textContent = "النص أطول من الحد المسموح (12000 حرف).";
          return;
        }
        button.disabled = true;
        button.textContent = "جارٍ إرسال النص إلى محرك الكلام…";
        try {
          const response = await fetch(api("/api/v1/audio/vibevoice/speech"), {
            method: "POST",
            credentials: "same-origin",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              text,
              language: language || "en",
            })
          });
          const data = await response.json().catch(() => ({}));
          if (!response.ok || data.ok !== true || !data.audio_url) {
            throw new Error(data.error || "تعذر إنشاء الصوت من المحرك.");
          }
          const player = document.createElement("audio");
          player.controls = true;
          player.preload = "metadata";
          player.className = "w-full mt-3";
          player.src = data.audio_url.startsWith("/") ? api(data.audio_url) : data.audio_url;
          button.insertAdjacentElement("afterend", player);
          button.textContent = "تم إنشاء التعليق الصوتي";
        } catch (error) {
          button.disabled = false;
          button.textContent = "تعذر إنشاء الصوت — حاول مجدداً";
          button.title = String(error && error.message || error);
        }
      });
    }
    output.insertAdjacentElement("afterend", button);
  }

  function observeResults() {
    const box = document.getElementById("resultBox");
    if (!box || typeof MutationObserver === "undefined") return;
    const observer = new MutationObserver(() => attachSpeechAction(box));
    observer.observe(box, { childList: true, subtree: true });
    attachSpeechAction(box);
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", () => {
      loadEngineStatus();
      observeResults();
    }, { once: true });
  } else {
    loadEngineStatus();
    observeResults();
  }
})();