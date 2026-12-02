import { test } from "node:test";
import assert from "node:assert/strict";
import { chmodSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { T0, MIN } from "./fixtures.mjs";
import { HELP, HELP_MARKDOWN } from "../extension/lib/format.mjs";
import { fakeHost, flush, sonnet } from "./helpers/fake-host.mjs";

// Command output in VS Code (issue #69): the host cancels a card whose command has already returned,
// and shows only error-level logs, so the command waits for OK and falls back to an error-level log.
const ELECTRON = { ELECTRON_RUN_AS_NODE: "1" };
const LEGACY = { VSCODE_CANVAS_DATA_DIR: "/x" };

const started = async (opts) => {
  const h = fakeHost(opts);
  await h.start();
  h.emit("assistant.usage", sonnet({ at: new Date(T0).toISOString() }));
  return h;
};

test("Electron-hosted VS Code without the canvas variable shows help as an OK card", async () => {
  const h = await started({ env: ELECTRON, answer: "OK" });
  await h.command("help");
  assert.deepEqual(h.asked.at(-1).options, ["OK"]);
  assert.equal(h.logs.length, 0);
});

test("help is Markdown in VS Code and plaintext in the CLI", async () => {
  const vs = await started({ env: ELECTRON, answer: "OK" });
  await vs.command("help");
  assert.equal(vs.asked.at(-1).message, HELP_MARKDOWN);
  const cli = await started({ answer: "OK" });
  await cli.command("help");
  assert.equal(cli.logs.at(-1).message, HELP);
});

test("legacy VS Code detection still shows a card", async () => {
  const h = await started({ env: LEGACY, answer: "OK" });
  await h.command("help");
  assert.deepEqual(h.asked.at(-1).options, ["OK"]);
  assert.equal(h.logs.length, 0);
});

test("a CLI inside VS Code's terminal keeps plaintext help", async () => {
  const h = await started({ env: { TERM_PROGRAM: "vscode" }, answer: "OK" });
  await h.command("help");
  assert.equal(h.asked.length, 0);
  assert.ok(h.logs.at(-1).message.startsWith("cache-clock: a clock"));
  assert.equal(h.logs.at(-1).level, undefined);
});

test("VS Code without question UI shows help at error level", async () => {
  const h = await started({ env: ELECTRON });
  await h.command("help");
  assert.equal(h.logs.at(-1).level, "error");
  assert.equal(h.logs.at(-1).message, HELP);
});

test("a dismissed help card falls back to the plain text, not the Markdown", async () => {
  const h = await started({ env: ELECTRON, answer: null });
  await h.command("help");
  const errors = h.logs.filter((l) => l.level === "error");
  assert.ok(errors.some((l) => l.message === HELP), "plain HELP at error level");
  assert.ok(!errors.some((l) => l.message === HELP_MARKDOWN), "no Markdown in the log");
});

test("the command stays pending until OK", async () => {
  let release;
  const h = await started({ env: ELECTRON, answer: () => new Promise((resolve) => { release = resolve; }) });
  const done = Promise.resolve(h.command("help")).then(() => "done");
  assert.equal(await Promise.race([done, new Promise((r) => setTimeout(() => r("waiting"), 20))]), "waiting");
  release("OK");
  assert.equal(await done, "done");
  assert.equal(h.logs.length, 0);
});

test("a dismissed card falls back to the full text at error level", async () => {
  const h = await started({ env: ELECTRON, answer: null });
  await h.command("");
  assert.match(h.logs.at(-1).message, /^cache-clock · /);
  assert.equal(h.logs.at(-1).level, "error");
});

test("a card the host cannot show falls back to the full text at error level", async () => {
  const h = await started({ env: ELECTRON, answer: new Error("no ui") });
  await h.command("");
  const errors = h.logs.filter((l) => l.level === "error");
  assert.ok(errors.some((l) => /^cache-clock · /.test(l.message)));
  assert.ok(h.logs.some((l) => /could not show the question \(no ui\); showed it as an error note instead\./.test(l.message)));
});

test("an answer that is neither OK nor a timeout falls back to the full text at error level", async () => {
  const h = await started({ env: ELECTRON, answer: () => undefined });
  await h.command("");
  assert.ok(h.logs.some((l) => l.level === "error" && /^cache-clock · /.test(l.message)));
});

test("a keep-warm confirmation the host cannot show says so in its own words", async () => {
  const h = await started({ answer: new Error("no ui") });
  await h.command("keepwarm 8");
  assert.ok(h.logs.some((l) => /could not show the question \(no ui\); showed the confirm-with-yes note instead\./.test(l.message)));
  assert.ok(!h.logs.some((l) => /refuse-once/.test(l.message)));
});

// A read-only config dir makes saveConfig fail with EACCES; root and Windows ignore the mode.
const cannotBlockWrites = process.platform === "win32" || process.getuid?.() === 0;

test("a failed settings save keeps its card open in VS Code", { skip: cannotBlockWrites }, async (t) => {
  const h = await started({ env: ELECTRON, answer: "pending" });
  chmodSync(h.dir, 0o500);
  try {
    // Some environments ignore the mode (CAP_DAC_OVERRIDE, some mounts): then a save cannot be made to fail.
    try {
      writeFileSync(join(h.dir, "probe"), "");
      t.skip("this environment ignores a read-only directory");
      return;
    } catch {
      // The write failed, as the test needs.
    }
    const done = Promise.resolve(h.command("guard warn")).then(() => "done");
    assert.equal(await Promise.race([done, new Promise((r) => setTimeout(() => r("waiting"), 20))]), "waiting");
    assert.match(h.asked.at(-1).message, /could not save settings/);
  } finally {
    chmodSync(h.dir, 0o700);
  }
});

test("a long keep-warm window asks, then shows the saved line as a second card in VS Code", async () => {
  const h = await started({ env: ELECTRON, answer: (message, options) => (options.includes("Turn on") ? "Turn on" : "OK") });
  await h.command("keepwarm 8");
  assert.equal(h.asked.length, 2);
  assert.deepEqual(h.asked[0].options, ["Turn on", "Cancel"]);
  assert.deepEqual(h.asked[1].options, ["OK"]);
  assert.match(h.asked[1].message, /keep-warm: 8h after your last message/);
  assert.ok(!h.logs.some((l) => l.level === "error"));
});

test("cancelling a long keep-warm window shows an unchanged card in VS Code", async () => {
  const h = await started({ env: ELECTRON, answer: (message, options) => (options.includes("Turn on") ? "Cancel" : "OK") });
  await h.command("keepwarm 8");
  assert.equal(h.asked.length, 2);
  assert.deepEqual(h.asked[0].options, ["Turn on", "Cancel"]);
  assert.deepEqual(h.asked[1].options, ["OK"]);
  assert.match(h.asked[1].message, /keep-warm unchanged/);
  assert.ok(!h.logs.some((l) => l.level === "error"));
});

test("an expired card adds no fallback", async () => {
  const h = await started({ env: ELECTRON, answer: "pending" });
  const p = h.command("");
  await flush();
  h.advance(10 * MIN);
  await p;
  assert.ok(!h.logs.some((l) => /^cache-clock · /.test(l.message)));
});
