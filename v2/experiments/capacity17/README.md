# Experiment: 17 sandboxes running at once

**Run:** 8 December 2026, 16:40–16:46, after submission · **Target:** Raspberry Pi 5, 4 GB, aarch64,
kernel 6.12.47 · **Code:** `7eb5d94` (fresh clone on the Pi) · **Prediction:** `PREDICTION.md`,
committed before the run and not edited since · **Not in the submitted report**

## Why

The capacity figure, 17 sandboxes in 60% of the device's memory, was computed from the memory each
sandbox used with six running. This run starts all 17 together and measures them.

## Method

As in `PREDICTION.md`: `experiments/unstrip/scale.py`, every sandbox with all ten platform components
(`--profile unstripped`), the household's Home Assistant (A) running throughout. Three rounds, each a
control of 6 sandboxes followed by the test of 17. Driver: `run.sh`.

## Result

| Round | 6 sandboxes (control): PSS each | 17 sandboxes: PSS each | 17 sandboxes: sum of PSS | 17: fall in available memory |
|---|---|---|---|---|
| 1 | 135.8 MB | 131.7 MB | 2,239.7 MB | 2,253.0 MB |
| 2 | 135.7 MB | 131.7 MB | 2,239.5 MB | 2,204.6 MB |
| 3 | 135.7 MB | 131.7 MB | 2,239.4 MB | 2,252.7 MB |

Every run exited cleanly: all 17 sandboxes reported ready in each round, and none was killed. (A) was
still up after every run.

| # | Prediction | Outcome |
|---|---|---|
| P1 | All 17 start and stay running | **Held**: 17 of 17 in all three rounds |
| P2 | About 133.6 MB each, below 135.8 MB (predicted 131.5–135.0) | **Held**: 131.7 MB, inside the range, 1.9 MB below the point prediction |
| P3 | Sum of PSS at most 2,430 MB | **Held**: 2,239.4–2,239.7 MB, 190 MB under the budget |
| C | Control within 134.2–137.4 MB | **Held**: 135.7–135.8 MB, the same as on 1 November |

## What it means

Seventeen sandboxes, each with all ten components, ran together on the device and used about
2,240 MB, within the 2,430 MB budget. The computed figure is now a measured one. Each sandbox's share
fell from 135.8 to 131.7 MB as the shared pages were divided among more sandboxes, so the six-sandbox
figure was on the cautious side, as argued.

The sharing model, PSS(n) = U + S/n fitted to 1–6 sandboxes, predicted 133.6 MB and measured 131.7 MB:
the shares kept falling a little faster than the model expected. The direction and the order of size
were right; the point prediction was 1.4% high.

The script's own arithmetic says 18 would fit at 131.7 MB each (2,430 / 131.7 = 18.4). That was not
run, so the claim stays "17, measured".

## Limits

Sandboxes were measured at rest, with a minimal integration, as in every earlier memory figure; an
integration doing work would use more. One device, one boot, three rounds back to back.

## Files

`run.sh` (driver), `results/summary.txt` (exit codes and times), `results/count{6,17}_r{1,2,3}.json`
and `.log` (per-sandbox readings), `results/house_a_after_*.log`. A copy was on the Pi in
`~/r2exp/cap17-20261208/v2/experiments/capacity17/` until 10 December 2026, when it was deleted to
free space.
