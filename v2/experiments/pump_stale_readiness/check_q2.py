#!/usr/bin/env python3
"""Q2 of PREDICTION.md on the laptop. Run from v2/ (needs the local verify/mutants/mutants.py).

1. Every mutant's original text occurs exactly once in the fixed framework.
2. M52 (the readiness check removed) applied to a scratch copy: selftest_pump must fail there;
   the unmutated copy must pass.
3. Every self-test, on the fixed framework and on the framework before the fix (commit 3786783),
   each with a 300 s limit: the exit codes are compared. Tests that need (A), the Pi's sandboxing
   or the network fail on both; Q2 asks only that the fix turns no pass into a failure.
"""
import importlib.util, pathlib, shutil, subprocess, sys, tempfile
V2 = pathlib.Path.cwd()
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

m52 = next(m for m in mod.MUTANTS if m[0] == "M52")
with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
    print("unmutated copy: exit %s · %s" % run(copy(a), "selftest_pump"))
    print("M52 applied:    exit %s · %s" % run(copy(b, m52), "selftest_pump"))

tests = sorted(p.stem for p in (V2 / "framework/confine").glob("selftest_*.py"))
changed = 0
with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
    fixed, before = copy(a), copy(b, commit="3786783")
    for t in tests:
        f, fl = run(fixed, t)
        o, ol = run(before, t) if (before / "confine" / f"{t}.py").exists() else ("absent", "")
        flag = "" if f == o else "   <-- differs"
        if f == o or (t == "selftest_pump" and f == 0):
            flag = flag if t != "selftest_pump" else "   (the new test: fails before, passes after)"
        else:
            changed += 1
        print(f"{t:32} before={o!s:8} fixed={f!s:8}{flag}  | {fl}")
print(f"self-tests whose result the fix changed, other than selftest_pump: {changed}")
