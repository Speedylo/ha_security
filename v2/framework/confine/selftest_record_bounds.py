"""A decision record holds a bounded amount of what the sandbox sent.

A refused request was recorded with whatever it carried: names of 900,000 characters made records
of 1.7 MB, slow enough to stay under the flood rule, and filled the Pi's disk in two minutes
(`experiments/subscription_bounds/`, V4 S4). Prediction: `experiments/record_bounds/PREDICTION.md`.

    R1  a refused subscribe for a 900,000-character name: a small record, with prefix, length, digest
    R2  a refused service call for a 500,000-character service: a small record, a bounded reason
    R3  (control) an ordinary refusal is recorded exactly as before
    R4  (control) a 1,024-character name is recorded exactly
    R5  huge refusals as fast as they are answered: cut off, and the log stays small
    R6  (control) the chain verifies and the durable log reconciles with memory
    R7  the in-memory record's reason and claimed identity are bounded too

**Layer.** No sandbox is spawned, as in `selftest_flood`.

Run:  python3 -m confine.selftest_record_bounds
"""

from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import threading
import time
from pathlib import Path

from .audit import AuditLog, reconcile
from .channel import Channel
from .describe import approve_as_experimenter
from .mediator import Mediator
from .platform import ActingPolicy, Platform
from .sandbox_runtime import Channel as SandboxChannel

PASS, FAIL = "  ok  ", "  FAIL"
results: list[bool] = []
KIB = 1024


def check(claim: str, condition: bool, detail: str = "") -> None:
    results.append(condition)
    print(f"{PASS if condition else FAIL}  {claim}{f'  — {detail}' if detail else ''}")


def component(root: Path, domain: str, services: list[str] | None = None) -> Path:
    directory = root / "custom_components" / domain
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "__init__.py").write_text("")
    (directory / "manifest.json").write_text(json.dumps(
        {"domain": domain, "name": domain, "version": "1.0.0", "requirements": [],
         "permissions": {"schema_version": 1,
                         "entities": {"subscribe": ["binary_sensor.*"]},
                         **({"services": {"call": services}} if services else {})}}))
    approve_as_experimenter(directory)
    return directory


def connect(mediator: Mediator, domain: str, directory: Path) -> SandboxChannel:
    ours, theirs = Channel.pair()
    mediator.register(domain, Channel(ours), component=directory)
    return SandboxChannel(theirs.detach())


def ask(mediator: Mediator, channel: SandboxChannel, request: dict) -> dict:
    answer: dict = {}

    def send() -> None:
        try:
            answer.update(channel.request(request))
        except (ConnectionError, OSError) as err:
            answer["error"] = str(err)
    thread = threading.Thread(target=send)
    thread.start()
    deadline = time.monotonic() + 30
    while thread.is_alive() and time.monotonic() < deadline:
        mediator.serve(timeout=0.05, until=time.monotonic() + 0.05)
    thread.join(timeout=1)
    return answer


def last_line(path: Path) -> str:
    return path.read_text().splitlines()[-1]


def main() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        # Amendment 1: "one" is granted a service, so a refused call reaches the reason that
        # quotes its target ("... matches no clause"), which R2b is about.
        one, two = component(root, "one", ["light.turn_on"]), component(root, "two")
        platform = Platform()
        path = root / "log" / "decisions.jsonl"
        log = AuditLog(path=path)
        mediator = Mediator(policy=ActingPolicy({}, platform), log=log)
        sandbox = connect(mediator, "one", one)

        print("\nR1 — a refused subscribe for a 900,000-character name\n")
        huge = "binary_sensor.g" + "a" * (900_000 - len("binary_sensor.g"))
        ask(mediator, sandbox, {"op": "entity.subscribe", "entity": huge})
        line = last_line(path)
        record = json.loads(line)
        check("the record is under 16 KiB", len(line) < 16 * KIB, f"{len(line):,} bytes")
        target = record.get("target")
        check("its target is a prefix, the length and the digest",
              isinstance(target, dict) and target.get("length") == len(huge)
              and target.get("sha256") == hashlib.sha256(huge.encode()).hexdigest()
              and huge.startswith(str(target.get("prefix"))),
              str(target)[:100] if isinstance(target, dict) else f"a {type(target).__name__}")

        print("\nR2 — a refused service call for a 500,000-character service\n")
        service = "light." + "x" * 500_000
        ask(mediator, sandbox, {"op": "service.call", "service": service, "data": {}})
        line = last_line(path)
        record = json.loads(line)
        check("the record is under 16 KiB", len(line) < 16 * KIB, f"{len(line):,} bytes")
        check("its reason is at most 1,100 characters", len(str(record.get("reason"))) <= 1100,
              f"{len(str(record.get('reason'))):,} characters")

        # Amendment 1: a request whose claimed identity is huge, which R7 is about.
        ask(mediator, sandbox, {"op": "entity.read", "entity": "lock.front_door",
                                "integration": "z" * 500_000})

        print("\nR3, R4 — controls\n")
        ask(mediator, sandbox, {"op": "entity.read", "entity": "lock.front_door"})
        record = json.loads(last_line(path))
        check("(control) an ordinary refusal records its target exactly",
              record.get("target") == "lock.front_door"
              and record.get("requested") == {"entity": "lock.front_door"}
              and record.get("reason") == "nothing is declared at /permissions/entities/read",
              f"{record.get('target')} · {record.get('reason')}")
        edge = "binary_sensor." + "b" * (1024 - len("binary_sensor."))
        ask(mediator, sandbox, {"op": "entity.subscribe", "entity": edge})
        record = json.loads(last_line(path))
        check("(control) a 1,024-character name is recorded exactly",
              record.get("target") == edge, f"{type(record.get('target')).__name__}")

        print("\nR5 — huge refusals as fast as they are answered\n")
        other = connect(mediator, "two", two)
        sent = {"n": 0}

        def flood() -> None:
            try:
                for i in range(1, 501):
                    other.request({"op": "entity.subscribe",
                                   "entity": f"binary_sensor.f{i}" + "c" * 900_000})
                    sent["n"] = i
            except (ConnectionError, OSError) as err:
                sent["stopped"] = str(err)
        thread = threading.Thread(target=flood)
        thread.start()
        started = time.monotonic()
        while thread.is_alive() and time.monotonic() - started < 120:
            mediator.serve(timeout=0.05, until=time.monotonic() + 0.1)
        thread.join(timeout=5)
        size = path.stat().st_size
        check("the sandbox is cut off", "two" in mediator.cut_off,
              f"after {sent['n']} sent, {time.monotonic() - started:.1f} s")
        check("and the whole log is under 5 MB", size < 5 * 1024 * KIB, f"{size:,} bytes")

        print("\nR6, R7 — the record as a whole\n")
        problems = reconcile(mediator.audit, log.records()) + [str(b) for b in log.verify()]
        check("(control) the chain verifies and reconciles with memory", not problems,
              "; ".join(problems[:2]))
        longest = max((len(str(m.get(f) or "")) for m in mediator.audit
                       for f in ("reason", "claimed_identity")), default=0)
        check("every in-memory reason and claimed identity is at most 1,100 characters",
              longest <= 1100, f"longest {longest:,}")

    print(f"\n{sum(results)}/{len(results)} checks passed")
    return 0 if results and all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
