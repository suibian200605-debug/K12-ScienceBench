#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""data-v2 自检：字段齐全、类型合法、选项与答案一致、图片路径可解析。

用法： python scripts/verify_data_v2.py
退出码 0 = 全部通过。
images/ 目录不存在时只提示 image_pack_absent，不判失败。
"""
import json, os, sys
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data-v2")
FIELDS = ["id", "subject", "grade", "type", "question", "options", "answer",
          "images", "answer_source", "source", "source_url"]
TYPES = {"single", "multiple", "short", "blank"}
CH = {"A", "B", "C", "D"}


def main():
    rows = [json.loads(l) for l in open(os.path.join(DATA, "questions.jsonl"), encoding="utf-8") if l.strip()]
    fail, warn = Counter(), Counter()
    for r in rows:
        rid = r.get("id")
        if list(r.keys()) != FIELDS:
            fail["fields"] += 1
        if r.get("type") not in TYPES:
            fail["type"] += 1
        if not isinstance(r.get("grade"), int):
            fail["grade"] += 1
        if not r.get("question"):
            fail["question_empty"] += 1
        if not isinstance(r.get("answer"), list) or not r["answer"]:
            fail["answer"] += 1
        if r["type"] in ("single", "multiple"):
            opt = r.get("options") or {}
            if set(opt) != CH:
                fail["options"] += 1
            elif any(a not in CH for a in r["answer"]):
                fail["answer_not_in_options"] += 1
            if r["type"] == "single" and len(r["answer"]) != 1:
                fail["single_multi_answer"] += 1
        for p in r["images"]:
            if not os.path.isfile(os.path.join(ROOT, p)):
                warn["image_pack_absent"] += 1
    print(f"记录数 {len(rows)}")
    print("必填项:", "全部通过" if not fail else dict(fail))
    if warn:
        print("提示:", dict(warn))
    print("学科:", dict(Counter(r["subject"] for r in rows)))
    print("类型:", dict(Counter(r["type"] for r in rows)))
    return 0 if not fail else 1


if __name__ == "__main__":
    sys.exit(main())
