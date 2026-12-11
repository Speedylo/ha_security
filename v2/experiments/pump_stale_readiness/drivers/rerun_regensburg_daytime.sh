#!/bin/bash
# Amendment 2 of PREDICTION.md: regensburg_transport once more, in the daytime, on the final code.
# common.sh's steps, with its own clone (the 9 December one was deleted to free space).
B=~/r2exp/regensburg-20261211; T=$B/clone/v2; R=$B/out; P=~/r2exp/ha314/bin/python
U=~/r2exp/corpus_uniform
OUT=$R/real_rerun_regensburg_daytime; mkdir -p "$R" && mkdir "$OUT" || exit 2
S="$OUT/summary.txt"
step() { local name=$1; shift; local t=$(date +%s); timeout 2400 "$@" > "$OUT/$name.log" 2>&1; echo "$name exit=$? seconds=$(( $(date +%s) - t )) $(date -Is)" >> "$S"; cp ~/r2exp/houseA/home-assistant.log "$OUT/a_after_$name.log" 2>/dev/null; }
echo "start $(date -Is) uptime $(uptime -p) commit $(git -C "$T" rev-parse HEAD) dirty=$(git -C "$T" status --porcelain | wc -l) host $(hostname) kernel $(uname -r) arch $(uname -m)" > "$S"
(cd "$T/framework/confine" && sha256sum real_platform.py) >> "$S"
cd "$T/framework" || exit 2
step house_a_down python3 -m confine.house_a down
step house_a_up python3 -m confine.house_a up --fresh
step egress_regensburg_transport systemd-run --user --scope -q python3 -u -m confine.endtoend_egress --subject regensburg_transport --corpus $U --python $P --platform real --json "$OUT/egress_regensburg_transport.json"
echo "dirty after=$(git -C "$T" status --porcelain | wc -l)" >> "$S"; echo "end $(date -Is)" >> "$S"; echo ALLDONE >> "$S"
