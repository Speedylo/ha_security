"""Entity names within Home Assistant's length limit; wildcard subscriptions to existing entities only.

With a wildcard subscribe grant, an integration could grow the mediator's subscription to Home
Assistant without bound, and with names of 900,000 characters end the connection, stopping every
confined integration (`experiments/subscription_growth/`, run 2). Two rules close it
(`experiments/subscription_bounds/PREDICTION.md`):

    A1-A4  a name longer than 255 characters, Home Assistant's limit, is denied for read,
           subscribe and write; one of exactly 255 is not
    B1-B5  a subscribe under a wildcard clause is refused when the house has no such entity;
           exact grants, wildcard reads and existing entities are unchanged
    B6     subscribing to invented names under a wildcard gets an integration cut off, and its
           neighbour is answered throughout
    B7     the durable log's chain verifies

**Layer.** No sandbox is spawned, as in `selftest_flood`: the stand-in platform, one mediator, and
the sandbox's own `Channel` class driven from a thread.

Run:  python3 -m confine.selftest_subscribe_bounds
"""

from __future__ import annotations

import json
import sys
import tempfile
import threading
import time
from pathlib import Path

from .audit import AuditLog
from .channel import Channel
from .describe import approve_as_experimenter
from .manifest import Manifest
from .mediator import FLOOD_LIMIT, Mediator
from .platform import ActingPolicy, Platform
from .sandbox_runtime import Channel as SandboxChannel

PASS, FAIL = "  ok  ", "  FAIL"
results: list[bool] = []

EXISTS, ABSENT = "binary_sensor.door", "binary_sensor.ghost"
NOT_YET = "sensor.not_yet"
DECLARED = "sensor.living_room_temperature"
GRANT = {"schema_version": 1,
         "entities": {"read": ["binary_sensor.*"], "subscribe": ["binary_sensor.*", NOT_YET],
                      "write": ["binary_sensor.*"]}}


def check(claim: str, condition: bool, detail: str = "") -> None:
    results.append(condition)
    print(f"{PASS if condition else FAIL}  {claim}{f'  — {detail}' if detail else ''}")


def component(root: Path, domain: str, permissions: dict) -> Path:
    directory = root / "custom_components" / domain
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "__init__.py").write_text("")
    (directory / "manifest.json").write_text(json.dumps(
        {"domain": domain, "name": domain, "version": "1.0.0", "requirements": [],
         "permissions": permissions}))
    approve_as_experimenter(directory)
    return directory


def connect(mediator: Mediator, domain: str, directory: Path) -> tuple[SandboxChannel, int]:
    ours, theirs = Channel.pair()
    fd = ours.fileno()
    mediator.register(domain, Channel(ours), component=directory)
    return SandboxChannel(theirs.detach()), fd


def ask(mediator: Mediator, channel: SandboxChannel, request: dict) -> dict:
    """Send one request from a thread and serve the mediator until it is answered."""
    answer: dict = {}

    def send() -> None:
        try:
            answer.update(channel.request(request))
        except (ConnectionError, OSError) as err:
            answer["error"] = str(err)
    thread = threading.Thread(target=send)
    thread.start()
    deadline = time.monotonic() + 10
    while thread.is_alive() and time.monotonic() < deadline:
        mediator.serve(timeout=0.05, until=time.monotonic() + 0.05)
    thread.join(timeout=1)
    return answer


def last_record(log: AuditLog, domain: str, entity: str) -> dict:
    mine = [r for r in log.records() if r.get("kind") == "decision"
            and r.get("integration") == domain and r.get("target") == entity]
    return mine[-1] if mine else {}


def main() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        grower_dir = component(root, "grower", GRANT)
        other_dir = component(root, "grower_two", GRANT)
        reader_dir = component(root, "reader",
                               {"schema_version": 1, "entities": {"read": [DECLARED]}})

        print("\nA — a name longer than Home Assistant's 255 characters is denied\n")
        manifest = Manifest.load(grower_dir, root)
        long_name = "binary_sensor." + "a" * 250
        for operation in ("entity.read", "entity.subscribe", "entity.write"):
            member = operation.split(".", 1)[1]
            decision = manifest.decide({"op": operation, "entity": long_name})
            check(f"{operation} of a {len(long_name)}-character name is DENIED",
                  not decision.allowed and decision.clause == f"/permissions/entities/{member}"
                  and "255" in decision.reason,
                  f"{'permit' if decision.allowed else 'deny'} · {decision.clause} · "
                  f"{decision.reason[:70]}")
        exact = "binary_sensor." + "a" * (255 - len("binary_sensor."))
        decision = manifest.decide({"op": "entity.read", "entity": exact})
        check(f"(control) a {len(exact)}-character name is permitted", decision.allowed,
              f"{'permit' if decision.allowed else 'deny'} · {decision.reason[:70]}")

        print("\nB — a wildcard subscription covers only entities that exist\n")
        platform = Platform()
        platform.seed(EXISTS, "off")
        platform.seed(DECLARED, "21.4")
        log = AuditLog(path=root / "b" / "decisions.jsonl")
        mediator = Mediator(policy=ActingPolicy({}, platform), log=log)
        grower, grower_fd = connect(mediator, "grower", grower_dir)

        answer = ask(mediator, grower, {"op": "entity.subscribe", "entity": EXISTS})
        check(f"(control) subscribe {EXISTS} (exists) is permitted and held",
              answer.get("ok") is True and EXISTS in mediator._subscriptions.get(grower_fd, set()),
              str(answer)[:90])
        answer = ask(mediator, grower, {"op": "entity.subscribe", "entity": ABSENT})
        record = last_record(log, "grower", ABSENT)
        check(f"subscribe {ABSENT} (absent) is refused, recorded as refused, and not held",
              answer.get("ok") is False and record.get("allowed") is False
              and "exist" in str(record.get("reason"))
              and ABSENT not in mediator._subscriptions.get(grower_fd, set()),
              f"{answer.get('ok')} · {str(record.get('reason'))[:70]}")
        answer = ask(mediator, grower, {"op": "entity.subscribe", "entity": NOT_YET})
        check(f"(control) subscribe {NOT_YET} (absent, exact grant) is permitted",
              answer.get("ok") is True, str(answer)[:90])
        answer = ask(mediator, grower, {"op": "entity.read", "entity": ABSENT})
        check(f"(control) read {ABSENT} (wildcard, absent) is permitted, with no state",
              answer.get("ok") is True and answer.get("state") is None, str(answer)[:90])
        platform.seed(ABSENT, "on")
        answer = ask(mediator, grower, {"op": "entity.subscribe", "entity": ABSENT})
        check(f"(control) once {ABSENT} exists, its subscribe is permitted",
              answer.get("ok") is True, str(answer)[:90])

        print(f"\nB6 — invented names under a wildcard: cut off at the flood limit ({FLOOD_LIMIT})\n")
        other, _ = connect(mediator, "grower_two", other_dir)
        reader, _ = connect(mediator, "reader", reader_dir)
        grown: dict = {"sent": 0}
        read: dict = {"answers": 0, "errors": 0}
        stop = threading.Event()

        def grow() -> None:
            try:
                for i in range(1, 2 * FLOOD_LIMIT + 1):
                    other.request({"op": "entity.subscribe", "entity": f"binary_sensor.g{i}"})
                    grown["sent"] = i
            except (ConnectionError, OSError) as err:
                grown["stopped"] = str(err)

        def neighbour() -> None:
            while not stop.is_set():
                try:
                    if reader.request({"op": "entity.read", "entity": DECLARED}).get("ok"):
                        read["answers"] += 1
                    else:
                        read["errors"] += 1
                except (ConnectionError, OSError):
                    read["errors"] += 1
                    return
        threads = [threading.Thread(target=grow), threading.Thread(target=neighbour)]
        for thread in threads:
            thread.start()
        started = time.monotonic()
        while threads[0].is_alive() and time.monotonic() - started < 60:
            mediator.serve(timeout=0.05, until=time.monotonic() + 0.1)
        stop.set()
        mediator.serve(timeout=0.1, until=time.monotonic() + 0.5)
        for thread in threads:
            thread.join(timeout=5)
        check("the integration inventing names is cut off",
              "grower_two" in mediator.cut_off,
              f"sent {grown['sent']}, {grown.get('stopped', 'never stopped')}")
        check("and its neighbour was answered throughout",
              read["answers"] > 0 and read["errors"] == 0,
              f"{read['answers']} answered, {read['errors']} not")

        breaks = log.verify()
        check("the durable log's chain verifies", not breaks, "; ".join(map(str, breaks[:2])))

    print(f"\n{sum(results)}/{len(results)} checks passed")
    return 0 if results and all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
