#!/usr/bin/env python3
"""Branch coverage of the final corpus, by function (PREDICTION.md, "reported, not judged").

Usage, after the fuzz run:  ~/fuzzenv/bin/python coverage_report.py corpus starting_inputs > results/coverage.txt
Replays every input once under coverage.py with branch coverage on, then reports the functions
PREDICTION.md names, and lists the branches no input reached.
"""
import json, subprocess, sys, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
FRAMEWORK = (HERE.parents[1] / "framework").resolve()
TARGETS = {
    "channel.py": None,                                   # the whole file: framing
    "manifest.py": {"Manifest.decide", "Manifest._target_of", "Manifest._matches"},
    "audit.py": {"target_of"},
    "mediator.py": {"Mediator._handle_ready", "Mediator._record"},
    "platform.py": {"ActingPolicy.__call__"},
}

def main() -> int:
    data_file = Path(tempfile.mkdtemp()) / ".coverage"
    py = sys.executable
    subprocess.run([py, "-m", "coverage", "run", "--branch", f"--data-file={data_file}",
                    f"--source={FRAMEWORK / 'confine'}", str(HERE / "fuzz_harness.py"),
                    "--replay", *sys.argv[1:]], check=False)
    out = data_file.with_suffix(".json")
    subprocess.run([py, "-m", "coverage", "json", f"--data-file={data_file}", "-o", str(out)],
                   check=True, capture_output=True)
    report = json.loads(out.read_text())
    for path, entry in sorted(report["files"].items()):
        name = Path(path).name
        if name not in TARGETS:
            continue
        wanted = TARGETS[name]
        units = ({"(whole file)": entry} if wanted is None else
                 {f: v for f, v in entry.get("functions", {}).items() if f in wanted})
        for unit, v in sorted(units.items()):
            s = v["summary"]
            nb, cb = s.get("num_branches", 0), s.get("covered_branches", 0)
            pct = 100 * cb / nb if nb else 100.0
            print(f"{name:<12} {unit:<28} branches {cb:>3}/{nb:<3} {pct:5.1f}%   "
                  f"lines {s['covered_lines']}/{s['num_statements']}")
            missing = v.get("missing_branches", [])
            if missing:
                print(f"{'':<12} not reached: " + ", ".join(f"{a}->{b}" for a, b in missing))
    return 0

if __name__ == "__main__":
    sys.exit(main())
