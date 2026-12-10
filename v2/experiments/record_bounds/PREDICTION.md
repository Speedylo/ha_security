# Prediction: a decision record holds a bounded amount of what the sandbox sent (2026-12-10)

Written before the test or the fix exists. Found by V4 S4 of `experiments/subscription_bounds/`
(`results/pi_20261210/VERDICTS.md`, `bab187f`): an integration sent refused subscribes for names of
900,000 characters about 5 times a second. Each refusal was recorded with the name twice (`target`
and `requested.entity`), 1.7 MB a record; writing and syncing that much kept the rate under the flood
rule's 100 refusals in 10 s, so it was never cut off; 645 records filled the Pi's disk in two
minutes, the next write raised "No space left on device", and the supervisor stopped, taking every
confined integration with it. Younes asked for it to be fixed on 10 December 2026.

## The defect

`AuditLog.decision` copies the sandbox's own values into the record unbounded: `target`, the
`requested` fields, `claimed`, and the `reason`, which for some refusals quotes the target
(`"{target!r} matches no clause"`). The mediator's in-memory record (`Mediator._record`) keeps
`reason` and `claimed` the same way, in memory, for the life of the process. A frame may be up to
1 MiB, so one request can make a record of about 2 MiB.

## The fix

One helper in `audit.py`, `bounded()`, used by both: any string longer than **1,024 characters**
is recorded as `{"prefix": <its first 200 characters>, "length": <n>, "sha256": <hex digest>}`,
inside dicts and lists too, keys included. A `reason` longer than 1,024 characters keeps its first
200 and says how long it was. Shorter values, which are every real entity id (at most 255), host
(at most 253), service and event name, are recorded exactly as before. The record still says what
was asked for, verifiably by its digest, without holding it.

Expected consequence: a refusal of a huge request now costs a few hundred bytes to record, so a
sandbox sending them as fast as it is answered reaches the flood limit and is cut off.

## The test (`framework/confine/selftest_record_bounds.py`, laptop)

One mediator, stand-in platform, durable log. A manifest grants `binary_sensor.*` for subscribe.

- **R1a** a refused subscribe for a valid 900,000-character name makes a durable record under
  16 KiB; **R1b** its `target` is `{"prefix", "length": 900014, "sha256"}` with the right digest.
- **R2a** a refused `service.call` for a 500,000-character service makes a record under 16 KiB;
  **R2b** its `reason` is at most 1,100 characters.
- **R3** (control) a refused read of `lock.front_door` records `target` exactly `lock.front_door`
  and the same reason as before.
- **R4** (control) a 1,024-character entity name (refused, too long) is recorded exactly.
- **R5a** a second sandbox sending refused 900,000-character subscribes as fast as it is answered is
  cut off; **R5b** the whole log is under 5 MB when it is.
- **R6** (control) the chain verifies, and `reconcile` finds no disagreement.
- **R7** every in-memory record's `reason` and `claimed_identity` is at most 1,100 characters.

## Predictions

| # | Prediction | Refuted if |
|---|---|---|
| W1 | On today's code the suite fails exactly **R1a, R1b, R2a, R2b, R5b and R7**; the controls R3, R4, R6 pass. R5a is not predicted on today's code (it depends on how fast the laptop's disk syncs) | any other check fails, or one of the six passes |
| W2 | After the fix, on the laptop: the suite passes; no other suite's result changes (the fdpass race aside, judged by rerunning); a mutant **M93** (`bounded()` returns its input) is killed by it | any of these not so |
| W3 | On the Pi: suites **40/40** twice; attack counts as before (BLOCKED 28, DENY 8, EMPTY 11, PERMIT 1) | any suite fails, or the counts change |
| W4 | On the Pi, `subscription_growth` run 4 (as run 3): **S4** `demo_subscribe` is cut off by the flood rule within its first minute, `demo_flood` keeps its first sandbox for the 5 minutes, and the S4 log is under 10 MB; G1, G2 and S5 as in run 3 | any of these not so |

## Not covered

A sandbox can still refuse-loop just under the flood rate with small requests, as it always could;
that costs a few hundred bytes a record (about 2 KB/s at most), not megabytes. Nothing rotates the
durable log, and a full disk still stops the supervisor (it fails closed): both are existing limits,
reported, not changed here.

## Amendment 1 (10 December 2026, after W1, before the fix)

**W1 was partly refuted** (`results/w1_as_written.txt`, `507859c`): R1a, R1b, R2a and R5b failed as
predicted, but R2b and R7 passed, because no request in the test reached the paths they are about.
The R2 manifest granted no services, so the refusal's reason was the short "nothing is declared at
/permissions/services/call", not "... matches no clause", which quotes the target; and no request
claimed an identity. The defect those checks name is still in the code (`Manifest.decide`'s
"{target!r} matches no clause at {pointer}"; `Mediator._record` and `AuditLog.decision` keep
`claimed` as sent).

**The test is amended** so both are reached: "one" is granted `light.turn_on`, so the refused
500,000-character service gets the quoting reason; and one more request, a refused read, claims an
identity of 500,000 characters before the controls. Nothing else changes.

**W1' (amended test, today's code):** fails exactly R1a, R1b, R2a, R2b, R5b and R7; R3, R4 and R6
pass. W2–W4 are unchanged.
