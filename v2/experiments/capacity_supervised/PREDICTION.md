# Prediction: 17 integrations kept by the one supervisor, at the capacity figure's worst case (written 10 December 2026, before the harness or the run)

**Why.** The capacity figure (17 sandboxes in 60% of the Raspberry Pi's memory; measured on
8 December at 131.7 MB each, 2,240 MB in all, `experiments/capacity17/`) was measured with
sandboxes started by the measurement script, `experiments/unstrip/scale.py`. An installation
starts them through the framework's supervisor, `supervise.py`, which since 10 December keeps
every integration on one mediator. This run measures the same worst case with the sandboxes
started and kept by that supervisor, so the figure describes the framework as it runs, and it
measures for the first time the memory of the supervisor process itself, which holds the mediator.

## What is measured

- **One supervisor process**, started once per measurement with N `--component`s, on the Pi with
  the household's Home Assistant (A) running, as on 8 December.
- **The integrations:** N copies of a test integration, `cap_probe_01` … `cap_probe_17`, in one
  configuration root, each approved. Each declares nothing (`{"schema_version": 1}`), completes
  its setup dialog with no input, and publishes one sensor once it is set up. Its `manifest.json`
  lists as `dependencies` the ten platform components of the worst case (`compat.UNSTRIPPED`:
  `http`, `websocket_api`, `frontend`, `lovelace`, `panel_custom`, `repairs`, `media_source`,
  `notify`, `mqtt`, `stream`), so Home Assistant inside each sandbox sets them up before the
  integration, as it would for a real integration that depends on them.
- **The same packages as 8 December:** `scale.py` mounted `~/r2exp/t2/platform-deps-aug`; the
  supervisor mounts `~/r2exp/platform-deps`, which lacks `paho` (needed by `mqtt`) and
  `RestrictedPython`. `supervise.py` gains one option, `--platform-deps DIR`, whose default is the
  current path, and this run passes the directory `scale.py` used. Nothing else in the supervisor
  changes.
- **Ready:** a sandbox counts as ready when its sensor's `entity.publish` is in the supervisor's
  durable log. Once all N are ready, the harness waits 30 s at rest and then reads, from outside,
  the proportional set size (PSS) of each sandbox process (the pid the supervisor prints, read as
  `scale.py` reads it) and of the supervisor process; the device's available memory before the
  start and at the reading; whether every sandbox is still running; and how many supervisor
  processes exist.
- **Design:** three rounds, each N = 6 then N = 17, the supervisor stopped and the next started
  20 s apart, as on 8 December.

## Predictions

The 8 December run measured 131.7 MB per sandbox at 17 and 135.8 MB at 6 with `scale.py`. The
sandbox here differs in three small ways: its integration is set up through a config entry (flow
mode, not idle), it loads the `sensor` component for its one entity, and its channel is served by
the supervisor's loop. Each adds a little, so the share is expected at or slightly above 8
December's.

| # | Prediction | Pass condition | Refuted if |
|---|---|---|---|
| K0 | Each sandbox sets up all ten components | no "Setup failed" or "Unable to set up dependencies" line for any of the ten in any sandbox's log | any such line |
| K1 | All 17 start under the one supervisor, publish, and stay running; one supervisor process and one durable log throughout | 17 of 17 ready and running at the reading, in every round; exactly one `confine.supervise` process; one `decisions-*.jsonl` | any of these not so |
| K2 | Each sandbox's share with 17 is close to 8 December's: about 132–138 MB | PSS per sandbox between 125.1 and 140.0 MB (8 December's 131.7 MB, −5% to +6%) | outside that range |
| K3 | 17 sandboxes and the supervisor process together fit in the budget of 2,430 MB | sum of the 17 sandboxes' PSS plus the supervisor's PSS at most 2,430 MB | above 2,430 MB |
| K4 | With fewer sandboxes each one's share is larger, as on 8 December | PSS per sandbox at N = 6 above PSS per sandbox at N = 17, in every round | not so in any round |

**Reported, not judged:** the supervisor process's PSS (no earlier figure exists); the fall in
available memory; time from the supervisor's start to all N ready; whether (A) is still running
after each round.

## What each outcome would mean for the paper

- **All pass:** the capacity statement holds for the framework as it runs: 17 integrations, each
  with all ten components, kept by one supervisor and one mediator, in [X] MB with the
  supervisor included.
- **K3 fails:** the largest N that fits, supervisor included, replaces 17, and "about four times
  the mean" is recomputed from it.
- **K2 fails high but K3 passes:** the supervisor's way of running a sandbox costs more than the
  script's; the paper quotes this run's figure.
- **K0 fails:** the worst case was not reached under the supervisor; the run is reported as a
  lighter case and does not replace the figure.

## How it will be run

A harness (`measure.py`, here) and a Pi driver, committed before the run, on a fresh clone of the
commit that adds them. Results in `results/` with the logs and a README written after the run.
