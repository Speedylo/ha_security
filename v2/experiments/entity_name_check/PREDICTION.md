# Prediction: entity grants match only valid entity names (2026-12-09)

Written before the test or the fix exists (prediction → fails first → fix → rerun). Made after
submission, the defence and the evaluation; it is a dated change to the evaluated code, and Amendment 5
of `experiments/fuzz_coverage/PREDICTION.md` (no change to the framework) is reversed by Younes on
9 December 2026.

## The defect

The 8-hour fuzzing run (`experiments/fuzz_coverage/`, commit `13e3040`) flagged 14,660 reads permitted
under the clause `binary_sensor.*` for names that are not entity names: `binary_sensor` (no dot),
`binary_sensor.x.y`, and names with control characters. `Manifest._matches` splits the clause and the
requested name at the first dot, compares the domains exactly, and for a `*` clause accepts any
remainder, including none.

Today this reaches nothing. A permitted read compares names exactly against every state the platform
holds (`real_platform.read`), and a permitted subscribe is matched by exact name both in the mediator
(`Mediator._subscriptions`) and in Home Assistant's `subscribe_entities`. No entity can have such a
name. But the protection then rests on how each later step looks names up, not on the decision, and
the decision record says "permitted" for a name that cannot exist.

## Fix

In `Manifest.decide`, for the `entities` capability (`entity.read`, `entity.subscribe`,
`entity.write`), before any clause is matched: a requested name that is not a valid entity name is
denied, recorded like any other denial, with a reason naming the rule and the clause pointer
`/permissions/entities/<member>`.

**The rule** is Home Assistant's own, `VALID_ENTITY_ID` in `homeassistant/core.py` at 2026.8.3:
domain and object id each of lowercase letters, digits and underscores, not starting or ending with an
underscore, no double underscore, joined by exactly one dot. It is copied, not imported, because the
mediator runs outside Home Assistant. It is applied with `fullmatch`; Home Assistant uses `match` with
`$`, which also accepts a trailing newline, so the copy is stricter by that one case. No existing line
of `manifest.py` is edited, so every existing mutant still applies.

**Consequence, stated now.** A malformed name was permitted and returned nothing; it is now a
refusal, and refusals count toward the flood cut-off. An integration that asks for such names
repeatedly would now be cut off. No evaluated integration is expected to (P4, P6).

## Predictions

**P1 (fails first, laptop, current code).** A new block in `selftest_policy.py`, with a manifest
granting `binary_sensor.*` for read, subscribe and write. Nine names must be denied: `binary_sensor`,
`binary_sensor.`, `binary_sensor.x.y`, `binary_sensor.a\x00b`, `binary_sensor.Door`,
`binary_sensor.door\n`, `binary_sensor._door`, `binary_sensor.door_`, `binary_sensor.a__b`. Three
controls keep their outcome: `binary_sensor.door` and `binary_sensor.door_2` permitted,
`lock.front_door` denied. On the current code the suite FAILS with exactly 9 failures (the nine
malformed names are permitted), and the controls pass.

**P2 (laptop, fixed).** `selftest_policy` PASS, including every existing check; each denial names
`/permissions/entities/read` (or subscribe, write). `verify/mutants/mutants.py` regenerates every
existing mutant (each replacement still matches exactly once). A new mutant that removes the check is
killed by `selftest_policy`.

**P3 (laptop, recorded logs, before the fix is applied anywhere).** Every entity name in the decision
records kept from the evaluation and the last rerun is valid under the rule: `final2_20261101`
`chunkF_step07_e2e`, `chunkF_step08_retest`, `chunkG_step08b_real`, `chunkH_step10_timing` (passes
1–5), and `capdrop_20261123/real`. Expected: 0 invalid names. The 77 compatibility measurements keep no
names, so P5 covers them.

**P4 (Pi, the capdrop procedure of 23 November, fixed clone).** Preflight READY; suites 36/36 twice;
adversary LEAKED 0 (BLOCKED 28, EMPTY 11, as on 23 November).

**P5 (Pi).** The 77 confined compatibility measurements, compared per integration with
`final2_20261101/chunkE_step05_compat/` by the capdrop `compare.py`: DIFFERENCES 0 in both corpora.

**P6 (Pi).** The fifteen against the real Home Assistant (final2 chunk G): the same outcomes as on
23 November, except live-value checks, which have failed on price or departure changes before and are
rerun once if they fail.

**P7 (laptop, fixed).** The fuzzing run repeated with the same harness, starting inputs, dictionary,
budget (8 hours) and seed (`-seed=3454643617`). Its P1, P2, P4 and P5 hold as before, and **K3 flags
nothing**: the Amendment 5 exception is not needed. Coverage is reported as before, not judged.

## Falsifiers

- P1 gives other than 9 failures: the defect or the test is not as described; stop and re-check.
- P3 finds an invalid name: an evaluated integration asks for one, so the fix changes its behaviour.
  Stop; judge that case before going on.
- Any suite, adversary attempt, compatibility measurement or real-platform outcome changes (P4–P6),
  other than a live value: the fix denies something an integration needs. Revert, and keep the
  evaluated code with the limit disclosed.
- K3 flags anything in P7: another form slips past the rule; judged on its own.

## Not measured

Mediation latency is not rerun. The fix adds one regular-expression match per entity request, which is
expected to be microseconds against the 3.7 ms of a mediated request; the paper will say it was not
measured.

## Paper (if every prediction holds; whether to mention it is Younes's decision)

Proposed: one sentence in §9.3, after the fuzzing result: the run found that a wildcard entity grant accepted
names that are not valid entity names (such reads returned nothing); the matcher was then restricted to
valid names, and the repeated run found no such permission. Part 4.2 of the response file is rewritten
to match.
