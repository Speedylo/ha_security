#!/usr/bin/env python3
"""Decisions a second through the one mediator, with the audit write, served as the supervisor serves it.

Prediction: `PREDICTION.md` (L1-L4). The clients and the manifest are `mediation_latency/scale.py`'s;
what differs is the durable log on real storage and the serving: `serve(timeout=0.5, until=now+0.5)`
repeated, as in `Supervisor.run`, against one uninterrupted `serve()` as the control.

Run on the Pi, from this directory:
    systemd-run --user --scope -q python3 measure.py --log-dir ~/r2exp/latsup-logs --json results/run1/latency.json
"""

from __future__ import annotations

import argparse
import json
import os
import platform as _platform
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "framework"))
sys.path.insert(0, str(HERE.parent / "mediation_latency"))

from confine.audit import AuditLog, reconcile             # noqa: E402
from confine.channel import Channel                       # noqa: E402
from confine.describe import approve_as_experimenter      # noqa: E402
from confine.manifest import Manifest                     # noqa: E402
from confine.mediator import Mediator                     # noqa: E402
from confine.platform import Platform, acting_policy      # noqa: E402
from confine.provenance import record_run                 # noqa: E402
from scale import ENTITY, GRANT, client, percentiles      # noqa: E402


def run(concurrency: int, iterations: int, manifest: Manifest, component: Path, log_dir: Path,
        sliced: bool) -> dict:
    stub = Platform()
    stub.seed(ENTITY, "17.4", unit_of_measurement="°C")
    folder = Path(tempfile.mkdtemp(prefix=f"n{concurrency}-{'sliced' if sliced else 'whole'}-",
                                   dir=log_dir))
    log = AuditLog(path=folder / "decisions.jsonl")
    mediator = Mediator(log=log)
    mediator.policy = acting_policy({f"s{i}": manifest for i in range(concurrency)}, stub)

    children, readers = [], []
    for index in range(concurrency):
        ours, theirs = Channel.pair()
        # A mediator with a durable log records each run, so it is told the component.
        mediator.register(f"s{index}", Channel(ours), component=component)
        read_fd, write_fd = os.pipe()
        pid = os.fork()
        if pid == 0:
            os.close(read_fd)
            client(theirs.detach(), iterations, write_fd)
        os.close(write_fd)
        theirs.close()
        children.append(pid)
        readers.append(read_fd)

    started = time.perf_counter()
    slices = 0
    if sliced:
        # `Supervisor.run`: while a channel is open, serve for half a second, then do the
        # supervisor's own work (here none: no integration starts or exits mid-run).
        while mediator.open_channels:
            mediator.serve(timeout=0.5, until=time.monotonic() + 0.5)
            slices += 1
    else:
        mediator.serve(timeout=300)
    elapsed = time.perf_counter() - started

    samples: list[float] = []
    for read_fd in readers:
        with os.fdopen(read_fd, "rb") as handle:
            raw = handle.read()
        if raw:
            samples += json.loads(raw.decode())
    for pid in children:
        os.waitpid(pid, 0)

    records = log.records()
    decisions = [r for r in records if r.get("kind") == "decision"]
    problems = reconcile(mediator.audit, records) + [str(b) for b in log.verify()]
    row = percentiles(samples)
    row.update({"concurrency": concurrency, "serving": "sliced" if sliced else "whole",
                "slices": slices, "wall_s": round(elapsed, 3),
                "decisions_per_s": round(len(samples) / elapsed, 1) if elapsed else 0.0,
                "decision_records": len(decisions), "answered": len(samples),
                "log_problems": problems[:5], "log_bytes": (folder / "decisions.jsonl").stat().st_size})
    return row


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--iterations", type=int, default=300)
    ap.add_argument("--levels", default="1,6,17")
    ap.add_argument("--rounds", type=int, default=3)
    ap.add_argument("--log-dir", type=Path, required=True,
                    help="on real storage: fsync to tmpfs costs nothing (§7.20)")
    ap.add_argument("--json", type=Path, required=True)
    args = ap.parse_args()
    args.log_dir.mkdir(parents=True, exist_ok=True)

    root = Path(tempfile.mkdtemp(prefix="latsup-manifest-"))
    component = root / "custom_components" / "bench"
    component.mkdir(parents=True)
    (component / "__init__.py").write_text("# bench\n")
    (component / "manifest.json").write_text(json.dumps(
        {"domain": "bench", "name": "bench", "version": "1.0.0", "permissions": GRANT}))
    approve_as_experimenter(component)
    manifest = Manifest.load(component, root)

    print(f"{_platform.machine()}, Python {_platform.python_version()}, log under {args.log_dir}")
    print(f"{'round':>5}{'clients':>8}{'serving':>8}{'dec/s':>9}{'median µs':>11}{'p95':>9}"
          f"{'p99':>9}{'max':>10}{'records':>9}")
    rows = []
    for round_ in range(1, args.rounds + 1):
        for level in [int(x) for x in args.levels.split(",")]:
            for sliced in (True, False):
                row = run(level, args.iterations, manifest, component, args.log_dir, sliced)
                row["round"] = round_
                rows.append(row)
                print(f"{round_:>5}{level:>8}{row['serving']:>8}{row['decisions_per_s']:>9}"
                      f"{row['median']:>11}{row['p95']:>9}{row['p99']:>9}{row['max']:>10}"
                      f"{row['decision_records']:>9}{'  LOG: ' + row['log_problems'][0] if row['log_problems'] else ''}",
                      flush=True)
    args.json.parent.mkdir(parents=True, exist_ok=True)
    args.json.write_text(json.dumps({"host": _platform.machine(), "python": _platform.python_version(),
                                     "log_dir": str(args.log_dir), "iterations_per_client": args.iterations,
                                     "rows": rows}, indent=2) + "\n")
    record_run(args.json)
    print(f"wrote {args.json}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
