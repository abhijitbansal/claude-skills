# core-workflow

The work around the code: lessons become shared skills, merged branches get deleted, and work goes to the right agent.

```
/plugin marketplace add abhijitbansal/claude-skills
/plugin install core-workflow@claude-skills
```

Every skill, command, agent and hook is listed in the [catalog](../../docs/skills-catalog.md).

## Commands

- **`/learn [topic]`** distils a lesson from the session, checks it against the existing skills, extends one or drafts a new one, and hands off to `contribute` for the branch and the pull request.
- **`/cleanup-branches [--list]`** prints one `delete` or `keep` line per local and remote branch, with the pull request that proves the merge. It deletes a branch only when its tip is the head of a pull request merged into the default branch. `--list` stops at the list. Needs `gh` and Python 3.
- **`/contribute-skill`** runs the `contribute` skill. With `--skill` it makes a new skill; without it, it copies this machine's settings and plugin list into the repo, prints the diff and stops.
  - `--skill <name>` scaffolds a new skill, and `--plugin <plugin>` picks where it goes (default `core-workflow`)
  - `--message "<text>"` is the commit message and the pull request title
  - `--commit` or `--push`, without `--skill`, also commits, or commits, pushes and opens a pull request
  - `--no-pr` pushes the branch and opens no pull request
  - `--auto-merge` queues the merge once the checks pass

`contribute` and `/learn` work on your clone of claude-skills (`$CLAUDE_SKILLS_HOME`, by default `~/projects/claude-skills`), not on the repo you are in. Clone your fork if you cannot push here. Run its `setup/setup.sh` once: it adds the `claude-skills-contribute` command and installs `bats` and `uv`, which new skills are tested with. A new skill has no catalog row yet, so the first run stops there and leaves the branch for you or Claude to finish.

## Agents

Claude picks these when they fit, or you ask for one by name.

- **`implementer`** builds one bounded task, with the failing test first.
- **`reviewer`** reports on a diff or a pull request and edits no code.
- **`web-researcher`** looks up APIs and documentation, and returns a short answer with its sources.
- **`image-parser`** reads screenshots: text, differences between two pictures, cut-off titles.

The `subagent-dispatch` skill says which model to use and how to word the prompt.

## Hooks

- **`shellcheck-on-edit`** runs shellcheck on each `.sh` file Claude edits and shows what it found. It never blocks, and it does nothing when shellcheck is not installed.
- **`skill-hint`** points Claude at a lesson skill when one of a few known error texts shows up in a command's output.
