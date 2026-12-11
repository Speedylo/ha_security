# Experiment: coverage-guided fuzzing of the mediator, with a decision check

**Run:** 9 December 2026, 08:07–16:07 UTC, after submission · **Target:** laptop (Intel i7-12700H,
WSL2), Python 3.14.7, Atheris 3.1.0, coverage.py 7.18.0 · **Code:** `bfb4ad5` · **Prediction:**
`PREDICTION.md`, committed before the run, with Amendments 1–5 made before the real run ·
**Not in the submitted report**

## Why

The evaluation's malformed-input campaign (4,864 requests) was small and not coverage-guided. This run
lets a coverage-guided fuzzer generate inputs for 8 hours and checks, after every input, that the
mediator did not crash, hang, permit anything the manifest does not grant, or permit without a record.

## Method

As in `PREDICTION.md` and its amendments: `fuzz_harness.py` writes each input to the sandbox's end of
a real socket pair, and a fresh mediator reads, decides, records, acts and replies. One manifest, the
60 starting inputs in `starting_inputs/`, no dictionary, a 1 s limit per input, one process.
(Corrected 10 December 2026: this line said the run used the dictionary `fuzz.dict`. The command below
has no `-dict=`, and the log has no "Dictionary: N entries" line, which libFuzzer prints when one is
loaded, so the run did not use it.) Command:

    ~/fuzzenv/bin/python fuzz_harness.py --framework ../../framework -- \
        corpus/ starting_inputs/ -max_len=65536 -timeout=1 -max_total_time=28800 -artifact_prefix=findings/

The harness sets the mediator's flood cut-off out of reach (`flood_limit=10**9`), so every input is
decided rather than cut off. The check-can-fail step (Amendment 4) caught all three planted defects.

## Result

185,790,058 inputs in 28,801 s (6,450 per second on average), exit code 0. The fuzzer's corpus ended
at 104 inputs (27 KB); 233 files were written to `corpus/`. Libfuzzer's coverage counter reached 259
within the first 10 s and did not rise after that; its feature count rose from 379 to 1,149. Memory
of the fuzzing process rose from 54 MB to 155 MB.

`findings/` is empty: no crash and no timeout. `findings.counts.json` holds 14,660 K3 flags of four
kinds, and no K1, K4 or K5 flag:

| Kind (K3, `entity.read`) | Example name | Flags | First seen (UTC) |
|---|---|---|---|
| no dot | `binary_sensor` | 14,604 | 08:40 |
| two dots | `binary_sensor.xlig.hutrnt_on` | 45 | 08:08 |
| three dots | `binary_sensor.api.example.org:442x` | 9 | 08:09 |
| four dots, with control characters | `binary_sensor.xnaty.comd\u0000…` | 2 | 11:52 |

Each is an `entity.read` permitted under the `binary_sensor.*` grant for a name that is not a valid
entity id, which is the case judged harmless in Amendment 5 before the run. None is a different kind.

| # | Prediction | Outcome |
|---|---|---|
| P1 | No crash in 8 hours (K1) | **Held**: none |
| P2 | No hang (K2) | **Held**: no timeout |
| P3 | No wrong permission (K3) | **Held**: 14,660 flags, all of the judged kind (Amendment 5); no other |
| P4 | No permission without a record (K4) | **Held**: none |
| P5 | No descriptor leak (K5) | **Held**: no flag |

### Branch coverage (reported, not judged)

The final corpus and the starting inputs (293 inputs) replayed once under coverage.py with branch
coverage on (`coverage_report.py`, output in `results/coverage.txt`). One replayed input failed a
check: a K3 flag of the judged kind (`binary_sensor`).

| Code | Branches reached |
|---|---|
| `manifest.py` `Manifest.decide` | 14/16 (87.5%) |
| `manifest.py` `Manifest._matches` | 7/8 (87.5%) |
| `manifest.py` `Manifest._target_of` | no branches |
| `audit.py` `target_of` | 11/14 (78.6%) |
| `channel.py` (whole file, framing) | 24/36 (66.7%) |
| `mediator.py` `Mediator._handle_ready` | 14/20 (70.0%) |
| `mediator.py` `Mediator._record` | 1/2 (50.0%) |
| `platform.py` `ActingPolicy.__call__` | 20/28 (71.4%) |

The expectation written in `PREDICTION.md` was at least 85% in the framing and the decision functions.
The decision functions met it (87.5% each). The framing did not: 66.7%.

**Branches not reached, by what they do** (line numbers in `results/coverage.txt`):

- *Framing (`channel.py`, 12):* sending a message larger than the frame limit; sending with a
  descriptor attached, and completing a partial send; receiving descriptors passed with a message,
  control data that is not a descriptor, truncated control data, too many descriptors, and closing
  received descriptors. Descriptors cannot be produced from the fuzzer's bytes (a limit stated in
  `PREDICTION.md`), and built inputs were capped at 150,000 bytes (Amendment 4).
- *Decision (`manifest.py`, 3):* no manifest bound (the run binds one throughout); a
  `config_entries` grant (the manifest has none); a capability other than entities, services and
  network reaching the final comparison.
- *Mediator (`mediator.py`, 7):* writing decisions and protocol errors to an audit log (the harness
  keeps the record in memory, with no log file attached); the flood cut-off, twice (disabled, above);
  watching a source and closing a descriptor returned by an act (the stand-in platform returns
  neither).
- *Target extraction (`audit.py`, 3)* and *acting (`platform.py`, 8):* see `results/coverage.txt`.

## What it means

Eight hours and 186 million coverage-guided inputs produced no crash, no hang, no permission beyond
the manifest other than the judged `binary_sensor.*` case, and no permission without a record. The
decision code was well covered. The framing code was covered at 66.7%, below the expectation; the
branches not reached are mostly the descriptor-passing path, which this method cannot exercise. That
path is tested by the hand-written self-test `framework/confine/selftest_fdpass.py`, not by
fuzzing, and the paper should say so.

## Limits

As stated in `PREDICTION.md`: the standard library's JSON parser is not visible to the fuzzer;
descriptors are not fuzzed; acts run against the stand-in platform, not Home Assistant; one manifest.
One run, one machine, one seed (3454643617).

## Run 2: repeated on the final code (P7), 10–11 December 2026

P7 of `experiments/entity_name_check/PREDICTION.md`: the same harness, 60 starting inputs, budget and
seed, from an empty corpus, on `915b4c2`, after the entity-name fix and the request bounds. As on
9 December, no dictionary was loaded. Output in `results/p7_20261210/`.

101,015,222 inputs in 28,801 s (3,507 per second on average). `findings/` is empty and no check
flagged anything: P1, P2, P4 and P5 **held**, and K3 flagged nothing, so **P7 held**. The
`binary_sensor` case of run 1, 14,660 flags, did not recur. Run 2 made about half as many inputs as
run 1 in the same time (see "Why run 2 made fewer inputs" below). The fuzzer's corpus ended at 139 inputs
(43 KB), with 241 files written; memory rose from 54 MB to 139 MB.

Branch coverage, reported and not judged (301 inputs replayed, none failing a check): as in run 1,
except `Manifest.decide`, which gained branches and is at 17/20 (85.0%). Its branches not reached are
the two of run 1 (no manifest bound; a `config_entries` grant) and the denial of a name over 255
characters, which `framework/confine/selftest_subscribe_bounds.py` tests. The framing stays at 66.7%.

### Why run 2 made fewer inputs

Most likely because the fuzzer drifted further into long inputs, not because the code changed. Checked
on 11 December 2026 on the same laptop, awake: the code of each run was fuzzed for 20 minutes from the
starting inputs with the same seed, and one input in 500 was timed. Both slowed within about two minutes.

| 20 minutes | Run 2's code | Run 1's code |
|---|---|---|
| Inputs per second, first 2 minutes | 8,094 | 7,356 |
| Inputs per second, last 2 minutes | 3,379 | 3,009 |
| Inputs over 1,000 bytes, last 2 minutes | 60% | 60% |
| Time spent on them | 84% | 89% |

From the same saved inputs, in 100-second runs, run 2's code was 6–13% slower, too little to explain
the halving. The same seed does not give the same path, so the number of inputs is not a measure of how
thorough a run was. Two limits: neither 8-hour run logged its input sizes, so that run 1 drifted less is
inferred; and run 2's later fall to about 2,900 a second was not reproduced.

## Files

`PREDICTION.md`, `fuzz_harness.py`, `fuzz.dict` (written for the run, not loaded by it), `starting_inputs/`, `plant_check.py` (the
check-can-fail step), `coverage_report.py`; `run_started.txt` (start and end times), `fuzz_run.log`
(the fuzzer's output), `findings.jsonl` (each kind once, with its input), `findings.counts.json`,
`corpus/` (the final corpus), `findings/` (empty), `results/coverage.txt`.
