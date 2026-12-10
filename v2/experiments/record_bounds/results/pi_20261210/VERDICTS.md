# W3 and W4 on the Pi, 10 December 2026

Clone at `f5ec76b` (records bounded). Driver `../../drivers/run.sh`.

| # | Measured | Verdict |
|---|---|---|
| W3 | Suites 40/40 twice; attack suite BLOCKED 28, DENY 8, EMPTY 11, PERMIT 1 in both (`w3/summary.txt`) | **held** |
| W4 S4 | `demo_subscribe` cut off by the flood rule 3 s after it started (14:19:14 → 14:19:17); `demo_flood` kept its first sandbox until the 5 minutes ended (no restart); the whole S4 log 130,757 bytes (`subscription_growth/results/run4/s4_audit/`) | **held** |
| W4 G1, G2 | G1: first subscribe refused (no such entity), 5 refusals, no mediator error, chain intact. G2: the 900,000-character name refused; the neighbour answered 130 of 130 | **held** |
| W4 S5 | Home Assistant up throughout; `get_states` never failed | **held** |

Run 3 (before the fix, `bab187f`): the same S4 was never cut off and wrote 1.1 GB until the disk was full.

## Rating of the finding (Younes, 10 December 2026)

**Major**, the more serious of the two found on 10 December. Any confined integration, with no grant,
could fill the disk with refused requests sent under the flood rate, which stopped the supervisor and
every confined integration with it; the disk stays full and the supervisor does not come back on its
own, and Home Assistant writes its database and logs to the same card. It realises T19 past the control
meant for it. Not Critical: availability only, nothing crosses the isolation boundary. Found by
`experiments/subscription_bounds/` V4 S4; fixed here.
