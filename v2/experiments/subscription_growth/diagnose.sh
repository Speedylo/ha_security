#!/bin/bash
# Why G1 and G2 stopped on 9 Dec: three runs on the Pi, each on a fresh (A). Results in diagnose/.
set -u
here=$(cd "$(dirname "$0")" && pwd); fw="$here/../../framework"; out="$here/diagnose"; mkdir -p "$out"
S="$out/summary.txt"; : > "$S"
echo "start $(date -Is) commit $(git -C "$here" rev-parse HEAD) host $(hostname)" >> "$S"
ha() { (cd "$fw" && python3 -m confine.house_a "$@"); }
for v in grower neighbour both; do
  ha down > "$out/house_a_down_$v.log" 2>&1; ha up --fresh > "$out/house_a_up_$v.log" 2>&1
  timeout 1800 systemd-run --user --scope -q python3 -u "$here/growth.py" --diagnose $v --top 2000 \
      --reads 3000 --json "$out/$v.json" > "$out/$v.log" 2>&1
  echo "$v exit=$? $(date -Is)" >> "$S"
  cp ~/r2exp/houseA/home-assistant.log "$out/a_after_$v.log" 2>/dev/null
done
echo "end $(date -Is)" >> "$S"; echo ALLDONE >> "$S"
