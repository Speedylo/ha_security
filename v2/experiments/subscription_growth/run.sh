#!/bin/bash
# Subscription growth on the Pi (PREDICTION.md with amendments 1 and 2). Run from this directory, with no
# other experiment using (A). Results in results/run2/; the supervisor's audit in results/run2/s4_audit/.
set -u
here=$(cd "$(dirname "$0")" && pwd); fw="$here/../../framework"; out="$here/results/${RUN:-run2}"; mkdir "$out" || exit 2   # a fresh directory; earlier runs are kept beside it
P=~/r2exp/ha314/bin/python; S="$out/summary.txt"; : > "$S"
echo "start $(date -Is) commit $(git -C "$here" rev-parse HEAD) dirty=$(git -C "$here" status --porcelain | wc -l) host $(hostname)" >> "$S"
ha() { (cd "$fw" && python3 -m confine.house_a "$@"); }

# G1 and G2, one mediator serving the grower and the neighbour
ha down > "$out/house_a_down_1.log" 2>&1; ha up --fresh > "$out/house_a_up_1.log" 2>&1
timeout 7200 systemd-run --user --scope -q python3 -u "$here/growth.py" --g1 --g2 --json "$out/growth.json" > "$out/growth.log" 2>&1
echo "growth exit=$? $(date -Is)" >> "$S"
cp ~/r2exp/houseA/home-assistant.log "$out/a_after_growth.log" 2>/dev/null

# S4 (amendment 2): one supervisor, one mediator: demo_subscribe (the grower) and demo_flood (the
# neighbour, idle), both from one configuration root, for 5 minutes
ha down > "$out/house_a_down_2.log" 2>&1; ha up --fresh > "$out/house_a_up_2.log" 2>&1
work=$(mktemp -d ~/r2exp/subgrowth-s4-XXXX); mkdir -p "$work/custom_components"
cp -r "$here/demo_subscribe" "$work/custom_components/demo_subscribe"
cp -r "$here/../flood/demo_flood" "$work/custom_components/demo_flood"
grower='{"schema_version": 1, "entities": {"subscribe": ["binary_sensor.*"]}}'; nothing='{"schema_version": 1}'
echo "$grower" > "$work/custom_components/demo_subscribe.permissions.json"
echo "$nothing" > "$work/custom_components/demo_flood.permissions.json"
for d in demo_subscribe demo_flood; do
  (cd "$fw" && python3 -c "import sys; from pathlib import Path; from confine.describe import approve_as_experimenter; approve_as_experimenter(Path(sys.argv[1]))" "$work/custom_components/$d") >> "$S" 2>&1
done
echo "s4 work $work" >> "$S"
python3 -u "$here/growth.py" --poll-rest 420 --json "$out/s4_rest.json" > "$out/s4_rest.log" 2>&1 &
poller=$!; echo "s4 poller pid $poller" >> "$S"
sleep 60
(cd "$fw" && timeout -s TERM 300 systemd-run --user --scope -q python3 -u -m confine.supervise \
    --component "$work/custom_components/demo_subscribe" --permissions "$grower" \
    --component "$work/custom_components/demo_flood" --permissions "$nothing" \
    --python "$P" --audit-dir "$out/s4_audit") > "$out/s4_supervise.log" 2>&1
echo "supervise exit=$? $(date -Is)" >> "$S"
wait $poller; echo "poller exit=$? $(date -Is)" >> "$S"
cp ~/r2exp/houseA/home-assistant.log "$out/a_after_s4.log" 2>/dev/null
echo "house_a $(ha status 2>&1 | tail -1)" >> "$S"
echo "end $(date -Is)" >> "$S"; echo ALLDONE >> "$S"
