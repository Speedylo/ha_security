# The mutant campaign and the fuzzing run on the final code, 10–11 December 2026

Predictions: `../PREDICTION.md`, committed before either run (`940f79b`), with its note after the pilot
(`a44abb7`). Both runs were after submission and are not in the submitted report.

## 1. The mutant campaign (Pi)

Clone at `a44abb7`, clean, 20:32 on 10 December to 03:29 on 11 December (the Pi's clock, +01:00).

| # | Measured | Verdict |
|---|---|---|
| X1 | Control: 40 of 40 suites pass; the kind suites pass (268 of 268, 49 of 49 and 194 of 194 checks) | **held** |
| X2 | Core mutants: 59 of 60 killed; M25 survives, as predicted (equivalent) | **held** |
| X3 | Kind mutants: 38 of 39 killed; **M65 survives** | **refuted** |
| X4 | All 99 applied exactly once; the tree was clean after every restore | **held** |

In all, 97 of 99 mutants were killed.

**M65.** It deletes `entity_picture` from the list of attributes the bridge's media player takes for
itself, so that the sandbox's own picture link might reach Home Assistant. Since the fix F71,
`entity.py`'s `NOT_PASSED` drops that attribute for every kind of entity, so the mutant changes
nothing: it is equivalent. This was already known: the rerun of 1 November predicted and recorded
M65 as a survivor for this reason. The prediction here left it out, so X3 as written is refuted. It
shows no gap in the tests.

**Weak kills.** `kinds/M51` is killed only by crashes (a `KeyError` in each of its three suites), not by
a failing check, as in October. Every other killed mutant fails at least one check.

## 2. The fuzzing run, P7 (laptop)

Code `915b4c2`, 19:00 on 10 December to 03:00 on 11 December (UTC).

| # | Measured | Verdict |
|---|---|---|
| P1 | No crash | **held** |
| P2 | No hang: no input reached the 1 s limit | **held** |
| P4 | No permission without a record | **held** |
| P5 | No descriptor leak | **held** |
| K3 | No flag of any kind (14,660 on 9 December, all the `binary_sensor` case since fixed) | **held** |

P7 **held**. The run, its coverage and how it differs from 9 December are in
`experiments/fuzz_coverage/README.md`.

## Files

`mutants_pi_20261211/`: `run.txt` (one line a mutant), `applied.txt` (what each mutant changes),
`pilot_run.txt`, and for each mutant `summary.txt` with the logs of the suites that failed. The logs
of passing suites are not committed; the full set (22 MB) is on the Pi. The fuzzing output is in
`experiments/fuzz_coverage/results/p7_20261210/`.
