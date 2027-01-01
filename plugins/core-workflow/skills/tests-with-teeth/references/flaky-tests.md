# Tests that fail by chance

Section 1 when you write a test that waits, or that depends on time, chance, or something other tests can reach. Section 2 when a test failed once.

"It passed on the rerun", "it passes alone" and "the machine was busy" say when a test fails, not why. A busy machine only makes a rare moment common, for your users too: in one study of 161 fixes (Luo and others, 2014) a quarter changed the product.

## 1. Write it so that it does not depend on chance

Every row comes from a test that failed by chance.

| The test relied on | What happened | Do this |
|---|---|---|
| a fixed wait for something to start | not started yet on a busy machine, and "nothing happened" passed for the wrong reason | wait for a signal from the thing itself: a ready message, an event, a file it writes |
| a fixed wait to show that nothing happens | too short to show anything | send a second thing down the same path, which cannot overtake the first; wait for it, then look |
| a state right after the call returned | the last step ran a moment later, elsewhere | poll for the end state, with a cap many times the normal time that says what was last seen |
| "done within 9 s" | 4 s when idle, 9.1 s when busy | count the work (calls, rounds, reads), or use a fake clock; a real promise about speed is measured in a run of its own |
| a shared port, folder, database, environment variable, browser or process name | another test file used it at the same time | one for each test: a new folder, a token in the name, a server that binds to port 0 and tells its port |
| state in a module, cleared between tests | work of the last test was still running and wrote into the next | end what the test started, and wait for the end |
| today's date, read twice | red at midnight | set the clock, or compare with the date that was stored |
| random or generated values | "60" is part of 9 % of all UUIDs | a fixed seed, or a new one that the failure prints; forbid only a text that the format cannot contain |
| the times of two files | now and then they were the same | set the times yourself |
| a test double that delays one event | the next one overtook it, an order the real system never gives | delay the whole stream, so that the order stays |
| the output of a process, read when it exits | the last lines had not arrived | wait for the exit and for its output to close, with a cap: a grandchild can hold the output open |

**Fast for the same reason:** a test with a fake clock and no real waiting is also the quickest. Share an expensive process between tests only if they leave no state in it.

**Before you hand over a test that waits or shares something,** run it 20 times while the machine is busy (busy loops on at most half of its cores that end by themselves after a minute), in random order, and with another time zone if it touches dates. This finds only common faults, so the table comes first.

## 2. A test failed once

Also when you meet it during other work: do steps 1 to 3, then fix it or report it as an open fault with what you found.

1. **Save the failed log before you run anything again,** with the seed, the test order, the number of workers, and what the run found missing or left behind (caches, folders, ports). The next run may start from another state. On GitHub the log of a job that was started again is still there: `gh run view <run> --attempt <the failed one> --log-failed`. Without `--attempt` you get the last attempt, which shows nothing if it passed.
2. **Read the log against the clock.** Does the number in the message fit the time the test took? "Timeout 5000ms" after 823 ms means that something counts wrongly, or that the two times do not cover the same span: find out which. Then list what else ran at that second and what it shares with the test, as in the table.
3. **Look for suspects in four places:** the product, the test, the shared setup, the test double. For a double, ask whether the real system could ever give that order. Only then look at the test tool or the machine.
4. **Force the rare moment** instead of repeating: same seed and order, one answer held over the edge, an empty cache, the second client started, the clock set. One fault did not come back in 3,876 repeats; the log gave it away, by the test file that ran at the same second.
5. **Try each suspect alone,** the others switched off, and write down failures and tries with it and without it. No failure in `n` tries still allows a rate of about `3/n` (at 95 %): for a fault of 1 in 100 that takes 300 clean runs, not three.
6. **Fix the place that was shown to be at fault.** Change the product only for a moment that can occur there. Leave a test that forces the moment and fails every time without the fix. For shared setup it fails when the sharing comes back; for a double, when its order is no longer the real one.

**Verdict,** one for each test, never a retry, a longer limit or a skip:

- **Fixed:** which of the four places was at fault, and the proof.
- **Remove:** another test catches the same fault. Plant it, see both fail, and ask the owner first.
- **Kept and open:** the suspects ruled out, their numbers, and what the test now records for the next failure.

A product bug that you may not fix: report it first, and mark only the test that forces the moment as an expected failure (`SKILL.md`, section 3). The one that fails now and then would turn red by chance there too.
