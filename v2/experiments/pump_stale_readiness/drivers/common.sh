# Pump fix, Pi run of Q3-Q5, 2026-12-09 (experiments/pump_stale_readiness/PREDICTION.md).
# The capdrop drivers of 23 Nov (experiments/verify/results/capdrop_20261123/drivers/), unchanged in
# their steps. The clone is committed code (fix 42628d0 or later); verify/ (not in git) is copied in
# from the capdrop clone; the final2 baselines are capdrop's copies.
B=~/r2exp/pumpfix-20261209; T=$B/clone/v2; R=$B/out; P=~/r2exp/ha314/bin/python
C=~/r2exp/corpus; U=~/r2exp/corpus_uniform; PD=~/r2exp/platform-deps; F2=~/r2exp/capdrop-20261123/final2
run="systemd-run --user --scope -q python3 -u -m"
begin() {
  OUT=$R/$1; [ -e "$OUT" ] && mv "$OUT" "$OUT.attempt_$(date +%Y%m%dT%H%M%S)"
  mkdir -p "$OUT"; S="$OUT/summary.txt"; : > "$S"
  echo "start $(date -Is) uptime $(uptime -p) commit $(git -C "$T" rev-parse HEAD) dirty=$(git -C "$T" status --porcelain | wc -l) host $(hostname) kernel $(uname -r) arch $(uname -m)" >> "$S"
  (cd "$T/framework/confine" && sha256sum real_platform.py selftest_pump.py) >> "$S"
}
keep() { cp ~/r2exp/houseA/home-assistant.log "$OUT/a_after_$1.log" 2>/dev/null; }
step() { local name=$1; shift; local t=$(date +%s); timeout ${TO:-2400} "$@" > "$OUT/$name.log" 2>&1; echo "$name exit=$? seconds=$(( $(date +%s) - t )) $(date -Is)" >> "$S"; keep "$name"; }
fin() { echo "dirty after=$(git -C "$T" status --porcelain | wc -l)" >> "$S"; echo "end $(date -Is)" >> "$S"; echo ALLDONE >> "$S"; }
