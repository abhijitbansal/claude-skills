---
name: tests-with-teeth
description: "Use when adding tests for a feature, a fix or untested code, when asked for \"good tests\", \"more tests\" or higher coverage, or when a suite is bloated with tests that repeat each other. Also when a test suite or CI is too slow, costs too many minutes, or goes red by chance: \"CI takes 30 minutes\", \"speed up the tests\", \"run only what changed\", \"shard the tests\", flaky or hanging tests, a required check that never reports. Any language and test tool."
---

# Tests with teeth

Every test is the only one that catches some fault. A test that never fails alone costs time on every run and every refactor, and protects nothing.

- **Adding tests:** follow this page.
- **A slow or flaky suite, or CI:** read `references/slow-suites-and-ci.md` instead.

## 1. List the faults

Read the existing tests, then walk the code line by line. Write one line per plausible fault, and the existing test that already catches it. A short list makes a weak suite, so look at each of these:

- **Each condition:** ignored, or wrong at its edge.
- **Each number, constant and rounding:** another value, another direction, rounded at another step.
- **Each value handed on:** left out, or a similar one used instead (the unit price for the line total, the value before the change for the one after).
- **New code meeting old code:** several items instead of one, nothing at all, a result of exactly zero.
- **Each thing the caller reads back:** every field, and the reason given for a refusal.

| Fault | Caught by |
|---|---|
| the last page is cut off (`<` for `<=`) | none: new row |
| a page number of 0 is accepted | `test_page_starts_at_one` |

## 2. Write the fewest tests that catch the list

- **One rule, one place.** Test each rule through one entry point, the public one that callers use. The layer above gets one test that it passes values on and one that it reports refusal, not the rules again.
- **The edge pair is the whole test of a limit:** the last value that works and the first that does not, in one parametrized test. It covers the ordinary value and the limit being ignored too.
- **Same call, same assertion, other values:** one parametrized test with one row per fault, or a new row in a test that exists.
- **Let one row catch several faults:** prefer a realistic input (two items, a quantity above one) with the whole result compared, to a bare one with one field compared.
- A test that depends on today's date or on chance sets the clock or the seed itself.
- Coverage is a hint about where to look. A test written only to raise it goes.

## 3. Prove it, test by test

Plant each fault from the list, one at a time, in a copy or in memory, and record **which** tests fail, not only that something failed:

| Fault | Tests that fail |
|---|---|

- No test fails: add a row for it.
- A test that is never alone in its row: move any value of its own into another test, then delete it. Delete one at a time and look again, because the next one may now be alone.
- Repeat until every new test function is alone in at least one row. A test that shows a real bug in the code stays.

Report the table with the tests. Leave tests that were there before as they are, and name the surplus ones for the owner.

## Trap

`node --test --test-rerun-failures` remembers tests by line number. Add a line above a failing test and it can be reported as passed without running. Run the failing files again instead.
