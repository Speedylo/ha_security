"""Measured demand: audited decisions per second from real integrations, confined (2026-12-06).

Not part of the framework. A wrapper around `confine.endtoend_function.run_confined`, unchanged,
that (1) keeps the durable log's timestamped records, (2) settles each integration for 240 s,
and (3) drives a busy world: temperature and humidity change every 10 s, the light toggles every
60 s. Each integration keeps the manifest the retest gave its declared variant.

Run on the Pi from `framework/`:
    systemd-run --user --scope -q python3 -m confine.demand_rate \
        --corpus ~/r2exp/corpus --python ~/r2exp/ha314/bin/python --json OUT.json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import endtoend_function as e2e
from .audit import summarise
from .cgroup import Delegation
from .preflight import require_ready
from .spawn import become_subreaper

SETTLE = 240
NAMES = ["thermal_comfort", "powercalc", "watchman", "adaptive_lighting", "scheduler", "alarmo"]


def busy_world(seconds: int) -> list[dict]:
    steps = []
    for i, at in enumerate(range(10, seconds, 10)):
        steps.append({"kind": "world", "at": at, "entity": e2e.TEMPERATURE,
                      "state": f"{21.0 + (i % 7) * 0.1:.1f}", "attributes": {}})
        steps.append({"kind": "world", "at": at + 5, "entity": e2e.HUMIDITY,
                      "state": str(45 + i % 6), "attributes": {}})
    for j, at in enumerate(range(30, seconds, 60)):
        on = j % 2 == 0
        steps.append({"kind": "world", "at": at, "entity": e2e.LIGHT,
                      "state": "on" if on else "off",
                      "attributes": {**e2e.MODES, **({"brightness": 51 + 40 * (j % 4)} if on else {})}})
    return steps


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--corpus", type=Path, required=True)
    ap.add_argument("--python", required=True)
    ap.add_argument("--uv", default=str(Path.home() / ".local/bin/uv"))
    ap.add_argument("--only")
    ap.add_argument("--subscribe", action="store_true",
                    help="grant subscribe on every entity the manifest declares for read")
    ap.add_argument("--json", type=Path, required=True)
    args = ap.parse_args()

    e2e.durable_summary = lambda m, d: summarise(m, d, keep_records=True)
    python = Path(args.python)
    uv = args.uv if Path(args.uv).exists() else None
    platform_deps = Path.home() / "r2exp/platform-deps"
    platform_deps = platform_deps if platform_deps.is_dir() else None
    require_ready(deep=False)
    become_subreaper()
    delegation = Delegation.discover()

    names = args.only.split(",") if args.only else NAMES
    results = []
    for name in names:
        base = e2e.VARIANTS[name]
        own_steps = [s for s in base.get("steps") or [] if s["kind"] != "world"]
        variant = {**base, "settle": SETTLE, "steps": own_steps + busy_world(SETTLE)}
        if args.subscribe:
            entities = dict((base["permissions"].get("entities") or {}))
            entities["subscribe"] = sorted(set(entities.get("subscribe") or [])
                                           | set(entities.get("read") or []))
            variant["permissions"] = {**base["permissions"], "entities": entities}
        print(f"  {name:<20}", end=" ", flush=True)
        report = e2e.run_confined(name, variant, args.corpus / base["domain"], python,
                                  delegation, uv, platform_deps)
        log = (report.get("durable") or {}).get("log") or []
        report = {k: report.get(k) for k in ("variant", "loaded", "level", "error", "durable",
                                             "history", "calls", "log_tail")}
        report["records"] = [{"time": r.get("time"), "kind": r.get("kind"),
                              "op": r.get("op") or r.get("operation"),
                              "allowed": r.get("allowed")} for r in log]
        if report.get("durable"):
            report["durable"].pop("log", None)
        results.append(report)
        print("loaded" if report.get("loaded") else report.get("level"),
              len(report["records"]), "records", flush=True)
        args.json.write_text(json.dumps(results, indent=1) + "\n")
    print(f"wrote {args.json}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
