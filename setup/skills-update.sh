#!/usr/bin/env bash
# Weekly job body: update globally installed npx skills (vercel-labs "skills" CLI),
# but only those whose skills.sh security audits are clean or already reviewed.
# It lists outdated skills (`skills check --json`), lets skill_audit_gate.py read
# their audits, then updates the cleared ones by name. Held skills stay at their
# installed version until their flag is added to the accepted file.
# Run by the launchd agent that setup.sh's `skills_schedule` step installs; safe to
# run by hand too. Appends a timestamped log and a before/after summary of
# ~/.agents/.skill-lock.json (skill name + updatedAt) to
# ~/Library/Logs/claude-skills/skills-update.log, and exits non-zero on a failure.
# A failure, or a change in what is held, also shows a macOS notification.
#
# Env (all optional):
#   SKILLS_NPX          absolute path to npx (the plist sets it at install time)
#   SKILLS_LOCK_FILE    lock file to diff (default ~/.agents/.skill-lock.json)
#   SKILLS_NPX_TIMEOUT  seconds before a hung npx is killed (default 900 = 15 min)
#   SKILLS_ACCEPTED     reviewed audit flags, `owner/repo/name provider...` per line
#                       (default ~/.config/claude-skills/accepted-skill-audits.txt)
#   SKILLS_NOTIFIER     osascript binary for notifications (default /usr/bin/osascript)
#   SKILLS_EXTRA_PATH   dirs put on PATH after npx's own (default
#                       /opt/homebrew/bin:/usr/local/bin); the one place PATH is set
set -uo pipefail

LOCK="${SKILLS_LOCK_FILE:-${HOME}/.agents/.skill-lock.json}"
LOG_DIR="${HOME}/Library/Logs/claude-skills"
LOG="${LOG_DIR}/skills-update.log"
HELD_STATE="${LOG_DIR}/held.txt"
ACCEPTED="${SKILLS_ACCEPTED:-${HOME}/.config/claude-skills/accepted-skill-audits.txt}"
NOTIFIER="${SKILLS_NOTIFIER:-/usr/bin/osascript}"
GATE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/skill_audit_gate.py"
DEFAULT_TIMEOUT=900
TIMEOUT="${SKILLS_NPX_TIMEOUT:-${DEFAULT_TIMEOUT}}"
MAX_LOG_BYTES=1048576
KEEP_LOG_LINES=2000

mkdir -p "${LOG_DIR}"

log() { printf '[%s] %s\n' "$(date '+%Y-%m-%dT%H:%M:%S%z')" "$*" >> "${LOG}"; }

# The text travels as argv, never inside the AppleScript source.
notify() {
  [[ -x "${NOTIFIER}" ]] || { log "no notifier at ${NOTIFIER}"; return 0; }
  "${NOTIFIER}" -e 'on run argv' \
    -e 'display notification (item 1 of argv) with title "Weekly skills update"' \
    -e 'end run' "$1" > /dev/null 2>&1 || log "notification failed"
}

# Keep the log under ~1 MB: when it is bigger, keep only its last lines.
if [[ -f "${LOG}" ]]; then
  log_bytes="$(wc -c < "${LOG}")"
  if [[ "${log_bytes}" -gt "${MAX_LOG_BYTES}" ]]; then
    if tail -n "${KEEP_LOG_LINES}" "${LOG}" > "${LOG}.trim" && mv "${LOG}.trim" "${LOG}"; then
      log "log trimmed to its last ${KEEP_LOG_LINES} lines (was ${log_bytes} bytes)"
    else
      rm -f "${LOG}.trim"
    fi
  fi
fi

if ! [[ "${TIMEOUT}" =~ ^[1-9][0-9]*$ ]]; then
  log "SKILLS_NPX_TIMEOUT '${TIMEOUT}' is not a positive integer; using ${DEFAULT_TIMEOUT}"
  TIMEOUT="${DEFAULT_TIMEOUT}"
fi

BASE_PATH="${PATH:-/usr/bin:/bin:/usr/sbin:/sbin}"
NPX="${SKILLS_NPX:-$(command -v npx 2>/dev/null || echo /opt/homebrew/bin/npx)}"

# launchd starts jobs with a near-empty PATH. npx is a node script, so node must
# be reachable: put npx's own directory first, then the usual install prefixes.
set_path() {
  local extra="${SKILLS_EXTRA_PATH-/opt/homebrew/bin:/usr/local/bin}"
  PATH="$(dirname "${NPX}")${extra:+:${extra}}:${BASE_PATH}"
  export PATH
}
set_path

if [[ ! -x "${NPX}" ]]; then
  # The pinned path can go stale (node upgrade, moved prefix): look on PATH.
  found="$(command -v npx 2>/dev/null || true)"
  if [[ -n "${found}" && -x "${found}" ]]; then
    log "SKILLS_NPX ${NPX} is not executable; falling back to ${found}"
    NPX="${found}"
    set_path
  else
    log "FAILED: npx not executable at ${NPX}"
    notify "Failed: npx not found. See ${LOG}"
    exit 126
  fi
fi

TMP_DIR="$(mktemp -d)"
trap 'rm -rf "${TMP_DIR}"' EXIT
BEFORE="${TMP_DIR}/before.json"
OUT="${TMP_DIR}/npx.out"
TIMED_OUT="${TMP_DIR}/timed-out"
CHECK="${TMP_DIR}/check.json"
DECISIONS="${TMP_DIR}/decisions"
HELD="${TMP_DIR}/held"

if [[ -f "${LOCK}" ]]; then cp "${LOCK}" "${BEFORE}"; else echo '{}' > "${BEFORE}"; fi

# run_npx OUT ERR ARGS...: npx in its own process group, killed after ${TIMEOUT}s.
# Returns npx's exit code, or 124 after a timeout.
run_npx() {
  local out="$1" err="$2" rc watchdog_pid
  shift 2
  rm -f "${TIMED_OUT}"
  # Job control gives npx its own process group (pgid == npx_pid), so a timeout
  # can take down npx and everything it spawned, grandchildren included.
  set -m
  "${NPX}" "$@" < /dev/null > "${out}" 2> "${err}" &
  npx_pid=$!
  set +m
  # Watchdog (macOS has no timeout binary): TERM npx's whole group after
  # ${TIMEOUT}s, KILL whatever is left after a 5 s grace. Ends by itself once the
  # group is gone.
  (
    waited=0
    while kill -0 "${npx_pid}" 2>/dev/null; do
      if [[ "${waited}" -ge "${TIMEOUT}" ]]; then
        : > "${TIMED_OUT}"
        kill -TERM -- "-${npx_pid}" 2>/dev/null
        grace=0
        while kill -0 -- "-${npx_pid}" 2>/dev/null; do
          if [[ "${grace}" -ge 50 ]]; then
            kill -KILL -- "-${npx_pid}" 2>/dev/null
            break
          fi
          sleep 0.1
          grace=$((grace + 1))
        done
        exit 0
      fi
      sleep 1
      waited=$((waited + 1))
    done
  ) > /dev/null 2>&1 &
  watchdog_pid=$!
  # launchd's TERM (bootout) reaches this script only; pass it on to npx's group.
  # shellcheck disable=SC2064  # expand the pids now: they are locals
  trap "kill ${watchdog_pid} 2>/dev/null; kill -TERM -- -${npx_pid} 2>/dev/null; exit 143" TERM INT HUP
  { wait "${npx_pid}"; } 2>/dev/null
  rc=$?
  # After a timeout let the watchdog finish its grace-period KILL; otherwise stop it.
  # The braces keep bash's job-status ("Terminated") line out of stderr.
  if [[ -e "${TIMED_OUT}" ]]; then
    { wait "${watchdog_pid}"; } 2>/dev/null
    rc=124
  else
    { kill "${watchdog_pid}"; wait "${watchdog_pid}"; } 2>/dev/null
  fi
  trap - TERM INT HUP
  return "${rc}"
}

log_file() { while IFS= read -r line; do log "$1: ${line}"; done < "$2"; }

fail() {  # $1 = exit code, $2 = what failed
  if [[ "$1" -eq 124 ]]; then
    log "FAILED: npx killed after ${TIMEOUT}s timeout"
  else
    log "FAILED (exit $1): $2"
  fi
  notify "Failed: $2. See ${LOG}"
}

log "start: ${NPX} -y skills check -g --json"
run_npx "${CHECK}" "${OUT}" -y skills check -g --json
rc=$?
log_file npx "${OUT}"
if [[ "${rc}" -eq 124 ]]; then
  fail 124 "the update check timed out"
  exit 124
fi

# `skills check` also exits 1 when something is outdated, so its JSON decides.
if ! python3 "${GATE}" "${CHECK}" "${ACCEPTED}" > "${DECISIONS}" 2> "${OUT}"; then
  log_file gate "${OUT}"
  [[ "${rc}" -eq 0 ]] && rc=1
  fail "${rc}" "the update check gave no usable answer"
  exit "${rc}"
fi
log_file gate "${DECISIONS}"

names=()
while read -r verdict name; do
  [[ "${verdict}" == "update" && "${name}" =~ ^[A-Za-z0-9_][A-Za-z0-9._-]*$ ]] && names+=("${name}")
done < "${DECISIONS}"

rc=0
if [[ "${#names[@]}" -gt 0 ]]; then
  log "update: ${names[*]}"
  run_npx "${OUT}" "${OUT}.err" -y skills update "${names[@]}" -g -y
  rc=$?
  log_file npx "${OUT}"
  log_file npx "${OUT}.err"
  [[ "${rc}" -eq 0 ]] || fail "${rc}" "npx skills update"
fi

# Notify about held or uncheckable skills once per change, not every week.
grep -E '^(held|unchecked) ' "${DECISIONS}" > "${HELD}"
if ! cmp -s "${HELD}" "${HELD_STATE}"; then
  held_names="$(sed -E 's/^(held|unchecked) ([^:]*):.*/\2/' "${HELD}" | paste -sd ' ' -)"
  [[ -n "${held_names}" ]] && notify "Needs your review: ${held_names}. See ${LOG}"
  cp "${HELD}" "${HELD_STATE}" || log "could not save ${HELD_STATE}"
fi

# Lock-file diff. Never fails the job: a diff problem is logged, not fatal.
diff_summary="$(python3 - "${BEFORE}" "${LOCK}" <<'PY' 2>&1
import json, sys

def load(path):
    try:
        with open(path) as f:
            return json.load(f).get("skills", {})
    except (OSError, ValueError):
        return {}

before, after = load(sys.argv[1]), load(sys.argv[2])
lines = []
for name in sorted(after):
    new = after[name].get("updatedAt")
    if name not in before:
        lines.append(f"added {name}: {new}")
    elif before[name].get("updatedAt") != new:
        lines.append(f"updated {name}: {before[name].get('updatedAt')} -> {new}")
for name in sorted(before):
    if name not in after:
        lines.append(f"removed {name}")
print("\n".join(lines) if lines else "no skill changes")
PY
)" || diff_summary="lock diff unavailable: ${diff_summary}"
while IFS= read -r line; do log "lock: ${line}"; done <<< "${diff_summary}"

[[ "${rc}" -eq 0 ]] && log "done"
exit "${rc}"
