#!/bin/bash
# Multi-supervisor R2-R4 on the Pi, 2026-12-10 (experiments/multi_supervise/PREDICTION.md).
# The clone is committed code (fc0d27e or later); verify/ (not in git) is copied in from the
# laptop, with M31-M33 moved and M89-M90 added. Steps as the pump fix's run.sh (9 Dec).
B=~/r2exp/multisup-20261210; T=$B/clone/v2; R=$B/out; P=~/r2exp/ha314/bin/python
begin() {
  OUT=$R/$1; [ -e "$OUT" ] && mv "$OUT" "$OUT.attempt_$(date +%Y%m%dT%H%M%S)"
  mkdir -p "$OUT"; S="$OUT/summary.txt"; : > "$S"
  echo "start $(date -Is) uptime $(uptime -p) commit $(git -C "$T" rev-parse HEAD) dirty=$(git -C "$T" status --porcelain | wc -l) host $(hostname) kernel $(uname -r) arch $(uname -m)" >> "$S"
  (cd "$T/framework/confine" && sha256sum supervise.py selftest_supervise_multi.py) >> "$S"
}
step() { local name=$1; shift; local t=$(date +%s); timeout ${TO:-2400} "$@" > "$OUT/$name.log" 2>&1; echo "$name exit=$? seconds=$(( $(date +%s) - t )) $(date -Is)" >> "$S"; }
fin() { echo "dirty after=$(git -C "$T" status --porcelain | wc -l)" >> "$S"; echo "end $(date -Is)" >> "$S"; echo ALLDONE >> "$S"; }

# R2 and R3: (A) fresh, preflight, the new test twice, then every suite twice
begin r2_r3
cd "$T/framework" || exit 2
step house_a_down python3 -m confine.house_a down
step house_a_up python3 -m confine.house_a up --fresh
step preflight systemd-run --user --scope -q python3 -m confine.preflight
step multi_1 systemd-run --user --scope -q python3 -u -m confine.selftest_supervise_multi
step multi_2 systemd-run --user --scope -q python3 -u -m confine.selftest_supervise_multi
cd "$T"
TO=5400 step suites_1 bash experiments/selftests/suites_all.sh "$OUT/suites_1"
TO=5400 step suites_2 bash experiments/selftests/suites_all.sh "$OUT/suites_2"
for n in 1 2; do echo "suites_$n failed=$(grep -c 'exit=[^0]' "$OUT/suites_$n/summary.txt") of $(grep -c 'exit=' "$OUT/suites_$n/summary.txt")" >> "$S"; done
for n in 1 2; do echo "attacks_$n $(grep -h -E '^ *BLOCKED [0-9]' "$OUT/suites_$n/selftest_adversary.log" | tail -1)" >> "$S"; done
fin

# R4: each supervise.py mutant against the three supervisor suites, in a fresh copy
begin r4_mutants
W=$B/mutwork-$(date +%Y%m%dT%H%M%S); mkdir "$W" || exit 2   # a fresh directory, nothing deleted
for m in M31 M32 M33 M34 M35 M41 M42 M45 M46 M48 M49 M89 M90; do
  d=$W/$m; mkdir "$d"; cp -r "$T/framework" "$T/experiments" "$d/"
  if ! (cd "$d" && patch -s -p1 < "$T/verify/mutants/$m.patch"); then echo "$m patch failed" >> "$S"; continue; fi
  failed=0; mkdir -p "$OUT/$m"
  for s in selftest_supervise_multi selftest_supervise selftest_keep; do
    (cd "$d/framework" && timeout 600 systemd-run --user --scope -q python3 -u -m confine.$s > "$OUT/$m/$s.log" 2>&1); rc=$?
    echo "$m $s exit=$rc $(tail -1 "$OUT/$m/$s.log")" >> "$S"; [ $rc -ne 0 ] && failed=$((failed+1))
  done
  echo "$m failed_suites=$failed $([ $failed -gt 0 ] && echo KILLED || echo SURVIVED)" >> "$S"
done
fin
echo RUNDONE >> $R/run.done
