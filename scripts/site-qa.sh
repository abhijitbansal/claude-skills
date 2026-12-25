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
#
# Exit codes are smokejumper's: 0 pass, 1 findings, 2 setup error, 3 incomplete.
# First time on a machine: npx playwright@1.64.1 install chromium
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SMOKEJUMPER="smokejumper@0.5.0"

MODE="${1:-run}"
[[ $# -gt 0 ]] && shift
case "${MODE}" in
  run|crawl) ;;
  -h|--help) sed -n '7,13p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; exit 0 ;;
  *) echo "unknown command: ${MODE} (accepted: run, crawl, -h/--help)" >&2; exit 2 ;;
esac

cd "${ROOT}"
export SITE_PREVIEW_NAME="site-qa-$$"   # leaves a preview you have open alone
trap 'scripts/site-preview.sh --stop >&2; rm -rf "${ROOT}/.scratch/site-qa-$$"' EXIT
preview="$(scripts/site-preview.sh)" || exit 2
PREVIEW_URL="$(sed -n 's#^200 \(http://.*\)/index\.html$#\1#p' <<<"${preview}")"
export PREVIEW_URL
echo "checking ${PREVIEW_URL}" >&2

args=("${MODE}")
[[ "${MODE}" == "crawl" ]] && args+=("${PREVIEW_URL}")
npx -y "${SMOKEJUMPER}" "${args[@]}" "$@"
