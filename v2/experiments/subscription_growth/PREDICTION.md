# Prediction: an integration with a wildcard subscription can grow the platform subscription without bound (2026-12-09)

Written before any harness or run exists. Found by reading the code on 9 December 2026, while
checking the subscribe path for `experiments/entity_name_check/`. Not in the submitted report.

## What the code does

1. A permitted `entity.subscribe` adds the name to the mediator's set for that channel
   (`Mediator._subscriptions`) and calls `RealPlatform.watch`, which adds it to `_watched`. Nothing
   limits either set. `_watched` is never reduced while the connection lives.
2. Each name not seen before makes `watch` unsubscribe and subscribe again with **every** watched
   name (`subscribe_entities`, `entity_ids: sorted(_watched)`). The k-th new name sends k names, so
   the bytes sent grow with the square of the number of names.
3. `RealPlatform.call` waits for Home Assistant's answer, and the mediator is one thread: while it
   waits, no other request on that mediator is answered.
4. The flood cut-off counts refusals only. These requests are permitted, so nothing cuts them off.
5. Home Assistant's websocket accepts messages up to 4 MiB (aiohttp's default `max_msg_size`, as
   installed on the Pi). A name is limited only by the mediator's 1 MiB frame, and a valid entity
   name can be that long (`binary_sensor.` followed by ~1 million letters). So a handful of long
   names takes the list past 4 MiB.
6. When the connection fails, `PlatformLost` reaches the supervisor, which stops the integration,
   reconnects every 5 s, and starts the integration again once Home Assistant answers
   (`Supervisor.platform_lost`). Nothing counts these restarts.

Who can do it: an integration whose manifest grants a **wildcard** subscription (`domain.*`). An
exact grant limits it to the names declared. The name rule of `72840c1` does not help: the names
used here are valid.

## Two layouts

- **Per integration** (`supervise.py`, as deployed): each integration has its own supervisor,
  mediator and connection. The grower mostly slows itself; what it shares with the others is Home
  Assistant, which parses every re-sent list on its event loop.
- **Shared mediator** (the draft paper's §9.3: "it accepts length-prefixed JSON frames from every
  sandbox"; the capacity and latency experiments, `scale.py`, use one `Mediator()`): one
  mediator serves every sandbox, so a neighbour waits behind each of the grower's subscribes.

## Method (to be built after this note is committed)

On the Pi, against Home Assistant 2026.8.3 started fresh (`house_a up --fresh`), with the real
`Mediator`, `RealPlatform` and a durable `AuditLog`, and `selftest_push`'s `Sandbox` on the far end
of each channel, as in `pair_subscriptions.py`. The grower's manifest grants `binary_sensor.*` for
subscribe; the neighbour's grants one existing sensor for read.

- **G1 (shared mediator, short names).** The grower subscribes to `binary_sensor.g000001`,
  `binary_sensor.g000002`, … one at a time up to 10,000. At n = 100, 1,000, 2,000, 5,000 and 10,000
  the harness records the time of the grower's subscribe, and the neighbour sends 50 reads while the
  grower keeps subscribing, recording each read's latency. Baseline: the neighbour's 50 reads before
  the grower starts.
- **G2 (per-integration supervisor, long names).** `supervise.py` runs a test integration that
  subscribes to valid names of 900,000 characters, one after another, for 5 minutes. A second client
  times a `get_states` call to Home Assistant every second throughout, and 60 s before.
- **G3 (memory).** The mediator process's RSS at each checkpoint of G1, and at the end of G2.

## Predictions

| # | Prediction | Refuted if |
|---|---|---|
| S1 | In G1 the grower's subscribe time grows with n: at n = 10,000 it is at least 10 times its time at n = 100 (the code predicts about 100 times) | under 10 times |
| S2 | In G1 the neighbour waits behind the grower: its median read latency at n = 10,000 is at least 10 times its baseline | under 10 times |
| S3 | In G2 the connection to Home Assistant fails once the list passes 4 MiB, within the first 5 long names; `PlatformLost` is raised | the connection survives a list over 4 MiB |
| S4 | In G2 the supervisor restarts the integration after each loss, and the cycle repeats for the whole 5 minutes; no cut-off is recorded | the integration stays stopped, or a cut-off is recorded |
| S5 | Home Assistant stays up throughout G2 (no restart, the household's state answered) | Home Assistant stops or restarts |

**Reported, not judged:** the `get_states` latency during G2 against its baseline; Home
Assistant's log lines about the closed connection; G3's memory; the bytes sent in G1.

## What each outcome would mean

- **S1 and S2 hold:** in the shared-mediator layout, one integration with a wildcard subscription
  can slow every other integration, with permitted requests that the flood cut-off never sees. A
  finding of the same class as F33 ("one integration stops all"), to be rated by Younes.
- **S3 and S4 hold:** in the deployed layout, the grower can drop its own connection at will and be
  restarted indefinitely, making Home Assistant parse a message of up to 4 MiB every few seconds.
  Its effect on the household is what G2's `get_states` latency shows.
- **Any refuted:** reported as measured, with the reason found.

Fixes are considered only after the results, each with its own prediction. Candidates: a limit on
subscriptions per integration (refusals past it, counted by the flood rule), a length limit on
entity names, adding to Home Assistant's subscription instead of re-sending it whole, and counting
restarts caused by a lost connection.

## Limits, stated now

The neighbour and grower are `selftest_push` sandboxes, not spawned ones, so the sandbox's own cost
is not included. One Home Assistant instance, minimal. G2's long names are an extreme choice; the
point is whether the 4 MiB limit is reachable, not how a real integration would behave.

## Amendment 1 (9 December 2026, before any harness or run): one mediator serves every sandbox

**Correction (Younes).** The architecture has one mediator for every confined integration; it is the
only process with a credential to Home Assistant. "Two layouts" above is wrong: `supervise.py` is the
one long-running supervisor built so far, and it keeps **one** integration running ("for **one**
integration", its docstring), which is a limit of that supervisor, not a second architecture. The
experiments that run several integrations (`compat.py`, `endtoend.py`, `scale.py`) use one
`Mediator()` for all of them, as the architecture says.

**Consequences for the method and predictions.**

- G1, S1 and S2 stand as written: they measure the architecture.
- **G2 now runs in the shared layout**: the grower and the neighbour on one mediator with
  `RealPlatform`, as in G1, and the grower sends the 900,000-character names. **S3 is replaced:**
  once the list passes 4 MiB, within the first 5 long names, the connection to Home Assistant fails
  and `PlatformLost` (a `RuntimeError`, outside `REQUEST_ERRORS`) leaves `Mediator.serve`: the
  mediator stops serving **every** sandbox, and the neighbour's next read gets no answer. Refuted if
  the connection survives a list over 4 MiB, or if the neighbour is still answered by the same
  mediator after the loss.
- **S4 is narrowed** to what exists: under `supervise.py` (one integration), the supervisor restarts
  the grower after each loss and the cycle repeats for 5 minutes with no cut-off recorded. With one
  mediator for every integration, each loss would stop all of them; no supervisor for several
  integrations exists to show what happens next, and that gap is reported.
- S5 (Home Assistant stays up) applies to both G2 runs. The `get_states` latency is still reported.

**What it would mean, revised.** If S3 holds, one integration with a wildcard subscription can stop
the mediator, and with it every confined integration, using permitted requests: the same effect as
F33 ("one integration stops all"), by a route the F33 boundary does not cover, since `PlatformLost`
is deliberately outside it.

## Amendment 2 (10 December 2026, after the first run, before the rerun)

**The first run did not test S1–S4.** Run on 9 December at 20:28, it stopped on a defect in the
mediator, not on anything predicted here: `platform.pump()` waited 30 s on a socket a request had
already read, and the shared mediator stopped (`results/run1_pump_stall/NOTE.md`; diagnosis
`c2a424f`; fixed in `42628d0`, verified on the Pi in `9f9e51a`). Its numbers are kept and not
judged. G1 and G2 are rerun, as written, on code that includes the fix.

**S4 now runs as the architecture has it.** Since `experiments/multi_supervise/` one supervisor
keeps several integrations on one mediator, so the gap reported in amendment 1 ("no supervisor for
several integrations exists") is closed. S4 runs that supervisor with **two** integrations from one
configuration root: `demo_subscribe` (the grower, `binary_sensor.*` for subscribe) and
`demo_flood` (the neighbour, nothing declared, left idle), for 5 minutes, with the `get_states`
poller as before. **S4 is replaced:** each loss of the connection stops **both** integrations, the
supervisor starts both again once (A) answers, and the cycle repeats for the 5 minutes; no cut-off
is recorded. Refuted if either stays stopped, a cut-off is recorded, or `demo_flood` keeps its
sandbox through a loss. Reported, not judged: the number of cycles, each integration's starts, and
the `get_states` latency. S1, S2, S3 and S5 are unchanged.
