#!/usr/bin/env python3
"""What GitHub Actions already knows about a workflow: how long each job and step takes, what failed, and which jobs failed
and passed on the same commit. Reads through `gh` (GET only) and changes nothing."""
import argparse
import json
import statistics
import subprocess
from collections import defaultdict
from datetime import datetime


def _seconds(item):
    start, end = (datetime.fromisoformat(item[key].replace("Z", "+00:00")) for key in ("started_at", "completed_at"))
    return round((end - start).total_seconds())


def _table(samples):
    rows = [(name, len(s), round(statistics.median(s)), min(s), max(s)) for name, s in samples.items()]
    return sorted(rows, key=lambda row: (-row[2], row[0]))


def times(jobs):
    """(job, count, median, shortest, longest) in seconds, over green jobs only."""
    samples = defaultdict(list)
    for job in jobs:
        if job["conclusion"] == "success":
            samples[job["name"]].append(_seconds(job))
    return _table(samples)


def step_times(jobs):
    samples = defaultdict(list)
    for job in jobs:
        if job["conclusion"] != "success":
            continue
        for step in job.get("steps") or []:
            if step["conclusion"] == "success" and step["started_at"] and step["completed_at"]:
                samples[f"{job['name']} / {step['name']}"].append(_seconds(step))
    return _table(samples)


def both_ways(jobs):
    """(run, job, commit, times failed, attempts) of each job that failed and passed in attempts of the same run."""
    results = defaultdict(list)
    for job in jobs:
        if job["conclusion"] in ("success", "failure"):
            results[(job["run_id"], job["name"], job["head_sha"][:8])].append(job["conclusion"])
    return [(*key, all_.count("failure"), len(all_)) for key, all_ in results.items() if len(set(all_)) == 2]


def _get(path):
    done = subprocess.run(["gh", "api", "--method", "GET", path], capture_output=True, text=True)
    if done.returncode != 0:
        raise SystemExit(f"gh api {path} failed: {done.stderr.strip()}")
    return json.loads(done.stdout)


def all_jobs(repo, run_id, get=_get):
    """The jobs of every attempt of a run, from all pages."""
    jobs, page = [], 1
    while True:
        answer = get(f"repos/{repo}/actions/runs/{run_id}/jobs?filter=all&per_page=100&page={page}")
        jobs += answer["jobs"]
        if not answer["jobs"] or len(jobs) >= answer["total_count"]:
            return jobs
        page += 1


def _count(text):
    if not text.isdigit() or not 1 <= int(text) <= 100:
        raise argparse.ArgumentTypeError("a number from 1 to 100")
    return int(text)


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("repo", help="owner/name")
    parser.add_argument("workflow", help="the file name in .github/workflows, such as ci.yml")
    parser.add_argument("--runs", type=_count, default=30, help="how many finished runs to read (default 30, at most 100)")
    args = parser.parse_args()
    runs = _get(f"repos/{args.repo}/actions/workflows/{args.workflow}/runs?status=completed&per_page={args.runs}")["workflow_runs"]
    jobs = []
    for run in runs:
        jobs += all_jobs(args.repo, run["id"])
    print(f"{len(runs)} finished runs of {args.workflow}, {runs[-1]['created_at'][:10]} to {runs[0]['created_at'][:10]}" if runs else "no finished runs")
    for title, rows in (("jobs", times(jobs)), ("steps, the 15 slowest", step_times(jobs)[:15])):
        print(f"\n{title} (green only): median, shortest to longest, count")
        for name, count, middle, low, high in rows:
            print(f"  {middle:>5} s  {low}-{high} s  {count}x  {name}")
    print("\nfailed runs (the last attempt):")
    for run in (r for r in runs if r["conclusion"] not in ("success", "cancelled", "skipped")):
        print(f"  {run['id']}  {run['conclusion']}  {run['created_at'][:10]}  {run['event']}  {run['head_branch']}")
    print("\nfailed and passed on the same commit:")
    for run_id, name, commit, failed, attempts in both_ways(jobs):
        print(f"  {run_id}  {commit}  failed {failed} of {attempts}  {name}")


if __name__ == "__main__":
    main()
