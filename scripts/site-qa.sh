#!/usr/bin/env bash
# Browser QA of the public site with smokejumper
# (https://github.com/abhijitbansal/smokejumper): stages and serves the site with
# site-preview.sh, checks it at four screen sizes, stops the server.
# Settings: smokejumper.config.yaml. Pages and flows: smokejumper/specs/specs.yaml.
#
# Usage:
#   scripts/site-qa.sh                      run every page spec
#   scripts/site-qa.sh run --spec catalog   run one spec (any `smokejumper run` flag)
#   scripts/site-qa.sh crawl                follow the links from the home page instead
#   scripts/site-qa.sh attach [run folder]  add the agent's answers to the latest report
#
# After `run` it writes two packs for the agent: the anomaly scan and the AI review
# (smokejumper/REVIEW.md says how to answer them). They never change the exit code.
# SITE_QA_NO_REVIEW=1 (CI) prints the anomaly statistics and writes no packs.
# Exit codes are smokejumper's: 0 pass, 1 findings, 2 setup error, 3 incomplete.
# First time on a machine: npx playwright@1.64.1 install chromium
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SMOKEJUMPER="smokejumper@0.9.1"
RUNS=".scratch/smokejumper/runs"
GROUP="site-qa"   # full runs share a group, so each is compared with the one before it
smokejumper() { npx -y "${SMOKEJUMPER}" "$@"; }

attach() {
  local run="$1" n=0 rc=0 args=()
  if [[ -f "${run}/analysis/answer.json" ]]; then
    n=1; smokejumper analyze "${run}" --ingest "${run}/analysis/answer.json" || rc=$?
  fi
  for f in "${run}"/review/answer.json "${run}"/review/pages-answer-*.json "${run}"/review/visual-answer-*.json; do
    [[ -f "${f}" ]] && args+=(--ingest "${f}")
  done
  if [[ ${#args[@]} -gt 0 ]]; then n=1; smokejumper review "${run}" "${args[@]}" || rc=$?; fi
  [[ "${n}" -eq 1 ]] || { echo "no answers in ${run}; see smokejumper/REVIEW.md" >&2; return 2; }
  return "${rc}"
}

MODE="${1:-run}"
[[ $# -gt 0 ]] && shift
case "${MODE}" in
  run|crawl|attach) ;;
  -h|--help) sed -n '7,17p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; exit 0 ;;
  *) echo "unknown command: ${MODE} (accepted: run, crawl, attach, -h/--help)" >&2; exit 2 ;;
esac

run_dir=""
if [[ "${MODE}" == "attach" && -n "${1:-}" ]]; then
  run_dir="$(cd "$1" && pwd)" || exit 2
fi
cd "${ROOT}"
export PREVIEW_URL="${PREVIEW_URL:-http://127.0.0.1:8791}"   # attach reads the config, not the site
if [[ "${MODE}" == "attach" ]]; then
  if [[ -z "${run_dir}" ]]; then   # the newest run, full or partial; a folder name starts with its time
    newest="$(find "${RUNS}/${GROUP}" "${RUNS}/${GROUP}-part" -mindepth 1 -maxdepth 1 -type d 2>/dev/null | sort -t/ -k5 | tail -1 || true)"
    [[ -n "${newest}" ]] || { echo "no run yet: scripts/site-qa.sh" >&2; exit 2; }
    run_dir="${ROOT}/${newest}"
  fi
  attach "${run_dir}"
  exit
fi
export SITE_PREVIEW_NAME="site-qa-$$"   # leaves a preview you have open alone
trap 'scripts/site-preview.sh --stop >&2; rm -rf "${ROOT}/.scratch/site-qa-$$"' EXIT
preview="$(scripts/site-preview.sh)" || exit 2
PREVIEW_URL="$(sed -n 's#^200 \(http://.*\)/index\.html$#\1#p' <<<"${preview}")"
echo "checking ${PREVIEW_URL}" >&2

if [[ "${MODE}" == "crawl" ]]; then smokejumper crawl "${PREVIEW_URL}" "$@"; exit; fi

[[ $# -gt 0 ]] && GROUP="${GROUP}-part"   # flags may leave pages out: never the baseline of a full run
latest="${RUNS}/${GROUP}/latest.txt"
before="$(cat "${latest}" 2>/dev/null || true)"
status=0
smokejumper run --run-id "${GROUP}" "$@" || status=$?
after="$(cat "${latest}" 2>/dev/null || true)"
if [[ "${status}" -eq 2 || "${after}" == "${before}" ]]; then exit "${status}"; fi   # no new run to review
if [[ -n "${SITE_QA_NO_REVIEW:-}" ]]; then
  smokejumper analyze "${GROUP}" --print || echo "site-qa: the anomaly scan failed" >&2
elif smokejumper analyze "${GROUP}" && smokejumper review "${GROUP}" --no-spec-refresh --level economy; then
  echo "agent: answer both packs above, then run scripts/site-qa.sh attach (smokejumper/REVIEW.md)" >&2
else
  echo "site-qa: a pack could not be written; the check result stands" >&2
fi
exit "${status}"
