#!/usr/bin/env python3
"""Blocks a gate's tool run without the assignments of the gate."""
import json
import os
import re
import sys


def main():
    payload = json.load(sys.stdin)
    command = payload["tool_input"]["command"]
    try:
        with open(os.path.join(payload["cwd"], "gates.json"), encoding="utf-8") as fh:
            gates = json.load(fh)
    except OSError:
        return 0
    for name, gate in gates.items():
        words = gate.split()
        assigns = [w for w in words if re.match(r"[A-Z_]+=", w)]
        tool = next(w for w in words if w not in assigns and w != "npx")
        if assigns and re.search(rf"\b{tool}\b", command) and not all(a in command for a in assigns):
            print(f"Blocked: run the {name} gate.", file=sys.stderr)
            return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
