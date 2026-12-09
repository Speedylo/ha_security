"""The mediator must not wait on (A)'s socket after a request has already read it (9 Dec 2026).

Found by the subscription-growth diagnosis (`experiments/subscription_growth/diagnose/`, commit
c2a424f): with a grower and a neighbour on one mediator, `platform.pump()` blocked for 30,014 ms
and the mediator stopped with `PlatformLost`. Prediction:
`experiments/pump_stale_readiness/PREDICTION.md`.

The case: one `select()` pass reports both (A)'s socket and a sandbox's request. If the request is
handled first, its call to (A) reads everything (A) had sent, including what made the socket
readable. `pump()` then reads a socket that is empty and waits for the connection's timeout.

(A) here is a stand-in WebSocket server in this process, speaking the few commands
`RealPlatform` sends, so the order of the two events can be set rather than waited for. Its
timeout is cut from 30 s to 3 s, which changes how long a stall lasts and nothing else.

    K1   the request arrives before (A)'s change, both pending before the mediator looks:
         the mediator answers it, does not wait on (A), and is still serving
    K2   the change (A) sent is not lost: it reaches the subscribed sandbox as a push
    K3   the same with the order reversed, (A)'s change first (the order that always worked)
    K4   a second sandbox's read is answered afterwards (the mediator serves everyone still)

Run:  python3 -m confine.selftest_pump
"""

from __future__ import annotations

import base64
import hashlib
import json
import select
import socket
import struct
import sys
import tempfile
import threading
import time
from pathlib import Path

from .audit import AuditLog
from .mediator import Mediator
from .platform import ActingPolicy
from .real_platform import RealPlatform
from .selftest_push import Sandbox, component
from .ws import GUID

SENSOR = "sensor.pump_test"
STALL_LIMIT = 3.0       # RealPlatform's 30 s, shortened for the test
results: list[bool] = []


def check(claim: str, condition: bool, detail: str = "") -> None:
    results.append(condition)
    print(f"{'  ok  ' if condition else '  FAIL'}  {claim}{f'  — {detail}' if detail else ''}")


def server_frame(message: dict) -> bytes:
    """A server's text frame: unmasked, as RFC 6455 §5.1 requires of a server."""
    payload = json.dumps(message).encode()
    n = len(payload)
    head = bytes([0x81]) + (bytes([n]) if n < 126 else
                            bytes([126]) + struct.pack(">H", n) if n < 1 << 16 else
                            bytes([127]) + struct.pack(">Q", n))
    return head + payload


class StandIn:
    """Just enough of (A)'s WebSocket API for `RealPlatform` to connect, read and subscribe."""

    def __init__(self) -> None:
        self.listener = socket.create_server(("127.0.0.1", 0))
        self.port = self.listener.getsockname()[1]
        self.conn: socket.socket | None = None
        self.subscription: int | None = None
        self.state = "21.5"
        self.send_lock = threading.Lock()
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def send(self, message: dict) -> None:
        with self.send_lock:
            assert self.conn is not None
            self.conn.sendall(server_frame(message))

    def change(self, value: str) -> None:
        """A state change in (A), pushed on the sandbox-side subscription."""
        self.state = value
        self.send({"id": self.subscription, "type": "event",
                   "event": {"c": {SENSOR: {"+": {"s": value}}}}})

    def _run(self) -> None:
        conn, _ = self.listener.accept()
        self.conn = conn
        request = b""
        while b"\r\n\r\n" not in request:
            request += conn.recv(4096)
        key = next(line.split(b":", 1)[1].strip().decode()
                   for line in request.split(b"\r\n") if line.lower().startswith(b"sec-websocket-key"))
        accept = base64.b64encode(hashlib.sha1((key + GUID).encode()).digest()).decode()
        conn.sendall(("HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\n"
                      f"Connection: Upgrade\r\nSec-WebSocket-Accept: {accept}\r\n\r\n").encode())
        self.send({"type": "auth_required"})
        buf = bytearray()
        while True:
            try:
                data = conn.recv(65536)
            except OSError:
                return
            if not data:
                return
            buf += data
            while (frame := self._client_frame(buf)) is not None:
                opcode, payload = frame
                if opcode == 0x8:          # the client's close
                    return
                if opcode == 0x1:
                    self._answer(json.loads(payload))

    @staticmethod
    def _client_frame(buf: bytearray) -> tuple[int, bytes] | None:
        if len(buf) < 2:
            return None
        n, at = buf[1] & 0x7F, 2
        if n == 126:
            if len(buf) < 4:
                return None
            n, at = struct.unpack(">H", buf[2:4])[0], 4
        elif n == 127:
            if len(buf) < 10:
                return None
            n, at = struct.unpack(">Q", buf[2:10])[0], 10
        if len(buf) < at + 4 + n:
            return None
        mask = buf[at:at + 4]
        payload = bytes(b ^ mask[i % 4] for i, b in enumerate(buf[at + 4:at + 4 + n]))
        opcode = buf[0] & 0x0F
        del buf[:at + 4 + n]
        return opcode, payload

    def _answer(self, message: dict) -> None:
        kind, ident = message.get("type"), message.get("id")
        if kind == "auth":
            self.send({"type": "auth_ok"})
            return
        result: object = None
        if kind == "get_config":
            result = {"state": "RUNNING"}
        elif kind == "config/entity_registry/list":
            result = []
        elif kind == "get_states":
            result = [{"entity_id": SENSOR, "state": self.state, "attributes": {}}]
        self.send({"id": ident, "type": "result", "success": True, "result": result})
        if kind == "subscribe_entities":
            self.subscription = ident
            self.send({"id": ident, "type": "event",
                       "event": {"a": {SENSOR: {"s": self.state, "a": {}}}}})

    def close(self) -> None:
        for sock in (self.conn, self.listener):
            if sock is not None:
                sock.close()


def serve(mediator: Mediator, seconds: float) -> tuple[float, str | None]:
    """Serve for `seconds`; return how long it took and what stopped it, if anything did."""
    t = time.monotonic()
    try:
        mediator.serve(timeout=0.05, until=time.monotonic() + seconds)
    except Exception as err:  # noqa: BLE001 — what stops the mediator is the result
        return time.monotonic() - t, f"{type(err).__name__}: {err}"[:200]
    return time.monotonic() - t, None


def pending(sock: socket.socket) -> bool:
    return bool(select.select([sock], [], [], 0)[0])


def case(label: str, request_first: bool) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        stand_in = StandIn()
        platform = RealPlatform("127.0.0.1", stand_in.port, token="selftest")
        platform.ws.sock.settimeout(STALL_LIMIT)
        mediator = Mediator(policy=ActingPolicy({}, platform),
                            log=AuditLog(path=root / "audit" / "decisions.jsonl"))
        mediator.attach_platform(platform)
        watcher = Sandbox(mediator, "watcher", component(root, "watcher", [SENSOR]))
        other = Sandbox(mediator, "other", component(root, "other", [SENSOR]))
        try:
            granted = watcher.ask({"op": "entity.subscribe", "entity": SENSOR})
            serve(mediator, 0.3)               # the initial states, applied
            watcher.drain()
            watcher.received.clear()
            if not granted.get("ok"):
                check(f"{label}: setup, the subscription is granted", False, str(granted))
                return

            # Both events pending before the mediator looks, in the order the case names.
            answers: list[dict] = []
            asker = threading.Thread(
                target=lambda: answers.append(
                    other.channel.request({"op": "entity.read", "entity": SENSOR})),
                daemon=True)
            if request_first:
                asker.start()
                other_end = next(c.sock for i, c in mediator._by_fd.values() if i == "other")
                while not pending(other_end):
                    time.sleep(0.005)
                stand_in.change("22.0")
            else:
                stand_in.change("22.0")
                time.sleep(0.05)
                asker.start()
            deadline = time.monotonic() + 2
            while not pending(platform.ws.sock) and time.monotonic() < deadline:
                time.sleep(0.005)
            time.sleep(0.05)

            took, error = serve(mediator, 0.5)
            asker.join(timeout=STALL_LIMIT + 2)
            check(f"{label}: the read is answered and the mediator does not wait on (A)",
                  error is None and took < 1.5 and len(answers) == 1
                  and answers[0].get("ok") is True,
                  f"served {took:.2f} s, error={error}, answers={answers}")
            watcher.drain()
            seen = [(m["entity"], m["state"]) for m in watcher.received]
            check(f"{label}: (A)'s change reaches the subscribed sandbox",
                  (SENSOR, "22.0") in seen, f"pushes={seen}")
            if error is None:
                server = threading.Thread(target=serve, args=(mediator, 0.5), daemon=True)
                server.start()
                again = watcher.channel.request({"op": "entity.read", "entity": SENSOR})
                server.join()
                check(f"{label}: the mediator still serves another sandbox afterwards",
                      again.get("ok") is True, str(again))
            else:
                check(f"{label}: the mediator still serves another sandbox afterwards", False,
                      "the mediator had stopped")
        finally:
            platform.close()
            stand_in.close()


def main() -> int:
    print("\nK1, K2, K4 — the request first, then (A)'s change\n")
    case("request first", request_first=True)
    print("\nK3 — (A)'s change first, then the request\n")
    case("change first", request_first=False)
    print(f"\n{sum(results)}/{len(results)} checks passed")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
