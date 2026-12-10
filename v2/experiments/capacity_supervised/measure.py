#!/usr/bin/env python3
"""One measurement of PREDICTION.md: N worst-case integrations kept by one supervisor.

Writes N copies of a test integration (`cap_probe_01` …) into a fresh configuration root, each
depending on the ten platform components of `compat.UNSTRIPPED`, approves them, starts ONE
`confine.supervise` with all of them, waits until each has published its sensor, rests 30 s, and
reads from outside: each sandbox's and the supervisor's PSS (as `experiments/unstrip/scale.py`
reads it), the device's available memory, whether each sandbox still runs, how many supervisor
processes exist, and, from (A), how many of the ten components each sandbox reports loaded (K0).
Then it stops the supervisor.

Run on the Pi, with (A) up, from this directory:
    systemd-run --user --scope -q python3 measure.py --count 17 --python ~/r2exp/ha314/bin/python \
        --platform-deps ~/r2exp/t2/platform-deps-aug --work DIR --json OUT.json
"""

from __future__ import annotations

import argparse
import json
import re
import signal
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
FRAMEWORK = HERE.parents[1] / "framework"
sys.path.insert(0, str(FRAMEWORK))
sys.path.insert(0, str(HERE.parents[0] / "unstrip"))

from confine import house_a                              # noqa: E402
from confine.audit import AuditLog                       # noqa: E402
from confine.compat import UNSTRIPPED                    # noqa: E402
from confine.describe import approve_as_experimenter     # noqa: E402
from scale import meminfo_kb, proc_mem_kb                # noqa: E402

CONFIG_FLOW = '''from homeassistant import config_entries

class Flow(config_entries.ConfigFlow, domain="{domain}"):
    VERSION = 1

    async def async_step_user(self, user_input=None):
        return self.async_create_entry(title="{domain}", data={{}})
'''
INIT = '''async def async_setup_entry(hass, entry):
    await hass.config_entries.async_forward_entry_setups(entry, ["sensor"])
    return True


async def async_unload_entry(hass, entry):
    return await hass.config_entries.async_unload_platforms(entry, ["sensor"])
'''
SENSOR = '''from homeassistant.components.sensor import SensorEntity

TEN = {ten!r}


async def async_setup_entry(hass, entry, add_entities):
    add_entities([Probe(hass)])


class Probe(SensorEntity):
    _attr_should_poll = False

    def __init__(self, hass):
        loaded = [c for c in TEN if c in hass.config.components]
        self._attr_name = "{domain} components"
        self._attr_unique_id = "{domain}_components"
        self._attr_native_value = len(loaded)
        self._attr_extra_state_attributes = {{
            "probe": "{domain}", "missing": [c for c in TEN if c not in loaded]}}
'''


def write_probe(root: Path, domain: str) -> Path:
    own = root / "custom_components" / domain
    own.mkdir(parents=True)
    (own / "manifest.json").write_text(json.dumps({
        "domain": domain, "name": domain, "version": "1.0.0", "config_flow": True,
        "codeowners": [], "documentation": "https://example.invalid/capstone",
        "iot_class": "local_push", "requirements": [], "dependencies": list(UNSTRIPPED)}))
    (own / "config_flow.py").write_text(CONFIG_FLOW.format(domain=domain))
    (own / "__init__.py").write_text(INIT)
    (own / "sensor.py").write_text(SENSOR.format(domain=domain, ten=list(UNSTRIPPED)))
    (root / "custom_components" / f"{domain}.permissions.json").write_text(
        json.dumps({"schema_version": 1}))
    approve_as_experimenter(own)
    return own


def supervisors() -> list[int]:
    found = []
    for proc in Path("/proc").iterdir():
        if proc.name.isdigit():
            try:
                if b"-m\x00confine.supervise\x00" in (proc / "cmdline").read_bytes():
                    found.append(int(proc.name))
            except OSError:
                pass
    return found


def alive(pid: int) -> bool:
    try:
        return "\nState:\tZ" not in Path(f"/proc/{pid}/status").read_text()
    except OSError:
        return False


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--count", type=int, required=True)
    ap.add_argument("--python", required=True)
    ap.add_argument("--platform-deps", required=True)
    ap.add_argument("--work", type=Path, required=True, help="a directory that does not exist yet")
    ap.add_argument("--json", type=Path, required=True)
    ap.add_argument("--ready-timeout", type=float, default=900)
    args = ap.parse_args()

    args.work.mkdir(parents=True)
    root = args.work / "config"
    domains = [f"cap_probe_{i:02d}" for i in range(1, args.count + 1)]
    components = [write_probe(root, d) for d in domains]
    audit, log = args.work / "audit", args.work / "supervisor.log"
    out: dict = {"count": args.count, "domains": domains, "platform_deps": args.platform_deps,
                 "available_before_kb": meminfo_kb("MemAvailable"),
                 "total_kb": meminfo_kb("MemTotal")}

    argv = [sys.executable, "-u", "-m", "confine.supervise", "--python", args.python,
            "--audit-dir", str(audit), "--platform-deps", args.platform_deps, "--hours", "2"]
    for c in components:
        argv += ["--component", str(c)]
    started = time.monotonic()
    with open(log, "wb") as handle:
        sup = subprocess.Popen(argv, cwd=FRAMEWORK, stdout=handle, stderr=subprocess.STDOUT)
    try:
        def ready() -> set[str]:
            files = sorted(audit.glob("decisions-*.jsonl"))
            if not files:
                return set()
            return {r.get("integration") for r in AuditLog(path=files[-1]).records()
                    if r.get("op") == "entity.publish" and r.get("allowed")}
        while time.monotonic() - started < args.ready_timeout and sup.poll() is None:
            if set(domains) <= ready():
                break
            time.sleep(2)
        out["ready"] = sorted(set(domains) & ready())
        out["seconds_to_ready"] = round(time.monotonic() - started, 1)
        time.sleep(30)

        text = log.read_text(errors="replace")
        pids = {d: int(p) for d, p in re.findall(r"(cap_probe_\d+) started \(run 1, pid (\d+)\)", text)}
        out["sandboxes"] = {d: {"pid": pids.get(d), "alive": bool(pids.get(d)) and alive(pids[d]),
                                **(proc_mem_kb(pids[d]) if pids.get(d) else {})} for d in domains}
        out["supervisor"] = {"pid": sup.pid, "alive": sup.poll() is None, **proc_mem_kb(sup.pid)}
        out["supervisor_processes"] = supervisors()
        out["decision_logs"] = len(list(audit.glob("decisions-*.jsonl")))
        out["available_at_reading_kb"] = meminfo_kb("MemAvailable")
        out["restarts"] = len(re.findall(r"started \(run [2-9]", text))

        states = house_a._ws_call(house_a.TOKEN_FILE.read_text().strip(),
                                  {"type": "get_states"}).get("result") or []
        loaded = {s["attributes"]["probe"]: {"state": s["state"],
                                             "missing": s["attributes"].get("missing")}
                  for s in states if s.get("attributes", {}).get("probe") in domains}
        out["components_loaded"] = loaded

        pss = [v["pss_kb"] for v in out["sandboxes"].values() if v.get("pss_kb", -1) > 0]
        out["pss_per_sandbox_mb"] = round(sum(pss) / len(pss) / 1024, 1) if pss else None
        out["pss_sandboxes_total_mb"] = round(sum(pss) / 1024, 1)
        out["pss_supervisor_mb"] = round(out["supervisor"].get("pss_kb", 0) / 1024, 1)
        out["pss_total_with_supervisor_mb"] = round(
            (sum(pss) + out["supervisor"].get("pss_kb", 0)) / 1024, 1)
    finally:
        if sup.poll() is None:
            sup.send_signal(signal.SIGTERM)
            try:
                sup.wait(timeout=120)
            except subprocess.TimeoutExpired:
                sup.kill()
                sup.wait(timeout=30)
        out["supervisor_exit"] = sup.returncode
        args.json.write_text(json.dumps(out, indent=1))
    print(json.dumps({k: out.get(k) for k in (
        "count", "seconds_to_ready", "pss_per_sandbox_mb", "pss_sandboxes_total_mb",
        "pss_supervisor_mb", "pss_total_with_supervisor_mb", "supervisor_processes",
        "decision_logs", "restarts")}))
    print("ready", len(out.get("ready", [])), "of", args.count,
          "| components", sorted({v["state"] for v in out.get("components_loaded", {}).values()}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
