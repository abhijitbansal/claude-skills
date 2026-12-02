# Cache Clock: visible command output in VS Code chat (issue #69), v1.2.1

Short design (small change). Source: GitHub issue #69, which carries a locally tested fix.

## Intent

`/cache-clock help` (and every other `/cache-clock` command) completes with no visible output
in current VS Code Copilot chat, while the CLI prints it. Make command output readable in
VS Code without changing CLI output, and ship it as release `cache-clock-v1.2.1`.

## Root cause (confirmed against `tools/cache-clock/extension/lib/wiring.mjs`)

1. `isVsCode` checks only `VSCODE_CANVAS_DATA_DIR`, absent in the observed host, so output goes
   to `session.log` at info level, which that host only writes to its log file.
2. `show()` starts the OK card through `quietly()`, which drops the promise. The command returns,
   and the host cancels the still-open card (shown as "skipped").

## Goals

- Every `/cache-clock` command's output is visible in VS Code chat until the user presses OK.
- If the card cannot be shown, or is dismissed or cancelled, the same text appears as an
  error-level log (the one level VS Code chat renders).
- Help in VS Code renders as Markdown (headings, one command per bullet, fenced report command).
- CLI output (including a CLI running inside VS Code's integrated terminal) is unchanged.
- One-line install keeps working: pins, checksums and docs move to `cache-clock-v1.2.1` together.

## Non-goals / anti-goals

- No durable assistant-message output API (none exists in the SDK; handlers return `void`).
- Keep-warm notifications must never become error boxes (`KEEPWARM_WARN` contract): they keep
  today's unawaited card with no fallback.
- No change to pricing, guard, thresholds or keep-warm behaviour.
- No tag or GitHub release from the agent: the owner tags the merge commit.

## Approaches considered

- **A. Issue's patch as written.** Awaits `show()` everywhere, falls back on every non-OK answer,
  picks Markdown by `message === HELP`. Rejected as-is: it also changes `notifyKeepWarm`
  (dismissed keep-warm card becomes an error box), falls back after a 5-minute timeout the user
  already saw, leaves `saveSettings`' unreturned `show()` floating, and couples format choice to
  string identity.
- **B. Issue's core, split by caller (chosen).** Command output path awaited with fallback;
  notification path unchanged; Markdown chosen in the help branch.
- **C. Structured help source rendered to plaintext and Markdown.** Most robust, but rewrites
  `HELP` and risks CLI drift. Rejected (YAGNI); a pinned Markdown test covers fragility of the
  derived transform.

## Design (B)

- `isVsCode(env)`: `VSCODE_CANVAS_DATA_DIR` **or** `ELECTRON_RUN_AS_NODE === "1"`. Comment states
  it is a heuristic, not a host-identity contract; `TERM_PROGRAM=vscode` alone stays CLI.
- `show(message, options)` (command output) becomes `async` and, in VS Code with question UI,
  awaits `askUser(message, [OK])`. Fallback to `say(message, { level: "error" })` when the answer
  is `UNASKED` (could not ask / ask threw) or `null` (dismissed, autopilot cancel). `EXPIRED` and
  `OK` log nothing more. Without question UI: unchanged (error level in VS Code, caller options in
  CLI).
- `notify(message)` (new, for `notifyKeepWarm`): today's fire-and-forget card, no fallback.
- `saveSettings` returns its failure `show()` so the command awaits it.
- `runCommand` help branch: `show(vsCode ? HELP_MARKDOWN : HELP)` (`vsCode` passed in ctx).
- `format.mjs`: `HELP` unchanged; new `HELP_MARKDOWN` derived from it per the issue, plus `$`
  escaped as `\$` so VS Code chat math cannot eat the price lines.
- `askUser` failure note takes a context-specific suffix: the guard keeps "used the refuse-once
  note instead"; command cards say "showed it as a plain note instead".
- Trade-off accepted: an open command card counts as an open question, so keep-warm pings pause
  until OK or the 5-minute timeout.

## Tests (red first, `node --test tools/cache-clock/test/*.test.mjs`)

New `tools/cache-clock/test/output.test.mjs`, through real `attach()` + fake host:
Electron-hosted VS Code shows help card; legacy detection still works; `TERM_PROGRAM=vscode`
alone prints plaintext; no question UI falls back to error level; command stays pending until OK;
dismissed (`null`) and thrown questions fall back to full text at error level; expired does not
fall back; a dismissed keep-warm card does not become an error box; Markdown has headings,
command bullets, a fenced report command and escaped `$`. Replace
`wiring.test.mjs` "returns without waiting for OK" with the pending-until-OK contract; re-check the
other VS Code tests (`wiring.test.mjs:77`, `wiring-keepwarm.test.mjs:576`,
`wiring-keepwarm-limits.test.mjs:143`, `wiring-selection.test.mjs:307`).

## Release

Bump every live pin `cache-clock-v1.2.0` to `cache-clock-v1.2.1` (`install.sh`, both READMEs,
`site/index.html`, `docs/features/cache-clock.html`, showcase `how-it-works.html` and the install
diagram source + render); historical plan docs keep old pins. Regenerate checksums with
`node tools/cache-clock/bin/checksums.mjs --write`. README: acknowledgment requirement,
transient card (collapses to "Answered: OK"), error-box fallback, Electron heuristic.

## Left to the builder

Exact test helper shapes, README wording, commit split.

## As shipped

Where the shipped code differs from the design above (the sections above are left as written):

- The command-output fallback fires on any answer except OK or EXPIRED, not only `UNASKED` or `null`.
- The failure notes read "showed it as an error note instead" (command cards), "the keep-warm note
  was not shown" (keep-warm cards) and "showed the confirm-with-yes note instead" (keep-warm
  confirmation). "showed it as a plain note instead" was not used.
- Help's fallback and its no-question-UI branch in VS Code use the plain `HELP`, not
  `HELP_MARKDOWN`: `show(message, options, plain = message)` takes the plain text as a third argument.
