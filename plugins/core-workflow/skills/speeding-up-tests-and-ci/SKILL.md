---
name: speeding-up-tests-and-ci
description: "Use when a test suite or CI is too slow, costs too many minutes, or goes red by chance: \"CI takes 30 minutes\", \"speed up the tests\", \"run only what changed\", \"shard the tests\", flaky or hanging tests, pointless or duplicate tests, a required check that never reports. Any language and test tool. Not for writing one good test."
---

# Speeding up tests and CI

Measure, fix the cause, and never let a faster suite catch less. The result is a branch and a report that the owner can check.

## 1. Measure before you change anything

- **CI:** `python3 <this skill>/scripts/ci_history.py <owner/name> <workflow.yml>` (GitHub Actions, reads only) prints the median and range of each job and step over 30 runs, the failed runs, and the jobs that both failed and passed on one commit. On another CI, collect the same four things.
- **Installs in CI:** for each tool, the test that runs it. No test: take it out, and show that the suite passes without it and skips nothing.
- **Locally:** time per test file and per test, from the test tool's own report. Three warm runs of the whole suite.
- **Settings:** the required checks of the default branch against the job names the workflow really reports. The visibility of the repository: private ones pay per job, rounded up to a minute.

If CI takes a few minutes, say that there is little to gain there. One slow cause, such as an unoptimized dependency, a fixed sleep or an unused install, is then worth more than new jobs.

## 2. Fix in this order

1. **The cause of slow tests:** what most of them wait for.
2. **Tests that fail by chance:** find the signal the test should wait for, or control its clock. No retry, no longer limit. Cause not found: write "not known" and what the next failure should record.
3. **Parallel jobs,** only when the longest job is still too long. Balance them by measured time per file, not by the number of files.
4. **Only what changed,** only when that is still too slow. See below.

## 3. A verdict for every slow test

The report has one row for each test that is slow by the suite's own measure (start with those that make up half of the time), and for each one that failed by chance:

| Test | Seconds | Verdict | Reason | Other test that catches the same fault | Planted fault, and what failed |
|---|---|---|---|---|---|

- **Remove:** another test catches the same fault. Plant that fault and see both fail. Then ask; the owner says yes to the list before anything is deleted, also when they asked for "fewer tests".
- **Full run only:** no other test catches it, but the fault is unlikely and mild. Judge by history: how often the code under it changes, and whether the test ever caught anything.
- **Cheaper:** a smaller input, a shorter limit passed as an argument, a shared page or process, a unit test. Plant the fault it guards against and see the cheaper test fail.
- **Keep:** the fault is likely or severe (sign-in, secrets, money, user data), however slow the test is.

## 4. Choosing tests by the change

- A path the rule does not know runs everything. So do the lockfile, configuration, the workflow and the rule itself.
- A package runs its tests and those of everything that depends on it, through all levels. Tests that read the docs run when the docs change.
- The default branch and releases always run everything, and a run there is never cancelled.
- One last job carries the name of the required check, waits for all others and runs with `if: always()`. It fails unless each job the plan named succeeded, because a job is also skipped when something before it failed. A path filter on the workflow itself leaves a required check waiting for ever.
- A pull request stacked on another branch runs everything, or is compared with the default branch. Moving it to the default branch starts no new run, so a narrow check would let the code below it in untested.
- Something must fail when the test tool knows a test file that the plan does not.
- Replay the rule on past failures: it must pick every test that failed. Then plant one fault for each kind of job and see the required check fail.

## 5. Done

- Before and after with the same command, three or more runs each, and the load of the machine.
- CI figures are **estimates until it has run there**. Name what still has to run: one full pull request, one with docs only, and ten green runs in a row for a time limit the owner set.
- Billed minutes for each push, before and after.
- What is weaker than before, in its own section. Changes to what is checked, or when, are commits of their own, so that each can be taken back.
- The project's contributor guide describes the new way.
