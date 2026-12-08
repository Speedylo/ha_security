#!/bin/bash
# 17-sandbox capacity run, as committed in PREDICTION.md (7eb5d94).
cd ~/r2exp/cap17-20261208/v2 || exit 2
OUT=$PWD/experiments/capacity17/results; P=~/r2exp/ha314/bin/python; AUG=~/r2exp/t2/platform-deps-aug
S=$OUT/summary.txt
echo "start $(date -Is) uptime $(uptime -p) commit $(git rev-parse HEAD) kernel $(uname -r)" > $S
(cd framework && python3 -m confine.house_a up --fresh) > $OUT/house_a_up.log 2>&1; echo "house_a_up exit=$? $(date -Is)" >> $S
cd experiments/unstrip
for round in 1 2 3; do
  for n in 6 17; do
    t=$(date +%s)
    timeout 3600 systemd-run --user --scope -q python3 scale.py --count $n --python $P \
      --profile unstripped --platform-deps $AUG --json $OUT/count${n}_r${round}.json > $OUT/count${n}_r${round}.log 2>&1
    echo "count${n}_r${round} exit=$? seconds=$(( $(date +%s) - t )) $(date -Is)" >> $S
    (cd ../../framework && python3 -m confine.house_a status) > $OUT/house_a_after_count${n}_r${round}.log 2>&1
    echo "  house_a status exit=$?" >> $S
    sleep 20
  done
done
echo "end $(date -Is)" >> $S; echo ALLDONE >> $S
