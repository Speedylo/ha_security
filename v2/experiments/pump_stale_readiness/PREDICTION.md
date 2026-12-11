# Prediction: the mediator never waits on (A)'s socket after a request has read it (2026-12-09)

Written after the failing test and before any fix (prediction → fails first → fix → rerun). Made
after submission, the defence and the evaluation; it is a dated change to the evaluated code.

## The defect

The subscription-growth run (`experiments/subscription_growth/`) stopped G1 after 103 names and G2
after its second name, both on `PlatformLost: the connection to (A) failed: timed out`, with nothing
in (A)'s log. Three diagnostic runs (commit `c2a424f`) separated it from growth: a grower alone
(2,000 subscribes) and a neighbour alone (3,000 reads) ran clean; together, one `platform.pump()`
took 30,014 ms and the mediator stopped.

The mediator serves every sandbox and (A)'s connection from one `select()` loop
(`Mediator.serve`). One pass can report both (A)'s socket and a sandbox's request. When the request
is handled first, its call to (A) (`RealPlatform.call`) reads everything (A) had sent, including
what made the socket readable. The loop then calls `pump()`, which reads the now-empty socket
(`WebSocket.messages`, `sock.recv`) and waits for the connection's 30 s timeout. The timeout
raises `PlatformLost`, which `Mediator.serve` does not catch (deliberately, F33), so the one
mediator stops for every integration. What (A) sent is not lost by the read itself — `_sort`
queues it — but it is never applied, because the mediator has stopped.

It needs no hostile code: two integrations, or one integration and any change (A) pushes, meeting
in one pass. Every earlier run used one sandbox at a time or the stand-in platform, so the two
never met. The sandbox's side of the channel already guards against the same case
(`SandboxChannel.poll`: "Readiness is checked again here, not trusted from the event loop").

## The test (`framework/confine/selftest_pump.py`)

A stand-in (A) in the test process, speaking the commands `RealPlatform` sends, so that the order
of the two events is set, not waited for. A watcher sandbox subscribes to `sensor.pump_test`;
another sandbox's read and a change in (A) are both pending before the mediator looks. The
connection's timeout is cut to 3 s, which changes how long a stall lasts and nothing else.

- **request first:** the read is answered and the mediator does not wait on (A) (served in under
  1.5 s, no error); (A)'s change reaches the watcher as a push; the mediator still answers another
  read afterwards.
- **change first:** the same three checks, in the order that has always worked.

## Fix

In `RealPlatform.pump`: check that (A)'s socket is readable without waiting (`select` with a zero
timeout, as `SandboxChannel.poll` does) before reading; if it is not, return and read nothing. Any
frames a call already read stay queued in `_events`/`_commands` and are applied by `dispatch()` on
the next pass, as now. No other line changes; the mediator's loop is not touched.

## Predictions

| # | Prediction |
|---|---|
| Q1 | On today's code (`c2a424f`) the test fails 3 of 6, the three *request first* checks, every time. **Held before this note:** 3/6, three runs out of three (`results/q1_fails_first.txt`). |
| Q2 | After the fix, on the laptop: 6/6, in each of 5 runs; a new mutant M52 (the readiness check removed) is killed by it; every existing self-test that runs without (A) still passes. |
| Q3 | On the Pi, fixed code: the suites pass 36/36 twice, and the attack suite matches 9 December (BLOCKED 28, DENY 8, EMPTY 11, PERMIT 1, no LEAKED). |
| Q4 | On the Pi, the diagnostic *both* run (`diagnose.sh`, real (A)) completes: 2,000 subscribes, every neighbour read answered, no `pump()` over 1 s, no mediator error, audit chain intact. *grower* and *neighbour* stay clean. |
| Q5 | On the Pi, the fifteen against the real (A) give the same results as on 9 December (`experiments/entity_name_check/results/p4_p6.txt`), apart from live-value checks, rerun once if they fail. The 77 compatibility measurements run with (A) down and do not use `RealPlatform`; they are not rerun. |

If Q2–Q5 hold, the subscription-growth run (G1, G2 under that prediction and its Amendment 1) is
repeated on the fixed code; its predictions are unchanged.

**Falsified if:** the test passes on today's code (the case is not reproduced); a check fails after
the fix (the fix is wrong or incomplete); or Q3–Q5 change any result other than a live value (the
fix changes what the mediator does, not only when it reads).

## Not measured

Mediation latency is not rerun: the fix adds one zero-timeout `select` per `pump()`, which runs
only when (A) has sent something, not per request. The 8-hour fuzzing run does not use
`RealPlatform` and is not affected.

## Paper

Not yet established: whether any evaluated run put several sandboxes on one mediator connected to
the real (A), the only setting where this case can occur (the stand-in platform has no socket to
wait on). To be checked before the paper text is written. Whether and how the paper mentions the
defect and the fix is Younes's decision.

## Amendment 1 (9 December 2026, after Q2, before any Pi run)

- **Q3 counts 37 suites, not 36.** `experiments/selftests/suites_all.sh` runs every
  `selftest_*.py`, which now includes `selftest_pump`. Q3 is 37/37, twice.
- **The flaky socket-pinning check.** Q2 found that `selftest_socket_pinning`'s TCP check fails
  on and off on the laptop with and without the fix (`results/q2_laptop.txt`): both sends reach the
  pinned peer and arrive in one read. It passed on the Pi on 23 November and 9 December. If it
  fails there now on that check alone, and its output shows both strings at the pinned peer, it is
  recorded as that pre-existing flake, not as a Q3 failure. Any other failure counts.

## Amendment 2 (11 December 2026, before the run): a deviation, one more run of regensburg_transport

Q5 allowed one rerun, and it is spent (`results/q3_q5.txt`): regensburg_transport failed at 23:14, and
again just after midnight, when it published "unavailable" for its next departure. The likely reason,
not established, is that no bus left in its window at that hour. Younes decided on one more run, which
departs from the rule above.

- **What runs:** the same `endtoend_egress` step against the real (A), once, in the daytime, on the Pi
  (`drivers/rerun_regensburg_daytime.sh`). It runs on `main` as committed with this note, so the
  record and subscription bounds of 10 December are included, unlike the two earlier attempts.
- **Prediction:** every check passes (16/16).
- **If it holds:** Q5 is recorded as confirmed for regensburg_transport, by a run outside the rule, with both
  failures still reported. **If any check fails,** Q5 stays not confirmed and the failed checks are
  reported. There is no further rerun either way; a run stopped by a fault of the Pi or the driver
  before the integration starts does not count.

## Amendment 3 (11 December 2026, after the daytime run): the live-value check corrected

Made after the results, at Younes's decision: a value that differs only because the departure board moved
on is not a failure. `endtoend_egress` now accepts a different departure from regensburg_transport only
if the confined arm's publish, timed by the mediator's record, came after the unconfined arm's bus
had left and before its own did. Any other difference, an "unavailable" included, still fails. No run was repeated; the
saved results were re-scored with `--recheck` (`results/q3_q5.txt`). The scores as first measured stay reported.
