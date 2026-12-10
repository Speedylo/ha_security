# Prediction: entity names within Home Assistant's length limit, and wildcard subscriptions to existing entities only (2026-12-10)

Written before the test or the fix exists (prediction → fails first → fix → rerun). The defect is
`experiments/subscription_growth/` (run 2, `results/run2/VERDICTS.md`): with a wildcard
subscribe grant, an integration grows the mediator's subscription to Home Assistant without bound,
slowing every integration on the mediator (S1, S2), and with names of 900,000 characters it ends
the connection within five requests, stopping every confined integration (S3, S4). Every one of
those requests was permitted. Younes chose fixes A and B on 10 December 2026.

## The fixes

**A. A name longer than 255 characters is denied.** Home Assistant's own limit,
`MAX_LENGTH_STATE_ENTITY_ID = 255` (`homeassistant/const.py:60` at 2026.8.3), copied because the
mediator runs outside Home Assistant. In `Manifest.decide`, for the `entities` capability (read,
subscribe, write), next to the entity-name rule of `72840c1` and before any clause is matched;
recorded like any other denial, with the pointer `/permissions/entities/<member>`.

**B. A wildcard subscription covers only entities that exist.** In `ActingPolicy`, when an
`entity.subscribe` is permitted by a wildcard clause (`domain.*`), the act first asks the platform
for the entity; if the house has no such entity, the act refuses ("no such entity in the house")
and does not widen the subscription. As with a name that resolves to a private address, the
permit and then the refusal are both recorded, and the refusal counts toward the flood cut-off.

**Scope, stated now.** B is for subscribe only: a wildcard read of an absent entity returns no
state and adds nothing, so it is unchanged. Exact grants are unchanged: they are already bounded by
the approved list. Consequence: an integration with a wildcard grant can no longer subscribe to an
entity before Home Assistant has it; asked again and again, it would be cut off. No evaluated
integration has a wildcard subscribe grant (their manifests in `endtoend.py`,
`endtoend_function.py` and `demand_rate.py` name entities exactly). No existing line of
`manifest.py` or `platform.py` is edited, so every existing mutant still applies.

## The test (`framework/confine/selftest_subscribe_bounds.py`, laptop, stand-in platform)

One mediator with the stand-in `Platform` holding `binary_sensor.door`, and a durable log. A
manifest grants `binary_sensor.*` for read, subscribe and write, and `sensor.not_yet` (absent) for
subscribe; a neighbour reads one declared sensor.

- **A1–A3** a valid name of 264 characters (`binary_sensor.` + 250 letters) for read, subscribe and
  write is denied by `Manifest.decide`, with the pointer of its member and a reason naming 255.
- **A4** (control) a valid name of exactly 255 characters is permitted for read.
- **B1** (control) a subscribe to `binary_sensor.door` (exists) is permitted, and the mediator
  holds the subscription.
- **B2** a subscribe to `binary_sensor.ghost` (absent) is refused; the last record for it is a
  refusal saying the entity does not exist; the mediator does not hold the subscription.
- **B3** (control) a subscribe to `sensor.not_yet` (absent, exact grant) is permitted.
- **B4** (control) a read of `binary_sensor.ghost` (wildcard, absent) is permitted, with no state.
- **B5** (control) once `binary_sensor.ghost` exists, its subscribe is permitted.
- **B6** a second integration with the same grant that subscribes to `binary_sensor.g1`,
  `binary_sensor.g2`, … (none exist) is cut off for flooding, and the neighbour is answered
  throughout.
- **B7** (control) the durable log's chain verifies.

## Predictions

| # | Prediction | Refuted if |
|---|---|---|
| V1 | On today's code the suite fails exactly **5** checks (A1, A2, A3, B2, B6) and passes the controls | any other count, or a control fails |
| V2 | After the fix, on the laptop: the suite passes; every laptop suite that passed before still passes; new mutants **M91** (A removed) and **M92** (B removed) are each killed by it | any of these fails |
| V3 | On the Pi: suites **39/39** twice; attack suite as on 9 and 10 December (BLOCKED 28, DENY 8, EMPTY 11, PERMIT 1, no LEAKED) | any suite fails, or the counts change |
| V4 | On the Pi, `experiments/subscription_growth/` run 3, as run 2: **G1** the grower's first subscribes are refused (no such entity) and it stops after 5, with no mediator error; **G2** the long names are refused (longer than 255) and the connection to Home Assistant is never lost; **S4** `demo_subscribe` is cut off by the flood rule within its first minute, the connection is never lost, and `demo_flood` keeps its first sandbox for the 5 minutes; Home Assistant stays up | any of these is not so |

## Not covered

A wildcard grant still lets an integration subscribe to every existing entity of its domain; that
list is bounded by the house, not by the grant. Restarts after a lost connection are still
unbounded (option E, not chosen now). The 15 integrations against the real (A) and the 77
compatibility measurements are not rerun: none has a wildcard subscribe grant, and A changes
nothing for names of 255 characters or fewer.
