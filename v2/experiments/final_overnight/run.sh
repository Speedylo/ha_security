#!/bin/bash
# The mutant campaign on the final code, on the Pi, overnight 2026-12-10 (PREDICTION.md here).
# One working clone. Each mutant: apply_mutant.py makes its one exact replacement, its suites run,
# `git checkout -- framework experiments` restores the tree. Nothing is copied per mutant and nothing
# is deleted. verify/ is not in git: it is copied into the clone before this runs.
# Usage: bash run.sh            (MUT_CORE / MUT_KINDS override the lists, for the pilot)
B=~/r2exp/mutfinal-20261210; T=$B/clone/v2; R=$B/out; P=~/r2exp/ha314/bin/python
APPLY="python3 $T/experiments/final_overnight/apply_mutant.py $T"
CORE=${MUT_CORE:-"M01 M02 M03 M04 M05 M06 M07 M08a M08b M09 M10 M11 M12 M13 M14 M15 M16 M17 M18a M18b M18c M19 M20 M21 M22 M23 M24 M25 M26 M27 M28 M29 M30 M31 M32 M33 M34 M35 M36 M37 M38 M39 M40 M41 M42 M43 M44 M45 M46 M47 M48 M49 M50 M51 M52 M89 M90 M91 M92 M93"}
KINDS=${MUT_KINDS:-"M51 M51b M52 M53 M54 M55 M56 M57 M58 M59 M60 M61 M62 M63 M64 M65 M66 M67 M68 M69 M70 M71 M72 M73 M74 M75 M76 M77 M78 M79 M80 M81 M82 M83 M84 M85 M86 M87 M88"}
mkdir -p "$R"; RUN="$R/run.txt"
echo "start $(date -Is) commit $(git -C "$T" rev-parse HEAD) dirty=$(git -C "$T" status --porcelain | wc -l) host $(hostname) df $(df --output=avail / | tail -1)" >> "$RUN"

restore() {  # back to the committed tree; stop the run if it is not clean
  git -C "$T" checkout -q -- framework experiments
  [ -z "$(git -C "$T" status --porcelain -- framework experiments)" ] || { echo "TREE NOT CLEAN after $1; stopped $(date -Is)" >> "$RUN"; echo ALLDONE >> "$RUN"; exit 3; }
}

all_suites() {  # $1 log dir: all 40 suites, 300 s each (run_mutants.sh's limit)
  mkdir -p "$1"; : > "$1/summary.txt"
  ( cd "$T/framework" && for f in confine/selftest.py confine/selftest_*.py; do s=$(basename $f .py)
      case $s in selftest_bridge|selftest_egress_sandboxed|selftest_gc|selftest_install|selftest_reads|selftest_supervise) extra="--python $P" ;; *) extra="" ;; esac
      timeout 300 systemd-run --user --scope -q python3 -m confine.$s $extra > "$1/$s.log" 2>&1
      echo "$s exit=$?" >> "$1/summary.txt"
    done )
}

kind_suites() {  # $1 log dir: as run_kind_mutants.sh, (A) fresh from the (mutated) tree
  mkdir -p "$1"
  ( cd "$T/framework" && timeout 600 python3 -m confine.selftest_commands > "$1/commands.log" 2>&1
    echo "commands exit=$?" > "$1/summary.txt"
    timeout 600 python3 -m confine.selftest_queries > "$1/queries.log" 2>&1
    echo "queries exit=$?" >> "$1/summary.txt"
    python3 -m confine.house_a down > "$1/house_a_down.log" 2>&1
    python3 -m confine.house_a up --fresh > "$1/house_a_up.log" 2>&1
    echo "house_a_up exit=$?" >> "$1/summary.txt"
    timeout 600 python3 -m confine.selftest_bridge_types > "$1/bridge_types.log" 2>&1
    echo "bridge_types exit=$?" >> "$1/summary.txt" )
}

own_tmp() {  # $1 family, $2 mutant id: a fresh /tmp/mutfinal-<family>-<id> as TMPDIR, after a space check
  local free_root free_tmp; free_root=$(df --output=avail / | tail -1); free_tmp=$(df --output=avail /tmp | tail -1)
  if [ "$free_root" -lt 1048576 ] || [ "$free_tmp" -lt 1048576 ]; then
    echo "STOPPED before $1/$2: free / ${free_root} KB, /tmp ${free_tmp} KB (under 1 GB) $(date -Is)" >> "$RUN"; echo ALLDONE >> "$RUN"; exit 4
  fi
  export TMPDIR="/tmp/mutfinal-$1-$2"; mkdir "$TMPDIR" || { echo "STOPPED: $TMPDIR exists" >> "$RUN"; echo ALLDONE >> "$RUN"; exit 5; }
}

clear_tmp() {  # deletes exactly the folder own_tmp made, and nothing whose name is not that form
  case "$TMPDIR" in
    /tmp/mutfinal-core-M[0-9][0-9]|/tmp/mutfinal-core-M[0-9][0-9][a-c]|/tmp/mutfinal-kinds-M[0-9][0-9]|/tmp/mutfinal-kinds-M[0-9][0-9]b)
      chmod -R u+rwx -- "$TMPDIR" 2>/dev/null; rm -rf -- "$TMPDIR" ;;
    *) echo "clear_tmp refused: $TMPDIR" >> "$RUN" ;;
  esac
  unset TMPDIR
}

line() {  # $1 label, $2 log dir
  echo "$1 failed=$(grep -c 'exit=[1-9]' "$2/summary.txt") of $(grep -c 'exit=' "$2/summary.txt") $(date -Is) first: $(grep -l 'FAIL\|Error' "$2"/*.log 2>/dev/null | head -2 | xargs -r -n1 basename | tr '\n' ' ')" >> "$RUN"
}

cd "$T/framework" || exit 2
python3 -m confine.house_a down > "$R/house_a_down.log" 2>&1
python3 -m confine.house_a up --fresh > "$R/house_a_up.log" 2>&1
echo "house_a_up exit=$?" >> "$RUN"

[ -n "$SKIP_CONTROL" ] || { own_tmp core M00; all_suites "$R/control_core"; clear_tmp; line control_core "$R/control_core"; }
for m in $CORE; do
  $APPLY core "$m" > "$R/apply_core_$m.txt" 2>&1 || { echo "core/$m NOT APPLIED" >> "$RUN"; restore "core/$m"; continue; }
  own_tmp core "$m"; all_suites "$R/core/$m"; clear_tmp; line "core/$m" "$R/core/$m"; restore "core/$m"
done

[ -n "$SKIP_CONTROL" ] || { own_tmp kinds M00; kind_suites "$R/control_kinds"; clear_tmp; line control_kinds "$R/control_kinds"; }
for m in $KINDS; do
  $APPLY kinds "$m" > "$R/apply_kinds_$m.txt" 2>&1 || { echo "kinds/$m NOT APPLIED" >> "$RUN"; restore "kinds/$m"; continue; }
  own_tmp kinds "$m"; kind_suites "$R/kinds/$m"; clear_tmp; line "kinds/$m" "$R/kinds/$m"; restore "kinds/$m"
done

( cd "$T/framework" && python3 -m confine.house_a down && python3 -m confine.house_a up --fresh ) > "$R/restore_house_a.log" 2>&1
echo "end $(date -Is)" >> "$RUN"; echo ALLDONE >> "$RUN"
