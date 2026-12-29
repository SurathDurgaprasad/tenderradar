// Smoke test of site/js/app.js with a tiny fake DOM (no browser or packages needed).
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

class ClassList {
  constructor() { this.s = new Set(); }
  add(c) { this.s.add(c); } remove(c) { this.s.delete(c); } contains(c) { return this.s.has(c); }
  toggle(c, on) { (on ?? !this.s.has(c)) ? this.s.add(c) : this.s.delete(c); }
}
class Node {
  constructor(tag) { this.tag = tag; this.children = []; this.attrs = {}; this.listeners = {}; this.classList = new ClassList(); this._text = ""; this.value = ""; this.checked = false; this.hidden = false; this.disabled = false; }
  set className(v) { v.split(/\s+/).filter(Boolean).forEach((c) => this.classList.add(c)); }
  setAttribute(k, v) { this.attrs[k] = v; if (k === "id") ids.set(v, this); if (k === "hidden") this.hidden = true; }
  getAttribute(k) { return this.attrs[k]; }
  removeAttribute(k) { delete this.attrs[k]; }
  append(...c) { for (const x of c) this.children.push(typeof x === "string" ? { text: x } : x); }
  replaceChildren(...c) { this.children = []; this._text = ""; this.append(...c); }
  set textContent(v) { this.children = []; this._text = String(v); }
  get textContent() { return this._text + this.children.map((c) => (c.text ?? c.textContent)).join(""); }
  addEventListener(t, fn) { (this.listeners[t] ||= []).push(fn); }
  async fire(t, extra = {}) { for (const fn of this.listeners[t] || []) await fn({ currentTarget: this, preventDefault() {}, ...extra }); }
  focus() { doc.activeElement = this; } showModal() { this.open = true; } close() { this.open = false; this.fire("close"); }
  find(pred) { if (pred(this)) return this; for (const c of this.children) if (c instanceof Node) { const r = c.find(pred); if (r) return r; } return null; }
}
const ids = new Map();
const doc = {
  activeElement: null,
  getElementById(id) { if (!ids.has(id)) { const n = new Node("div"); n.attrs.id = id; ids.set(id, n); } return ids.get(id); },
  createElement: (t) => new Node(t),
  querySelectorAll: () => [],
  contains: () => true,
};
class Mem { constructor() { this.m = new Map(); } getItem(k) { return this.m.get(k) ?? null; } setItem(k, v) { this.m.set(k, String(v)); } removeItem(k) { this.m.delete(k); } }

globalThis.document = doc;
globalThis.sessionStorage = new Mem();
globalThis.localStorage = new Mem();
globalThis.TENDERRADAR_CONFIG = { sdkUrl: new URL("./fixtures/fake-sdk.mjs", import.meta.url).href };
const sample = readFileSync(new URL("../../site/data/sample-digest.json", import.meta.url), "utf8");
const fetched = [];
globalThis.fetch = async (url) => { fetched.push(url); return { ok: true, json: async () => JSON.parse(sample) }; };

const KEY = "sk-ant-api03-" + "z".repeat(40);
const tick = () => new Promise((r) => setTimeout(r, 0));

test("renders the digest, writes template notes, then Claude notes with the saved key", async () => {
  await import("../../site/js/app.js");
  await tick(); await tick();
  assert.deepEqual(fetched, ["data/sample-digest.json"]);
  const data = JSON.parse(sample);
  const matches = doc.getElementById("matches");
  const slips = matches.children.filter((c) => c.tag === "article");
  assert.equal(slips.length, data.matches.length);
  assert.equal(doc.getElementById("key-chip-text").textContent, "Template mode");

  // Template mode: a note built from the score, labelled as such.
  const first = slips[0];
  const btn = first.find((n) => n.tag === "button" && n.textContent === "Write a bid note");
  await btn.fire("click");
  const answer = first.find((n) => n.classList.contains("answer"));
  assert.match(answer.textContent, /Template mode: add your Claude key for AI-written results/);

  // Bad key: field error, nothing stored.
  const input = doc.getElementById("key-input");
  input.value = "not-a-key";
  await doc.getElementById("key-form").fire("submit");
  assert.equal(doc.getElementById("key-error").hidden, false);
  assert.equal(sessionStorage.getItem("tenderradar.claudeKey"), null);

  // Good key, not remembered: sessionStorage only, field cleared.
  input.value = KEY;
  await doc.getElementById("key-form").fire("submit");
  assert.equal(sessionStorage.getItem("tenderradar.claudeKey"), KEY);
  assert.equal(localStorage.getItem("tenderradar.claudeKey"), null);
  assert.equal(input.value, "");
  assert.equal(doc.getElementById("key-chip-text").textContent, "Using your key");

  // With a key the note comes from the (fake) SDK, and the key is only in the client options.
  await btn.fire("click");
  await tick();
  const { calls } = await import("./fixtures/fake-sdk.mjs");
  assert.equal(calls.length, 1);
  assert.equal(calls[0].opts.apiKey, KEY);
  assert.ok(!JSON.stringify(calls[0].req).includes(KEY));
  assert.match(answer.textContent, /Bid\. Fits the profile\./);

  // Remove key: back to template mode.
  await doc.getElementById("key-remove").fire("click");
  assert.equal(sessionStorage.getItem("tenderradar.claudeKey"), null);
  assert.equal(doc.getElementById("key-chip-text").textContent, "Template mode");
});
