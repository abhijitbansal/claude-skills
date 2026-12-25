# Repository Architecture

> Visual version: [architecture.html](architecture.html) (open in a browser)

`claude-skills` is three things in one repo:

1. A **Claude Code plugin marketplace** hosting three focused plugins, and listing one more from its own repo.
2. A home for a **standalone tool**: the Cache Clock extension for Copilot CLI.
3. **Adapters** that wire the same skills into Codex, Copilot CLI, and any AGENTS.md-aware agent.

Plus private **seed machinery** that rebuilds the owner's full dev environment on a fresh machine.

## System overview

```mermaid
flowchart TD
  MP["marketplace.json (.claude-plugin/)"]
  IOS["ios-dev — 59 skills · 6 cmds"]
  CW["core-workflow — 21 skills · 3 cmds · 4 agents · 2 hooks"]
  PA["portable-artifacts — own repo · git-subdir"]
  SC["session-compass — compass band · /compass pane"]
  SP["social-post — 1 skill · X and LinkedIn"]
  CCLK[("tools/cache-clock — Copilot CLI extension")]
  AD["adapters/install.sh"]
  SEED["setup/ — setup.sh · capture.sh · contribute.sh"]
  CC(("Claude Code"))
  OTHER(("Codex / Copilot / AGENTS.md agents"))

  MP --> IOS & CW & SC & SP
  MP -.->|git-subdir| PA
  CC -->|"/plugin marketplace add"| MP
  SEED -->|local_plugins step| CC
  AD -->|symlink skills| OTHER
  CCLK -->|"install.sh → ~/.copilot/extensions"| OTHER
  IOS & CW & SP -->|skills/| AD
```

## The four plugins

| Plugin | One-liner | Contents |
| --- | --- | --- |
| `ios-dev` | build → screenshot → phone → ship | app-preview, ios-build, release skills; `/preview`, `/fix` |
| `core-workflow` | everyday glue | contribute, learn-lesson, github-repo-go-public-preflight-scan, github-solo-branch-protection-codeowners, repo-bootstrap, subagent-dispatch, branch-test-checklist skills; `/contribute-skill`, `/learn`, `/cleanup-branches`; image-parser, web-researcher, implementer + reviewer agents; shellcheck-on-edit hook |
| `session-compass` | what each session has done, is doing and has next | compass band with the open pull request, `/compass` pane, `compass_status` tool; capture + register hooks |
| `social-post` | draft → read → tap → posted | social-post skill: drafts for X and LinkedIn, sent by the owner through the official APIs; Python scripts and a Touch ID helper in Swift (macOS) |

### Companion plugin

| Plugin | One-liner | Contents |
| --- | --- | --- |
| `portable-artifacts` | companion plugin in its own repo, [abhijitbansal/portable-artifacts](https://github.com/abhijitbansal/portable-artifacts): dashboards, diagrams, explainer pages, 3D scenes and animated videos from a prompt, offline | listed here with a `git-subdir` source, so `portable-artifacts@claude-skills` still installs it; see its [site](https://abhijitbansal.github.io/portable-artifacts/) |

Full per-item descriptions: [skills-catalog.md](skills-catalog.md).

## How installs flow

**Public user, Claude Code** — two commands:

```
/plugin marketplace add abhijitbansal/claude-skills
/plugin install <name>@claude-skills
```

**Public user, other agents** — clone, then one script:

```bash
adapters/install.sh codex      # or copilot, agents-md, all
```

**Owner, fresh machine** — `setup/setup.sh` runs ten idempotent steps:

```
preflight → claude → marketplaces → plugins → skills → skills_schedule → dotfiles → guidelines → local_plugins → symlinks
```

The `local_plugins` step adds this repo as a local marketplace and installs every plugin listed in
`marketplace.json` — the owner's machines use the **same mechanism the public does**, so there is no
second code path to drift. The `symlinks` step also cleans up pre-plugin-era symlinks and puts
`claude-skills-contribute` on PATH.

## Directory map

| Path | What |
| --- | --- |
| `.claude-plugin/marketplace.json` | marketplace manifest — the list of plugins |
| `plugins/<name>/` | one plugin each: `.claude-plugin/plugin.json` + `skills/`, `commands/`, `agents/`, `hooks/` |
| `tools/cache-clock/` | Copilot CLI extension (prompt-cache clock + cold-send guard), `bin/report.mjs`, node tests |
| `adapters/install.sh` | codex / copilot / agents-md wiring |
| `setup/` | seed machinery (setup, capture, contribute) |
| `templates/`, `claude-setup.toml` | personal machine seed data |
| `tests/` | bats (shell) + pytest suites |

## Testing

- `bats tests/bats/` — shell behavior: setup steps, adapters, contribute flow, skill scripts, manifest validation.
- `uv tool run pytest tests/pytest -q` — TOML parse/write round-trip.
- `(cd tools/cache-clock && node --test "test/*.test.mjs")` — Cache Clock's clock, guard, report and installer.
- CI (GitHub Actions, macOS + Ubuntu): manifest validation, shellcheck, all three suites.
