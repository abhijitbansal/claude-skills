# Contributing

Thanks for your interest! This repo is a collection of AI-agent **skills**,
**plugins**, and **tools** that work across Claude Code, Codex, Copilot CLI, and
any AGENTS.md-aware agent.

## Ways to contribute

- **Fix a bug** in a skill, command, hook, or tool.
- **Add a skill** — a `SKILL.md` directory teaching an agent a reusable technique.
- **Improve docs** — clearer install steps, better examples, fixed typos.

## Repo layout

| Path | What |
| --- | --- |
| `plugins/` | the four plugins (`ios-dev`, `core-workflow`, `session-compass`, `social-post`) — `ios-dev` ships skills and commands, `core-workflow` adds agents and hooks, `session-compass` is a function-hook mod, and `social-post` ships one skill with Python scripts and a Swift helper. `portable-artifacts` lives in [its own repo](https://github.com/abhijitbansal/portable-artifacts); the marketplace lists it with a `git-subdir` source |
| `tools/` | the Copilot CLI extension (`cache-clock`) |
| `adapters/` | wire the skills into non-Claude tools |
| `AGENTS.md`, `CLAUDE.md` | contributor + agent conventions — `AGENTS.md` owns process (repo shape, the skills list, subagent rules, branch/commit/CI workflow); `CLAUDE.md` owns the behavioral guidelines |
| `setup/`, `templates/`, `claude-setup.toml` | the owner's personal machine seed — safe to ignore |
| `tests/` | bats + pytest suites |

## Adding or changing a skill

1. A skill is a directory with a `SKILL.md` whose frontmatter has `name` and a
   **trigger-rich `description`** (list the phrasings that should fire it — this
   is what makes the skill discoverable).
2. Keep skills tool-agnostic where possible: prefer reading config (e.g.
   `.claude/app.yml`) over hardcoding any one project's names or paths.
3. Put scripts under the skill's own directory; make them `set -euo pipefail`
   and portable (macOS bash 3.2 + Linux).
4. Add a row for it in `docs/skills-catalog.md`, then run
   `python3 scripts/build_catalog.py --write` to rebuild the site's catalog.

## Before opening a PR

```bash
bats tests/bats/                              # shell suites
uv tool run pytest tests/pytest -q            # TOML round-trip
shellcheck setup/*.sh adapters/*.sh plugins/**/*.sh
bash -n <any-changed-shell-script>            # quick syntax gate
```

CI runs the same suites on macOS and Ubuntu. Keep PRs focused, describe the
change and how you tested it, and flag anything that needs manual (device-only)
verification.

## Reporting issues

Use the issue templates. For anything security-sensitive, see
[SECURITY.md](SECURITY.md) instead of opening a public issue.
