---
name: tests-with-teeth
description: "Use when adding tests for a feature, a fix or untested code, when asked for \"good tests\", \"more tests\" or higher coverage, or when a suite is bloated with tests that repeat each other. Also when a test suite or CI is too slow, costs too many minutes, or goes red by chance: \"CI takes 30 minutes\", \"speed up the tests\", \"run only what changed\", \"shard the tests\", flaky or hanging tests, a test that failed once and passed on the rerun, a required check that never reports. Any language and test tool."
---

# Tests with teeth

Every test is the only one that catches some fault. A test that never fails alone costs time on every run and every refactor, and protects nothing.

- **Adding tests:** follow this page. Before the code exists, make the fault list from the requirement, and do section 3 once it works.
- **A suite full of repeats:** plant faults as in section 3, then use the verdict table in `references/slow-suites-and-ci.md` (section 3 there). The owner says yes before anything is deleted.
- **A test that fails by chance, or failed once:** read section 2 of `references/flaky-tests.md` before you run it again, also when you meet it during other work.
- **A slow suite, or CI:** read `references/slow-suites-and-ci.md` instead.

## 1. List the faults

Read the existing tests, then walk the code line by line. Write one line per plausible fault, and the existing test that already catches it. A short list makes a weak suite, so look at each of these:

- **Each condition:** ignored, or wrong at its edge.
- **Each number, constant and rounding:** another value, another direction, rounded at another step.
- **Each value handed on:** left out, or a similar one used instead (the unit price for the line total, the value before the change for the one after).
- **Unusual input:** several items instead of one, nothing at all, a result of exactly zero, text that is empty after cleaning, very long or not Latin.
- **Each choice between candidates:** the first, last or best one wins.
- **Each thing the caller reads back:** every field, and the reason given for a refusal.

| Fault | Caught by |
|---|---|
| the last page is cut off (`<` for `<=`) | none: new row |
| a page number of 0 is accepted | `test_page_starts_at_one` |

## 2. Write the fewest tests that catch the list

- **One rule, one place.** Test each rule through one entry point, the public one that callers use. The layer above gets one test that it passes values on and one that it reports refusal, not the rules again.
- **A limit needs three values:** an ordinary one, the last that works and the first that does not. The ordinary one can be a row that another rule already needs.
- **Same call, same assertion, other values:** one parametrized test with one row per fault, or a new row in a test that exists.
- **Let one row catch several faults:** prefer a realistic input (two items, a quantity above one) with the whole result compared, to a bare one with one field compared.
- A test that waits, or depends on time, chance, or something other tests can reach (a port, a shared folder, a process, a browser): follow section 1 of `references/flaky-tests.md`. That makes it fast too.
- Coverage is a hint about where to look. A test written only to raise it goes.

## 3. Prove it, test by test

Plant each fault from the list, one at a time, in a copy or in memory, and record **which** tests fail, not only that something failed. Let the run go on after a failure (`cargo test --no-fail-fast`, no `-x`, no `bail`), or a duplicate looks alone. A fault that does not compile proves nothing.

| Fault | Tests that fail |
|---|---|

- No test fails: add a row for it.
- No input can reveal it: the code may be dead, or hide a bug. Find out why and report it.
- A test you added that is never alone in its row: move any value of its own into another test, then delete it. Delete one at a time and look again, because the next one may now be alone.
- Repeat until every new test function is alone in at least one row. This counts functions, not the rows of a parametrized test.

**The test of a bug fix** always stays. Undo the fix and see it fail.

**A test that shows a bug still there** always stays too. If you may not fix the source, mark it as an expected failure with the reason, in a form that turns red once the bug is gone (pytest `xfail(strict=True)`, Vitest `it.fails`, Jest `it.failing`, Rust `#[should_panic(expected = "...")]`), and put the bug first in the report. It does not count as catching a planted fault.

**Tests that were there before:** add rows to them if that is the cheapest place, delete none. Name a surplus one for the owner only after planting the fault it is named for and seeing another test fail too.

Report the table with the tests.

## Traps

- `node --test --test-rerun-failures` (seen in Node 24.7) remembers tests by line number. Add a line above a failing test and it can be reported as passed without running. Run the failing files again instead.
- Python can run a planted fault from a stale `__pycache__` and call it survived. Set `PYTHONDONTWRITEBYTECODE=1` and plant in a copy without caches; the setting alone does not clear an old one.
- A mutation run that stops at its first step can have the wrong test list. StrykerJS first runs every test of its config once, within a time limit: give it every test that reaches the mutated code and no other, and leave out tests that read source text, because it rewrites that text.
