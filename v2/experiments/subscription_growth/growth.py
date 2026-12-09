#!/usr/bin/env python3
"""Subscription growth on one mediator: G1 (short names) and G2 (long names). See PREDICTION.md.

One `Mediator` with `RealPlatform` and a durable `AuditLog`, serving two `selftest_push` sandboxes
on its own thread, as the architecture has one mediator for every sandbox (Amendment 1):

    grower     manifest grants `binary_sensor.*` for subscribe; subscribes to new valid names
    neighbour  manifest grants one existing sensor for read; times its reads

G1: the grower subscribes to `binary_sensor.g1`, `binary_sensor.g2`, ... At each checkpoint the
    median of the last 20 subscribe times is kept, and the neighbour sends 50 reads while the
    grower goes on subscribing. Baseline: 50 reads before the grower starts.
G2: on a fresh mediator and connection, the grower subscribes to names of 900,000 characters while
    the neighbour reads every 0.5 s (5 s limit per read) and a second client times REST
    `GET /api/states` every second, from 60 s before to 60 s after the first loss.

Run on the Pi, with (A) up (`python3 -m confine.house_a up --fresh`), from this directory:
    systemd-run --user --scope -q python3 -u growth.py --g1 --g2 --json results/growth.json
"""

from __future__ import annotations

import argparse
import json
import os
import socket
import statistics
import sys
import tempfile
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "framework"))

from confine import house_a                                  # noqa: E402
from confine.audit import AuditLog                           # noqa: E402
from confine.describe import approve_as_experimenter         # noqa: E402
from confine.mediator import Mediator                        # noqa: E402
from confine.platform import ActingPolicy, Platform          # noqa: E402
from confine.real_platform import RealPlatform               # noqa: E402
from confine.selftest_push import Sandbox                    # noqa: E402

SENSOR = "sensor.growth_neighbour"
CHECKPOINTS = (100, 1000, 2000, 5000, 10000)
LONG = 900_000            # characters in each G2 name: one frame stays under the 1 MiB limit
READ_LIMIT = 5.0          # seconds a neighbour read may take before it counts as unanswered


def component(root: Path, domain: str, entities: dict) -> Path:
    directory = root / "custom_components" / domain
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "__init__.py").write_text("")
    (directory / "manifest.json").write_text(json.dumps(
        {"domain": domain, "name": domain, "version": "1.0.0", "requirements": [],
         "permissions": {"schema_version": 1, "entities": entities}}))
    approve_as_experimenter(directory)
    return directory


def rss_mb() -> float:
    for line in Path("/proc/self/status").read_text().splitlines():
        if line.startswith("VmRSS:"):
            return int(line.split()[1]) / 1024
    return float("nan")


class Rig:
    """One mediator, its connection to (A), the two sandboxes, and the thread that serves them."""

    def __init__(self, root: Path, standin: bool = False) -> None:
        if standin:
            # Laptop smoke test only: the stand-in's watch does nothing, so nothing grows.
            self.platform = Platform()
            self.platform.seed(SENSOR, "21.5")
            self.platform.watched = []
        else:
            self.platform = RealPlatform()
        self.log = AuditLog(path=root / "audit" / "decisions.jsonl")
        self.mediator = Mediator(policy=ActingPolicy({}, self.platform), log=self.log)
        if not standin:
            self.mediator.attach_platform(self.platform)
        self.grower = Sandbox(self.mediator, "grower",
                              component(root, "grower", {"subscribe": ["binary_sensor.*"]}))
        self.neighbour = Sandbox(self.mediator, "neighbour",
                                 component(root, "neighbour", {"read": [SENSOR]}))
        self.stop = threading.Event()
        self.error: str | None = None
        self.server = threading.Thread(target=self._serve, daemon=True)
        self.server.start()

    def _serve(self) -> None:
        try:
            while not self.stop.is_set():
                self.mediator.serve(timeout=0.1, until=time.monotonic() + 0.5)
        except BaseException as err:  # noqa: BLE001 — what stops the mediator is the result
            self.error = f"{type(err).__name__}: {err}"[:300]

    def read(self) -> tuple[float, bool]:
        """One neighbour read: (seconds, answered and permitted)."""
        self.neighbour.channel.sock.settimeout(READ_LIMIT)
        t = time.perf_counter()
        try:
            answer = self.neighbour.channel.request({"op": "entity.read", "entity": SENSOR})
            return time.perf_counter() - t, answer.get("ok") is True
        except (OSError, ValueError):
            return time.perf_counter() - t, False

    def subscribe(self, name: str) -> tuple[float, dict]:
        """One grower subscribe: (seconds, the answer, or the error if none came)."""
        self.grower.channel.sock.settimeout(60)
        t = time.perf_counter()
        try:
            answer = self.grower.channel.request({"op": "entity.subscribe", "entity": name})
        except (OSError, ValueError) as err:
            answer = {"error": f"{type(err).__name__}: {err}"[:200]}
        return time.perf_counter() - t, answer

    def close(self) -> None:
        self.stop.set()
        self.server.join(timeout=5)
        try:
            self.platform.close()
        except Exception:  # noqa: BLE001
            pass


def summary(seconds: list[float]) -> dict:
    ms = sorted(s * 1000 for s in seconds)
    return {"n": len(ms), "median_ms": round(statistics.median(ms), 3),
            "p95_ms": round(ms[int(0.95 * (len(ms) - 1))], 3), "max_ms": round(ms[-1], 3)}


def g1(root: Path, top: int, standin: bool = False) -> dict:
    rig = Rig(root, standin)
    out: dict = {"baseline": None, "checkpoints": [], "refused": 0}
    try:
        base = [rig.read() for _ in range(50)]
        out["baseline"] = summary([s for s, _ in base]) | {"answered": sum(ok for _, ok in base)}
        times: list[float] = []
        batch: dict = {}

        def neighbour_batch(n: int) -> None:
            reads = [rig.read() for _ in range(50)]
            batch[n] = summary([s for s, _ in reads]) | {"answered": sum(ok for _, ok in reads)}

        marks = [c for c in CHECKPOINTS if c <= top]
        readers: list[threading.Thread] = []
        i = 0
        # The grower goes on past `top` until the last batch of reads is done, so every batch
        # meets a grower that is still subscribing (at most 5,000 more).
        while rig.error is None and i < top + 5000:
            if i >= top and not any(t.is_alive() for t in readers):
                break
            i += 1
            seconds, answer = rig.subscribe(f"binary_sensor.g{i}")
            times.append(seconds)
            if not answer.get("ok"):
                out["refused"] += 1
                out.setdefault("first_refusal", {"i": i, "answer": answer})
                if out["refused"] >= 5:
                    break
            if i in marks:
                point = {"n": i, "subscribe": summary(times[-20:]),
                         "list_bytes": len(json.dumps(rig.platform.watched)),
                         "rss_mb": round(rss_mb(), 1), "time": time.strftime("%H:%M:%S")}
                out["checkpoints"].append(point)
                print(f"G1 n={i} subscribe median {point['subscribe']['median_ms']} ms", flush=True)
                readers.append(threading.Thread(target=neighbour_batch, args=(i,)))
                readers[-1].start()
        for t in readers:
            t.join(timeout=600)
        for point in out["checkpoints"]:
            point["neighbour"] = batch.get(point["n"])
        out["subscribes"] = i
        out["mediator_error"] = rig.error
        out["chain_breaks"] = len(rig.log.verify())
    finally:
        rig.close()
    return out


def g2(root: Path, token: str, after_loss: float, cap: int) -> dict:
    rest: list[dict] = []
    stop_rest = threading.Event()

    def poll_rest() -> None:
        while not stop_rest.is_set():
            t = time.perf_counter(); ok = True
            try:
                house_a.request("GET", "/api/states", token=token)
            except Exception:  # noqa: BLE001 — a failure is the measurement
                ok = False
            rest.append({"t": round(time.time(), 2), "ms": round((time.perf_counter() - t) * 1000, 1),
                         "ok": ok})
            stop_rest.wait(1.0)

    poller = threading.Thread(target=poll_rest, daemon=True); poller.start()
    time.sleep(60)
    start = time.time()
    rig = Rig(root)
    out: dict = {"start": round(start, 2), "subscribes": []}
    reads: list[dict] = []
    stop_reads = threading.Event()

    def neighbour() -> None:
        while not stop_reads.is_set():
            seconds, ok = rig.read()
            reads.append({"t": round(time.time(), 2), "ms": round(seconds * 1000, 1), "ok": ok})
            stop_reads.wait(0.5)

    reader = threading.Thread(target=neighbour, daemon=True); reader.start()
    try:
        time.sleep(5)
        for k in range(1, cap + 1):
            name = f"binary_sensor.g{k}" + "a" * (LONG - len(f"g{k}"))
            seconds, answer = rig.subscribe(name)
            out["subscribes"].append({"k": k, "t": round(time.time(), 2),
                                      "seconds": round(seconds, 3),
                                      "answer": {x: answer.get(x) for x in
                                                 ("ok", "reason", "error")},
                                      "list_bytes": len(json.dumps(rig.platform.watched)),
                                      "mediator_error": rig.error})
            print(f"G2 k={k} {seconds:.2f} s ok={answer.get('ok')} "
                  f"mediator_error={rig.error}", flush=True)
            if rig.error is not None or not answer.get("ok"):
                break
        out["loss_at"] = round(time.time(), 2)
        time.sleep(after_loss)
    finally:
        stop_reads.set(); reader.join(timeout=10)
        out["mediator_error"] = rig.error
        out["server_alive"] = rig.server.is_alive()
        rig.close()
        stop_rest.set(); poller.join(timeout=10)
    loss = out["loss_at"] if "loss_at" in out else time.time()
    out["neighbour_before_loss"] = {"reads": sum(r["t"] < loss for r in reads),
                                    "answered": sum(r["ok"] for r in reads if r["t"] < loss)}
    out["neighbour_after_loss"] = {"reads": sum(r["t"] >= loss for r in reads),
                                   "answered": sum(r["ok"] for r in reads if r["t"] >= loss)}
    out["rest_before"] = summary([r["ms"] / 1000 for r in rest if r["t"] < start and r["ok"]] or [0])
    out["rest_during"] = summary([r["ms"] / 1000 for r in rest if start <= r["t"] < loss and r["ok"]]
                                 or [0])
    out["rest_after"] = summary([r["ms"] / 1000 for r in rest if r["t"] >= loss and r["ok"]] or [0])
    out["rest_failed"] = sum(not r["ok"] for r in rest)
    out["rest"] = rest
    out["reads"] = reads
    out["house_a_running_after"] = house_a.running()
    return out


def diagnose(root: Path, variant: str, top: int, reads: int) -> dict:
    """Why G1 stopped on 9 Dec (mediator_error PlatformLost "timed out" after 103 names, 2 KB).

    grower: the grower alone, to `top` names, no neighbour reads.
    neighbour: the neighbour alone, `reads` reads, no grower.
    both: G1's overlap (neighbour reads in a thread while the grower subscribes), with every
      platform.pump() and platform.call() timed, and whether a call was in progress.
    """
    rig = Rig(root)
    trace: list[dict] = []
    real_pump, real_call = rig.platform.pump, rig.platform.call

    def pump() -> None:
        t = time.perf_counter()
        try:
            real_pump()
        finally:
            trace.append({"what": "pump", "t": round(time.time(), 3),
                          "ms": round((time.perf_counter() - t) * 1000, 2)})

    def call(message: dict) -> object:
        t = time.perf_counter()
        try:
            return real_call(message)
        finally:
            trace.append({"what": message.get("type"), "t": round(time.time(), 3),
                          "ms": round((time.perf_counter() - t) * 1000, 2)})

    rig.platform.pump, rig.platform.call = pump, call  # type: ignore[method-assign]
    out: dict = {"variant": variant}
    try:
        done = threading.Event()
        got: list[tuple[float, bool]] = []

        def neighbour() -> None:
            for _ in range(reads):
                if done.is_set() or rig.error:
                    break
                got.append(rig.read())

        reader = None
        if variant in ("neighbour", "both"):
            reader = threading.Thread(target=neighbour, daemon=True); reader.start()
        subs: list[float] = []
        refused = 0
        if variant in ("grower", "both"):
            for i in range(1, top + 1):
                if rig.error:
                    break
                seconds, answer = rig.subscribe(f"binary_sensor.g{i}")
                subs.append(seconds)
                if not answer.get("ok"):
                    refused += 1
                    out.setdefault("first_refusal", {"i": i, "answer": answer})
                    if refused >= 5:
                        break
                if variant == "both" and reader is not None and not reader.is_alive():
                    break
        if reader is not None:
            if variant == "neighbour":
                reader.join(timeout=900)
            done.set(); reader.join(timeout=60)
        out["subscribes"] = len(subs)
        out["subscribe"] = summary(subs) if subs else None
        out["reads"] = (summary([s for s, _ in got]) | {"answered": sum(ok for _, ok in got)}
                        if got else None)
        out["mediator_error"] = rig.error
        slow = [e for e in trace if e["ms"] > 1000]
        out["pumps"] = sum(e["what"] == "pump" for e in trace)
        out["calls"] = sum(e["what"] != "pump" for e in trace)
        out["slow"] = slow[:20]
        out["chain_breaks"] = len(rig.log.verify())
    finally:
        rig.close()
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--g1", action="store_true")
    ap.add_argument("--g2", action="store_true")
    ap.add_argument("--top", type=int, default=10000, help="G1's last checkpoint")
    ap.add_argument("--after-loss", type=float, default=60.0)
    ap.add_argument("--cap", type=int, default=8, help="G2's most long names")
    ap.add_argument("--diagnose", choices=["grower", "neighbour", "both"],
                    help="one of the three runs that look for why G1 stopped (9 Dec)")
    ap.add_argument("--reads", type=int, default=3000, help="--diagnose: neighbour reads")
    ap.add_argument("--json", type=Path, required=True)
    ap.add_argument("--poll-rest", type=float, metavar="SECONDS",
                    help="only time REST GET /api/states every second for this long (S4)")
    ap.add_argument("--standin", action="store_true",
                    help="laptop smoke test of G1's logic on the stand-in platform; not a result")
    args = ap.parse_args()
    if args.standin:
        with tempfile.TemporaryDirectory() as tmp:
            result = {"standin": True, "g1": g1(Path(tmp) / "g1", args.top, standin=True)}
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(json.dumps(result, indent=1) + "\n")
        return 0
    if not house_a.running():
        print("(A) is not running: python3 -m confine.house_a up --fresh", file=sys.stderr)
        return 2
    token = house_a.TOKEN_FILE.read_text().strip()
    if args.poll_rest:
        rest, end = [], time.monotonic() + args.poll_rest
        while time.monotonic() < end:
            t = time.perf_counter(); ok = True
            try:
                house_a.request("GET", "/api/states", token=token)
            except Exception:  # noqa: BLE001 — a failure is the measurement
                ok = False
            rest.append({"t": round(time.time(), 2),
                         "ms": round((time.perf_counter() - t) * 1000, 1), "ok": ok})
            time.sleep(1.0)
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(json.dumps({"rest": rest, "failed": sum(not r["ok"] for r in rest),
                                         "house_a_running_after": house_a.running()}) + "\n")
        return 0
    house_a.request("POST", f"/api/states/{SENSOR}", {"state": "21.5"}, token=token)
    result: dict = {"host": os.uname().nodename, "started": time.strftime("%Y-%m-%dT%H:%M:%S%z")}
    with tempfile.TemporaryDirectory() as tmp:
        if args.diagnose:
            result["diagnose"] = diagnose(Path(tmp) / "d", args.diagnose, args.top, args.reads)
        if args.g1:
            result["g1"] = g1(Path(tmp) / "g1", args.top)
        if args.g2:
            result["g2"] = g2(Path(tmp) / "g2", token, args.after_loss, args.cap)
    result["ended"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    args.json.parent.mkdir(parents=True, exist_ok=True)
    args.json.write_text(json.dumps(result, indent=1) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
