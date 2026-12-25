#!/usr/bin/env bats

# Repo-file content checks for the onboarding & features-showcase surfaces.
ROOT="${BATS_TEST_DIRNAME}/../.."

@test "catalog lists every plugin and the filter chips" {
  local f="$ROOT/docs/catalog.html"
  [ -f "$f" ]
  for name in core-workflow ios-dev session-compass; do
    grep -q "$name" "$f"
  done
  grep -q 'data-filter="Plugin"' "$f"
  grep -q 'data-filter="Skill"' "$f"
  grep -q 'data-filter="Command"' "$f"
  grep -q 'data-filter="Agent"' "$f"
  grep -q 'data-filter="CLI"' "$f"
  grep -q 'data-filter="Hook"' "$f"
}

@test "every plugin has a feature page on the shared design system" {
  for name in core-workflow ios-dev mods; do
    local f="$ROOT/docs/features/$name.html"
    [ -f "$f" ]
    # all feature pages pull the one shared stylesheet (no per-page theme)
    grep -q 'site/assets/site.css' "$f"
    # consistent chrome + the required deep-dive sections
    grep -q 'nav class="site"' "$f"
    grep -q 'id="usability"' "$f"
    grep -q 'id="how"' "$f"
    grep -q 'id="install"' "$f"
  done
}

@test "the whole site shares one design system" {
  [ -f "$ROOT/site/assets/site.css" ]
  [ -f "$ROOT/site/assets/site.js" ]
  for f in "$ROOT/site/index.html" "$ROOT/docs/catalog.html" \
           "$ROOT/docs/architecture.html" "$ROOT/docs/machine-setup.html" \
           "$ROOT/docs/second-wind/index.html"; do
    grep -q 'assets/site.css' "$f"
  done
}

@test "landing showcases features and links to detail pages + catalog" {
  local f="$ROOT/site/index.html"
  grep -q 'docs/catalog.html' "$f"
  grep -q 'docs/features/ios-dev.html' "$f"
  grep -q 'docs/features/mods.html' "$f"
}

@test "copy buttons never carry a trailing comment in data-copy" {
  # A trailing "# comment" may stay in the visible <code class="ct"> text, but
  # must never reach the clipboard payload (bit the site twice, PR #13).
  run grep -rnE 'data-copy="[^"]*[[:space:]]#' "$ROOT/site" "$ROOT/docs"
  [ "$status" -ne 0 ]
}

@test "pages of retired plugins stay up as notices that point at the tag" {
  for page in features/second-wind features/prompt-craft features/linear-pm second-wind/index; do
    local f="$ROOT/docs/$page.html"
    grep -q 'assets/site.css' "$f"
    grep -q 'was retired' "$f"
    grep -q 'tree/pre-slim-2026-12/' "$f"
  done
}
