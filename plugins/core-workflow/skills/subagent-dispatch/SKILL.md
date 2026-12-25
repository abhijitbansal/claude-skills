---
name: subagent-dispatch
description: Use before dispatching any subagent, teammate or Workflow stage (Agent, Workflow, SendMessage) to pick the model tier and effort, word the dispatch prompt (commit authorization, COMMAND LIMITS, QUIET rule, report-only reviewers, report delivery, schemas), and decide whether to reuse a warm agent. Also use when writing a Workflow script or an agent definition's frontmatter.
---

# Subagent dispatch: right model, right effort

Claude Code only: the tool, setting and model names below are its own.

Every Agent / Workflow dispatch sets the **model** explicitly and the **effort** wherever the tool allows (Workflow stages take `opts.effort`; the `Agent` tool takes `effort`). Omitted, it uses the agent definition's `effort:`, then other settings that may not match your session. Setting `CLAUDE_CODE_SUBAGENT_MODEL=sonnet` in your settings makes a forgotten model land on the executor tier.

Precedence: a session-level instruction (spawn cap, "do not double-check with subagents") wins, then a repo's AGENTS.md routing section, then the defaults below. **Model names live in one place:** the repo's AGENTS.md tier-mapping line where it has one. The names below are defaults, not a second source of truth.

## Agent definitions (shipped with this plugin)

- **`core-workflow:implementer`** (Sonnet, effort high): TDD, COMMAND LIMITS, QUIET rule and REPORT DELIVERY are built in. Dispatch prompt still states commit authorization and the literal trailer.
- **`core-workflow:reviewer`** (Opus, effort medium): report only, one allowed write (its report file). Dispatch prompt names the report path; the report-everything sentence is built in.
- A repo's own `.claude/agents/` reviewer wins, such as one for its language.

## Tiers

Ask for each stage first: **does it need judgment?** If not (scraping, digests, inventory, counting), write a script. If a script cannot do it, use Haiku.

- **Planner tier** (Fable; Opus if unavailable) + `high`: planning, architecture, clustering, judging, and the few hardest verifications. `xhigh` for one hardest verify; never `max` for fleets.
- **Reviewer tier** (Opus) + `medium`: phase-gate review of an executor-authored diff, and verifier fleets. Adversarial and final reviews may run at `high`.
- **Executor tier** (Sonnet) + `high`: implementation. Move a task to Opus only after two different fixes failed on the same problem, with the cause written down first. Breadth mining and finders at `medium`.
- **Chore tier** (Haiku, or Sonnet at `low` when a little judgment is needed): inventory, grep sweeps, digests, file moves, summaries.
- **Verifier cap:** at most 2 verifiers per finding and at most 20 verifier agents per run. Fable verifies only the hardest few, never a whole fleet; the rest run at the reviewer tier. An adversary is a fresh-context agent; it need not outrank the author, but it must not share the author's context.
- **Spend checkpoint:** before any fan-out, state the planned agent count and tiers in one line and continue. Stop and ask before more than 4 dispatches, or more than 10 where the user has said to fan out freely; never pass 20.
- Escalate **effort one step before tier**. Committed agent definitions pin `model:` and `effort:` in frontmatter.
- **Orchestration shape (heuristic):** more than about 8 dispatches usually means a Workflow script (deterministic fan-out, schema-validated aggregation), not an agent team. Teams for long-lived roles that need cross-talk, whatever the count. A repo AGENTS.md orchestration-modes rubric overrides this count.

## Parallel runs

Orchestrator only; a subagent follows its dispatch prompt and does not fan out.

- **At most, and only where the user or the repo's instructions allow commits:** the per-writer worktrees, their branches, and the local merge into the integration branch. Never a PR merge, a push of a worker branch, or a branch deletion.

- **Split criteria:** units with disjoint files and no shared generated file (lockfile, project spec, snapshots). Run them at once: several Agent calls in one message, or Workflow `pipeline()` (`parallel()` only where all results are needed together). Stay serial where a unit needs another's output or a serial resource. Git repo only; give each writer its own build directory and ports, and let one agent own a simulator.
- **Cost:** parallelism buys wall-clock, never a higher tier. Add an agent only for an independent unit that would otherwise wait. Spend checkpoint per § Tiers. At most 4 parallel writers unless the user raises it.
- **Writers:** each writer's dispatch authorizes local commits on its worktree branch and forbids push. Only the integration branch is pushed. Name the gates the writer must not run (simulator/`xcodebuild` tests, browser runs, migrations) and the narrower check it runs instead.
- **Base ref:** before fan-out, confirm each worktree starts at the integration branch HEAD (`git log -1` in the worktree). If not, the writer runs `git merge --ff-only <integration>` first.
- **Merge:** the orchestrator merges worker branches into the integration branch one at a time and runs the serial gate after each. It resolves trivial textual conflicts only. A red gate, or a conflict that needs design judgment, goes to an executor-tier fix pass in that worktree.
- **Review:** once, on the integrated diff at the phase gate, before the push. Review a worker branch alone only when it touches authentication or authorization, user input or data, DB queries, the file system, external APIs, crypto or payments; name the security lens in that prompt.
- **Gate (yours, never in the reviewer's prompt):** CRITICAL (security, data loss) and HIGH (bug, significant quality issue) block the push. MEDIUM: fix or defer as a follow-up. LOW: optional. A repo may relax HIGH.
- **Reuse:** a warm agent for a follow-up on its own unit (fix pass, revision); a new unit gets a new writer.
- **Background:** run long work with `run_in_background` and do independent steps meanwhile. The harness notifies on exit: do not poll. Use one `Monitor` only for a condition with no exit event.
- **Cleanup:** the harness auto-removes an unchanged isolation worktree. Leave changed ones in place, never `remove` without asking (§ Close when done). List merged worker branches and their worktrees in the final report and leave deleting them to the user.
- **Design work** stays in one writer, so one eye keeps it consistent.

## Dispatch prompt rules

- **Commit authorization, for subagents:** every dispatch prompt states whether the agent may commit/push and gives the literal trailer line (the repo's own, else `Co-Authored-By: Claude <noreply@anthropic.com>`; no model-named or `Claude-Session:` lines). "Write the file" is not authorization to commit. When implementers may not commit, the orchestrator commits on green, if it has that permission itself.
- **COMMAND LIMITS block** (paste into every implementer and reviewer prompt unless this plugin's `implementer`/`reviewer` agent is used). Why: worktree guards refuse compound commands, and a hold on `rm` stalls an agent nobody is watching (`core-workflow:worktree-isolation-guard-refuses-complex-bash`, `core-workflow:blast-radius-rm-hold-unattended-subagent-stall`). With neither guard, shorten it:
  ```
  COMMAND LIMITS: one plain command per Bash call with literal absolute paths; no cd && chains,
  pipes, ;, shell variables, loops or heredocs; no paths outside the worktree except the
  session scratchpad; write scripts with the Write tool under <repo>/.scratch/ or the session
  scratchpad; never run rm (leave scratch in place and list it in the report); run noisy
  commands (build, test, lint) bare, never piped into head/tail/grep; no foreground sleep, wait
  with one Monitor until-loop.
  ```
- **QUIET rule** (same prompts): while a gate, build or test runs, wait with one Monitor until-loop. Do not end the turn, and do not message the lead with "still waiting" or progress pings. Send exactly one final message.
- **Reviewers report only:** reviewer/teammate dispatches say "report only — never write session logs / project docs". A reviewer's one allowed write is its report file at the absolute path named in the prompt. Carry this sentence verbatim (models read a severity bar as a reporting filter; the `reviewer` agent already has it):
  > Report every issue you find, including ones you are uncertain about or consider low-severity. Do not filter for importance or confidence at this stage — a separate verification step will do that. Your goal here is coverage: it is better to surface a finding that later gets filtered out than to silently drop a real bug. For each finding, include your confidence level and an estimated severity so a downstream filter can rank them.
- **Never `SendMessage` a review or re-review to the agent that authored the change.** Re-review goes to a fresh reviewer; the author gets only the findings to fix.
- **Reviewer briefs:** give the reviewer the user-visible claim, not only the diff. Re-derive any residual risk the implementer reported instead of trusting it. Repair-stage and fix-of-fix commits get the same review as task commits.
- **Verify prompts embed the exact sanctioned invocation** with all flags. A bare build/test command invites a repair agent to invent machine-wide fixes.
- **Schema != substance:** structured output can validate while holding placeholder garbage. Workflow scripts add a content sanity check (min length, non-placeholder) and one retry.
- **Superpowers prompt files**, if that plugin is installed: name them by skill (`superpowers:subagent-driven-development`) or a version glob, never a pinned `~/.claude/plugins/cache/.../superpowers/<version>/` path; autoUpdate replaces it.
- **Caching:** subagents don't share your prompt cache. Anchor `file:line` instead of pasting code, continue warm agents via `SendMessage` over respawning (never for a review of their own change), iterate within the cache TTL (about 5 minutes for subagents), and give every data-returning dispatch a schema.

## Report delivery

Put this block in every prompt for an agent that can write files. For one that cannot, use the block in `core-workflow:subagent-report-truncation-delivery-contract` instead. Never paste both:

```
REPORT DELIVERY: write the full report to <absolute path>. Return that path plus a summary
of at most 2,500 characters, verdict first, ending with the line END OF REPORT.
Send the report once.
```

Reports are cut at about 3,000 to 4,000 characters (estimated from transcripts). For review rounds, prefer a Workflow stage with a schema over free text. If a report never arrives, follow the Recovery section of `core-workflow:subagent-report-truncation-delivery-contract` instead of asking the agent to "send the rest".

## Close when done

Close each agent, teammate, background task, shell, dev server, watcher, `Monitor` stream, cron and browser tab you started once its result is read and no follow-up is planned. Keep an agent only if you will message it again within about 5 minutes (its prompt cache).

- Agents and teammates: `TaskStop` by name or ID (a teammate by `name@session`); a completed agent still resumes via `SendMessage`, cold. Shells, dev servers, watchers, `Monitor` streams: `TaskStop` (track their IDs). Crons: `CronDelete`; in `/loop` dynamic mode end with `ScheduleWakeup` `stop: true`.
- Browsers: close tabs you opened (`mcp__claude-in-chrome__tabs_close_mcp`, if that extension is in use); quit any headless browser you started.
- Worktrees: don't call `ExitWorktree` unprompted and never use `remove` without asking (it deletes the branch); at branch end tell the user the worktree is still open.
- Before the final report check `ListAgents` and your own shells, close what you started, and name anything left open and why. Never stop an agent or process another session started; report it.
- On `fork failed: Device not configured`, stop idle teammates before spawning again, and fall back to an in-process Agent or a Workflow stage.
