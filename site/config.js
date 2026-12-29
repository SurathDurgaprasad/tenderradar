// Optional settings for the static web demo. Edit and redeploy; no build step.
// There is no apiBase: tenderradar has no backend in the AI step. The browser calls the
// Claude API directly with the visitor's own key, so a GitHub Pages copy needs no server.
window.TENDERRADAR_CONFIG = {
  // Default Claude model. Visitors can pick another one in the key settings.
  model: "claude-opus-5-6",
  // The scored digest the page shows (written by `tenderradar export`).
  dataUrl: "data/sample-digest.json",
  // The full HTML digest for the same day (written by `tenderradar digest`).
  digestUrl: "digest/digest-2026-12-27.html",
  // The official Anthropic SDK, loaded only when a visitor asks Claude something.
  sdkUrl: "https://esm.sh/@anthropic-ai/sdk@1.25.0",
  repoUrl: "https://github.com/SurathDurgaprasad/tenderradar",
};
