// A model name Copilot adds tomorrow must be timed, priced and guarded like the ones known today:
// everything comes from the host's own usage payload, never from a list of names in the extension.
import { test } from "node:test";
import assert from "node:assert/strict";
import { usage, SONNET_PRICES, T0, MIN } from "./fixtures.mjs";
import { fakeHost, iso } from "./helpers/fake-host.mjs";

// Made-up ids in the shapes hosts use: dotted, dated, with a vendor path, a bracketed variant, upper case.
const NEW_MODELS = [
  ["claude-nova-9.1", "Claude Nova 9.1"],
  ["gpt-9-20290101-preview", "GPT-9 (Preview)"],
  ["vendor/some-model:thinking", "Some Model"],
  ["claude-nova-9.1[1m]", "Claude Nova 9.1 (1M)"],
  ["O9-MAX", undefined],
];

const call = (model, display, at) => ({
  ...usage({ model, at: iso(at), ttl: 300, input: 200_000, read: 0, write: 200_000, output: 0, prices: SONNET_PRICES.map((p) => ({ ...p, model })) }),
  modelDisplayName: display,
});

for (const [model, display] of NEW_MODELS) {
  const name = display ?? model;
  // VS Code reports a provider and tier with every selection (#73); the CLI does not.
  for (const qualifier of [{}, { providerId: "copilot", contextTier: "standard" }]) {
    const host = Object.keys(qualifier).length === 0 ? "plain" : "qualified";

    test(`${model} (${host} selection): warm, then cold, priced and refused`, async () => {
      const h = fakeHost();
      await h.start();
      h.emit("session.model_change", { newModel: model, ...qualifier });
      h.emit("assistant.usage", call(model, display, T0));
      h.advance(2 * MIN);
      await h.command("");
      const card = h.logs.at(-1).message;
      assert.ok(card.includes(name), card);
      assert.match(card, /warm,/);
      assert.doesNotMatch(card, /unknown/);
      h.advance(5 * MIN);
      await h.prompt("recap");
      assert.equal(h.aborts, 1);
      const refusal = h.logs.at(-1).message;
      assert.ok(refusal.includes(name), refusal);
      assert.match(refusal, /\$0\.50/);
      assert.doesNotMatch(refusal, /unknown/);
    });
  }

  test(`switching to ${model} warns once, then guards from its first call on`, async () => {
    const h = fakeHost();
    await h.start();
    h.emit("assistant.usage", call("claude-sonnet-5.5", "Claude Sonnet 5.5", T0));
    h.emit("session.model_change", { newModel: model });
    await h.prompt("one");
    await h.prompt("two");
    assert.equal(h.aborts, 0);
    assert.equal(h.logs.filter((l) => /unknown/.test(l.message)).length, 1);
    h.emit("assistant.usage", call(model, display, h.now));
    h.advance(7 * MIN);
    await h.prompt("three");
    assert.equal(h.aborts, 1);
    assert.match(h.logs.at(-1).message, /\$0\.50/);
  });
}
