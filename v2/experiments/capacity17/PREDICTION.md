# Prediction: 17 sandboxes running at once (written 8 December 2026, before the run)

**Why.** The paper's capacity figure, 17 sandboxes in 60% of the Raspberry Pi's memory, is computed
from the memory each sandbox used with six running. It was never measured with 17 running. The
supervisor's draft asks for it: "confirm the capacity estimate by running 17 sandboxes concurrently."
This note is committed before the run, so the prediction cannot be adjusted to fit the result.

## What is measured

The same script and settings as the six-sandbox measurement in the final rerun
(`experiments/unstrip/scale.py`, as in `verify/results/final2_20261101/drivers/chunk_H.sh`, step 11):

- each sandbox runs Home Assistant's runtime with **all ten platform components** (`--profile
  unstripped`), the worst case the capacity figure is based on;
- sandboxes are started one after another, held at rest, and measured from outside as proportional
  set size (PSS), the measure the paper uses;
- the household's Home Assistant (A) is running during the run, as it was in step 11;
- the budget is 60% of the memory the device reports (4,050 MB), which is **2,430 MB**.

**Design.** Three rounds. Each round runs a **control** of 6 sandboxes, then the **test** of 17
sandboxes, 20 s apart. The control repeats the earlier measurement on the same boot and code, so any
drift since 1 November shows up there and not as an effect of running 17.

**Code.** A fresh copy of `main` at the commit that adds this note. The framework has changed since the
1 November freeze only by the seccomp, capability and banner fixes (F72–F77), and none of them is
expected to change memory.

## Predictions

The six-sandbox run shows how each sandbox's share falls as sandboxes are added: the newest sandbox
measured 157.4, 145.8, 141.2, 138.6, 136.9 and 135.8 MB with 1 to 6 running
(`final2_20261101/chunkH_step11_depth/depth_ten_r1.log`). A sandbox's PSS is its own memory U plus
an equal share of the memory S that all the sandboxes share, so PSS(n) = U + S/n. A least-squares fit
gives U = 132.1 MB and S = 25.7 MB, with residuals under 1 MB. The fit predicts 136.4 MB at 6 (it
measured 135.8, so the model runs about 0.6 MB high) and **133.6 MB at 17**.

| # | Prediction | Pass condition | Refuted if |
|---|---|---|---|
| P1 | All 17 sandboxes start, report ready and stay running; none is killed for memory | 17 of 17 ready, in every round | any sandbox fails to report ready or is killed |
| P2 | Each sandbox's share is lower with 17 running than with 6: about **133.6 MB** | PSS per sandbox below 135.8 MB, predicted between 131.5 and 135.0 MB | PSS per sandbox at or above 135.8 MB |
| P3 | 17 sandboxes fit in the budget: the total is about 17 × 133.6 ≈ **2,270 MB** | sum of PSS at most 2,430 MB (equivalently, at most 142.9 MB per sandbox) | sum of PSS above 2,430 MB |
| C | The control reproduces the earlier measurement | PSS per sandbox with 6 running within 1.2% of 135.8 MB (134.2–137.4 MB) | outside that range: conditions changed, and P2 is judged against this run's own control |

**P3 is the claim the paper makes.** P2 tests the reasoning behind it, that the six-sandbox figure is
on the cautious side. P1 checks that the device actually copes with the load, not only that the
arithmetic adds up.

**Also recorded, not judged:** the fall in the device's available memory as each sandbox starts (the
script's "machine" column). Extrapolated from the six-sandbox run (about 133 MB per added sandbox), it
should reach about 2,270 MB at 17. This is a different measure from PSS, because it includes kernel and
page-cache effects, so it is reported beside the result and not used to judge it. Whether (A) is still
running after each round is also recorded.

## What each outcome would mean for the paper

- **All pass:** "17 sandboxes, each with all ten components, ran concurrently on the device and used
  [X] MB, within the 2,430 MB budget" replaces the statement that 17 is computed.
- **P3 passes but P2 fails:** 17 still fit, but the six-sandbox figure is not on the cautious side; the
  paper says so.
- **P1 or P3 fails:** the capacity figure is wrong as stated; the paper reports the largest number that
  ran, and the claim of "about four times the mean" is recomputed from it.

## How it will be run

On the Pi, from a fresh copy of this commit, after starting (A):

```
for round in 1 2 3; do
  for n in 6 17; do
    systemd-run --user --scope -q python3 scale.py --count $n --python ~/r2exp/ha314/bin/python \
      --profile unstripped --platform-deps ~/r2exp/t2/platform-deps-aug \
      --json results/count${n}_r${round}.json
    sleep 20
  done
done
```

Results go in `experiments/capacity17/results/`, with the logs and a README written after the run.
