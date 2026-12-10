# Prediction: the one mediator, served as the supervisor serves it, carries its decisions with the audit write (2026-12-10)

Written before the harness or the run.

## Why

The report gives the mediator's capacity as about **269 decisions a second**. That figure was never
measured end to end: it is arithmetic, 1 / (3.67 ms + 43 µs), the durable write's median (§7.20.1,
`experiments/durability/`, 2 September) plus the mediated request's (§7.45.1). The end-to-end
latency measurement (`experiments/mediation_latency/scale.py`, up to 26 clients) ran without the
audit write and with one uninterrupted `serve()`. The installation runs neither way: every decision
is written and synced before it is answered, and since 10 December the one supervisor
(`supervise.py`, `Supervisor.run`) serves the mediator in slices of 0.5 s between which it starts,
reaps and restarts integrations.

## What runs (`experiments/latency_supervised/measure.py`, on the Pi)

`scale.py`'s clients and manifest (each client asks `entity.read` for a granted entity, waits for
the answer, asks again), with two changes:

- the mediator has a durable `AuditLog` on the SD card (`~/r2exp/...`, ext4, not the tmpfs `/tmp`);
- it is served the way `Supervisor.run` serves it: `serve(timeout=0.5, until=now + 0.5)` repeated
  while any channel is open, with nothing else in between (the supervisor's other work is
  starting and reaping processes, which costs nothing while none starts or exits).

Levels **1, 6 and 17** concurrent clients (17 = the capacity just measured), 300 requests per client,
three rounds. A control arm in each round serves the same load with one uninterrupted `serve()`.
Reported per level: decisions per second, the latency median, p95, p99 and maximum. After each
level the log is read back.

**Not covered.** The stand-in platform answers the read; with (A) a read is a dictionary lookup in
the mediator's copy of the states, so the platform's cost is not what is measured. Push delivery is
not exercised (§7.36 measured it at 10.9 µs, nothing written).

## Predictions

| # | Prediction | Refuted if |
|---|---|---|
| L1 | Sliced serving with the audit write carries between **200 and 340 decisions a second** at every level, in every round (269 −26% / +26%: SD cards differ in fsync time, and the figure was never measured) | below 200 or above 340 at any level in any round |
| L2 | Slicing costs nothing measurable: at each level, sliced throughput is within **10%** of the uninterrupted control's, in every round | more than 10% apart at any level in any round |
| L3 | Queueing, not work, sets the latency: at 17 the median is between **10 and 25 times** the median at 1 (a serial server with 17 waiting), and below **100 ms** | outside 10–25×, or 100 ms or more |
| L4 | Every decision is in the log: the records equal the requests answered, the chain verifies and `reconcile` finds nothing | any of these not so |

## What each outcome means

- **L1 holds:** the paper's capacity is measured, under the deployed serving, and 269 can be
  replaced by the measured figure.
- **L1 fails low:** the capacity is lower than the paper says; the headroom over the measured
  demand (3.1 a second, `experiments/demand_measured/`) is recomputed from the measurement.
- **L2 fails:** the supervisor's slicing has a cost the architecture did not account for.

## Run 2 (declared 10 December 2026, after run 1, before run 2)

Run 1 (`fe7570f`) ran with the Pi's root filesystem at 99% (344 MB free); L1 and L2 were refuted.
Run 2 repeats it unchanged (same clone `4f56550`, same command, a fresh log directory, results in
`results/run2/`) after four committed-result clones were deleted: the filesystem is at **97%
(909 MB free)**. The predictions are not changed. If run 2's throughput is clearly higher than run
1's (above 200 at 6 and 17), the full disk was part of the cause; if it is about the same (160–180),
the card's sync stalls are, and 165 stands. A run at 97% is still a nearly full card, so a result
like run 1's does not exclude the fill level as a cause.
