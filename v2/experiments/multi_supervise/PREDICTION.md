# Prediction: one supervisor keeps several confined integrations running on one mediator (2026-12-10)

Written before the test or the change exists.

## Why

The architecture has one mediator for every confined integration (amendment 1 of
`experiments/subscription_growth/PREDICTION.md`, Younes, 9 December). The experiments that run
several integrations (`compat.py`, `endtoend.py`, `scale.py`) already share one `Mediator()`, but
they start, measure and exit. The one long-running supervisor, `supervise.py`, keeps **one**
integration: given `--component` twice, `argparse` keeps the last and the first is silently not
run. So nothing yet shows the deployed form of the architecture: one supervisor, one mediator, one
connection to Home Assistant and one durable log, serving several integrations, each cut off,
reinstated, allowed and restarted on its own. The subscription-growth S4 run needs that form too.

## The change (to be made after the failing test)

`supervise.py` is split in two, with no new rule:

- **`Integration`**, one per component: its copy, its manifest, its kept folder, its sandbox and
  cgroup, and the code that starts, stops and reaps it and answers its Repairs screens. That code
  is moved as it is.
- **`Supervisor`**: the one mediator, the one `RealPlatform`, the one audit log, the policy built
  from every integration's manifest, and the loop. A cut-off or reinstatement names an
  integration, and only that one is stopped or asked to start. When Home Assistant goes away,
  every integration is stopped; when it is back, each that was running is started again.

Command line: `--component` may be repeated; `--permissions` and `--keep-dir` are either left out
or given once per component, in the same order. Refused at start: the same integration named
twice, and, with no `--approvals`, components from different configuration roots (there is one
approvals file per supervisor). One `--component` behaves exactly as today.

## The test (`framework/confine/selftest_supervise_multi.py`)

On the Pi against (A), as `selftest_supervise` runs: one supervisor process with `demo_flood` and
`demo_stubborn` (each a switch that floods refused requests when turned on; `demo_stubborn` also
blocks its own event loop, so only a kill stops it).

1. Both start under the one supervisor: two sandboxes, each in its own cgroup named for that
   supervisor's pid; both switches published; **one** audit file holds both integrations' decisions.
2. `demo_stubborn` is cut off: its sandbox and cgroup go. `demo_flood` keeps the same pid, and a
   switch press to it after the cut-off is decided and published through the same mediator.
3. `demo_stubborn`'s Repairs issue is submitted: it starts again (run 2); `demo_flood`'s pid is
   unchanged.
4. (A) restarts: the supervisor stops both and starts both again, as the same process.
5. `demo_flood`'s sandbox is killed: reported as exited by itself and not restarted;
   `demo_stubborn` keeps running.
6. SIGTERM: the supervisor stops, and no cgroup of either is left.
7. A new supervisor with `demo_flood` approved and `demo_stubborn` not: `demo_flood` starts;
   `demo_stubborn` does not, and (A) shows its `not_started` issue. Allow on that screen starts
   it; `demo_flood`'s pid is unchanged.
8. The same component named twice: the supervisor refuses to start and no sandbox runs.
9. Every audit file: no sequence, link or hash break.

## Predictions

| # | Prediction | Refuted if |
|---|---|---|
| R1 | On today's code (`d734b73`) the test stops at step 1: `demo_flood`, the first `--component`, never starts | it gets past step 1 |
| R2 | After the change, on the Pi: every check passes, in two runs | any check fails |
| R3 | After the change, on the Pi: the suites pass 38/38 twice (37 + this one); the attack suite matches 9 December (BLOCKED 28, DENY 8, EMPTY 11, PERMIT 1, no LEAKED) | any suite fails, or the attack counts change |
| R4 | The eleven `supervise.py` mutants (M31–M35, M41, M42, M45, M46, M48, M49) are still killed. M31–M33 have their text moved to the new code, the same fault in the same place; the rest apply unchanged. Two new mutants are killed by the new test: **M89** a cut-off stops every integration, **M90** after (A) returns only the first integration is started again | any of them survives |

## Not tested

Two integrations, not many; their memory and latency are measured elsewhere (17 sandboxes,
`experiments/capacity17/`). The subscription-growth runs are not part of this; S4 is rerun under
this supervisor afterwards, with its own amendment.

## Amendment 1 (10 December 2026, after development runs, before the R2 runs)

**What happened before this.** The first runs of the changed code on the Pi failed at step 1:
the integration started first never published. Both shared the supervisor's temporary root, and
each launch wrote its sandbox spec to `root/spec.json`; the second launch overwrote it before the
first sandbox read it, so that sandbox set up the other's domain. Fixed in `61ac98f` (one spec file
per integration). A defect of the change, found by the test; recorded here, not a prediction.

**Step 2's last check is changed.** It asked that a press to `demo_flood` after the other's
cut-off be "decided and published". The press was decided (an allowed `entity.command` for
`demo_flood` in the log) and nothing was published, because the switch was turned off while off:
the sandbox publishes on Home Assistant's `state_changed`, which an unchanged state does not fire.
Turning it on instead would make it flood and be cut off too. The check is now: the press is
decided and recorded for `demo_flood` by the same mediator, and its sandbox is still running.
R1–R4 are otherwise unchanged.
