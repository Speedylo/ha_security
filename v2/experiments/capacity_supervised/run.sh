#!/bin/bash
# Capacity under the one supervisor (PREDICTION.md), on the Pi. Run from a fresh clone's
# experiments/capacity_supervised/, with nothing else using (A). Three rounds of N = 6 then N = 17.
set -u
here=$(cd "$(dirname "$0")" && pwd); fw="$here/../../framework"; P=~/r2exp/ha314/bin/python
AUG=~/r2exp/t2/platform-deps-aug
out="$here/results/${RUN:-run1}"; mkdir -p "$here/results"; mkdir "$out" || exit 2
work=$(mktemp -d ~/r2exp/capsup-work-XXXX)
S="$out/summary.txt"
echo "start $(date -Is) uptime $(uptime -p) commit $(git -C "$here" rev-parse HEAD) dirty=$(git -C "$here" status --porcelain | wc -l) host $(hostname) work $work" >> "$S"
(cd "$fw" && python3 -m confine.house_a down && python3 -m confine.house_a up --fresh) > "$out/house_a_up.log" 2>&1; echo "house_a_up exit=$? $(date -Is)" >> "$S"
for round in ${ROUNDS:-1 2 3}; do
  for n in ${COUNTS:-6 17}; do
    t=$(date +%s)
    timeout 2400 systemd-run --user --scope -q python3 -u "$here/measure.py" --count $n --python $P \
      --platform-deps $AUG --work "$work/count${n}_r${round}" --json "$out/count${n}_r${round}.json" > "$out/count${n}_r${round}.log" 2>&1
    echo "count${n}_r${round} exit=$? seconds=$(( $(date +%s) - t )) $(date -Is)" >> "$S"
    cp "$work/count${n}_r${round}/supervisor.log" "$out/count${n}_r${round}_supervisor.log" 2>/dev/null
    (cd "$fw" && python3 -m confine.house_a status) > "$out/house_a_after_count${n}_r${round}.log" 2>&1
    echo "  house_a status exit=$?" >> "$S"
    sleep 20
  done
done
echo "end $(date -Is)" >> "$S"; echo ALLDONE >> "$S"
