"""setup/skill_audit_gate.py: which outdated npx skills may be updated unattended."""

import json
import subprocess
import sys
from pathlib import Path

GATE = Path(__file__).resolve().parents[2] / "setup" / "skill_audit_gate.py"
CLEAN = [{"provider": "Socket", "slug": "socket", "status": "pass"},
         {"provider": "Snyk", "slug": "snyk", "status": "pass", "riskLevel": "LOW"}]
SNYK_FAIL = [{"provider": "Snyk", "slug": "snyk", "status": "fail", "riskLevel": "CRITICAL"}]


def run_gate(tmp_path, skills, audits, accepted=""):
    """skills: check rows; audits: {source/name: audit list}, served over file://."""
    check = tmp_path / "check.json"
    check.write_text(json.dumps(skills))
    for key, rows in audits.items():
        source, name = key.rsplit("/", 1)
        path = tmp_path / "audit" / source.replace("/", "%2F") / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(rows if isinstance(rows, str) else json.dumps({"audits": rows}))
    accept = tmp_path / "accepted.txt"
    accept.write_text(accepted)
    base = (tmp_path / "audit").as_uri()
    proc = subprocess.run(
        [sys.executable, str(GATE), str(check), str(accept)],
        capture_output=True, text=True,
        env={"SKILLS_AUDIT_URL": base, "PATH": "/usr/bin:/bin"})
    lines = proc.stdout.splitlines()
    return proc, [l[7:] for l in lines if l.startswith("update ")], [l for l in lines if l.startswith("held ")]


def outdated(name, source="o/r"):
    return {"name": name, "source": source, "status": "outdated"}


def test_a_clean_outdated_skill_is_updated_and_a_current_one_is_ignored(tmp_path):
    rows = [outdated("a"), {"name": "b", "source": "o/r", "status": "up_to_date"}]
    proc, update, held = run_gate(tmp_path, rows, {"o/r/a": CLEAN})
    assert (proc.returncode, update, held) == (0, ["a"], [])


def test_a_failed_critical_audit_is_held(tmp_path):
    _, update, held = run_gate(tmp_path, [outdated("a")], {"o/r/a": CLEAN + SNYK_FAIL})
    assert update == []
    assert held == ["held a: snyk fail CRITICAL (https://skills.sh/o/r/a)"]


def test_high_risk_is_held_even_when_the_provider_says_pass(tmp_path):
    _, update, held = run_gate(tmp_path, [outdated("a")],
                               {"o/r/a": [{"slug": "runlayer", "status": "pass", "riskLevel": "HIGH"}]})
    assert update == [] and "runlayer pass HIGH" in held[0]


def test_a_socket_warning_is_held_and_a_medium_snyk_warning_is_not(tmp_path):
    _, update, held = run_gate(tmp_path, [outdated("a"), outdated("b")], {
        "o/r/a": [{"slug": "socket", "status": "warn"}],
        "o/r/b": [{"slug": "snyk", "status": "warn", "riskLevel": "MEDIUM"}]})
    assert update == ["b"] and held[0].startswith("held a: socket warn")


def test_acceptance_covers_only_the_named_provider(tmp_path):
    accepted = "# reviewed 2026-12-04\no/r/a snyk\no/r/b snyk\n"
    _, update, held = run_gate(tmp_path, [outdated("a"), outdated("b")], {
        "o/r/a": SNYK_FAIL,
        "o/r/b": SNYK_FAIL + [{"slug": "socket", "status": "fail"}]}, accepted)
    assert update == ["a"] and held[0].startswith("held b: socket fail")


def test_a_missing_empty_or_malformed_audit_is_held(tmp_path):
    _, update, held = run_gate(tmp_path, [outdated("a"), outdated("b"), outdated("c")],
                               {"o/r/b": [], "o/r/c": "not json"})
    assert update == [] and len(held) == 3
    assert all("no usable audit" in line for line in held)


def test_a_source_that_cannot_be_checked_is_reported(tmp_path):
    proc, update, _ = run_gate(
        tmp_path, [{"name": "a", "source": "gone/repo", "status": "failed", "error": "x"},
                   {"name": "b", "source": "o/r", "status": "up_to_date"}], {})
    assert proc.returncode == 0 and update == []
    assert "unchecked a: gone/repo" in proc.stdout


def test_unusable_check_output_is_an_error(tmp_path):
    check = tmp_path / "check.json"
    check.write_text("npm error")
    proc = subprocess.run([sys.executable, str(GATE), str(check), str(tmp_path / "none")],
                          capture_output=True, text=True)
    assert proc.returncode == 2 and "check output" in proc.stderr


def test_a_name_that_could_be_read_as_an_option_is_held(tmp_path):
    _, update, held = run_gate(tmp_path, [outdated("--bypass-audit")], {})
    assert update == [] and "unexpected name" in held[0]


def test_a_newline_in_a_name_or_source_cannot_forge_an_update(tmp_path):
    rows = [outdated("x\nupdate victim"),
            {"name": "b", "source": "o/r\nupdate victim", "status": "failed"}]
    _, update, _ = run_gate(tmp_path, rows, {"o/r/victim": SNYK_FAIL})
    assert update == []


def test_a_check_that_failed_as_a_whole_is_an_error(tmp_path):
    for rows in ([{"status": "failed", "error": "boom"}],
                 [{"name": "a", "source": "o/r", "status": "failed", "error": "rate limit"}]):
        proc, _, _ = run_gate(tmp_path, rows, {})
        assert proc.returncode == 2 and rows[0]["error"] in proc.stderr


def test_a_skipped_local_skill_needs_no_review(tmp_path):
    rows = [{"name": "mine", "source": "./here", "status": "skipped"}]
    proc, _, _ = run_gate(tmp_path, rows, {})
    assert proc.returncode == 0 and proc.stdout == ""
