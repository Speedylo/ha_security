#!/usr/bin/env python3
"""P3 of PREDICTION.md: every entity name in the recorded evaluation results, checked against Home
Assistant's entity-name rule (VALID_ENTITY_ID, homeassistant/core.py at 2026.8.3), with fullmatch.

Walks every .json and .jsonl file under the given directories, finds every object whose "op" is
entity.read, entity.subscribe or entity.write, and takes its "entity" (or "target") value.
Usage: python3 check_recorded_names.py DIR...
"""
import json, re, sys
from pathlib import Path

_OBJECT_ID = r"(?!_)[\da-z_]+(?<!_)"
_DOMAIN = r"(?!.+__)" + _OBJECT_ID
VALID_ENTITY_ID = re.compile(_DOMAIN + r"\." + _OBJECT_ID)
OPS = {"entity.read", "entity.subscribe", "entity.write"}

def walk(x, found):
    if isinstance(x, dict):
        if x.get("op") in OPS:
            name = x.get("entity", x.get("target"))
            if name is not None:
                found.append((x["op"], name))
        for v in x.values():
            walk(v, found)
    elif isinstance(x, list):
        for v in x:
            walk(v, found)

def load(path):
    text = path.read_text(errors="replace")
    try:
        return [json.loads(text)]
    except ValueError:
        out = []
        for line in text.splitlines():
            try:
                out.append(json.loads(line))
            except ValueError:
                pass
        return out

found, files, with_names = [], 0, 0
for d in sys.argv[1:]:
    for path in sorted(Path(d).rglob("*")):
        if path.suffix in (".json", ".jsonl") and path.is_file():
            files += 1
            before = len(found)
            for doc in load(path):
                walk(doc, found)
            with_names += len(found) > before
names = {}
for op, name in found:
    names.setdefault(name, set()).add(op)
bad = {n: ops for n, ops in names.items() if not (isinstance(n, str) and VALID_ENTITY_ID.fullmatch(n))}
print(f"{files} files read, {with_names} with entity requests, {len(found)} requests, "
      f"{len(names)} distinct names, {len(bad)} invalid")
for n, ops in sorted(bad.items(), key=str):
    print(f"  INVALID {n!r}  {sorted(ops)}")
for n in sorted(names, key=str):
    print(f"  {n}")
