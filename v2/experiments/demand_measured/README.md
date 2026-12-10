# Experiment — measured demand on the mediator

**Run:** 2026-12-06, after submission (defence prep) · **Target:** Raspberry Pi 5, aarch64, HA 2026.8.3,
Python 3.14 · **Code:** `a3c568c`, framework unchanged · **Not in the submitted report**

## Why

The final report says the mediator, limited to about 269 decisions a second by the audit write,
runs "about sixty times clear" of "a generous estimate of real demand, about four per second".
The capacity was measured; the demand was not. It was arithmetic (`report/07_evaluation.md`,
§7.19.3):

```
26 sandboxes × 5 mediated operations ÷ 30 s = 4.33 req/s
```

26 is the memory budget, 30 s is Home Assistant's polling interval (checked in the 2026.8.3
source: 30 s for sensor, binary_sensor, switch, light, weather; 15 s for cover and the base
default; 60 s for climate), and the 5 had no source. This run measures it.

## Method

`demand_rate.py` wraps `confine.endtoend_function.run_confined` without changing it. It:

1. keeps the durable audit log's timestamped records (`summarise(..., keep_records=True)`);
2. settles each integration for 240 s instead of 10–160 s;
3. drives a busy world on the stand-in platform: temperature changes every 10 s, humidity every
   10 s (5 s apart), the light toggles on/off every 60 s; each integration's own retest steps
   (options flow, scheduler add, alarm arm/disarm) are kept.

Six integrations ran confined one at a time, each with the manifest of its declared retest
variant. A second pass (`--subscribe`) granted subscribe on every entity the manifest declares
for read, for the three whose manifests lack it.

`analyse.py` splits each run's decisions into setup (first 10 s) and after setup (the next
230 s) and reports the rate after setup.

Run on the Pi from `framework/` (the script copied into `confine/`):

```
systemd-run --user --scope -q python3 -m confine.demand_rate \
    --corpus ~/r2exp/corpus --python ~/r2exp/ha314/bin/python --json demand.json
systemd-run --user --scope -q python3 -m confine.demand_rate --subscribe \
    --only thermal_comfort,watchman,scheduler ... --json demand_sub.json
python3 analyse.py demand.json demand_sub.json
```

## Result

All runs loaded. Decisions per integration:

| Integration | Manifest | After setup | Per 30 s | Setup burst (≤ 10 s) |
|---|---|---|---|---|
| thermal_comfort | retest (read only) | 0 /s | 0 | 19 |
| thermal_comfort | **+ subscribe** | **3.0 /s** | **90** | 19 |
| powercalc | retest (read + subscribe) | 0.043 /s | 1.3 | 7 |
| watchman | retest (read only) | 0.035 /s | 1.0 | 15 |
| watchman | + subscribe | 0.035 /s | 1.0 | 16 |
| adaptive_lighting | retest (read + subscribe) | 0.017 /s | 0.5 | 22 |
| scheduler | retest / + subscribe | 0.009 /s | 0.3 | 4 |
| alarmo | retest (none) | 0.009 /s | 0.3 | 2 |

thermal_comfort with subscribe made exactly 30 decisions in every 10 s window: two input changes,
each republishing all 15 of its sensors. Without subscribe it received none of the 50 world
changes and logged nothing after setup.

The 15 per change is thermal_comfort's own design, not the framework's. Its sensors share one
device object that listens to both input entities (`sensor.py`, `async_track_state_change_event`)
and, on any change, schedules every one of its sensors to update (`async_update_sensors`). All
sensors carry the device's attributes, which include the current temperature and humidity. So
even a label sensor whose state stays "comfortable" has changed attributes, and Home Assistant
fires a `state_changed` event for it. The sandbox forwards exactly those events
(`watch_local_state` in `sandbox_runtime.py`), so an unconfined installation records the same 15
changes. Confinement only makes each one an audited decision. In the subscribe pass, 362 of the
690 publishes repeated the sensor's previous state and differed only in attributes.

## What it means

- **The estimate's total holds; its model does not.** Five of six integrations are well below
  5 per 30 s, and one is 18 times above it. Demand follows how often the entities an integration
  watches change, not a polling interval.
- **Typical household** (thermal_comfort with subscribe, powercalc, watchman, adaptive_lighting):
  about 3.1 decisions/s, so 269 / 3.1 ≈ **85× clear**, close to the report's "about sixty times".
- **Worst case at the budget:** 26 sandboxes all as busy as thermal_comfort ≈ 78/s → about
  **3.4× clear**. Saturation needs more than about 10 decisions/s from each of 26 sandboxes.
- **Setup bursts** reach 19 decisions within one second, about 70 ms of audit writes.

## Limits

Stand-in platform, not the real (A). The world's change rate was chosen, not observed; real
sensors report anywhere from every few seconds to every few minutes, and thermal_comfort's rate
scales with it. 230 s per integration, one run each, six integrations, run one at a time rather
than together. thermal_comfort's 3.0/s needs subscribe, which its evaluated manifest did not
declare. No prediction was registered before the run, unlike the report's experiments; the
subscribe pass was added after the first pass showed thermal_comfort idle. The run counts
decisions only and times nothing, so where the audit log sat (the harness's temporary
directory) does not affect the result.

## Files

`demand_rate.py`, `analyse.py`; `results/demand.json` (first pass), `results/demand_sub.json`
(subscribe pass), `results/run*.log`. A copy of the run was kept on the Pi in `~/r2exp/demand-20261206/` until 10 December 2026, when it was deleted to free space; everything above is committed here.
