import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { askClaude, buildRequest, friendlyError, templateNote, TEMPLATE_LABEL } from "../../site/js/explain.js";

const digest = JSON.parse(readFileSync(new URL("../../site/data/sample-digest.json", import.meta.url), "utf8"));
const match = digest.matches[0];
const miss = digest.near_misses.find((t) => t.hard_fails.length);
const KEY = "sk-ant-api03-" + "k".repeat(40);

function fakeSdk(reply = [{ type: "text", text: "Bid. It fits." }], fail = null) {
  const calls = { ctor: [], create: [] };
  class Anthropic {
    constructor(opts) { calls.ctor.push(opts); this.messages = { create: async (req) => { calls.create.push(req); if (fail) throw fail; return { content: reply }; } }; }
  }
  return { Anthropic, calls };
}

test("with a key, the key goes only into the SDK client, not the request", async () => {
  const { Anthropic, calls } = fakeSdk();
  const out = await askClaude({ Anthropic, apiKey: KEY, model: "claude-opus-5-6", tender: match, profile: digest.profile });
  assert.equal(out, "Bid. It fits.");
  assert.equal(calls.ctor.length, 1);
  assert.equal(calls.ctor[0].apiKey, KEY);
  assert.equal(calls.ctor[0].dangerouslyAllowBrowser, true);
  const body = JSON.stringify(calls.create[0]);
  assert.ok(!body.includes(KEY), "key must not appear in the message body");
  assert.equal(calls.create[0].model, "claude-opus-5-6");
});

test("the request carries the tender, its score reasons and the profile", () => {
  const req = buildRequest(match, digest.profile, "claude-sonnet-5-6");
  assert.equal(req.model, "claude-sonnet-5-6");
  assert.ok(req.max_tokens > 0 && req.max_tokens <= 1024);
  const text = req.messages[0].content;
  assert.ok(text.includes(match.id) && text.includes(match.title));
  for (const c of match.components) assert.ok(text.includes(c.reason));
  assert.ok(text.includes(digest.profile.name));
  assert.match(req.system, /official tender document/);
});

test("without a key the template note is built from the score", () => {
  const n = templateNote(match);
  assert.match(n.verdict, /^Bid/);
  assert.ok(n.checklist.some((c) => c.includes(match.emd_text) || c.includes("No EMD")));
  const m = templateNote(miss);
  assert.match(m.verdict, /^Skip/);
  assert.ok(m.points[0].startsWith("Blocking:"));
  assert.match(TEMPLATE_LABEL, /^Template mode: add your Claude key for AI-written results$/);
});

test("errors become actionable messages that never echo the key", () => {
  const err = Object.assign(new Error(`bad key ${KEY}`), { status: 401 });
  const msg = friendlyError(err);
  assert.match(msg, /did not accept this key/);
  assert.ok(!msg.includes(KEY));
  assert.match(friendlyError({ status: 429 }), /rate limit/);
  assert.match(friendlyError({ status: 503 }), /busy/);
  assert.match(friendlyError(new TypeError("fetch failed")), /connection/);
});

test("an empty answer is reported, not shown blank", async () => {
  const { Anthropic } = fakeSdk([]);
  const out = await askClaude({ Anthropic, apiKey: KEY, model: "claude-opus-5-6", tender: match, profile: digest.profile });
  assert.match(out, /empty answer/);
});
