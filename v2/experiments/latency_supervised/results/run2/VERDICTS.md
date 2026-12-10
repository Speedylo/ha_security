# Latency run 2, 10 December 2026 (declared in PREDICTION.md, "Run 2")

Same clone (`4f56550`) and command as run 1; root filesystem at 97% (930 MB free) instead of 99%.

| # | Measured | Verdict |
|---|---|---|
| L1 | Decisions a second: **168–261 at 1 client, 174–203 at 6, 160–177 at 17**; 12 of 18 rows below 200 | **refuted** (low), as in run 1 |
| L2 | Sliced and whole within **0.4–9.9%** at every level in every round | **held** (refuted in run 1, where the card stalled for 2.3 s once) |
| L3 | Median at 17 over median at 1: 20.6×, 21.6×, 21.9× (75.9–80.6 ms); all medians below 100 ms (one control row at 17: 107.9 ms, which L3 does not judge) | **held** |
| L4 | Decision records = requests answered in every row; chain verifies; `reconcile` finds nothing | **held** |

## Against run 1

At 17 clients, the level that matters for the installation, run 2 carried 160–177 decisions a
second against run 1's 164–173: **about the same**. By the reading declared before the run, the card's
sync stalls set the capacity, and **about 170 decisions a second** stands (run 1 and run 2 together
at 17: 160–177). Freeing 2% of the card made no measurable difference; a run on a mostly empty card
was not made. Over the measured demand of 3.1 a second that is about 55×.

The median decision is 3.66–3.73 ms (§7.20.1: 3.67 ms); the p99 at one client is 11–74 ms, and
those slow syncs set the mean.
