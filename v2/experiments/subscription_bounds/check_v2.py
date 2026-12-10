#!/usr/bin/env python3
"""V2 of PREDICTION.md on the laptop. Run from v2/ (needs the local verify/mutants/mutants.py).

1. M91 and M92 each applied to a scratch copy: selftest_subscribe_bounds must fail there; the
   unmutated copy must pass. Every other mutant's original text is reported if it no longer
   occurs exactly once.
2. Every self-test on the fixed framework and on the framework before the fix (commit 1798552),
   each with a 300 s limit: exit codes compared. Tests that need (A), the Pi's sandboxing or the
   network fail on both; V2 asks only that the fix turns no pass into a failure.
"""
import importlib.util, pathlib, shutil, subprocess, sys, tempfile
V2 = pathlib.Path.cwd()
BEFORE = "1798552"
NEW = "selftest_subscribe_bounds"
spec = importlib.util.spec_from_file_location("mutants", V2 / "verify/mutants/mutants.py")
mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
bad = [i for i, _, _, p, old, _ in mod.MUTANTS if (V2 / p).read_text().count(old) != 1]
print(f"{len(mod.MUTANTS)} mutants, {len(mod.MUTANTS) - len(bad)} apply exactly once; not: {bad}")

def copy(tmp, mutant=None, commit=None):
    fw = pathlib.Path(tmp) / "framework"
    if commit:
        fw.mkdir()
        archive = subprocess.run(["git", "archive", commit, "framework"], cwd=V2,
                                 capture_output=True, check=True).stdout
        subprocess.run(["tar", "xf", "-", "--strip-components=1", "-C", str(fw)],
                       input=archive, check=True)
    else:
        shutil.copytree(V2 / "framework", fw, ignore=shutil.ignore_patterns("__pycache__"))
    if mutant:
        _, _, _, path, old, new = mutant
        target = fw / path.split("/", 1)[1]
        text = target.read_text(); assert text.count(old) == 1
        target.write_text(text.replace(old, new))
    return fw

def run(fw, test, limit=300):
    try:
        r = subprocess.run([sys.executable, "-m", f"confine.{test}"], cwd=fw, capture_output=True,
                           text=True, timeout=limit)
        last = (r.stdout.strip().splitlines() or [""])[-1][:90]
        return r.returncode, last
    except subprocess.TimeoutExpired:
        return "timeout", ""

with tempfile.TemporaryDirectory() as a:
    print("unmutated copy: exit %s · %s" % run(copy(a), NEW))
for name in ("M91", "M92"):
    mutant = next(m for m in mod.MUTANTS if m[0] == name)
    with tempfile.TemporaryDirectory() as b:
        code, last = run(copy(b, mutant), NEW)
        print(f"{name} applied:    exit {code} · {last}   {'KILLED' if code != 0 else 'SURVIVED'}")

tests = sorted(p.stem for p in (V2 / "framework/confine").glob("selftest_*.py"))
changed = 0
with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
    fixed, before = copy(a), copy(b, commit=BEFORE)
    for t in tests:
        f, fl = run(fixed, t)
        o, ol = run(before, t)
        if t == NEW:
            flag = "   (the new test: fails before, passes after)" if (o != 0 and f == 0) else "   <-- new test"
        elif f == o:
            flag = ""
        else:
            flag = "   <-- differs"; changed += 1
        print(f"{t:32} before={o!s:8} fixed={f!s:8}{flag}  | {fl}", flush=True)
print(f"self-tests whose result the fix changed, other than {NEW}: {changed}")
