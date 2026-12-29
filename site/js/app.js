// tenderradar web demo: renders the scored sample digest and writes bid notes,
// with Claude (visitor's own key) or from the score itself (template mode).
import { createKeyStore, checkKey, MODELS } from "./keystore.js";
import { TEMPLATE_LABEL, askClaude, friendlyError, loadSdk, templateNote } from "./explain.js";

const DEFAULTS = {
  model: "claude-opus-5-6",
  dataUrl: "data/sample-digest.json",
  digestUrl: "digest/digest-2026-12-27.html",
  sdkUrl: "https://esm.sh/@anthropic-ai/sdk@1.25.0",
  repoUrl: "https://github.com/SurathDurgaprasad/tenderradar",
};
const CFG = { ...DEFAULTS, ...(globalThis.TENDERRADAR_CONFIG || {}) };
const store = createKeyStore();
const $ = (id) => document.getElementById(id);
let digest = null;

function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v === false || v == null) continue;
    if (k === "class") node.className = v;
    else if (k === "style") node.setAttribute("style", v);
    else if (k.startsWith("on")) node.addEventListener(k.slice(2), v);
    else node.setAttribute(k, v === true ? "" : v);
  }
  for (const c of children.flat()) if (c != null && c !== false) node.append(c);
  return node;
}

function niceDate(iso) {
  const d = new Date(iso + "T00:00:00");
  return d.toLocaleDateString("en-GB", { weekday: "long", day: "numeric", month: "long", year: "numeric" });
}
function shortDate(iso) {
  return new Date(iso + "T00:00:00").toLocaleDateString("en-GB", { day: "2-digit", month: "short", year: "numeric" });
}

// --- key state ---------------------------------------------------------------------

function refreshMode() {
  const on = store.has();
  const where = store.remembered() ? "remembered on this device" : "for this tab only";
  $("key-chip-text").textContent = on ? "Using your key" : "Template mode";
  $("key-open").classList.toggle("on", on);
  $("mode-banner").classList.toggle("on", on);
  $("mode-text").textContent = on
    ? `Using your Claude key (${where}). Bid notes are written by ${modelLabel()}.`
    : `${TEMPLATE_LABEL}.`;
  $("mode-key").textContent = on ? "Change key settings" : "Add your Claude key";
  const status = $("kd-status");
  status.textContent = on ? `Using your key, ${where}` : "Template mode: no key saved";
  status.classList.toggle("on", on);
  $("key-remove").hidden = !on;
  $("key-save").textContent = on ? "Save settings" : "Save key";
  document.querySelectorAll(".mode-tag").forEach((t) => (t.textContent = on ? `With ${modelLabel()}` : "Template mode"));
}

function modelLabel() {
  const id = store.getModel(CFG.model);
  return (MODELS.find((m) => m.id === id)?.label || id).replace(/ \(.*\)$/, "");
}

let opener = null;
function openKeyDialog(from) {
  opener = from || document.activeElement;
  const dlg = $("key-dialog");
  $("key-input").value = ""; // never prefilled
  setFieldError("");
  $("key-remember").checked = store.remembered();
  $("model").value = store.getModel(CFG.model);
  refreshMode();
  dlg.showModal();
  $("key-input").focus();
}
function closeKeyDialog() {
  $("key-dialog").close();
}

function setFieldError(msg) {
  const input = $("key-input");
  const err = $("key-error");
  const summary = $("key-summary");
  err.textContent = msg;
  err.hidden = !msg;
  summary.hidden = !msg;
  summary.textContent = msg ? "The key was not saved. Fix the key field below." : "";
  if (msg) input.setAttribute("aria-invalid", "true");
  else input.removeAttribute("aria-invalid");
}

function wireKeyDialog() {
  const sel = $("model");
  for (const m of MODELS) sel.append(el("option", { value: m.id }, m.label));
  $("key-open").addEventListener("click", (e) => openKeyDialog(e.currentTarget));
  $("mode-key").addEventListener("click", (e) => openKeyDialog(e.currentTarget));
  $("key-close").addEventListener("click", closeKeyDialog);
  $("key-dialog").addEventListener("close", () => {
    $("key-input").value = "";
    if (opener && document.contains(opener)) opener.focus();
  });
  // Validate on leaving the field and on submit; while typing only clear a shown error.
  $("key-input").addEventListener("input", () => {
    if (!$("key-error").hidden && !checkKey($("key-input").value)) setFieldError("");
  });
  $("key-input").addEventListener("blur", (e) => {
    if (e.relatedTarget && ["key-close", "key-remove"].includes(e.relatedTarget.id)) return;
    const v = $("key-input").value;
    if (v) setFieldError(checkKey(v));
  });
  $("key-form").addEventListener("submit", (e) => {
    e.preventDefault();
    const raw = $("key-input").value;
    const remember = $("key-remember").checked;
    store.setModel(sel.value);
    if (!raw && store.has()) {
      // Only settings changed: keep the saved key, move it if "remember" changed.
      store.save(store.get(), remember);
    } else {
      const msg = checkKey(raw);
      if (msg) {
        setFieldError(msg);
        $("key-summary").focus();
        return;
      }
      try {
        store.save(raw, remember);
      } catch {
        setFieldError("This browser blocked storage, so the key cannot be kept. Allow site data and try again.");
        return;
      }
    }
    $("key-input").value = "";
    refreshMode();
    closeKeyDialog();
  });
  $("key-remove").addEventListener("click", () => {
    store.remove();
    $("key-input").value = "";
    refreshMode();
    $("key-input").focus();
  });
}

// --- rendering ---------------------------------------------------------------------

function bar(t) {
  const label = t.components.map((c) => `${c.label} ${Math.round(c.points)}`).join(", ");
  return el(
    "div",
    { class: "bar", role: "img", "aria-label": `Score breakdown: ${label}` },
    t.components.map((c) => el("i", { style: `width:${c.points}%;background:var(--c-${c.name})`, title: `${c.label} ${c.points}` })),
  );
}

function whyTable(t) {
  return el(
    "details",
    {},
    el("summary", {}, "Why this score"),
    el(
      "table",
      { class: "why" },
      el(
        "tbody",
        {},
        t.components.map((c) =>
          el("tr", {}, el("td", { class: "name", style: `--sw:var(--c-${c.name})` }, c.label), el("td", { class: "pts" }, `${c.points} of ${c.max}`), el("td", {}, c.reason)),
        ),
      ),
    ),
  );
}

function askBlock(t) {
  const answer = el("div", { class: "answer", hidden: true, "aria-live": "polite", id: `ans-${t.id}` });
  const btn = el("button", { type: "button", class: "btn", "aria-controls": answer.id }, "Write a bid note");
  btn.addEventListener("click", () => writeNote(t, btn, answer));
  const tag = el("span", { class: "mode-tag" }, store.has() ? `With ${modelLabel()}` : "Template mode");
  return [el("div", { class: "ask" }, btn, tag), answer];
}

async function writeNote(t, btn, answer) {
  answer.hidden = false;
  answer.classList.remove("error");
  const key = store.get();
  if (!key) {
    renderTemplate(t, answer);
    return;
  }
  const model = store.getModel(CFG.model);
  btn.disabled = true;
  btn.textContent = "Writing the note";
  answer.setAttribute("aria-busy", "true");
  answer.replaceChildren(el("p", { class: "by" }, `Asking ${modelLabel()}`));
  try {
    const Anthropic = await loadSdk(CFG.sdkUrl);
    const text = await askClaude({ Anthropic, apiKey: key, model, tender: t, profile: digest.profile });
    answer.replaceChildren(
      el("h4", {}, "Bid note"),
      el("p", { class: "by" }, `Written by ${modelLabel()} with your key. Check every fact against the tender document.`),
      el("div", { class: "ai" }, text),
    );
  } catch (err) {
    answer.classList.add("error");
    const fix = el("button", { type: "button", class: "linkbtn", onclick: (e) => openKeyDialog(e.currentTarget) }, "Open key settings");
    const retry = el("button", { type: "button", class: "linkbtn", onclick: () => writeNote(t, btn, answer) }, "Try again");
    answer.replaceChildren(el("p", {}, friendlyError(err)), el("p", {}, retry, fix));
  } finally {
    btn.disabled = false;
    btn.textContent = "Write the note again";
    answer.removeAttribute("aria-busy");
  }
}

function renderTemplate(t, answer) {
  const n = templateNote(t);
  const parts = [
    el("h4", {}, "Bid note"),
    el("p", { class: "verdict" }, n.verdict),
    n.points.length ? el("ul", {}, n.points.map((p) => el("li", {}, p))) : null,
    el("p", { class: "by", style: "margin-top:10px" }, "Before the deadline, prepare:"),
    el("ul", {}, n.checklist.map((c) => el("li", {}, c))),
    el(
      "p",
      { class: "tm" },
      `${TEMPLATE_LABEL}.`,
      el("button", { type: "button", class: "linkbtn", onclick: (e) => openKeyDialog(e.currentTarget) }, "Add your Claude key"),
    ),
  ];
  answer.replaceChildren(...parts.filter(Boolean));
}

function matchSlip(t) {
  const where = t.city ? `${t.city}, ${t.location}` : t.location;
  const days = t.days_left === 0 ? "0" : String(t.days_left);
  const word = t.days_left === 0 ? "closes today" : t.days_left === 1 ? "day left" : "days left";
  return el(
    "article",
    { class: `tender${t.urgent ? " urgent" : ""}`, id: t.id, "aria-labelledby": `t-${t.id}` },
    el("div", { class: "seal", "aria-hidden": "true" }, el("b", {}, String(t.score)), el("small", {}, "of 100")),
    el(
      "div",
      {},
      el("h3", { class: "title", id: `t-${t.id}` }, t.title),
      el("p", { class: "org" }, t.issuing_body),
      el("p", { class: "vh" }, `Score ${t.score} of 100.${t.urgent ? " Closes within a week." : ""}`),
      el(
        "div",
        { class: "when" },
        el("div", { class: "left" }, days, " ", el("small", {}, word)),
        el("div", {}, el("span", {}, "Bid closes"), shortDate(t.deadline)),
        t.urgent ? el("span", { class: "stamp" }, "Closes soon") : null,
      ),
      el(
        "dl",
        { class: "kv" },
        el("div", {}, el("dt", {}, "Location"), el("dd", {}, where)),
        el("div", {}, el("dt", {}, "Estimated value"), el("dd", {}, t.estimated_value_text)),
        el("div", {}, el("dt", {}, "EMD"), el("dd", {}, t.emd_text)),
        el("div", {}, el("dt", {}, "Reference"), el("dd", { class: "ref" }, t.id)),
      ),
      bar(t),
      whyTable(t),
      askBlock(t),
    ),
  );
}

function missRow(t) {
  const failed = t.hard_fails.length > 0;
  const side = failed ? `${t.score} now, ${t.potential_score} if eligible` : `${t.score} of 100`;
  return el(
    "li",
    { class: t.urgent ? "urgent" : "" },
    el("div", { class: "row" }, el("h3", { class: "title" }, t.title), el("span", { class: "potential" }, side)),
    el("p", { class: "meta" }, `${t.issuing_body}, ${t.location}, due ${shortDate(t.deadline)}${t.urgent ? ", closes soon" : ""}, ref ${t.id}`),
    el("p", { class: "reason" }, el("b", {}, failed ? "Not eligible: " : "Below threshold: "), t.near_miss_reason),
    askBlock(t),
  );
}

function renderProfile(p) {
  $("p-name").textContent = p.name;
  const rows = [
    ["Works in", `${p.states_served.join(", ")} (also ${p.nearby_states.join(", ")})`],
    ["Contract value", p.value_band_text],
    ["Turnover", `${p.turnover_text} a year, ${p.years_in_business} years in business`],
    ["Certificates", p.certifications.join(", ")],
    ["EMD budget", p.emd_budget_text],
    ["Looks for", p.capabilities.slice(0, 10).join(", ") + (p.capabilities.length > 10 ? ` and ${p.capabilities.length - 10} more` : "")],
  ];
  $("profile").replaceChildren(...rows.map(([k, v]) => el("div", {}, el("dt", {}, k), el("dd", {}, v))));
}

function render(d) {
  const urgent = d.matches.filter((m) => m.urgent).length;
  $("today-summary").replaceChildren(
    `${d.summary}`,
    el("small", {}, `Sample digest for ${niceDate(d.date)}. ${d.counts.considered} tenders checked, ${d.counts.near_misses} near misses.`),
  );
  $("m-hint").textContent = `Scored ${d.match_threshold} or more.${urgent ? ` A red edge means it closes within ${d.urgent_days} days of the digest date.` : ""} Select Write a bid note for a plain-language verdict and a checklist.`;
  $("n-hint").textContent = `Relevant tenders that failed a rule or scored between ${d.near_miss_floor} and ${d.match_threshold - 1}.`;
  $("auth").textContent = d.authoritative;
  const legend = el("ul", { class: "legend", "aria-label": "Score colours" }, d.matches[0]?.components.map((c) => el("li", { style: `--sw:var(--c-${c.name})` }, c.label)));
  const box = $("matches");
  box.replaceChildren(
    ...(d.matches.length ? [legend, ...d.matches.map(matchSlip)] : [el("p", { class: "empty" }, "No new matches on this day. The near misses below may still be worth a look.")]),
  );
  box.removeAttribute("aria-busy");
  $("misses").replaceChildren(
    d.near_misses.length ? el("ul", { class: "misses" }, d.near_misses.map(missRow)) : el("p", { class: "empty" }, "No near misses on this day."),
  );
  renderProfile(d.profile);
  refreshMode();
}

async function load() {
  try {
    const res = await fetch(CFG.dataUrl, { cache: "no-cache" });
    if (!res.ok) throw new Error(String(res.status));
    digest = await res.json();
    render(digest);
  } catch {
    $("today-summary").textContent = "The sample digest did not load.";
    const box = $("matches");
    box.removeAttribute("aria-busy");
    box.replaceChildren(
      el(
        "p",
        { class: "empty error" },
        `Could not load ${CFG.dataUrl}. If you opened index.html straight from disk, serve the folder instead: run python3 -m http.server inside site/ and open http://localhost:8000.`,
      ),
    );
  }
}

document.querySelectorAll("[data-repo]").forEach((a) => (a.href = CFG.repoUrl));
$("digest-link").href = CFG.digestUrl;
wireKeyDialog();
refreshMode();
load();
