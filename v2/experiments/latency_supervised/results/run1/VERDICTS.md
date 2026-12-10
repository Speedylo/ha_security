# Latency and capacity under the supervisor's serving, 10 December 2026

Clone at `4f56550`; `run.log` holds every row, `latency.json` the full figures. The Pi's root
filesystem was 99% full during the run (344 MB free); see "Confounder" below.

| # | Measured | Verdict |
|---|---|---|
| L1 | Decisions a second, audit write included: **137–254 at 1 client, 160–178 at 6, 164–173 at 17**; one sliced row at 6 fell to 29.0 during a 2.3 s stall. 14 of 18 rows are below 200 | **refuted** (low) |
| L2 | At 17, sliced and whole are within 6% in every round (167.4/167.8, 167.1/166.7, 164.0/173.1); at 1 and 6 they differ by up to 48% **in both directions** (round 1 at 1: sliced 34% faster; round 3 at 1: whole 48% faster; round 1 at 6: sliced 83% slower, the stall) | **refuted** as written; the differences change sign between rounds, so they are the card's stalls, not the slicing |
| L3 | Median at 17 over median at 1: 20.0×, 22.7×, 21.6× (75.7–83.2 ms against 3.66–3.78 ms); all below 100 ms | **held** |
| L4 | Every row: decision records = requests answered (300, 1,800, 5,100); chain verifies; `reconcile` finds nothing | **held** |

## What it means

The median decision costs what §7.20.1 measured: 3.66–3.78 ms at one client (§7.20.1: 3.67 ms).
But the capacity is set by the **mean**, not the median, and the SD card's occasional long syncs
(p99 up to 75 ms at one client, maximum 2.3 s) raise the mean to about 6 ms. Measured end to end,
the one mediator carries about **165 decisions a second** under load (160–178 at 6 and 17), not the
269 computed from the median. Over the measured demand of 3.1 decisions a second
(`experiments/demand_measured/`) that is about **53×** rather than 87×; over the report's estimate of
4.33, about 38× rather than 62×.

## Confounder

The run's own log directory was on a filesystem at 99% use. ext4 and SD cards both slow down when
nearly full, so this may understate the capacity of a device with space to spare. A repeat with the
disk freed would separate the two; it would be its own declared run.
