// Stands in for @anthropic-ai/sdk in tests/web/app.test.mjs. Records what the page sends.
export const calls = [];
export default class Anthropic {
  constructor(opts) {
    this.opts = opts;
    this.messages = { create: async (req) => { calls.push({ opts, req }); return { content: [{ type: "text", text: "Bid. Fits the profile." }] }; } };
  }
}
