"""One supervisor, one mediator, several confined integrations, against (A).

The architecture has one mediator for every confined integration. `selftest_supervise` runs the
supervisor with one; this runs it with two, `demo_flood` and `demo_stubborn`, and checks that each
is cut off, reinstated, allowed and restarted on its own while the other is still served by the
same mediator. Prediction: `experiments/multi_supervise/PREDICTION.md`.

Needs (A) up (`python3 -m confine.house_a up`).
Run:  systemd-run --user --scope -q python3 -m confine.selftest_supervise_multi [--python PATH]
"""

from __future__ import annotations

import argparse
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from . import house_a
from .audit import AuditLog
from .cgroup import Delegation
from .describe import record_approval
from .manifest import Manifest, Provenance
from .selftest_supervise import (DEMO, FRAMEWORK, STUBBORN, Stop, alive, check, issue,
                                 not_started, open_screen, repair, results, switch_of, wait)

FLOOD, STUB = DEMO.name, STUBBORN.name


class MultiRun:
    """One supervisor process given several `--component`s."""

    def __init__(self, python: Path, audit: Path, log: Path, components: list[Path],
                 approve: set[str] | None = None) -> None:
        self.log, self.audit = log, audit
        self.approvals = audit.parent / f"approvals-{audit.name}.jsonl"
        nothing = {"schema_version": 1}
        for component in components:
            if approve is None or component.name in approve:
                record_approval(component, self.approvals,
                                Manifest(component.name, Provenance.DERIVED, nothing))
        argv = [sys.executable, "-u", "-m", "confine.supervise", "--python", str(python),
                "--audit-dir", str(audit), "--approvals", str(self.approvals)]
        for component in components:
            argv += ["--component", str(component), "--permissions", json.dumps(nothing),
                     "--keep-dir", str(audit.parent / f"kept-{audit.name}-{component.name}")]
        self.out = open(log, "wb")
        self.proc = subprocess.Popen(argv, cwd=FRAMEWORK, stdout=self.out,
                                     stderr=subprocess.STDOUT)

    def text(self) -> str:
        return self.log.read_text(errors="replace")

    def says(self, words: str, seconds: float) -> bool:
        return wait(lambda: words in self.text(), seconds)

    def sandbox(self, domain: str, run: int, seconds: float = 60) -> int | None:
        pattern = re.compile(rf"{domain} started \(run {run}, pid (\d+)\)")
        found: list[int] = []
        wait(lambda: bool(found or found.extend(int(m) for m in pattern.findall(self.text()))),
             seconds)
        return found[0] if found else None

    def cgroup(self, domain: str, run: int) -> Path | None:
        parent = Delegation.discover().parent
        return None if parent is None else parent / f"sup-{domain}-{self.proc.pid}-{run}"

    def files(self) -> list[Path]:
        return sorted(self.audit.glob("decisions-*.jsonl"))

    def records(self) -> list[dict]:
        files = self.files()
        return AuditLog(path=files[-1]).records() if files else []

    def publishes(self, domain: str) -> int:
        return sum(1 for r in self.records() if r.get("op") == "entity.publish"
                   and r.get("allowed") and r.get("integration") == domain)

    def published(self, domain: str, times: int, seconds: float = 90) -> bool:
        return wait(lambda: self.publishes(domain) >= times, seconds)

    def end(self, sig: int) -> None:
        if self.proc.poll() is None:
            self.proc.send_signal(sig)
            try:
                self.proc.wait(timeout=30)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait(timeout=10)
        self.out.close()


def press(entity: str | None, service: str) -> None:
    user = house_a.User()
    user.press(entity, service).join(timeout=15)
    user.close()


def steps(python: Path, work: Path, runs: list[MultiRun]) -> None:
    print("\n1 — one supervisor starts both, on one mediator\n")
    sup = MultiRun(python, work / "audit_a", work / "supervisor_a.log", [DEMO, STUBBORN])
    runs.append(sup)
    flood1, stub1 = sup.sandbox(FLOOD, 1), sup.sandbox(STUB, 1)
    check(f"{FLOOD}'s sandbox started", flood1 is not None and alive(flood1), f"pid {flood1}")
    check(f"{STUB}'s sandbox started", stub1 is not None and alive(stub1), f"pid {stub1}")
    check("two processes", flood1 != stub1)
    groups = {d: sup.cgroup(d, 1) for d in (FLOOD, STUB)}
    check("each in its own cgroup, named for this supervisor",
          all(g is not None and g.is_dir() for g in groups.values()),
          ", ".join(str(g) for g in groups.values()))
    check("both integrations have published their switch",
          sup.published(FLOOD, 1) and sup.published(STUB, 1))
    check("one durable log holds both", len(sup.files()) == 1
          and {FLOOD, STUB} <= {r.get("integration") for r in sup.records()},
          f"{len(sup.files())} file(s)")

    print(f"\n2 — {STUB} is cut off; {FLOOD} is still served (M89)\n")
    press(switch_of(STUB), "turn_on")
    check("the supervisor is told", sup.says(f"{STUB} cut off by the mediator", 30))
    check(f"{STUB}'s process is gone", wait(lambda: not alive(stub1), 15), f"pid {stub1}")
    check("and its cgroup", wait(lambda: not groups[STUB].exists(), 15))
    check(f"{FLOOD} was not touched: same process, same cgroup",
          alive(flood1) and groups[FLOOD].is_dir() and f"{FLOOD} cut off" not in sup.text())
    # Turned off while off, the switch's state does not change, so nothing is published (the
    # sandbox publishes on `state_changed`); turned on, it would flood and be cut off too. What
    # shows the mediator still serves it is the press decided and recorded for it (amendment 1).
    def commands() -> int:
        return sum(1 for r in sup.records() if r.get("op") == "entity.command"
                   and r.get("allowed") and r.get("integration") == FLOOD)
    before = commands()
    press(switch_of(FLOOD), "turn_off")
    check(f"a press to {FLOOD} after the cut-off is decided by the same mediator",
          wait(lambda: commands() > before, 30), f"{before} -> {commands()}")
    check(f"and {FLOOD}'s sandbox is still running", alive(flood1), f"pid {flood1}")

    print(f"\n3 — {STUB}'s Repairs issue is submitted; only {STUB} starts again\n")
    check("the house shows its Repairs issue", wait(lambda: bool(issue(STUB)), 15))
    done = repair(STUB)
    check("the fix flow completes", done.get("type") == "create_entry", str(done.get("type")))
    stub2 = sup.sandbox(STUB, 2, 30)
    check(f"{STUB} run 2 started", stub2 is not None and alive(stub2), f"pid {stub2}")
    check(f"{FLOOD} is the same process", alive(flood1)
          and f"{FLOOD} started (run 2" not in sup.text())
    kinds = [(r["kind"], r.get("integration")) for r in sup.records()]
    check("the log holds one cut-off and one reinstatement, both for it",
          kinds.count(("cutoff", STUB)) == 1 and kinds.count(("reinstate", STUB)) == 1
          and not any(k in ("cutoff", "reinstate") and d != STUB for k, d in kinds))

    print("\n4 — (A) restarts; both come back under the same supervisor (M90)\n")
    house_a.stop(house_a.DEFAULT_CONFIG)
    house_a.start(house_a.DEFAULT_CONFIG)
    house_a.wait_until_running()
    check("the supervisor saw (A) go", sup.says("went away", 30))
    check(f"{FLOOD} started again", sup.says(f"is back; starting {FLOOD} again", 90))
    check(f"{STUB} started again", sup.says(f"is back; starting {STUB} again", 30))
    flood2, stub3 = sup.sandbox(FLOOD, 2, 30), sup.sandbox(STUB, 3, 30)
    check("both running, new processes", None not in (flood2, stub3)
          and alive(flood2) and alive(stub3) and not alive(flood1) and not alive(stub2),
          f"{FLOOD} {flood2}, {STUB} {stub3}")
    check("the same supervisor process", sup.proc.poll() is None)

    print(f"\n5 — {FLOOD}'s sandbox exits by itself; it is not restarted, {STUB} runs on\n")
    os.kill(flood2, signal.SIGKILL)
    check("the supervisor reports it", sup.says(f"{FLOOD} exited by itself", 15))
    time.sleep(10)
    check("and starts nothing in its place", f"{FLOOD} started (run 3" not in sup.text())
    check(f"{STUB} still running", alive(stub3), f"pid {stub3}")

    print("\n6 — it stops cleanly\n")
    sup.end(signal.SIGTERM)
    check("it says it stopped", sup.text().rstrip().endswith("stopped"))
    parent = Delegation.discover().parent
    left = sorted(p.name for d in (FLOOD, STUB) for p in parent.glob(f"sup-{d}-*")) if parent else []
    check("no cgroup of either is left", not left, ", ".join(left))

    print(f"\n7 — {STUB} not approved: {FLOOD} runs, {STUB} waits for Allow\n")
    sup2 = MultiRun(python, work / "audit_b", work / "supervisor_b.log", [DEMO, STUBBORN],
                    approve={FLOOD})
    runs.append(sup2)
    flood_b = sup2.sandbox(FLOOD, 1)
    check(f"{FLOOD} started", flood_b is not None and alive(flood_b), f"pid {flood_b}")
    check(f"{STUB} not started", sup2.says("not started", 30)
          and f"{STUB} started (run 1" not in sup2.text())
    check(f"(A) shows {STUB}'s not_started issue", wait(lambda: bool(not_started(STUB)), 15))
    screen = open_screen(f"not_started_{STUB}")
    done = house_a.request("POST", f"/api/repairs/issues/fix/{screen['flow_id']}", {},
                           token=house_a.TOKEN_FILE.read_text().strip())
    stub_b = sup2.sandbox(STUB, 1, 60)
    check("Allow and start: it starts", done.get("type") == "create_entry"
          and stub_b is not None and alive(stub_b), f"{done.get('type')}, pid {stub_b}")
    check(f"{FLOOD} is the same process", alive(flood_b)
          and f"{FLOOD} started (run 2" not in sup2.text())
    check("and the issue is gone", wait(lambda: not not_started(STUB), 15))
    sup2.end(signal.SIGTERM)

    print("\n8 — the same integration named twice is refused\n")
    sup3 = MultiRun(python, work / "audit_c", work / "supervisor_c.log", [DEMO, DEMO])
    runs.append(sup3)
    check("the supervisor exits", wait(lambda: sup3.proc.poll() is not None, 30))
    check("with an error, having started nothing", sup3.proc.returncode not in (0, None)
          and "started (run" not in sup3.text(), f"exit {sup3.proc.returncode}")

    for run in runs:
        for path in run.files():
            breaks = [b for b in AuditLog(path=path).verify(key=b"") if b.kind != "mac"]
            check(f"{path.name}: no sequence, link or hash break", not breaks,
                  "; ".join(str(b) for b in breaks[:2]))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--python", type=Path, default=Path.home() / "r2exp" / "ha314" / "bin" / "python")
    args = ap.parse_args()
    if not house_a.running():
        print("  FAIL  (A) is not up: run `python3 -m confine.house_a up` first")
        return 1
    runs: list[MultiRun] = []
    work = Path(tempfile.mkdtemp(prefix="selftest-supervise-multi-"))
    try:
        steps(args.python, work, runs)
    except Stop as stopped:
        print(f"\n  stopped at: {stopped}")
    finally:
        for run in runs:
            run.end(signal.SIGTERM)
        print(f"\n  logs: {work}")
    print(f"\n{sum(results)}/{len(results)} checks passed")
    return 0 if results and all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
