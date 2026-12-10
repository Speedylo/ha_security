#!/bin/bash
# Record bounds W3-W4 on the Pi, 2026-12-10 (experiments/record_bounds/PREDICTION.md).
# The clone is committed code with the record bound. Steps as the mediator/supervisor fix's run.sh.
B=~/r2exp/recbounds-20261210; T=$B/clone/v2; R=$B/out
begin() {
  OUT=$R/$1; [ -e "$OUT" ] && mv "$OUT" "$OUT.attempt_$(date +%Y%m%dT%H%M%S)"
  mkdir -p "$OUT"; S="$OUT/summary.txt"; : > "$S"
  echo "start $(date -Is) uptime $(uptime -p) commit $(git -C "$T" rev-parse HEAD) dirty=$(git -C "$T" status --porcelain | wc -l) host $(hostname) kernel $(uname -r) arch $(uname -m)" >> "$S"
  (cd "$T/framework/confine" && sha256sum audit.py mediator.py selftest_record_bounds.py) >> "$S"
}
step() { local name=$1; shift; local t=$(date +%s); timeout ${TO:-2400} "$@" > "$OUT/$name.log" 2>&1; echo "$name exit=$? seconds=$(( $(date +%s) - t )) $(date -Is)" >> "$S"; }
fin() { echo "dirty after=$(git -C "$T" status --porcelain | wc -l)" >> "$S"; echo "end $(date -Is)" >> "$S"; echo ALLDONE >> "$S"; }

# W3: (A) fresh, preflight, every suite twice, attack counts
begin w3
cd "$T/framework" || exit 2
step house_a_down python3 -m confine.house_a down
step house_a_up python3 -m confine.house_a up --fresh
step preflight systemd-run --user --scope -q python3 -m confine.preflight
cd "$T"
TO=5400 step suites_1 bash experiments/selftests/suites_all.sh "$OUT/suites_1"
TO=5400 step suites_2 bash experiments/selftests/suites_all.sh "$OUT/suites_2"
for n in 1 2; do echo "suites_$n failed=$(grep -c 'exit=[^0]' "$OUT/suites_$n/summary.txt") of $(grep -c 'exit=' "$OUT/suites_$n/summary.txt")" >> "$S"; done
for n in 1 2; do echo "attacks_$n $(grep -h -E '^ *BLOCKED [0-9]' "$OUT/suites_$n/selftest_adversary.log" | tail -1)" >> "$S"; done
fin

# W4: subscription growth, run 4 (its own results/run4/ in the clone; its own summary)
begin w4
cd "$T/experiments/subscription_growth" || exit 2
TO=9000 step growth_run4 env RUN=run4 bash run.sh
fin
echo RUNDONE >> $R/run.done
