# Prediction: the mutant campaign and the fuzzing run, repeated on the final code (2026-12-10)

Written and committed before either run. Code: `main` as committed with this file (the record bounds,
the subscription bounds, the one supervisor for every integration, the pump and entity-name fixes
included).

## 1. The mutant campaign (Pi)

**What runs** (`run.sh`, one working clone; each mutant is applied as one exact replacement by
`apply_mutant.py`, its suites run, and `git checkout` restores the tree before the next, so nothing is
copied or deleted):

- **Control:** the unmutated tree, all 40 suites, then the three kind suites.
- **Core mutants** (`verify/mutants/mutants.py`, 60: M01–M50, M51–M52 of 9 December, M89–M93): each
  against all 40 suites, 300 s a suite. Killed when at least one suite exits non-zero.
- **Kind mutants** (`verify/mutants/mutants_kinds.py`, 39: M51–M88 of the bridge's kinds; their M51
  and M52 are other mutants than the core list's, and are reported as `kinds/M51`, `kinds/M52`):
  each against `selftest_commands`, `selftest_queries` and `selftest_bridge_types`, (A) brought up
  fresh from the mutated tree, as on 31 October.

M50 was re-targeted before this file was written: F77 (`219d0ce`) rewrote the banner comparison it
mutated, so its text no longer occurred. The claim it tests is unchanged. All 99 now apply exactly once
(checked on the laptop).

| # | Prediction | Refuted if |
|---|---|---|
| X1 | The control passes: 40/40 suites, and all three kind suites | any fails |
| X2 | Every core mutant is killed except **M25**, predicted equivalent on Python 3.13 and 3.14 since October | any other core mutant survives, or M25 is killed |
| X3 | Every kind mutant is killed | any survives |
| X4 | Each mutant applies exactly once, and the tree is clean after every restore | any does not |

A kill only by a crash unrelated to the mutant's claim is reported as killed, weakly, as before.

## 2. The fuzzing run (laptop): P7 of `experiments/entity_name_check/PREDICTION.md`, on the final code

Unchanged from P7 as committed on 9 December: the same harness, starting inputs, dictionary, 8-hour
budget and seed (`-seed=3454643617`), from a fresh corpus, written to
`experiments/fuzz_coverage/results/p7_20261210/`. P1, P2, P4 and P5 hold as before (no crash, no
hang, no permission without a record, no descriptor leak), and **K3 flags nothing**. Coverage is
reported, not judged.

**Refuted if** any finding is written, or K3 flags anything.

## Not covered

The real integrations together under one supervisor (deferred by Younes on 10 December).

## Note before the fuzzing run (10 December 2026)

The 9 December run's log (`experiments/fuzz_coverage/fuzz_run.log`) has no "Dictionary: N entries"
line: libFuzzer prints one when `-dict=` is given, and the recorded command has no `-dict=`. So that
run did **not** load `fuzz.dict`, although its README lists the dictionary among its inputs. To repeat
it like for like, P7 runs the recorded command unchanged (no `-dict=`), with the seed added as P7
specifies. A 60-second pilot of this command on the final code ran 687,502 inputs with no finding.

## Note before the mutant campaign (10 December 2026, after its pilot)

The pilot (`core/M11` and `kinds/M53`, both killed, the tree clean after each restore) showed that a
mutant can leave a suite's temporary files behind: under M11, `selftest_flood` ran to its 300 s limit
and was killed before it removed 1.4 GB from the Pi's 2 GB `/tmp`. The driver was changed before the
campaign, and nothing else was: each mutant (and each control) runs with its own `TMPDIR`,
`/tmp/mutfinal-<family>-<id>`, which is removed after it by a helper that refuses any other path; and
the run stops, rather than carrying on, if `/` or `/tmp` has under 1 GB free before a mutant. The
predictions are unchanged. The Pi was cleared first (6.8 GB free on `/`, `/tmp` 1% used).
