# Tests that fail by chance

Section 1 when you write a test that waits, or that touches time, chance, a process, a port, a folder or a browser. Section 2 when a test failed once.

"It passed on the rerun", "it passes alone" and "the machine was busy" say when a test fails, not why. A busy machine only makes a rare moment common, for your users too: in one study a quarter of the fixes were in the product.

## 1. Write it so that it cannot

Every row comes from a test that failed by chance.

| The test relied on | What happened | Do this |
|---|---|---|
| a fixed wait for something to start | not started yet on a busy machine, and "nothing happened" passed for the wrong reason | wait for a signal from the thing itself: a ready message, an event, a file it writes |
| a fixed wait to show that nothing happens | too short to show anything | send a second thing that must arrive, wait for it, then look |
| a state right after the call returned | the last step ran a moment later, elsewhere | poll for the end state; only a real failure reaches the cap |
| "done within 9 s" | 4 s when idle, 9.1 s when busy | count the work (calls, rounds, reads), or use a fake clock |
| a shared port, folder, browser or process name | another test file used it at the same time | one for each test: port 0, a new folder, a token in the name |
| state in a module, cleared between tests | work of the last test was still running and wrote into the next | end what the test started, and wait for the end |
| today's date, read twice | red at midnight | set the clock, or compare with the date that was stored |
| random or generated values | "60" is part of 9 % of all UUIDs | a fixed seed; forbid a text that the format cannot contain |
| the times of two files | now and then they were the same | set the times yourself |
| a test double that delays one event | the next one overtook it, an order the real system never gives | delay the whole stream, so that the order stays |
| the output of a process, read when it exits | the last lines had not arrived | wait until its output is closed |

**Fast for the same reason:** a test with a fake clock and no real waiting is also the quickest. Share an expensive process between tests only if they leave no state in it.

**Before you hand it over,** run the new tests 20 times while the machine is busy (busy loops on half of its cores; stop them afterwards), in random order, and with another time zone if they touch dates. Most tools have switches to repeat and to shuffle.

## 2. A test failed once

Also when you meet it during other work: do steps 1 to 3, then fix it or report it as an open fault with what you found.

1. **Save the failed log before you run anything again,** and what the failed run left behind or found missing: caches, folders, ports. The next run may start from another state. On GitHub the log of a job that was started again is still there: `gh run view <run> --attempt 1 --log-failed`. Without `--attempt` you get the last attempt, which shows nothing if it passed.
2. **Read the log against the clock.** Does the number in the message fit the time the test took? "Timeout 5000ms" after 823 ms is a fault in the code that counts. Then list what else ran at that second, and what it shares with the test.
3. **Name every suspect in four places:** the product, the test, the shared setup, the test double. For a double, ask whether the real system could ever give that order.
4. **Force the rare moment** instead of repeating: hold one answer over the edge, empty the cache, start the second client, set the clock. One fault did not come back in 3,876 repeats; the log gave it away, by the test file that ran at the same second.
5. **Try each suspect alone,** the others switched off, and write down failures and tries for both sides. No failure in `n` tries still allows a rate of about `3/n`: a fault of 1 in 100 needs 300 clean runs, not three.
6. **Fix the place that was shown to be at fault.** Change the product only for a moment that can occur there. Leave a test that forces the moment and fails every time without the fix, and for a setup fault one that fails when the sharing comes back.

**Verdict,** one for each test: fixed; removed, with the other test that catches the same fault; or kept and open, with the suspects ruled out, their numbers, and what the test now records for the next failure. Never a retry, a longer limit or a skip.
