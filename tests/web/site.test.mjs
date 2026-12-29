import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync, existsSync, readdirSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { join } from "node:path";

const site = fileURLToPath(new URL("../../site/", import.meta.url));
const html = readFileSync(join(site, "index.html"), "utf8");

test("every local file the page references exists and paths are relative", () => {
  const refs = [...html.matchAll(/(?:src|href)="([^"#][^"]*)"/g)].map((m) => m[1]).filter((u) => !/^(https?:|data:|mailto:)/.test(u));
  assert.ok(refs.length >= 4);
  for (const r of refs) {
    assert.ok(!r.startsWith("/"), `${r} must be relative so it works under /tenderradar/`);
    assert.ok(existsSync(join(site, r)), `missing ${r}`);
  }
  const cfg = readFileSync(join(site, "config.js"), "utf8");
  for (const m of cfg.matchAll(/(dataUrl|digestUrl): "([^"]+)"/g)) assert.ok(existsSync(join(site, m[2])), `config ${m[1]} -> ${m[2]}`);
});

test("the key field is a password input, never prefilled, with the privacy note and key link", () => {
  const input = html.match(/<input id="key-input"[^>]*>/)[0];
  assert.match(input, /type="password"/);
  assert.doesNotMatch(input, /value=/);
  assert.match(html, /Your key stays in this browser\. It is sent only with your own AI requests and is never stored on our server\./);
  assert.match(html, /href="https:\/\/platform\.claude\.com\/settings\/keys"/);
  assert.match(html, /id="key-remember"/);
  assert.doesNotMatch(html.match(/<input type="checkbox" id="key-remember"[^>]*>/)[0], /checked/);
});

test("the site code never logs the key or puts it in a URL", () => {
  for (const f of readdirSync(join(site, "js"))) {
    const src = readFileSync(join(site, "js", f), "utf8");
    assert.doesNotMatch(src, /console\.(log|info|debug|warn|error)/, f);
    assert.doesNotMatch(src, /[?&](api_?key|key)=/i, f);
    assert.doesNotMatch(src, /sk-ant-[A-Za-z0-9]{8,}/, f);
  }
});

test("no payment or pricing UI is left in the site", () => {
  const all = [html, readFileSync(join(site, "js", "app.js"), "utf8")].join("\n");
  assert.doesNotMatch(all, /razorpay|stripe|checkout|subscribe|pricing|buy now|paywall/i);
});
