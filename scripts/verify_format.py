#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""data-v2 自检：逐条对齐参照组模板（初中理科 3000 / EduMathBench v0.4）要求。

用法：python scripts/verify_format.py
退出码 0 = 全部合格。
图片检查：若同级 images/ 目录存在则校验文件与 sha256；不存在时只记录 image_pack_absent，不判失败。
"""
import json, os, hashlib, sys
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data-v2")
IMG_DIRS = [os.path.join(ROOT, "images"), os.path.join(ROOT, "assets")]

CH = ["A", "B", "C", "D"]
TOP = ["question_type", "question", "img_url", "choices", "answers",
       "grade", "subject", "source", "source_url", "meta_data"]
META = ["id", "source", "exam", "position", "content", "answer", "assets",
        "quality", "provenance", "extensions"]


def find_img(name):
    for d in IMG_DIRS:
        p = os.path.join(d, name)
        if os.path.isfile(p):
            return p
    return None


rows = [json.loads(l) for l in open(os.path.join(DATA, "questions.jsonl"), encoding="utf-8") if l.strip()]
fail = Counter()
warn = Counter()
detail = []


def bad(i, code):
    fail[code] += 1
    if len(detail) < 20:
        detail.append((i, code))


for r in rows:
    i = (r.get("meta_data") or {}).get("id")
    if sorted(r.keys()) != sorted(TOP):
        bad(i, "top_keys")
    md = r.get("meta_data") or {}
    for k in META:
        if k not in md:
            bad(i, "meta_missing:" + k)
    if r.get("question_type") in ("single_choice", "multiple_choice"):
        if not all(k in (r.get("choices") or {}) for k in CH):
            bad(i, "choices_incomplete")
        if not r.get("answers") or any(a not in CH for a in r["answers"]):
            bad(i, "answers_not_in_choices")
    if not isinstance(r.get("answers"), list) or not r["answers"]:
        bad(i, "answers_empty")
    if not isinstance(r.get("grade"), int):
        bad(i, "grade_not_int")
    if not r.get("source") or not r.get("subject"):
        bad(i, "source_or_subject")
    if not md.get("quality", {}).get("status"):
        bad(i, "quality_status")

    paths = []
    for u in ([r.get("img_url")] if r.get("img_url") else []) + (md.get("img_urls") or []):
        if u and u not in paths:
            paths.append(u)
    imgs = []
    for u in paths:
        p = find_img(os.path.basename(u))
        if p is None:
            warn["image_pack_absent"] += 1
            imgs.append(os.path.splitext(os.path.basename(u))[0])
        else:
            imgs.append(hashlib.sha256(open(p, "rb").read()).hexdigest())
    h = hashlib.sha256(json.dumps([r.get("question"), r.get("choices"), imgs],
                                 ensure_ascii=False, sort_keys=True,
                                 separators=(", ", ": ")).encode("utf-8")).hexdigest()
    if h != (md.get("extensions") or {}).get("content_hash"):
        bad(i, "content_hash_mismatch")

print(f"记录数: {len(rows)}")
print("必需项:", "全部通过" if not fail else dict(fail))
if warn:
    print("提示:", dict(warn))
if detail:
    print("首例:", detail[:5])
print("题型:", dict(Counter(r["question_type"] for r in rows)))
print("年级:", dict(Counter(r["grade"] for r in rows)))
print("质量:", dict(Counter(r["meta_data"]["quality"]["status"] for r in rows)))
sys.exit(0 if not fail else 1)
