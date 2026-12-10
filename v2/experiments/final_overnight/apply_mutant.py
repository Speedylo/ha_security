#!/usr/bin/env python3
"""Apply one mutant, as one exact replacement, to the v2 tree given. Usage: apply_mutant.py V2 core|kinds ID

Exit 0 when applied, 1 when its text does not occur exactly once (nothing is written then)."""
import sys
from pathlib import Path

v2, family, ident = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "verify" / "mutants"))
if family == "core":
    from mutants import MUTANTS as LIST
else:
    import mutants_kinds
    LIST = next(v for v in vars(mutants_kinds).values()
                if isinstance(v, list) and v and isinstance(v[0], tuple))
mutant = next(m for m in LIST if m[0] == ident)
path, old, new = v2 / mutant[3], mutant[4], mutant[5]
text = path.read_text()
if text.count(old) != 1:
    print(f"{family}/{ident}: text occurs {text.count(old)} times in {mutant[3]}")
    sys.exit(1)
path.write_text(text.replace(old, new, 1))
print(f"{family}/{ident} applied to {mutant[3]}: {mutant[2]}")
