#!/usr/bin/env python3
"""P2 of PREDICTION.md, mutant part. Run from v2/ (needs the local verify/mutants/mutants.py).

1. Every mutant's original text still occurs exactly once in the fixed framework (the generator's own
   rule), without rewriting the stored .patch files.
2. M51 (the entity-name check removed) is applied to a scratch copy of framework/, and
   `confine.selftest_policy` must fail there; the unmutated copy must pass.
"""
import importlib.util, pathlib, shutil, subprocess, sys, tempfile
V2 = pathlib.Path.cwd()
spec = importlib.util.spec_from_file_location("mutants", V2 / "verify/mutants/mutants.py")
mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
bad = 0
for ident, claim, what, path, old, new in mod.MUTANTS:
    n = (V2 / path).read_text().count(old)
    if n != 1:
        bad += 1; print(f"{ident}: occurs {n} times in {path}")
print(f"{len(mod.MUTANTS)} mutants, {len(mod.MUTANTS) - bad} apply exactly once, {bad} do not")

def run(mutant):
    with tempfile.TemporaryDirectory() as tmp:
        fw = pathlib.Path(tmp) / "framework"
        shutil.copytree(V2 / "framework", fw, ignore=shutil.ignore_patterns("__pycache__"))
        if mutant:
            _, _, _, path, old, new = mutant
            target = fw / path.split("/", 1)[1]
            text = target.read_text(); assert text.count(old) == 1
            target.write_text(text.replace(old, new))
        r = subprocess.run([sys.executable, "-m", "confine.selftest_policy"], cwd=fw,
                           capture_output=True, text=True)
        return r.returncode, r.stdout.strip().splitlines()[-1]
m51 = next(m for m in mod.MUTANTS if m[0] == "M51")
print("unmutated copy: exit %d · %s" % run(None))
print("M51 applied:    exit %d · %s" % run(m51))
