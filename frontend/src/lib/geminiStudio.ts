/**
 * FMStar Studio Gemini adapter.
 *
 * Provider credentials must never be used in browser code.
 * The browser sends prompts to the FMStar backend; the backend reads
 * GEMINI_API_KEY / OmniRoute credentials from its private environment.
 */

type FMStarWindow = typeof globalThis & {
  FMSTAR_API_BASE_URL?: string;
};

function getApiBaseUrl(): string {
  const configured = (globalThis as FMStarWindow).FMSTAR_API_BASE_URL || "";
  const fallback = "https://fmstar-ai-studio.onrender.com";
  return (configured || fallback).replace(/\\/+$/, "");
}

export async function generateStudioContent(promptText: string): Promise<string | null> {
  const prompt = (promptText || "").trim();
  if (!prompt) return null;

  try {
    const response = await fetch(`${getApiBaseUrl()}/api/v1/studio/generate`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "Accept": "application/json",
      },
      body: JSON.stringify({
        prompt,
        agent: "gemini",
        mode: "studio",
      }),
    });

    if (!response.ok) {
      // Do not expose provider credentials or raw upstream diagnostics in the UI.
      return null;
    }

    const data = await response.json();
    return typeof data.preview === "string" ? data.preview : null;
  } catch {
    // Network errors are intentionally handled without logging request secrets.
    return null;
  }
}
