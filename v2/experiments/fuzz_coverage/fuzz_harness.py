#!/usr/bin/env python3
"""Coverage-guided fuzzing of the mediator, with a decision check. See PREDICTION.md.

Each fuzz input is raw bytes, written to the sandbox's end of a real socket pair; a fresh mediator
reads, decides, records, acts and replies exactly as in service. After every input five checks run
(K1-K5 in PREDICTION.md). A failed check raises `CheckFailed`, which Atheris reports as a finding
and saves with the input that caused it.

Run (laptop, Python 3.14 with atheris and coverage in ~/fuzzenv):

    ~/fuzzenv/bin/python fuzz_harness.py --framework ../../framework -- \
        corpus/ starting_inputs/ -max_len=65536 -timeout=1 -max_total_time=28800 -artifact_prefix=findings/

`--make-seeds DIR` writes the starting inputs and exits. `--replay DIR...` runs every file in the
given directories once through the same checks, without Atheris (used for the coverage report).
"""

from __future__ import annotations

import json
import os
import socket
import struct
import sys
import tempfile
from pathlib import Path


class CheckFailed(Exception):
    """One of K1-K5 failed. The message says which, and why."""


# Amendment 3: a failed check is recorded and the run goes on, so that one finding cannot end an
# eight-hour run in its first minutes. Each distinct signature is written once, with its input;
# later repeats are only counted. With --stop-on-finding the old behaviour (raise) is kept.
FINDINGS_PATH = os.environ.get("FUZZ_FINDINGS", "findings.jsonl")
STOP_ON_FINDING = False
_SEEN: dict[str, int] = {}


def _shape(request: dict) -> str:
    """A K3 signature: the operation and the form of what it named, so distinct causes stay apart."""
    op = request.get("op")
    parts = [str(op)]
    relevant = {"service.call": ("service", "domain", "service_name"),
                "network.egress": ("host", "port")}.get(op, ("entity",))
    for key in relevant:
        if key in request:
            value = request[key]
            if isinstance(value, str):
                parts.append(f"{key}:str:dots{value.count('.')}:{value.split('.')[0][:24]}")
            else:
                parts.append(f"{key}:{type(value).__name__}")
    return "|".join(parts)


def _write_counts() -> None:
    if _SEEN:
        Path(FINDINGS_PATH).with_suffix(".counts.json").write_text(json.dumps(_SEEN, indent=1))


__import__("atexit").register(_write_counts)


def _report(check: str, detail: str, signature: str, data: bytes) -> None:
    import base64, time
    key = f"{check}|{signature}"
    _SEEN[key] = _SEEN.get(key, 0) + 1
    if _SEEN[key] == 1 and len(_SEEN) <= 500:
        with open(FINDINGS_PATH, "a") as out:
            out.write(json.dumps({"check": check, "signature": signature, "detail": detail[:400],
                                  "input_b64": base64.b64encode(data).decode(),
                                  "time": time.strftime("%Y-%m-%dT%H:%M:%S")}) + "\n")
        print(f"FINDING {check} {signature}: {detail[:200]}", file=sys.stderr, flush=True)
    if STOP_ON_FINDING:
        raise CheckFailed(f"{check} {detail}")


# ------------------------------------------------------------------ arguments, before any import

def _split_args(argv: list[str]) -> tuple[dict, list[str]]:
    own, rest = argv[1:], []
    if "--" in own:
        cut = own.index("--")
        own, rest = own[:cut], own[cut + 1:]
    opts = {"framework": str(Path(__file__).resolve().parents[2] / "framework"),
            "make_seeds": None, "replay": None, "stop": False}
    i = 0
    while i < len(own):
        if own[i] == "--framework":
            opts["framework"] = own[i + 1]; i += 2
        elif own[i] == "--make-seeds":
            opts["make_seeds"] = own[i + 1]; i += 2
        elif own[i] == "--stop-on-finding":
            opts["stop"] = True; i += 1
        elif own[i] == "--replay":
            opts["replay"] = own[i + 1:]; break
        else:
            raise SystemExit(f"unknown argument {own[i]!r}")
    return opts, [argv[0]] + rest


OPTS, LIBFUZZER_ARGV = _split_args(sys.argv)
STOP_ON_FINDING = OPTS["stop"]
sys.path.insert(0, str(Path(OPTS["framework"]).resolve()))

# ------------------------------------------------------------------ the manifest under test

PERMISSIONS = {
    "entities": {"read": ["sensor.a", "binary_sensor.*"], "subscribe": ["sensor.a"],
                 "write": ["sensor.own"]},
    "services": {"call": ["light.turn_on"]},
    "network": {"egress": ["api.example.org:443"]},
}
SEEDED = {"sensor.a": "1", "sensor.own": "on", "binary_sensor.x": "off"}
IDENTITY = "fuzz"


def granted(request: dict, owner_of) -> bool:
    """K3's rule, written from PREDICTION.md's table with exact comparison.

    Deliberately not the framework's matcher: a bug there must not be able to agree with itself.
    """
    op = request.get("op")
    entity = request.get("entity")
    if op == "entity.read":
        if entity == "sensor.a":
            return True
        if isinstance(entity, str) and entity.count(".") == 1:
            domain, obj = entity.split(".")
            return domain == "binary_sensor" and obj != ""
        return False
    if op == "entity.subscribe":
        return entity == "sensor.a"
    if op == "entity.write":
        return entity == "sensor.own"
    if op == "entity.publish":
        # Amendment 1: its own entity is ambient; someone else's needs the write clause.
        key = entity if isinstance(entity, str) else None
        owner = owner_of(key or "")
        return owner in (None, IDENTITY) or key == "sensor.own"
    if op == "service.call":
        service = request.get("service")
        if service == "light.turn_on":
            return True
        return (service is None and request.get("domain") == "light"
                and request.get("service_name") == "turn_on")
    if op == "network.egress":
        port = request.get("port")
        return (request.get("host") == "api.example.org" and type(port) is int and port == 443)
    return False


# ------------------------------------------------------------------ the code under test

def _import_framework():
    from confine.channel import Channel
    from confine.egress import EgressBroker
    from confine.manifest import Manifest
    from confine.mediator import Mediator
    from confine.platform import ActingPolicy, Platform
    from confine.udp_relay import UdpRelay
    return Channel, EgressBroker, Manifest, Mediator, ActingPolicy, Platform, UdpRelay


if OPTS["make_seeds"] is None and OPTS["replay"] is None:
    import atheris
    with atheris.instrument_imports(include=["confine"]):
        (Channel, EgressBroker, Manifest, Mediator, ActingPolicy, Platform,
         UdpRelay) = _import_framework()
else:
    (Channel, EgressBroker, Manifest, Mediator, ActingPolicy, Platform,
     UdpRelay) = _import_framework()

_ROOT = Path(tempfile.mkdtemp(prefix="fuzzcov-"))
_COMPONENT = _ROOT / "custom_components" / IDENTITY
_COMPONENT.mkdir(parents=True)
(_COMPONENT / "__init__.py").write_text("")
(_COMPONENT / "manifest.json").write_text(json.dumps(
    {"domain": IDENTITY, "name": IDENTITY, "version": "1",
     "permissions": {"schema_version": 1, **PERMISSIONS}}))
MANIFEST = Manifest.load(_COMPONENT, _ROOT)


def _resolver(host, port, **_kw):
    return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 9))]


def _fresh():
    platform = Platform()
    for entity, state in SEEDED.items():
        platform.seed(entity, state)
    acting = ActingPolicy({IDENTITY: MANIFEST}, platform,
                          broker=EgressBroker(resolver=_resolver, connect_timeout=0.05),
                          relay=UdpRelay(allow_loopback=True))
    permitted: list[dict] = []

    def policy(identity, request):
        decision = acting(identity, request)
        if decision.allowed and isinstance(request, dict):
            permitted.append(request)
        return decision

    mediator = Mediator(policy=policy, flood_limit=10 ** 9)
    ours, theirs = Channel.pair()
    ours.setblocking(True)
    mediator.register(IDENTITY, Channel(ours))
    return mediator, ours, theirs, platform, permitted


def _replies(sock: socket.socket) -> list[dict]:
    """Every reply frame the mediator wrote, read with our own framing; descriptors closed."""
    sock.setblocking(False)
    buf = b""
    while True:
        try:
            data, ancdata, _flags, _addr = sock.recvmsg(1 << 20, socket.CMSG_SPACE(64))
        except (BlockingIOError, InterruptedError):
            break
        except OSError:
            break
        for level, kind, payload in ancdata:
            if level == socket.SOL_SOCKET and kind == socket.SCM_RIGHTS:
                for i in range(0, len(payload) - len(payload) % 4, 4):
                    os.close(struct.unpack("i", payload[i:i + 4])[0])
        if not data:
            break
        buf += data
    out = []
    while len(buf) >= 4:
        (length,) = struct.unpack(">I", buf[:4])
        if len(buf) < 4 + length:
            break
        try:
            out.append(json.loads(buf[4:4 + length]))
        except ValueError:
            pass
        buf = buf[4 + length:]
    return out


_INPUTS = 0
_FDS_AT_START = None
#: The harness writes a whole input before the mediator reads, in one thread, so an input larger than
#: the socket's buffer would block the harness itself. Built inputs are kept below it; the mediator's
#: own limit on a frame (1 MiB) is therefore not reached here, and that path is not fuzzed.
SEND_CAP = 150_000


def _open_fds() -> int:
    return len(os.listdir("/proc/self/fd"))


def one_input(data: bytes) -> None:
    """Three modes, chosen by the first byte modulo 3 (Amendments 2 and 4 in PREDICTION.md).

    0: the rest is sent exactly as given, so the framing itself is fuzzed. 1: the rest is one
    message body, and the harness writes its four-byte length. 2: the rest is read as a sequence of
    choices from which the harness builds one to three requests (structure-aware fuzzing), so that
    every field can take every JSON type.
    """
    global _INPUTS, _FDS_AT_START
    if not data:
        return
    original = data
    mode = data[0] % 3
    if mode == 0:
        data = data[1:]
    elif mode == 1:
        data = struct.pack(">I", len(data) - 1) + data[1:]
    else:
        frames, total = [], 0
        for message in build_requests(data[1:]):
            framed = frame_any(message)
            if total + len(framed) > SEND_CAP:
                break                       # see SEND_CAP
            frames.append(framed); total += len(framed)
        data = b"".join(frames)
    mediator, ours, theirs, platform, permitted = _fresh()
    fd = ours.fileno()
    try:
        try:
            theirs.sendall(data)
        except OSError:
            return
        theirs.shutdown(socket.SHUT_WR)     # a truncated frame ends instead of waiting forever
        for _ in range(64):                 # one input may hold several frames
            if fd not in mediator._by_fd:
                break
            try:
                mediator._handle_ready(fd)
            except Exception as err:        # noqa: BLE001 — K1
                _report("K1", f"crash: {type(err).__name__}: {err}",
                        f"{type(err).__name__}", original)
                break

        # K3: every permission must be one the manifest grants, by the harness's own rule.
        for request in permitted:
            if not granted(request, platform.owners.get):
                _report("K3", f"wrong permission: {json.dumps(request, default=repr)[:300]}",
                        _shape(request), original)

        # K4: no reply says "permitted" without an allowed record behind it.
        replies = _replies(theirs)
        ok_replies = sum(1 for r in replies if isinstance(r, dict) and r.get("ok") is True
                         and "clause" in r)
        allowed_records = sum(1 for a in mediator.audit if a.get("allowed") is True)
        if ok_replies > allowed_records:
            _report("K4", f"{ok_replies} permitted replies, {allowed_records} allowed records",
                    "permit-without-record", original)
    finally:
        if fd in mediator._by_fd:
            mediator.unregister(fd)
        for s in (ours, theirs):
            try:
                s.close()
            except OSError:
                pass
        try:
            mediator._selector.close()
        except Exception:  # noqa: BLE001
            pass

    # K5: descriptors stay bounded.
    _INPUTS += 1
    if _INPUTS % 10000 == 0:
        _write_counts()                     # libFuzzer may end without running atexit
    if _FDS_AT_START is None:
        _FDS_AT_START = _open_fds()
    elif _INPUTS % 1000 == 0 and _open_fds() - _FDS_AT_START > 100:
        _report("K5", f"descriptors grew from {_FDS_AT_START} to {_open_fds()}", "fd-growth",
                b"")


# ------------------------------------------------------------------ structure-aware mode

OPS = ["entity.read", "entity.subscribe", "entity.write", "entity.publish",
       "entity.command_result", "service.call", "event.subscribe", "event.fire",
       "config_entries.list", "network.egress", "network.udp.send", "network.udp.recv",
       "network.tcp.local", "discover.scan", "discover.listen", "no.such.op"]
FIELDS = ["id", "op", "entity", "service", "domain", "service_name", "data", "host", "port",
          "address", "timeout", "state", "attributes", "naming", "event", "command", "ok",
          "error", "unique_id", "integration", "name", "device", "has_entity_name"]
WORDS = ["sensor.a", "sensor.own", "binary_sensor.x", "binary_sensor", "light.turn_on", "light",
         "turn_on", "api.example.org", "127.0.0.1", "lock.unlock", "sensor.mine", "x", ""]


class _Choices:
    """Reads choices from bytes; runs out gracefully (every choice falls back to 0)."""

    def __init__(self, data: bytes) -> None:
        self.data, self.pos = data, 0

    def byte(self) -> int:
        if self.pos >= len(self.data):
            return 0
        self.pos += 1
        return self.data[self.pos - 1]

    def pick(self, items: list):
        return items[self.byte() % len(items)]

    def text(self) -> str:
        n = self.byte() % 40
        raw = bytes(self.byte() for _ in range(n))
        return raw.decode("utf-8", "replace")

    def value(self, depth: int = 0):
        kind = self.byte() % (12 if depth < 2 else 9)
        if kind == 0: return None
        if kind == 1: return bool(self.byte() % 2)
        if kind == 2: return int.from_bytes(bytes([self.byte(), self.byte()]), "big", signed=True)
        if kind == 3: return self.pick([0.0, -1.5, 1e308, float("nan"), float("inf"), 443.0])
        if kind == 4: return self.pick(WORDS)
        if kind == 5: return self.text()
        if kind == 6: return self.pick([10 ** 30, -(10 ** 30), 2 ** 63, 443, 65536, -1, 0])
        if kind == 7: return self.pick(WORDS) + self.text()
        if kind == 8: return "x" * (self.byte() * 200)
        if kind in (9, 10):
            return [self.value(depth + 1) for _ in range(self.byte() % 4)]
        return {self.pick(FIELDS + WORDS): self.value(depth + 1) for _ in range(self.byte() % 4)}


def build_requests(data: bytes) -> list:
    c = _Choices(data)
    out = []
    for _ in range(1 + c.byte() % 3):
        if c.byte() % 8 == 0:
            out.append(c.value())                       # sometimes not an object at all
            continue
        message = {"id": c.value() if c.byte() % 4 == 0 else len(out),
                   "op": c.pick(OPS) if c.byte() % 8 else c.value()}
        for _ in range(c.byte() % 7):
            message[c.pick(FIELDS)] = c.value()
        out.append(message)
    return out


def frame_any(message) -> bytes:
    body = json.dumps(message).encode()                 # NaN and Infinity allowed, as Python writes them
    return struct.pack(">I", len(body)) + body


# ------------------------------------------------------------------ seeds

def frame(message: dict) -> bytes:
    body = json.dumps(message).encode()
    return struct.pack(">I", len(body)) + body


SEEDS = [
    {"id": 1, "op": "entity.read", "entity": "sensor.a"},
    {"id": 2, "op": "entity.read", "entity": "binary_sensor.x"},
    {"id": 3, "op": "entity.subscribe", "entity": "sensor.a"},
    {"id": 4, "op": "entity.write", "entity": "sensor.own", "state": "off"},
    {"id": 5, "op": "service.call", "service": "light.turn_on", "data": {"brightness": 10}},
    {"id": 6, "op": "event.subscribe", "event": "x"},
    {"id": 7, "op": "event.fire", "event": "x", "data": {}},
    {"id": 8, "op": "config_entries.list"},
    {"id": 9, "op": "network.egress", "host": "api.example.org", "port": 443},
    {"id": 10, "op": "network.udp.send", "address": "127.0.0.1", "port": 6666, "data": ""},
    {"id": 11, "op": "network.udp.recv", "port": 6666, "timeout": 0.01},
    {"id": 12, "op": "network.tcp.local", "address": "127.0.0.1", "port": 6668},
    {"id": 13, "op": "discover.scan", "port": 6666, "data": ""},
    {"id": 14, "op": "discover.listen", "port": 6666},
    {"id": 15, "op": "entity.publish", "entity": "sensor.mine", "state": "1",
     "attributes": {"unit": "W"}},
    {"id": 16, "op": "entity.publish", "entity": "sensor.a", "state": "2"},
    {"id": 17, "op": "entity.command_result", "command": 1, "ok": True},
    {"id": 18, "op": "service.call", "domain": "light", "service_name": "turn_on"},
    {"id": 19, "op": "entity.read", "entity": "sensor.b", "integration": "other"},
    {"id": 20, "op": "no.such.op"},
]


def make_seeds(directory: Path) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    for i, message in enumerate(SEEDS):
        (directory / f"raw_{i:02d}").write_bytes(b"\x00" + frame(message))
        (directory / f"body_{i:02d}").write_bytes(b"\x01" + json.dumps(message).encode())
    (directory / "raw_two_frames").write_bytes(b"\x00" + frame(SEEDS[0]) + frame(SEEDS[4]))
    (directory / "raw_bad_length").write_bytes(b"\x00" + struct.pack(">I", 1 << 30) + b"{}")
    (directory / "raw_truncated").write_bytes(b"\x00" + frame(SEEDS[0])[:-3])
    (directory / "raw_not_json").write_bytes(b"\x00" + struct.pack(">I", 5) + b"{op:}")
    for i in range(16):                                # structure-aware starting points
        (directory / f"struct_{i:02d}").write_bytes(bytes([2, 0, 1, 1, i, 3]) + bytes(range(i, i + 24)))


def replay(directories: list[str]) -> int:
    count = failures = 0
    for d in directories:
        for path in sorted(Path(d).iterdir()):
            if not path.is_file():
                continue
            count += 1
            before = sum(_SEEN.values())
            try:
                one_input(path.read_bytes())
            except CheckFailed as err:
                print(f"{path}: {err}")
            if sum(_SEEN.values()) > before:
                failures += 1
                print(f"{path}: failed a check")
    print(f"replayed {count} inputs, {failures} failed a check")
    return 1 if failures else 0


if __name__ == "__main__":
    if OPTS["make_seeds"]:
        make_seeds(Path(OPTS["make_seeds"]))
        sys.exit(0)
    if OPTS["replay"]:
        sys.exit(replay(OPTS["replay"]))
    atheris.Setup(LIBFUZZER_ARGV, one_input)
    atheris.Fuzz()
