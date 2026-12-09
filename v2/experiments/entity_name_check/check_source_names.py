#!/usr/bin/env python3
"""P3, added after the prediction: most recorded decisions keep no entity name, so the names the
evaluation drivers declare and request are checked in their source instead. Every quoted string of
the form <known entity domain>.<anything> in framework/ and experiments/ Python (fuzzing and this
check excluded), tested against Home Assistant's rule with fullmatch; `*` objects excluded.
Heuristic: it finds names written as literals in a known domain only. Run from v2/.
"""
import pathlib, re
DOM = (r"(?:sensor|binary_sensor|light|switch|lock|climate|cover|fan|media_player|input_boolean|"
       r"input_number|input_select|input_text|input_datetime|number|select|button|weather|sun|person|"
       r"device_tracker|zone|calendar|camera|vacuum|alarm_control_panel|water_heater|humidifier|scene|"
       r"script|automation|update|event|text|time|date|datetime|siren|valve|lawn_mower|todo|image|"
       r"remote|counter|timer|group|notify)")
PAT = re.compile(r'["\'](' + DOM + r'\.[^"\'\s]*)["\']')
_O = r"(?!_)[\da-z_]+(?<!_)"
VALID = re.compile(r"(?!.+__)" + _O + r"\." + _O)
names = {}
for f in sorted(pathlib.Path("framework").rglob("*.py")) + sorted(pathlib.Path("experiments").rglob("*.py")):
    if "fuzz_coverage" in str(f) or "entity_name_check" in str(f) or f.name == "selftest_policy.py":
        continue
    for m in PAT.finditer(f.read_text(errors="replace")):
        names.setdefault(m.group(1), set()).add(str(f))
bad = {n: s for n, s in names.items() if n.split(".", 1)[1] != "*" and not VALID.fullmatch(n)}
print(f"{len(names)} distinct names; {len(bad)} not valid (wildcards excluded)")
for n, s in sorted(bad.items()):
    print(f"  {n!r}  {sorted(s)}")
