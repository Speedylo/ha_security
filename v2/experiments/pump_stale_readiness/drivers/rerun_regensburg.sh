#!/bin/bash
# The one rerun PREDICTION.md allows for a live-value check: regensburg_transport's F2 compared a
# departure board fetched minutes apart (C2 at 20:28 vs 11 at 20:42) and failed on 9 Dec.
# Attempt 1 (20:14) ran from v2/ instead of v2/framework/, so every step failed with "No module named
# confine" before touching anything; kept as real_rerun_regensburg.attempt_*.
source ~/r2exp/pumpfix-20261209/drivers/common.sh
begin real_rerun_regensburg
cd "$T/framework" || exit 2
step house_a_down python3 -m confine.house_a down
step house_a_up python3 -m confine.house_a up --fresh
step egress_regensburg_transport $run confine.endtoend_egress --subject regensburg_transport --corpus $U --python $P --platform real --json "$OUT/egress_regensburg_transport.json"
fin
