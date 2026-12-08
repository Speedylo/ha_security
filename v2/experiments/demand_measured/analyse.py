import json, sys
from collections import Counter
for path in sys.argv[1:]:
    print("==", path)
    tot_steady = 0.0
    for r in json.load(open(path)):
        recs = [x for x in r["records"] if x["kind"] == "decision"]
        if not recs: print(r["variant"], "no decisions", r.get("level")); continue
        t0 = min(x["time"] for x in r["records"])
        t_end = t0 + 1 + 240  # settle window
        span = max(x["time"] for x in recs) - t0
        setup = [x for x in recs if x["time"] - t0 <= 10]
        steady = [x for x in recs if x["time"] - t0 > 10]
        win = 240 - 10
        rate = len(steady) / win
        tot_steady += rate
        # peak decisions in any 1 s window
        ts = sorted(x["time"] for x in recs)
        peak = max(sum(1 for u in ts if t <= u < t + 1) for t in ts)
        print(f"{r['variant']:<18} loaded={r['loaded']} total={len(recs):>3} setup(<=10s)={len(setup):>3} "
              f"after={len(steady):>3} -> {rate:.3f}/s  ({rate*30:.1f} per 30 s)  peak 1s={peak}  "
              f"ops_after={dict(Counter(x['op'] for x in steady))}")
    print(f"sum of steady rates: {tot_steady:.3f}/s")
