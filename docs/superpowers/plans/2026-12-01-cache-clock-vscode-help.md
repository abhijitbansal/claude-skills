# Cache Clock VS Code command output (issue #69) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make every `/cache-clock` command's output visible in current VS Code Copilot chat, without changing CLI output, released as `cache-clock-v1.2.1`.

**Architecture:** Widen VS Code detection; split `wiring.mjs` output into an awaited command path (`show`, with an error-level fallback) and an unchanged fire-and-forget notification path (`notify`, keep-warm only); derive a Markdown help from the plaintext `HELP`.

**Tech Stack:** Node ESM, `node:test`, no dependencies.

**Spec:** `docs/superpowers/specs/2026-12-01-cache-clock-vscode-help-design.md`

## Global Constraints

- CLI output byte-identical: `HELP` unchanged; CLI log levels/options unchanged.
- Keep-warm notifications never become error boxes in VS Code.
- No new dependencies, no pricing/guard/keep-warm behaviour change.
- Test command: `node --test tools/cache-clock/test/*.test.mjs` (run bare, quoted glob in zsh: `node --test 'tools/cache-clock/test/*.test.mjs'`).
- Commit trailer, exactly one line: `Co-Authored-By: Claude <noreply@anthropic.com>`.

## Review Focus

1. Dismissed/autopilot-cancelled keep-warm card in VS Code: no error box (test in Task 1).
2. Question UI that throws on a command card: full text still shown at error level (Task 1).
3. CLI inside VS Code terminal (`TERM_PROGRAM=vscode`, no `ELECTRON_RUN_AS_NODE`): plaintext, default level (Task 1).
4. `$` amounts in Markdown help: escaped so chat math cannot swallow them (Task 2).
5. Installer: checksums match the bumped files and `install.test.mjs` stays green (Task 3).

---

### Task 1: Detection and awaited command output

**Files:**
- Modify: `tools/cache-clock/extension/lib/wiring.mjs` (`isVsCode` ~128, `askUser` ~219, `show` ~228-233, `notifyKeepWarm` ~422-425, `saveSettings` ~619-631, `runCommand` ctx)
- Create: `tools/cache-clock/test/output.test.mjs`
- Modify: `tools/cache-clock/test/wiring.test.mjs:166-172` (replace the "returns without waiting for OK" test)
- Modify: `tools/cache-clock/test/wiring-keepwarm-limits.test.mjs` (add dismissed keep-warm card test next to the daily-limit test ~141)

**Interfaces:**
- Produces: `isVsCode(env)` true for `VSCODE_CANVAS_DATA_DIR` or `ELECTRON_RUN_AS_NODE === "1"`; `show(message, options): Promise<void>` awaited by every command; `notify(message): void` (old fire-and-forget card); `runCommand` ctx gains `vsCode: boolean` (Task 2 uses it).

- [ ] **Step 1: Write failing tests in `output.test.mjs`** (use `fakeHost`, `flush`, `sonnet` from `./helpers/fake-host.mjs`; `T0`, `MIN` from `./fixtures.mjs`)
  - `Electron-hosted VS Code without the canvas variable shows help as an OK card`: env `{ ELECTRON_RUN_AS_NODE: "1" }`, answer `"OK"`; `await h.command("help")`; `h.asked.at(-1).options` deep-equals `["OK"]`; `h.logs.length === 0`.
  - `legacy VS Code detection still shows a card`: env `{ VSCODE_CANVAS_DATA_DIR: "/x" }`, same asserts.
  - `a CLI inside VS Code's terminal keeps plaintext help`: env `{ TERM_PROGRAM: "vscode" }`, answer `"OK"`; `h.asked.length === 0`; last log message starts with `"cache-clock: a clock"` and `level === undefined`.
  - `VS Code without question UI shows help at error level`: env Electron, no answer; last log level `"error"`.
  - `the command stays pending until OK`: answer is a function returning a promise resolved by a test-held `release`; race `h.command("help")` against 20 ms → `"waiting"`; call `release("OK")`; then the command promise resolves; no logs.
  - `a dismissed card falls back to the full text at error level`: answer `null`; after `await h.command("")`, last log matches `/^cache-clock · /` with level `"error"`.
  - `a card the host cannot show falls back to the full text at error level`: answer `new Error("no ui")`; last error-level log matches `/^cache-clock · /`; a log matches `/could not show the question \(no ui\); showed it as a plain note instead\./`.
  - `an expired card adds no fallback`: answer `"pending"`; `const p = h.command("")`; `await flush()`; `h.advance(10 * MIN)`; `await p`; no log matches `/^cache-clock · /`.
  - Status-card tests call `h.emit("assistant.usage", sonnet({ at: new Date(T0).toISOString() }))` after `start()` as `wiring.test.mjs:156` does.
- [ ] **Step 2: Add to `wiring-keepwarm-limits.test.mjs`**: `in VS Code a dismissed keep-warm card never becomes an error box`: copy the daily-limit test's setup with `answer: null`; assert at least one asked message matches `/daily limit/` and no log with `level === "error"` matches `/daily limit/`.
- [ ] **Step 3: Replace `wiring.test.mjs` "in VS Code /cache-clock returns without waiting for OK"** with `in VS Code /cache-clock waits for OK`: answer `"pending"`, race → `"waiting"`, card message matches `/^cache-clock · /`.
- [ ] **Step 4: Run** `node --test 'tools/cache-clock/test/*.test.mjs'`. Expected: the new tests (except legacy-detection, CLI-terminal and keep-warm ones, which may already pass) FAIL.
- [ ] **Step 5: Implement in `wiring.mjs`**
  - `isVsCode`: add `|| env?.ELECTRON_RUN_AS_NODE === "1"`; extend the comment: heuristic seen in VS Code 1.148 (Electron 43), not a host-identity contract; `TERM_PROGRAM=vscode` deliberately not used.
  - `askUser(message, options, fallbackNote = "used the refuse-once note instead")`: logOnce key `` `ask:${fallbackNote}` ``, text `` `cache-clock: could not show the question (${messageOf(err)}); ${fallbackNote}.` ``.
  - `show`: `async`; in VS Code with `canAsk`: `const answer = await askUser(message, [OK], "showed it as a plain note instead")`; if `answer === UNASKED || answer === null` then `say(message, { level: "error" })`; return. Otherwise unchanged branch. Update the comment (waits for OK so the host does not cancel the card).
  - `notify = (message) => quietly(() => askUser(message, [OK]))`; `notifyKeepWarm` calls `notify(text)` instead of `show(text)`.
  - `saveSettings`: `return` is not possible (it returns settings); make it `async`, `await show(...)` before `return null`, and `await` it at both call sites (`confirmKeepWarm`, `runCommand`).
  - `onCommand` passes `vsCode` in the `runCommand` ctx.
- [ ] **Step 6: Run** `node --test 'tools/cache-clock/test/*.test.mjs'`. Expected: all pass, 0 fail.
- [ ] **Step 7: Commit** `fix(cache-clock): show command output in current VS Code chat (#69)` with the trailer.

### Task 2: Markdown help for VS Code

**Files:**
- Modify: `tools/cache-clock/extension/lib/format.mjs` (append `HELP_MARKDOWN` after `HELP`)
- Modify: `tools/cache-clock/extension/lib/wiring.mjs` (import; help branch in `runCommand`)
- Modify: `tools/cache-clock/test/format-config.test.mjs`, `tools/cache-clock/test/output.test.mjs`

**Interfaces:**
- Consumes: ctx `vsCode` from Task 1.
- Produces: `export const HELP_MARKDOWN: string`.

- [ ] **Step 1: Failing tests.** In `format-config.test.mjs`: `HELP_MARKDOWN` starts with `"## Cache Clock\n\n"`; contains `"### Commands"`, `"### Keep-warm (off until you turn it on; it costs money)"`, `"### VS Code"`; contains the line ``- `/cache-clock guard warn`: send it and print the price``; contains ``- `/cache-clock keepwarm off` ``(bullet with no description); contains `` "```sh\nnode ~/.copilot/extensions/cache-clock/report.mjs --since 7d\n```" ``; contains no unescaped `$` (`/(^|[^\\])\$/` does not match); `HELP` still contains `"$0.25"` (CLI unchanged). In `output.test.mjs`: Electron VS Code help card message equals `HELP_MARKDOWN`; CLI help log equals `HELP`.
- [ ] **Step 2: Run tests**, expect FAIL (`HELP_MARKDOWN` undefined).
- [ ] **Step 3: Implement `HELP_MARKDOWN`** with the transform from issue #69 (split on `"\n\n"`; first section → `## Cache Clock`; `VS Code Copilot chat:` section → `### VS Code` with hard line breaks; other sections → `### <heading>`; `/cache-clock` lines → bullets split on 2+ spaces; `node ` line → fenced `sh`; Commands joined by `\n`, prose by two-space hard breaks), then escape every `$` as `\$` outside the fenced block. Help branch: `show(vsCode ? HELP_MARKDOWN : HELP)`.
- [ ] **Step 4: Run** `node --test 'tools/cache-clock/test/*.test.mjs'`, all pass.
- [ ] **Step 5: Commit** `feat(cache-clock): Markdown help in VS Code chat (#69)` with the trailer.

### Task 3: Release v1.2.1 pins, checksums, README

**Files:**
- Modify (pin `cache-clock-v1.2.0` → `cache-clock-v1.2.1`): `tools/cache-clock/install.sh`, `README.md`, `tools/cache-clock/README.md`, `site/index.html`, `docs/features/cache-clock.html`, `docs/features/showcase/cache-clock/how-it-works.html`, `docs/features/showcase/cache-clock/diagram-install/candidate.json`, `docs/features/showcase/cache-clock/diagram-install/cache-clock-install.html`. Leave `docs/superpowers/plans/2026-11-20-cache-clock-issue-60.md` alone.
- Modify: `tools/cache-clock/README.md` VS Code section.

- [ ] **Step 1:** Replace every pin in the listed files (Edit tool, no `sed -i`). Verify: `grep -rn 'cache-clock-v1.2.0' docs site tools README.md` lists only the issue-60 plan doc.
- [ ] **Step 2:** `node tools/cache-clock/bin/checksums.mjs --write`, then `node tools/cache-clock/bin/checksums.mjs --check` exits 0.
- [ ] **Step 3:** README VS Code section: command output arrives as a card with OK; it collapses to "Answered: OK" after you press it (not a permanent message); a dismissed/cancelled card or a host without questions shows the text as an error box; while a card is open keep-warm pauses (up to 5 min); VS Code is detected by `VSCODE_CANVAS_DATA_DIR` or `ELECTRON_RUN_AS_NODE=1` (heuristic).
- [ ] **Step 4:** Run `node --test 'tools/cache-clock/test/*.test.mjs'` (includes `install.test.mjs`), all pass.
- [ ] **Step 5: Commit** `chore(cache-clock): pin install to cache-clock-v1.2.1` with the trailer.

## As shipped

Where the shipped code differs from the tasks above (the sections above are left as written):

- The command-output fallback fires on any answer except OK or EXPIRED, not only `UNASKED` or `null`.
- The failure notes read "showed it as an error note instead" (command cards), "the keep-warm note
  was not shown" (keep-warm cards) and "showed the confirm-with-yes note instead" (keep-warm
  confirmation).
- Help's fallback uses the plain `HELP`: `show(message, options, plain = message)` takes it as a third
  argument, and the help branch calls `show(vsCode ? HELP_MARKDOWN : HELP, undefined, HELP)`. VS Code
  without question UI also logs the plain `HELP` at error level.
