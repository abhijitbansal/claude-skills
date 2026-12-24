#!/usr/bin/env python3
"""Decide which outdated npx skills the weekly job may update unattended.

Usage: skill_audit_gate.py CHECK_JSON ACCEPTED_FILE

CHECK_JSON is the output of `npx skills check -g --json`. Each outdated skill's
audits are read from skills.sh before anything is installed. Prints one line per
decision:

    update NAME
    held NAME: REASON
    unchecked NAME: SOURCE

A skill is held when a provider fails it, rates it HIGH or CRITICAL, when Socket
does anything but pass it, or when its audit cannot be read. ACCEPTED_FILE lists
flags the owner reviewed, one skill per line: `owner/repo/name provider...`.
Only the named providers are accepted, so a new flag from another one still holds.
Exits 2 when the check itself failed or no skill could be checked.

Limits: skills.sh dates an audit but does not name the version it read, so a
commit pushed after the audit is judged by the older result. A skill from a host
other than GitHub is looked up by owner/repo only.

Env: SKILLS_AUDIT_URL overrides the audit API base (tests).
"""

import http.client
import json
import os
import re
import sys
from pathlib import Path
from urllib.parse import quote
from urllib.request import Request, urlopen

AUDIT_URL = "https://skills.sh/api/v1/skills/audit"
TIMEOUT_SECONDS = 20
SAFE_NAME = re.compile(r"[A-Za-z0-9_][A-Za-z0-9._-]*")
SAFE_SOURCE = re.compile(r"[A-Za-z0-9_][A-Za-z0-9._-]*/[A-Za-z0-9_][A-Za-z0-9._-]*")


def read_accepted(path):
    accepted = {}
    if path.is_file():
        for line in path.read_text().splitlines():
            words = line.split("#", 1)[0].split()
            if words:
                accepted.setdefault(words[0].lower(), set()).update(w.lower() for w in words[1:])
    return accepted


def fetch_audits(source, name):
    """The provider rows, or None when there is no usable audit."""
    base = os.environ.get("SKILLS_AUDIT_URL", AUDIT_URL)
    # A file:// base (tests) decodes the path, so its %2F needs escaping once more.
    sep = "%252F" if base.startswith("file:") else "%2F"
    url = f"{base}/{source.replace('/', sep)}/{quote(name)}"
    try:
        with urlopen(Request(url, headers={"User-Agent": "skills-update"}), timeout=TIMEOUT_SECONDS) as r:
            rows = json.load(r)["audits"]
    except (OSError, http.client.HTTPException, ValueError, KeyError, TypeError):
        return None
    usable = isinstance(rows, list) and rows and all(isinstance(r, dict) for r in rows)
    return rows if usable else None


def flags(rows, accepted):
    found = []
    for row in rows:
        slug = str(row.get("slug") or row.get("provider") or "unknown").lower()
        status = str(row.get("status") or "missing").lower()
        risk = str(row.get("riskLevel") or "").upper()
        is_flag = (status not in ("pass", "warn") or risk in ("HIGH", "CRITICAL")
                   or (slug == "socket" and status != "pass"))
        if is_flag and slug not in accepted:
            found.append(f"{slug} {status} {risk}".strip())
    return found


def decide(row, accepted):
    name, source = str(row.get("name")), str(row.get("source"))
    # First, because the caller reads these lines: a newline here could forge one.
    if not SAFE_NAME.fullmatch(name) or not SAFE_SOURCE.fullmatch(source):
        return f"held {json.dumps(name)}: unexpected name or source {json.dumps(source)}"
    if row.get("status") == "failed":
        return f"unchecked {name}: {source}"
    page = f"https://skills.sh/{source}/{name}"
    rows = fetch_audits(source, name)
    if rows is None:
        return f"held {name}: no usable audit ({page})"
    found = flags(rows, accepted.get(f"{source}/{name}".lower(), set()))
    return f"held {name}: {', '.join(found)} ({page})" if found else f"update {name}"


def main(argv):
    if len(argv) != 3:
        print(__doc__, file=sys.stderr)
        return 2
    try:
        rows = json.loads(Path(argv[1]).read_text())
        if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
            raise ValueError("not a list of skills")
        errors = [str(r.get("error", "no reason given")) for r in rows if r.get("status") == "failed"]
        if any(r.get("status") == "failed" and not r.get("name") for r in rows) \
                or (errors and len(errors) == len(rows)):
            raise ValueError("; ".join(sorted(set(errors))))
    except (OSError, ValueError) as err:
        print(f"unusable check output: {err}", file=sys.stderr)
        return 2
    accepted = read_accepted(Path(argv[2]))
    for row in rows:
        if row.get("status") not in ("up_to_date", "skipped"):
            print(decide(row, accepted))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
