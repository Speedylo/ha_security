# Mediator/supervisor fix on the Pi, 10 December 2026

Clone at `e3f986f` (supervise.py as of `61ac98f`, test as of `fc0d27e`), `verify/mutants` copied in
from the laptop. Driver: `../../drivers/run.sh`.

- **R2 held:** `selftest_supervise_multi` 37/37, twice (`r2_r3/multi_1.log`, `multi_2.log`).
- **R3 held:** suites 38/38, twice; attack suite BLOCKED 28, DENY 8, EMPTY 11, PERMIT 1 in both, as
  on 9 December (`r2_r3/summary.txt`).
- **R4 held:** all 13 mutants killed (`r4_mutants/summary.txt`). M89 by step 2 ("demo_flood was
  not touched"), M90 by step 4 ("demo_stubborn started again"); with either applied the
  single-integration suites still pass, so only the new test sees those faults. Each mutant ran
  against the three supervisor suites only, not all 38.
- `development/`: the runs before amendment 1: step 1 failing on the `spec.json` overwrite
  (`quick_*`), after the fix step 2's check failing (`quick2_*`), and the amended test (`dev3`).
