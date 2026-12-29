// "Ask Claude about this tender": a bid / no-bid note for one tender.
// With the visitor's key the note is written by Claude, from the browser.
// Without a key the page stays in template mode and builds the note from the score itself.

export const TEMPLATE_LABEL = "Template mode: add your Claude key for AI-written results";

const SYSTEM = [
  "You help a small Indian IT and electrical contractor decide whether a public tender is worth bidding on.",
  "You get the company profile, one tender and tenderradar's explainable 0-100 score with a reason per component.",
  "Answer in plain English for a busy owner, under 220 words, with three short parts:",
  "1. A verdict on the first line: Bid, Consider or Skip, then one sentence why.",
  "2. Up to three points: what fits and what could go wrong.",
  "3. A short checklist of what to prepare before the deadline (documents, EMD, site visit if relevant).",
  "Use only the facts given. Do not invent requirements, dates or amounts.",
  "End with: Check the official tender document before you bid.",
  "Plain text only, no Markdown headings or tables.",
].join(" ");

export function buildRequest(tender, profile, model) {
  const facts = {
    company: profile,
    tender: {
      id: tender.id,
      title: tender.title,
      issuer: tender.issuing_body,
      category: tender.category,
      location: [tender.city, tender.location].filter(Boolean).join(", "),
      description: tender.description,
      estimated_value: tender.estimated_value_text,
      emd: tender.emd_text,
      deadline: tender.deadline,
      days_left_on_digest_date: tender.days_left,
      eligibility: tender.eligibility,
    },
    score: {
      score: tender.score,
      potential_score: tender.potential_score,
      status: tender.status,
      hard_fails: tender.hard_fails,
      components: tender.components.map((c) => ({ name: c.label, points: c.points, of: c.max, reason: c.reason })),
    },
  };
  return {
    model,
    max_tokens: 700,
    system: SYSTEM,
    messages: [
      {
        role: "user",
        content: "Should we bid on this tender? The data is invented sample data.\n\n" + JSON.stringify(facts, null, 1),
      },
    ],
  };
}

export function templateNote(tender) {
  const strong = tender.components.filter((c) => c.fraction >= 0.8);
  const weak = tender.components.filter((c) => c.fraction < 0.6);
  let verdict;
  if (tender.hard_fails.length) verdict = "Skip for now: it fails a hard rule";
  else if (tender.status === "match") verdict = tender.urgent ? "Bid, and start today" : "Bid";
  else verdict = "Consider: it scores below the match threshold";

  const points = [];
  for (const f of tender.hard_fails) points.push(`Blocking: ${f}.`);
  for (const c of weak.slice(0, 2)) if (!tender.hard_fails.length || c.name !== "eligibility") points.push(`Weak on ${c.label.toLowerCase()}: ${c.reason}.`);
  for (const c of strong.slice(0, 2)) points.push(`Strong on ${c.label.toLowerCase()}: ${c.reason}.`);

  const checklist = [];
  const certs = tender.eligibility.certifications;
  checklist.push(certs.length ? `Copies of ${certs.join(", ")}` : "No certificates are named in the eligibility rules");
  checklist.push(`Turnover proof (minimum ${tender.eligibility.min_turnover_text})`);
  if (tender.eligibility.min_years) checklist.push(`Proof of ${tender.eligibility.min_years} or more years in business`);
  checklist.push(tender.emd ? `EMD of ${tender.emd_text}` : "No EMD is listed");
  checklist.push(tender.days_left === 0 ? "It closes on the digest date" : `Submit before ${tender.deadline} (${tender.days_left} days after the digest date)`);
  return { verdict, points: points.slice(0, 4), checklist };
}

// Turns any failure into a message the visitor can act on. Never echoes the key or the raw error.
export function friendlyError(err) {
  const status = err && typeof err.status === "number" ? err.status : 0;
  if (status === 401) return "Claude did not accept this key. Check it in the Claude Console, then save it again.";
  if (status === 403) return "This key is not allowed to use that model. Pick another model in the key settings.";
  if (status === 404) return "That model is not available to your key. Pick another model in the key settings.";
  if (status === 429) return "Your Claude account hit its rate limit. Wait a minute and try again.";
  if (status === 400 && /credit|billing/i.test(String(err.message))) return "Your Claude account has no credit left. Add credit in the Claude Console and try again.";
  if (status >= 500) return "The Claude API is busy right now. Try again in a minute.";
  if (err && err.name === "SdkLoadError") return "Could not load the Claude SDK. Check your connection and try again.";
  return "Could not reach the Claude API. Check your connection and try again.";
}

export class SdkLoadError extends Error {
  constructor() {
    super("sdk load failed");
    this.name = "SdkLoadError";
  }
}

let sdkPromise = null;
export function loadSdk(url) {
  sdkPromise ??= import(url).then(
    (m) => m.default ?? m.Anthropic,
    () => {
      sdkPromise = null;
      throw new SdkLoadError();
    },
  );
  return sdkPromise;
}

// Anthropic is the SDK's client class (injected in tests). The key goes only into this client.
export async function askClaude({ Anthropic, apiKey, model, tender, profile }) {
  const client = new Anthropic({ apiKey, dangerouslyAllowBrowser: true, maxRetries: 1 });
  const msg = await client.messages.create(buildRequest(tender, profile, model));
  const text = (msg.content || [])
    .filter((b) => b.type === "text")
    .map((b) => b.text)
    .join("\n")
    .trim();
  return text || "Claude returned an empty answer. Try again.";
}
