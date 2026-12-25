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
curl -s -o /dev/null -w 'served %{http_code}\n' "${PREVIEW_URL}/index.html"
exit "${NPX_EXIT:-0}"
S
  chmod +x "${T}/bin/npx"
  export PATH="${T}/bin:/usr/bin:/bin:${PATH}"
}

@test "site-qa runs the pinned CLI against the served site, then stops the server" {
  run "${T}/scripts/site-qa.sh" run --spec catalog
  [ "$status" -eq 0 ]
  [[ "$output" == *"npx -y smokejumper@0.5.0 run --spec catalog"* ]]
  [[ "$output" == *"served 200"* ]]
  [ -z "$(find "${T}/.scratch" -name site-preview.pid)" ]
}

@test "site-qa crawl passes the served address" {
  run "${T}/scripts/site-qa.sh" crawl
  [ "$status" -eq 0 ]
  [[ "$output" =~ smokejumper@0.5.0\ crawl\ http://127.0.0.1:[0-9]+ ]]
}

@test "site-qa hands on the exit code of a failing run and still stops the server" {
  NPX_EXIT=1 run "${T}/scripts/site-qa.sh"
  [ "$status" -eq 1 ]
  [ -z "$(find "${T}/.scratch" -name site-preview.pid)" ]
}

@test "site-qa refuses an unknown command" {
  run "${T}/scripts/site-qa.sh" nope
  [ "$status" -eq 2 ]
  [[ "$output" == *"accepted: run, crawl"* ]]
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
