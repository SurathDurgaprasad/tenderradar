// Where the visitor's Claude API key lives: only in this browser.
// Default: sessionStorage (gone when the tab closes). "Remember on this device": localStorage.
// The key is never logged, never put in a URL and never sent anywhere except with the
// visitor's own request to the Claude API.

export const KEY_NAME = "tenderradar.claudeKey";
export const MODEL_NAME = "tenderradar.model";
export const MODELS = [
  { id: "claude-opus-5-6", label: "Claude Opus 5.6 (best answers)" },
  { id: "claude-sonnet-5-6", label: "Claude Sonnet 5.6 (faster)" },
  { id: "claude-haiku-5-5", label: "Claude Haiku 5.5 (fastest, lowest cost)" },
];

function safe(fn, fallback) {
  try {
    return fn();
  } catch {
    return fallback; // storage can be blocked (private mode, strict settings)
  }
}

export function createKeyStore({ session = globalThis.sessionStorage, local = globalThis.localStorage } = {}) {
  return {
    get() {
      return safe(() => session?.getItem(KEY_NAME), null) || safe(() => local?.getItem(KEY_NAME), null) || "";
    },
    has() {
      return this.get() !== "";
    },
    remembered() {
      return Boolean(safe(() => local?.getItem(KEY_NAME), null));
    },
    save(key, remember = false) {
      const value = normaliseKey(key);
      if (!value) throw new Error("empty key");
      this.remove();
      const target = remember ? local : session;
      const ok = safe(() => (target.setItem(KEY_NAME, value), true), false);
      if (!ok) throw new Error("storage unavailable");
      return value;
    },
    remove() {
      safe(() => session?.removeItem(KEY_NAME));
      safe(() => local?.removeItem(KEY_NAME));
    },
    getModel(fallback) {
      const m = safe(() => local?.getItem(MODEL_NAME), null);
      return MODELS.some((x) => x.id === m) ? m : fallback;
    },
    setModel(id) {
      if (MODELS.some((x) => x.id === id)) safe(() => local?.setItem(MODEL_NAME, id));
    },
  };
}

// Pasted keys often carry spaces or line breaks; keys never contain them.
export function normaliseKey(raw) {
  return String(raw ?? "").replace(/\s+/g, "");
}

// Returns an error message for the field, or "" when the key looks right.
export function checkKey(raw) {
  const key = normaliseKey(raw);
  if (!key) return "Paste your Claude API key. It starts with sk-ant-.";
  if (!key.startsWith("sk-ant-")) return "Claude API keys start with sk-ant-. Check that you copied the whole key.";
  if (key.length < 20) return "This key looks too short. Copy it again from the Claude Console.";
  return "";
}
