# Rerun, 10 December 2026: S1–S5 judged

On the Pi at 12:56, clone at `40249f4` (`dirty=1` is this folder, made before the line was written),
Home Assistant 2026.8.3 started fresh before G1/G2 and again before S4. Prediction with amendments 1
and 2: `../../PREDICTION.md`. Every prediction held.

| # | Measured | Verdict |
|---|---|---|
| S1 | Grower's subscribe, median: 0.84 ms at n = 100, 48.0 ms at n = 10,000: **57×** (≥ 10× predicted; the code suggested about 100×). 10,070 subscribes, none refused, no mediator error, no chain break. List sent at n = 10,000: 228,894 bytes | **held** |
| S2 | Neighbour's read, median: 0.36 ms before the grower, 49.2 ms at n = 10,000: **138×** (≥ 10×); every read answered (50 of 50 at each checkpoint) | **held** |
| S3 | Long names (900,000 characters): subscribes 1–4 answered in 0.2–0.5 s, lists 0.9–3.6 MB. The 5th took the list to 4,500,090 bytes, over 4 MiB: the call waited 60.1 s and then `PlatformLost` (connection reset by peer). The neighbour's reads after the loss: **0 of 12 answered**; the mediator stopped serving every sandbox | **held** |
| S4 | One supervisor, `demo_subscribe` and `demo_flood`, 5 minutes: **37 losses**, each stopping **both** (74 "went away" lines) and each followed by both starting again (38 runs of each, a new process every time). No cut-off in the supervisor's output or the log (`s4_audit_summary.txt`). One cycle about every 8 s | **held** |
| S5 | Home Assistant up after G2 and after S4; `get_states` never failed. During S4 its latency was unchanged: median 1.7 ms (before 1.9 ms), max 6.4 ms (`s4_rest_summary.txt`). In G2, max 36.1 ms during, medians 1.9 ms before, during and after | **held** |

## Reported, not judged

- **While the 5th long subscribe waited, every sandbox waited.** The mediator's call to Home
  Assistant blocked for 60 s before the loss was declared, and 10 of the neighbour's 23 reads in
  that period were not answered. In S4 the loss came about 3 s after each start instead.
- **Memory (G3):** the G1 harness process went from 32.6 MB at n = 100 to 40.6 MB at n = 10,000.
- **The log grows with the names:** S4's one decision log is 318 MB after 5 minutes (185 permitted
  subscribes of 900,000-character names, each recorded with its name). It was kept on the Pi
  (`~/r2exp/subgrowth2-20261210/`), not here, until 10 December 2026, when it was deleted to free space; `s4_audit_summary.txt` counts its records and
  checks its chain (0 breaks).

## What it means (amendment 1's terms)

An integration granted a wildcard subscription can, with permitted requests the flood cut-off never
counts, (1) slow every other integration on the mediator in proportion to how many names it has
subscribed (S1, S2), and (2) end the mediator's connection to Home Assistant at will (S3), which
stops every confined integration; the supervisor then restarts all of them, and the grower does it
again, every 8 s for as long as it runs (S4). Home Assistant itself stays up and responsive (S5).
The rating, and whether and how to fix it (the candidates are in the prediction), are Younes's.

## Rating (Younes, 10 December 2026)

**Major.** Like F33, one confined integration could stop the mediator for every sandbox: it stalled
them all and made the mediator lose its connection to Home Assistant, so every confined integration
stopped and restarted, 37 times in 5 minutes, through permitted requests the flood rule never counts.
Home Assistant itself stayed up, and nothing was disclosed or changed. It needs an administrator to
have approved a wildcard subscribe grant. Fixed: `experiments/subscription_bounds/`.
