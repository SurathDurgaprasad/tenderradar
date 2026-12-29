// node --test tests/web/   (no packages needed)
import test from "node:test";
import assert from "node:assert/strict";
import { createKeyStore, checkKey, normaliseKey, KEY_NAME, MODEL_NAME } from "../../site/js/keystore.js";

class MemStorage {
  constructor() { this.m = new Map(); }
  getItem(k) { return this.m.has(k) ? this.m.get(k) : null; }
  setItem(k, v) { this.m.set(k, String(v)); }
  removeItem(k) { this.m.delete(k); }
}
const KEY = "sk-ant-api03-" + "x".repeat(40);

test("by default the key goes to sessionStorage only", () => {
  const session = new MemStorage(), local = new MemStorage();
  const s = createKeyStore({ session, local });
  assert.equal(s.has(), false);
  s.save(KEY);
  assert.equal(session.getItem(KEY_NAME), KEY);
  assert.equal(local.getItem(KEY_NAME), null);
  assert.equal(s.get(), KEY);
  assert.equal(s.remembered(), false);
});

test("remember on this device uses localStorage and moves the key", () => {
  const session = new MemStorage(), local = new MemStorage();
  const s = createKeyStore({ session, local });
  s.save(KEY);
  s.save(KEY, true);
  assert.equal(local.getItem(KEY_NAME), KEY);
  assert.equal(session.getItem(KEY_NAME), null);
  assert.equal(s.remembered(), true);
  s.save(KEY, false);
  assert.equal(local.getItem(KEY_NAME), null, "unticking remember forgets the device copy");
});

test("remove forgets the key everywhere", () => {
  const session = new MemStorage(), local = new MemStorage();
  const s = createKeyStore({ session, local });
  session.setItem(KEY_NAME, KEY);
  local.setItem(KEY_NAME, KEY);
  s.remove();
  assert.equal(s.has(), false);
  assert.equal(session.getItem(KEY_NAME), null);
  assert.equal(local.getItem(KEY_NAME), null);
});

test("blocked storage does not throw on read and reports failure on save", () => {
  const broken = { getItem() { throw new Error("blocked"); }, setItem() { throw new Error("blocked"); }, removeItem() { throw new Error("blocked"); } };
  const s = createKeyStore({ session: broken, local: broken });
  assert.equal(s.get(), "");
  assert.throws(() => s.save(KEY), /storage unavailable/);
});

test("pasted whitespace is removed and bad keys get a fix-it message", () => {
  assert.equal(normaliseKey(`  ${KEY}\n`), KEY);
  assert.match(checkKey(""), /Paste your Claude API key/);
  assert.match(checkKey("abc-123-456-789-000-111"), /start with sk-ant-/);
  assert.match(checkKey("sk-ant-1"), /too short/);
  assert.equal(checkKey(KEY), "");
});

test("only known models are stored", () => {
  const local = new MemStorage();
  const s = createKeyStore({ session: new MemStorage(), local });
  assert.equal(s.getModel("claude-opus-5-6"), "claude-opus-5-6");
  s.setModel("claude-haiku-5-5");
  assert.equal(s.getModel("claude-opus-5-6"), "claude-haiku-5-5");
  s.setModel("not-a-model");
  assert.equal(local.getItem(MODEL_NAME), "claude-haiku-5-5");
});
