#!/usr/bin/env python3
"""Show each check can fail (PREDICTION.md): plant one defect per scratch copy, fuzz until caught.

Usage: ~/fuzzenv/bin/python plant_check.py SCRATCH_DIR [SECONDS]
The defects exist only in the scratch copies; nothing here is committed to the framework.
"""
import shutil, subprocess, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
FRAMEWORK = HERE.parents[1] / "framework"
DEFECTS = {
    "K3_matcher_accepts_any_service": ("manifest.py",
        "            return clause == target\n        if capability == \"entities\":",
        "            return True\n        if capability == \"entities\":"),
    "K1_crash_on_list_data": ("mediator.py",
        "        if request.get(\"op\") == \"entity.command_result\":",
        "        if isinstance(request, dict) and isinstance(request.get(\"data\"), list):\n"
        "            raise RuntimeError(\"planted\")\n"
        "        if request.get(\"op\") == \"entity.command_result\":"),
    "K4_permit_without_record": ("mediator.py",
        "        self._record(identity, request, decision)\n        if not decision.allowed and self._refused(identity):",
        "        if not decision.allowed:\n            self._record(identity, request, decision)\n"
        "        if not decision.allowed and self._refused(identity):"),
}

def main() -> int:
    scratch = Path(sys.argv[1]); seconds = sys.argv[2] if len(sys.argv) > 2 else "300"
    results = {}
    only = sys.argv[3].split(",") if len(sys.argv) > 3 else list(DEFECTS)
    for name, (file, old, new) in DEFECTS.items():
        if name not in only:
            continue
        copy = scratch / name / "framework"
        shutil.copytree(FRAMEWORK, copy, ignore=shutil.ignore_patterns("__pycache__"))
        target = copy / "confine" / file
        text = target.read_text()
        assert text.count(old) == 1, f"{name}: anchor not found exactly once"
        target.write_text(text.replace(old, new))
        corpus = scratch / name / "corpus"; corpus.mkdir()
        findings = scratch / name / "findings"; findings.mkdir()
        log = scratch / name / "fuzz.log"
        env = dict(__import__("os").environ, FUZZ_FINDINGS=str(findings / "findings.jsonl"))
        with open(log, "w") as out:
            proc = subprocess.run(
                [sys.executable, str(HERE / "fuzz_harness.py"), "--framework", str(copy), "--",
                 str(corpus), str(HERE / "starting_inputs"), "-max_len=65536", "-timeout=1", f"-dict={HERE / 'fuzz.dict'}",
                 f"-max_total_time={seconds}", f"-artifact_prefix={findings}/"],
                stdout=out, stderr=subprocess.STDOUT, env=env)
        want = name.split("_")[0]
        record = findings / "findings.jsonl"
        caught = [l for l in (record.read_text().splitlines() if record.exists() else [])]
        hit = any(__import__("json").loads(l)["check"] == want for l in caught)
        caught = [l for l in caught if __import__("json").loads(l)["check"] == want] or caught
        results[name] = hit
        print(f"{name}: {'CAUGHT' if hit else 'NOT CAUGHT'}  exit={proc.returncode}  "
              f"{(caught[0][:160] if caught else '')}", flush=True)
    return 0 if all(results.values()) else 1

if __name__ == "__main__":
    sys.exit(main())
