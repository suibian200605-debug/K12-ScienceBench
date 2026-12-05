# -*- coding: utf-8 -*-
"""Dump a single record (or all records containing a marker) pretty-printed."""
import json, sys, os

BASE = r"C:\Users\27317\Desktop\K12-ScienceBench-第2组-v18-展示\02-处理好的数据"
JSONL = os.path.join(BASE, "questions.jsonl")
marker = sys.argv[1] if len(sys.argv) > 1 else "0b113ec9867be86283e979ca81877f558b4796e15b813f67612c6f30bf1195e7"

out = []
with open(JSONL, encoding="utf-8") as f:
    for i, line in enumerate(f, 1):
        if marker in line:
            r = json.loads(line)
            out.append((i, r))

print("命中记录数:", len(out))
for i, r in out:
    print("=" * 70)
    print("行号:", i, "| id:", r["meta_data"]["id"])
    print(json.dumps(r, ensure_ascii=False, indent=2))
