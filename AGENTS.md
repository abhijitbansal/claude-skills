# AGENTS.md — claude-skills conventions

The engineering guide for **claude-skills**, for human contributors and AI
coding agents (Claude Code, Cursor, Codex, …). [`CLAUDE.md`](./CLAUDE.md)
imports this file (`@AGENTS.md`); other tools read it directly. To
confirm Claude Code loaded it, look at the session's context listing. The
**behavioral guidelines** live in `CLAUDE.md`; this file covers **process**.
Where the two overlap, CLAUDE.md wins on behavioral guidelines and this file
wins on process. The process rules are adapted from Cubby's `AGENTS.md` (Cubby
is named here on purpose).

---

## Repo shape (what agents touch)

- **Plugins** live under `plugins/<name>/` (skills, commands, hooks, agents);
  the machine bootstrap is `setup/setup.sh`, driven by `claude-setup.toml`.
- **`portable-artifacts`** lives in
  <https://github.com/abhijitbansal/portable-artifacts>: change that plugin,
  its gallery and its on-demand dependencies there, not here.
  `.claude-plugin/marketplace.json` lists it with a `git-subdir` source (an
  object, not a path), so any check that reads an entry's `source` as a
  directory must skip non-string sources. Its skills are not counted here.
- **Tests** are bats under `tests/bats/` and pytest under `tests/pytest/`. Run
  `bats tests/bats` after touching anything in `setup/` or a skill's shell
  scripts.
- **CI** is `.github/workflows/test.yml` (manifests, shellcheck, bats, pytest,
  and on PRs the commit-trailer and plugin-version checks);
  `claude-code-review.yml` posts an automated review, `site-qa.yml` checks the
  site in a browser on PRs that touch it, and `pages.yml` deploys the site from
  `docs/`/`site/`.
- **Site** pages (`docs/`, `site/`) follow the per-line copy-button contract in
  `CLAUDE.md`: one button per command, no `#` comments in `data-copy`.
  Home and each plugin's page list every skill (generated, see below); the text
  around the lists stays short: 350 words on home, 500 on a product page. The
  catalog searches everything, and `docs/architecture.html` draws the repo. Longer reference goes in the product's `README.md`. A
  page that goes away leaves a redirect or a notice at its old address
  (`tests/pytest/test_site_pages.py` checks both).
  `docs/features/portable-artifacts.html` is a redirect stub to that repo's
  site and keeps `location.hash`.

---

## Agent behavior

Follow the `claude-skills:guidelines` block in [`CLAUDE.md`](./CLAUDE.md)
(Think before coding · Simplicity first · Surgical changes · Goal-driven
execution); read it there if your tool does not load that file. Surgical
changes cover skill prose too: don't reformat or "clean up" adjacent text while
editing a skill for an unrelated reason.

- **One list holds the inventory: `docs/skills-catalog.md`.** Adding, renaming or
  removing a skill, command, agent or hook changes its row there, then
  `python3 scripts/build_catalog.py --write` rebuilds every list on the site: the
  catalog, the home page and each plugin's page. `Group` and `Title` are what
  visitors read, so write them and the last column in plain words. CI
  fails when something ships without a row, a row has nothing behind it, or a
  page is stale (`tests/pytest/test_build_catalog.py`). The catalog's search also
  reads each item's own `description`, so rebuild after changing one. Never edit a list
  between the `start` and `end` markers. State no skill counts anywhere else. A new
  plugin also needs a page in `docs/features/`, a row on `site/index.html` and a
  `README.md`; with more than one item, both pages need its `skills:<plugin>` markers.

---

## Subagents

- Dispatch prompts here deny commit by default. A subagent commits only when its
  prompt authorises it, and only on green; otherwise the orchestrating session
  commits.
- Stop an agent you started once its result is read and no follow-up is planned.
- A subagent never runs `rm`: a safety hook can hold it for 10 minutes and a
  subagent cannot answer (see
  `core-workflow:blast-radius-rm-hold-unattended-subagent-stall`). It writes
  scratch under `.scratch/` or the session scratchpad by literal path, leaves
  it in place and lists it in its report; the attended orchestrator removes it
  with one plain `rm -rf <literal absolute path>`, never a variable path.
- When dispatching, never give a code or skill change (scripts, hooks, tests,
  skill content, a `SKILL.md` body, a plugin manifest) to the cheapest model;
  use it only for searches, inventories, file moves and summaries. This is
  about dispatch only: it is never a reason for the current session to refuse
  work because of the model it runs as.
- Shell rules for Claude Code sessions in a worktree with the isolation guard
  (see `core-workflow:worktree-isolation-guard-refuses-complex-bash`): follow
  these, and put them in every dispatch prompt as COMMAND LIMITS. One plain
  command per Bash call with literal absolute paths; no `cd … &&`, pipes, `;`,
  shell variables, loops, heredocs, or paths outside the worktree except the session scratchpad;
  scripts via the Write tool under `.scratch/`; noisy commands run bare, with
  no pipe into `head`, `tail` or `grep`; no foreground `sleep` and no `timeout`
  (use Monitor with an until-loop); no `rm`.

---

## Branch & commit workflow

Multiple contributors; **PR + CI is the gate**. Work batches onto a feature
branch, opens a PR, and merges once CI is green and review passes.

- **Branch first — never commit work directly to `main`.** One integration
  branch and one PR per plan, wave or topic (`feat/<slug>`, `fix/<slug>`,
  `docs/<slug>`); the phases are commits on it (`fix(phaseN):` for follow-ups).
  Default to the session's current branch. On `main`, branch off and say so in
  one line, without asking. A second branch only when the owner asks;
  follow-ups go on the existing branch and PR, and sibling PRs are folded into
  it and closed. Stack branches only when the owner picks that. In a session
  worktree, rename a `worktree-*` branch to the prefix above before the first
  commit.
- **No finishing menu.** When `superpowers:finishing-a-development-branch`
  asks how to integrate and the plan names a PR, push the branch and open the
  PR; skip the merge/PR/keep menu.
- **Reviewing or testing a PR: work on that PR's own branch** (`gh pr checkout
  <n>`, or fetch `pull/<n>/head` and switch to it). Test there, and put
  follow-up commits (learnings, fixes) on the same branch so they ship with the
  PR. Push author rework (yours, or a reviewer's follow-up) to the original PR
  branch, not a new branch unless asked; open a superseding PR only when that
  branch cannot be pushed, and say why in the new PR. In a session worktree,
  push with `git push origin HEAD:<pr-branch>` rather than inventing a branch
  name. For a contributor's PR:
  - Reproduce each claimed bug with a failing test before you fix it, then
    leave one PR comment naming the fix commit sha and what it changed.
  - When several contributor PRs overlap, merge the oldest first and rebase
    the rest before re-review.
  - Close a duplicate PR with a comment that points at the surviving one;
    never merge it.
- **Commits are task-level and atomic:** conventional format
  (`feat`/`fix`/`refactor`/`docs`/`test`/`chore`), one logical change, each
  leaving the tree green (`bats tests/bats`, plus `shellcheck` where scripts
  changed). Prefer several focused commits over one sprawling commit; never
  bundle unrelated edits.
- **Standing authorization to commit and push** at natural boundaries, with no
  per-commit confirmation (subagents: see Subagents). Still pause and confirm
  before a **force-push**, a history rewrite of shared history, or pushing
  directly to a protected branch.
- **Push feature branches** with `-u` once a unit of work is complete and has
  had the pre-push review (gates below), then open a PR. PR body: analyze the
  full commit history (`git fetch origin`, then `git diff origin/main...HEAD`; in a
  fork, use the remote that points at this repo),
  draft a comprehensive summary, include a test plan. A bug-fix PR body opens
  with four lines: the symptom, the root cause, the fix, and the test that
  failed before it.
- **Pre-review gates, in order:** relevant tests green locally → a
  fresh-context reviewer (`/code-review` on the diff) **before the first
  push** → CI green on the PR, whose automated `claude-code-review` workflow
  also reviews → merge (see Merging) with no CRITICAL/HIGH unfixed from either
  review. Each code fix ships with a regression test that failed first (docs
  and prose fixes are exempt). MEDIUM/LOW may defer as follow-up commits.
- **Merging.** `main` needs the owner's approval, so the owner merges with one
  plain command: `gh pr merge <N> --squash --admin`. An agent confirms CI is
  green (`gh pr checks <N>`), then ends its report with that line, ready to
  paste. It runs the merge itself only when the owner asks for it in that turn,
  and then as the single plain command, never inside a pipe, `&&` chain or
  `$(…)`, which skip the allow rule, so the merge is denied (see
  `core-workflow:github-solo-branch-protection-codeowners`). Before merging a
  parent PR with `--delete-branch`, retarget each open child PR
  (`gh pr edit <child> --base main`): deleting the parent's branch closes the
  child, and a closed PR's base cannot be changed.
- **After the merge, verify the deploy.** A merge that touches `site/**` or
  `docs/**` triggers `pages.yml` (while Pages is enabled; see its header). Run
  `gh run list --workflow pages.yml --limit 3`; if no run started for the merge
  commit, start one with `gh workflow run pages.yml`. Poll until it is green,
  then fetch the live page and look for a marker from the change before saying
  it is deployed.
- **Plugin versions.** The `plugin-version-guard` job in `test.yml` fails a PR
  that touches `plugins/<name>/**` and leaves that plugin's
  `.claude-plugin/plugin.json` `version` unchanged. Make one bump per plugin
  per PR, and one `CHANGELOG.md` heading where the plugin keeps one (none here
  today): one version bump per merged release, not per commit. A change that
  ships nothing to users puts `[skip-plugin-bump]` in a commit message, which
  skips the check for the whole PR.
- **Site/inventory changes** that touch the copy-button contract must
  pass the per-line-copy discipline in `CLAUDE.md`. When the change is visual,
  verify rendered pages locally (Chrome MCP: navigate, inspect DOM,
  screenshot) before committing. `scripts/site-preview.sh` stages `site/` and
  `docs/` as `pages.yml` does, serves them on a free loopback port and prints
  each page URL; `scripts/site-preview.sh --stop` stops it.
  `scripts/site-qa.sh` then checks every page with
  [smokejumper](https://github.com/abhijitbansal/smokejumper) (about 40 s). Run it
  before pushing a change to `site/` or `docs/*.html`, and every time answer the
  anomaly and AI review packs it writes, as `smokejumper/REVIEW.md` says. CI
  (`site-qa.yml`) runs the checks on such PRs, without the AI review. It checks the
  light theme only, so look at dark by hand (the switch is in the top bar). Scroll
  and 3D effects are CSS only, few, and still for reduced motion. A new page needs an entry in
  `smokejumper/specs/specs.yaml`.
- **Local gate for the mod** (`session-compass`). CI does not run its
  TypeScript tests or type check, so run before you push, from the repo root:

  ```
  claude plugin validate plugins/session-compass
  claude --plugin-dir plugins/session-compass
  npx -y -p typescript@5.6.3 tsc -p plugins/session-compass
  claude plugin test plugins/session-compass
  ```

  The `claude --plugin-dir` run lays the gitignored `.claude-plugin/types` that
  `tsc` needs. Whether
  `claude plugin test` runs unauthenticated on a CI runner is unconfirmed, so
  there is no CI job for it yet.
- **Test installs in a temp dir.** Run an installer (`adapters/install.sh`,
  the portable-artifacts repo's `plugins/portable-artifacts/tools/install.mjs`,
  `npx skills add`) against a temporary directory or a fake `HOME`, never the
  repo checkout: a project-scope install leaves `.agents/`, `.claude/skills/`
  and `skills-lock.json` that shadow the plugin's skills for every later
  session here.

---

## Commit / PR trailers

End commit messages with exactly this one trailer:

```
Co-Authored-By: Claude <noreply@anthropic.com>
```

No model-named `Co-Authored-By` or `Claude-Session:` line, even where the
harness asks.

End PR bodies with the Claude Code generation trailer. Follow the repo's
existing PR style (see recent merged PRs for the house format).
