---
name: contribute
description: "Contribute a change or new skill back to the claude-skills seeding repo from any working directory. Use when the user says \"contribute this back\", \"add this to claude-skills\", \"share this skill\", or invokes /contribute-skill. Wraps the claude-skills-contribute script: branches, validates, commits, opens a PR. Refuses on dirty tree and unauthenticated gh."
---

# Contribute to claude-skills

Drives `claude-skills-contribute` from any repo or machine.

## When to use

- User wrote a new custom skill locally and wants it shared.
- User changed an existing skill, agent, hook, or command in claude-skills and wants the change captured + reviewed.
- User installed/removed a Claude plugin or npx skill and wants the manifest snapshotted.

## Steps

1. Confirm the user's intent — capture state, or scaffold a new skill? Ask if ambiguous.
2. Run `claude-skills-contribute --skill <name> [--plugin <plugin>] --message "<msg>"` for a brand-new skill, or `claude-skills-contribute --message "<msg>"` to capture live state.
   - `--plugin` picks the target plugin; default `core-workflow`. It must already exist under `plugins/`.
   - `--skill` scaffolds the `templates/skill.md.example` placeholder (substituting the name) into `plugins/<plugin>/skills/<name>/`, then runs bats and pytest BEFORE committing, and commits only that skill directory. It fails before branching when `bats` or `uv` is not installed. It fails on a dirty claude-skills tree and if the skill dir already exists (that failure leaves you on a new `contrib/…` branch; switch back and delete it).
   - A freshly scaffolded skill fails `test_build_catalog.py::test_the_real_catalog_is_current` (it has no catalog row), so the script stops with "pytest failing — leaving branch contrib/…" and the scaffold stays UNCOMMITTED on that branch. Expect this. To ship real content, add `--no-pr`, then on that branch overwrite the scaffold, do step 3, run `bats tests/bats` and `pytest tests/pytest -q`, commit, push, and `gh pr create` yourself.
   - Extending an existing skill is not a `--skill` job: start from an updated `main` in `${CLAUDE_SKILLS_HOME:-$HOME/projects/claude-skills}` on a clean tree, branch manually, edit, commit, push, `gh pr create`.
   - Capture mode (no `--skill`) copies `~/.claude/settings.json` into `templates/` and rewrites the lists in `claude-setup.toml`. It never reads `~/.claude/CLAUDE.md`. Settings keep only allowlisted keys with your home path rewritten to `$HOME`, and a secret-like value stops the capture before anything is written (it names the key, never the value). It then prints the diff and stops on the `contrib/…` branch without committing. Review the diff for secrets and private names, then commit the listed paths yourself (`git add -- <paths>` and `git commit` in the claude-skills checkout), push, and open the PR. A rerun on that dirty branch is refused, so `--commit` (commit only) or `--push` (commit, push, PR) is for a one-shot run from a clean tree once you trust the capture. Only the paths capture wrote are ever staged.
   - `--auto-merge` queues the merge (`gh pr merge --auto`); it is not merged when the script exits. On claude-skills the solo CODEOWNERS rule still blocks it until the owner merges with `--admin`.
   - A PR that touches `plugins/<name>/**` needs one `plugin.json` version bump for that plugin (plus one CHANGELOG heading where the plugin keeps a CHANGELOG), or `[skip-plugin-bump]` in a commit message when it ships nothing to users; see the `plugin-version-guard` job in `.github/workflows/test.yml`.
3. If this added, renamed or removed a skill, command, agent or hook, update the
   catalog in the same PR: edit its row in `docs/skills-catalog.md` (the one list
   written by hand), then run `python3 scripts/build_catalog.py --write` to
   rebuild the lists on the catalog, the home page and the plugin's page (commit every
   page it names). Rebuild after changing a `description` too. Without it CI fails and names what is missing. A
   new plugin also needs a page in `docs/features/`, a row on `site/index.html`
   and a `README.md`.
   Skip this step only for changes that touch no skill/command/agent/hook (e.g. a pure bugfix inside an existing skill's script).
   If the change adds or edits a command block on any site page, follow the per-line copy-button convention in this repo's `CLAUDE.md` ("Working in this repo") — one button per command, comment-free `data-copy`.
4. Surface the PR URL printed by `gh`.
5. If `--no-pr` was used (e.g. offline), tell the user the branch name so they can push later.

## Hard rules

- Never run with `--auto-merge` unless the user explicitly asks.
- Refuse if `gh auth status` fails — tell the user to run `gh auth login` first.
- Do not stash or rewrite working tree state in the user's current repo. claude-skills-contribute operates on `$CLAUDE_SKILLS_HOME`, not the caller's cwd.
- Never skip the site-sync step (3) silently when it applies — a new skill with no site entry is what caused this exact drift previously.
