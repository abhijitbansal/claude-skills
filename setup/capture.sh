#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="${CLAUDE_SKILLS_HOME:-$(cd "${SCRIPT_DIR}/.." && pwd)}"
# shellcheck source=_lib.sh
# shellcheck disable=SC1091
source "${SCRIPT_DIR}/_lib.sh"

TOML="${REPO_ROOT}/claude-setup.toml"

# What setup can install again: enabled user-scope plugins from a GitHub marketplace. This repo's
# own come from setup's local_plugins step, so only the settings template names them, all of them.
KEPT="$(python3 - "${HOME}/.claude" "${REPO_ROOT}/.claude-plugin/marketplace.json" <<'PY'
import json, os, sys
home, manifest = sys.argv[1:3]
def load(path):
    return json.load(open(path)) if os.path.isfile(path) else {}
enabled = load(f"{home}/settings.json").get("enabledPlugins", {})
repos = {name: m["source"]["repo"] for name, m in load(f"{home}/plugins/known_marketplaces.json").items()
         if m.get("source", {}).get("source") == "github" and m["source"].get("repo")}
own = [p["name"] for p in load(manifest).get("plugins", [])]
plugins = []
for full, scopes in sorted(load(f"{home}/plugins/installed_plugins.json").get("plugins", {}).items()):
    name, _, market = full.partition("@")
    if name not in own and market != "claude-skills" and market in repos \
            and enabled.get(full, True) and any(s.get("scope") == "user" for s in scopes):
        plugins.append({"name": name, "marketplace": market})
used = {p["marketplace"] for p in plugins}
print(json.dumps({"plugins": plugins, "own": own,
                  "marketplaces": [{"name": n, "repo": r} for n, r in sorted(repos.items()) if n in used]}))
PY
)"

bold "1/4  Dotfiles"
# The template lands in a public repo. Settings keep only allowlisted keys and
# have ${HOME} rewritten to $HOME, and are scanned for secret-like values first;
# any hit stops the capture before anything is written. ~/.claude/CLAUDE.md is
# never read: it is prose about private work, which no scan can clear.
python3 - "${HOME}/.claude/settings.json" "${REPO_ROOT}/templates/user-settings.json" "${KEPT}" <<'PY'
import json, os, re, sys

settings_src, settings_out = sys.argv[1:3]
kept = json.loads(sys.argv[3])
home = os.environ["HOME"].rstrip("/")

# hooks and statusLine stay out: they run scripts only this machine has.
ALLOWED_KEYS = {
    "env", "permissions", "enabledPlugins",
    "extraKnownMarketplaces", "model", "advisorModel", "effortLevel",
    "alwaysThinkingEnabled", "outputStyle", "includeGitInstructions",
    "awaySummaryEnabled", "autoUpdatesChannel", "tui", "showThinkingSummaries",
    "editorMode", "showTurnDuration", "teammateMode", "inputNeededNotifEnabled",
    "agentPushNotifEnabled", "skipAutoPermissionPrompt",
}
PATTERNS = {
    "github-token": r"\bgh[pousr]_[A-Za-z0-9]{36,}",
    "github-pat": r"\bgithub_pat_[A-Za-z0-9_]{22,}",
    "anthropic-key": r"\bsk-ant-[A-Za-z0-9_-]{20,}",
    "api-key": r"\bsk-[A-Za-z0-9_-]{32,}",
    "slack-token": r"\bxox[abprs]-[A-Za-z0-9-]{10,}",
    "aws-access-key": r"\bAKIA[0-9A-Z]{16}\b",
    "private-key": r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
    "bearer-token": r"(?i)\bBearer\s+[A-Za-z0-9._~+/=-]{16,}",
    "url-credentials": r"://[^/\s:@]+:[^@\s/]+@",
}
# Key names that end like a secret (GITHUB_TOKEN, authToken, ANTHROPIC_API_KEY);
# a suffix match keeps counts such as MAX_THINKING_TOKENS out.
SECRET_KEY_NAME = re.compile(
    r"(?i)(token|secret|passw(or)?d|(api|access|private|secret)[_-]?key|credentials?)$")
# Looser suffixes (OPENAI_KEY, GITHUB_PAT, SERVICE_AUTH) also match harmless
# names, so they only count when the value looks like a credential: one
# unbroken run of 12+ characters that is not a variable reference or a path.
LOOSE_SECRET_KEY_NAME = re.compile(r"(?i)(key|pat|auth|authorization)$")
CREDENTIAL_LIKE_VALUE = re.compile(r"^[^\s$/\\]{12,}$")
hits = []

def is_secret_key(name, value):
    if SECRET_KEY_NAME.search(name):
        return True
    return bool(LOOSE_SECRET_KEY_NAME.search(name) and CREDENTIAL_LIKE_VALUE.match(value))

def scan_text(where, text):
    for name, pat in PATTERNS.items():
        if re.search(pat, text):
            hits.append(f"{where} ({name})")

def scan_tree(label, node, path=""):
    if isinstance(node, dict):
        for k, v in node.items():
            p = f"{path}.{k}" if path else k
            if isinstance(v, str) and v and is_secret_key(k, v):
                hits.append(f"{label} {p} (secret-like key name)")
            scan_tree(label, v, p)
    elif isinstance(node, list):
        for i, v in enumerate(node):
            scan_tree(label, v, f"{path}[{i}]")
    elif isinstance(node, str):
        scan_text(f"{label} {path}", node)

def normalise(node):
    if isinstance(node, dict):
        return {k: normalise(v) for k, v in node.items()}
    if isinstance(node, list):
        return [normalise(v) for v in node]
    if isinstance(node, str):
        return re.sub(re.escape(home) + r"(?=/|$|[\s\"'])", "$HOME", node)
    return node

settings = None
if os.path.isfile(settings_src):
    raw = json.load(open(settings_src))
    dropped = sorted(k for k in raw if k not in ALLOWED_KEYS)
    settings = normalise({k: v for k, v in raw.items() if k in ALLOWED_KEYS})
    # These folders exist only here, and their names can be private.
    if isinstance(settings.get("permissions"), dict):
        settings["permissions"].pop("additionalDirectories", None)
    if "enabledPlugins" in settings:
        names = [f"{p['name']}@{p['marketplace']}" for p in kept["plugins"]]
        names += [f"{name}@claude-skills" for name in kept["own"]]
        settings["enabledPlugins"] = {name: True for name in names}
    if "extraKnownMarketplaces" in settings:
        names = {m["name"] for m in kept["marketplaces"]}
        settings["extraKnownMarketplaces"] = {
            k: v for k, v in settings["extraKnownMarketplaces"].items() if k in names}
    scan_tree("~/.claude/settings.json", settings)
    if dropped:
        print(f"  → settings keys not captured: {', '.join(dropped)}")

if hits:
    print("  ✗ capture stopped: secret-like values found; nothing written:", file=sys.stderr)
    for h in hits:
        print(f"    - {h}", file=sys.stderr)
    sys.exit(3)
if settings is not None:
    with open(settings_out, "w") as f:
        json.dump(settings, f, indent=2)
        f.write("\n")
PY

write_section() {
  local section="$1" payload="$2"
  printf '%s' "${payload}" | uv run --quiet "${SCRIPT_DIR}/write_toml.py" "${TOML}" "${section}"
}

kept() { python3 -c 'import json,sys; print(json.dumps(json.loads(sys.argv[1])[sys.argv[2]]))' "${KEPT}" "$1"; }

bold "2/4  Marketplaces"
[[ -f "${HOME}/.claude/plugins/known_marketplaces.json" ]] && write_section marketplaces "$(kept marketplaces)"

bold "3/4  Plugins (user scope)"
[[ -f "${HOME}/.claude/plugins/installed_plugins.json" ]] && write_section plugins "$(kept plugins)"

bold "4/4  npx-skills"
LOCK="${HOME}/.agents/.skill-lock.json"
if [[ -f "${LOCK}" ]]; then
  payload="$(python3 - "${LOCK}" "${TOML}" <<'PY'
import json, sys, tomllib
data = json.load(open(sys.argv[1]))
left_out = set(tomllib.load(open(sys.argv[2], "rb")).get("capture", {}).get("left_out_skills", []))
out = []
for name, meta in sorted(data.get("skills", {}).items()):
    src = meta.get("source")
    if not src:
        continue
    if name in left_out:
        print(f"  → {name}: left out (see [capture] in the TOML)", file=sys.stderr)
        continue
    out.append({"source": src, "name": name})
print(json.dumps(out))
PY
)"
  write_section skills "${payload}"
fi

bold "Done. Review with:  git -C \"${REPO_ROOT}\" diff"
