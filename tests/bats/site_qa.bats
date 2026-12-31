#!/usr/bin/env bats
# scripts/site-qa.sh, in a copy of the repo's scripts with a stub npx: no browser, no network.

load helpers

setup() {
  T="${BATS_TEST_TMPDIR}/repo"
  mkdir -p "${T}/scripts" "${T}/site/assets" "${T}/docs/features" "${T}/bin"
  cp "${BATS_TEST_DIRNAME}"/../../scripts/{site-qa.sh,site-preview.sh,site_server.py} "${T}/scripts/"
  for f in index.html og.png favicon.ico apple-touch-icon.png assets/site.css; do echo x > "${T}/site/${f}"; done
  cat > "${T}/bin/npx" <<'S'
#!/usr/bin/env bash
echo "npx $*"
[[ "$*" == *" run "* || "$*" == *" crawl "* ]] || { [[ "$*" == *analyze* ]] && exit "${NPX_ANALYZE_EXIT:-0}"; exit 0; }
curl -s -o /dev/null -w 'served %{http_code}\n' "${PREVIEW_URL}/index.html"
# like the CLI: a finished run is named in the latest.txt of its group
if [[ "$*" == *" --run-id "* && -z "${NPX_NO_RUN:-}" ]]; then
  group="$(sed 's/.*--run-id \([^ ]*\).*/\1/' <<<"$*")"
  mkdir -p ".scratch/smokejumper/runs/${group}"; echo "run-$$" > ".scratch/smokejumper/runs/${group}/latest.txt"
fi
exit "${NPX_EXIT:-0}"
S
  chmod +x "${T}/bin/npx"
  export PATH="${T}/bin:/usr/bin:/bin:${PATH}"
}

@test "site-qa runs the pinned CLI against the served site, then stops the server" {
  run "${T}/scripts/site-qa.sh" run --spec catalog
  [ "$status" -eq 0 ]
  [[ "$output" == *"npx -y smokejumper@0.9.1 run --run-id site-qa-part --spec catalog"* ]]
  [[ "$output" == *"served 200"* ]]
  [ -z "$(find "${T}/.scratch" -name site-preview.pid)" ]
}

@test "site-qa crawl passes the served address" {
  run "${T}/scripts/site-qa.sh" crawl
  [ "$status" -eq 0 ]
  [[ "$output" =~ smokejumper@0.9.1\ crawl\ http://127.0.0.1:[0-9]+ ]]
}

@test "site-qa hands on the exit code of a failing run and still stops the server" {
  NPX_EXIT=1 run "${T}/scripts/site-qa.sh"
  [ "$status" -eq 1 ]
  [ -z "$(find "${T}/.scratch" -name site-preview.pid)" ]
}

@test "site-qa refuses an unknown command" {
  run "${T}/scripts/site-qa.sh" nope
  [ "$status" -eq 2 ]
  [[ "$output" == *"accepted: run, crawl, attach"* ]]
}

@test "site-qa leaves an open preview running" {
  "${T}/scripts/site-preview.sh" >/dev/null 3>&-
  pid="$(cat "${T}/.scratch/site-preview.pid")"
  run "${T}/scripts/site-qa.sh"
  [ "$status" -eq 0 ]
  run kill -0 "${pid}"
  kill "${pid}"
  [ "$status" -eq 0 ]
}

@test "site-qa writes the anomaly and review packs after every run, also a failing one" {
  NPX_EXIT=1 run "${T}/scripts/site-qa.sh"
  [ "$status" -eq 1 ]
  [[ "$output" == *"smokejumper@0.9.1 analyze site-qa"* ]]
  [[ "$output" == *"smokejumper@0.9.1 review site-qa --no-spec-refresh --level economy"* ]]
  [[ "$output" == *"smokejumper/REVIEW.md"* ]]
}

@test "SITE_QA_NO_REVIEW prints the anomaly statistics and writes no review pack" {
  SITE_QA_NO_REVIEW=1 run "${T}/scripts/site-qa.sh"
  [ "$status" -eq 0 ]
  [[ "$output" == *"analyze site-qa --print"* ]]
  [[ "$output" != *"smokejumper@0.9.1 review"* ]]
}

@test "site-qa attach hands every answer of the latest run to smokejumper" {
  runs="${T}/.scratch/smokejumper/runs/site-qa"
  mkdir -p "${runs}/20260101-a/review" "${runs}/20260102-b/review" "${runs}/20260102-b/analysis"
  touch "${runs}/20260102-b/analysis/answer.json" "${runs}/20260102-b/review/answer.json" "${runs}/20260102-b/review/"{pages-answer-1,pages-answer-2,visual-answer-1}.json
  run "${T}/scripts/site-qa.sh" attach
  [ "$status" -eq 0 ]
  [[ "$output" == *"analyze ${runs}/20260102-b --ingest ${runs}/20260102-b/analysis/answer.json"* ]]
  [[ "$output" == *"--ingest ${runs}/20260102-b/review/answer.json --ingest ${runs}/20260102-b/review/pages-answer-1.json --ingest ${runs}/20260102-b/review/pages-answer-2.json --ingest ${runs}/20260102-b/review/visual-answer-1.json"* ]]
}

@test "site-qa attach says what is missing" {
  run "${T}/scripts/site-qa.sh" attach
  [ "$status" -eq 2 ]
  [[ "$output" == *"no run yet"* ]]
  mkdir -p "${T}/.scratch/smokejumper/runs/site-qa/20260101-a"
  run "${T}/scripts/site-qa.sh" attach
  [ "$status" -eq 2 ]
  [[ "$output" == *"no answers in"* ]]
}

@test "site-qa writes no packs when the run left no report" {
  "${T}/scripts/site-qa.sh" >/dev/null 2>&1
  NPX_NO_RUN=1 NPX_EXIT=1 run "${T}/scripts/site-qa.sh"
  [ "$status" -eq 1 ]
  [[ "$output" != *"analyze"* ]]
}

@test "site-qa attach adds the review even when the anomaly answer is refused" {
  mkdir -p "${T}/r/analysis" "${T}/r/review"
  touch "${T}/r/analysis/answer.json" "${T}/r/review/answer.json"
  cd "${T}"
  NPX_ANALYZE_EXIT=2 run scripts/site-qa.sh attach r
  [ "$status" -eq 2 ]
  [[ "$output" == *"review ${T}/r --ingest ${T}/r/review/answer.json"* ]]
}

@test "site-qa --help prints only the usage" {
  run "${T}/scripts/site-qa.sh" --help
  [ "$status" -eq 0 ]
  [[ "$output" == *"attach [run folder]"* ]]
  [[ "$output" != *"set -euo"* ]]
}
