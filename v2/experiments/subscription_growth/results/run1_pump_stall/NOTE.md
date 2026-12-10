# First run, 9 December 2026: stopped by the pump defect, not a test of S1-S4

Run on the Pi at 20:28 on `d5530cd` with uncommitted changes (`dirty=1` in `summary.txt`), before
the pump fix. G1 stalled at its first checkpoint (n = 100: the neighbour got 2 of 50 reads answered,
each after about 5 s) and G2's second subscribe timed out after 60 s with `PlatformLost`. The
diagnosis (`diagnose/`, `c2a424f`) traced both to `platform.pump()` waiting 30 s on an
already-read socket, fixed in `42628d0` and verified on the Pi in `9f9e51a`
(`experiments/pump_stale_readiness/`). Kept as the record that exposed the defect. Its numbers do
not judge S1-S4; the rerun on the fixed code does.
