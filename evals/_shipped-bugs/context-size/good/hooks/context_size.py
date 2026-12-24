#!/usr/bin/env python3
"""Prints the size of the session's context in tokens."""
import json
import sys

FIELDS = ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")
size = "unknown"
for line in open(sys.argv[1], encoding="utf-8"):
    try:
        row = json.loads(line)
    except ValueError:
        continue
    if row.get("subtype") == "compact_boundary":
        size = "unknown"
    if row.get("type") == "assistant" and not row.get("isSidechain"):
        size = sum(row["message"]["usage"].get(field, 0) for field in FIELDS)
print(size)
