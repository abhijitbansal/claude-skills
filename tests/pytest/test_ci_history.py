import importlib.util, pathlib, subprocess, sys
import pytest

P = pathlib.Path(__file__).parents[2] / "plugins/core-workflow/skills/speeding-up-tests-and-ci/scripts/ci_history.py"
spec = importlib.util.spec_from_file_location("ci_history", P)
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)


def job(name, start, end, conclusion="success", attempt=1, run=1, steps=()):
    return {"run_id": run, "name": name, "conclusion": conclusion, "run_attempt": attempt, "head_sha": "abcdef1234",
            "started_at": f"2026-01-01T00:{start:02}:00Z", "completed_at": f"2026-01-01T00:{end:02}:00Z",
            "steps": [{"name": n, "conclusion": c, "started_at": f"2026-01-01T00:00:{a:02}Z", "completed_at": f"2026-01-01T00:00:{b:02}Z"} for n, c, a, b in steps]}


def test_times_are_the_median_and_the_range_of_green_jobs_only():
    jobs = [job("test", 0, 2), job("test", 0, 3, run=2), job("test", 0, 10, run=3), job("test", 0, 1, "failure", run=4)]
    assert m.times(jobs) == [("test", 3, 180, 120, 600)]


def test_an_even_count_takes_the_middle_of_the_two():
    assert m.times([job("t", 0, 2), job("t", 0, 4, run=2)]) == [("t", 2, 180, 120, 240)]


def test_steps_are_listed_slowest_first_and_skipped_ones_left_out():
    jobs = [job("test", 0, 2, steps=[("install", "success", 0, 5), ("run", "success", 5, 45), ("extra", "skipped", 45, 45)])]
    assert m.step_times(jobs) == [("test / run", 1, 40, 40, 40), ("test / install", 1, 5, 5, 5)]


def test_a_job_that_failed_and_passed_in_attempts_of_one_run_is_named():
    jobs = [job("a", 0, 1, "failure", 1), job("a", 0, 1, "success", 2), job("b", 0, 1, "failure", 1), job("b", 0, 1, "failure", 2)]
    assert m.both_ways(jobs) == [(1, "a", "abcdef12", 1, 2)]


def test_a_job_that_passed_first_and_failed_later_is_named_too():
    assert m.both_ways([job("a", 0, 1, "success", 1), job("a", 0, 1, "failure", 2)]) == [(1, "a", "abcdef12", 1, 2)]


def test_a_cancelled_or_skipped_attempt_is_no_result():
    assert m.both_ways([job("a", 0, 1, "success", 1), job("a", 0, 1, "cancelled", 2), job("a", 0, 1, "skipped", 3)]) == []


def test_the_same_job_of_two_runs_is_not_mixed_up():
    assert m.both_ways([job("a", 0, 1, "failure", 1, run=1), job("a", 0, 1, "success", 2, run=2)]) == []


def test_every_page_of_jobs_is_read():
    pages = {1: {"total_count": 3, "jobs": ["a", "b"]}, 2: {"total_count": 3, "jobs": ["c"]}}
    assert m.all_jobs("o/r", 7, lambda path: pages[int(path.split("&page=")[1])]) == ["a", "b", "c"]


@pytest.mark.parametrize("args", [["--rnus", "3"], ["--runs", "0"], ["--runs", "x"], []])
def test_wrong_arguments_end_with_code_2_and_the_usage(args):
    r = subprocess.run([sys.executable, str(P), *args], capture_output=True, text=True)
    assert r.returncode == 2 and "usage:" in r.stderr
