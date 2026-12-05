# -*- coding: utf-8 -*-
"""一致性体检：img_url / meta_data.img_urls / figure_source_regions / 磁盘文件。"""
import json, os
from collections import Counter

BASE = r"C:\Users\27317\Desktop\K12-ScienceBench-第2组-v18-展示\02-处理好的数据"
JSONL = os.path.join(BASE, "questions.jsonl")

rows = []
with open(JSONL, encoding="utf-8") as f:
    for line in f:
        line = line.strip()
        if line:
            rows.append(json.loads(line))

issues = Counter()
detail = []
for r in rows:
    md = r["meta_data"]
    qid = md["id"]
    top = r.get("img_url")
    imgs = md.get("img_urls") or []
    regions = md.get("figure_source_regions") or []
    st = md.get("figure_field_status")

    if top is not None and not isinstance(imgs, list):
        issues["img_urls 非列表"] += 1; detail.append((qid, "img_urls 非列表"))
    if top is None and imgs:
        issues["img_url 为 null 但 img_urls 非空"] += 1; detail.append((qid, "img_url null vs img_urls 非空"))
    if top is not None and not imgs:
        issues["img_url 非空但 img_urls 为空"] += 1; detail.append((qid, "img_url 非空 vs img_urls 空"))
    if top is not None and imgs and imgs[0] != top:
        issues["img_url != img_urls[0]"] += 1; detail.append((qid, f"img_url != img_urls[0]: {top} | {imgs[0]}"))
    if st == "verified_figure" and not imgs:
        issues["verified_figure 但无图"] += 1; detail.append((qid, "verified_figure 无图"))
    if st == "verified_no_figure" and imgs:
        issues["verified_no_figure 却有图"] += 1; detail.append((qid, "verified_no_figure 有图"))
    # 区域记录与图片列表一致性
    reg_paths = [x.get("path") for x in regions if isinstance(x, dict)]
    for p in reg_paths:
        if p not in imgs:
            issues["figure_source_regions 路径不在 img_urls"] += 1
            detail.append((qid, f"region 不在 img_urls: {p}"))
    for p in imgs:
        if p not in reg_paths:
            issues["img_urls 路径无 figure_source_regions"] += 1
            detail.append((qid, f"img_urls 无 region: {p}"))
        if not os.path.exists(os.path.join(BASE, p.replace("/", os.sep))):
            issues["img_urls 指向文件缺失"] += 1; detail.append((qid, f"文件缺失: {p}"))
        if p.startswith("/") or ".." in p or "\\" in p:
            issues["路径不合规(绝对/反斜杠/..)"] += 1; detail.append((qid, f"路径不合规: {p}"))

print("记录数:", len(rows))
print("\n== 一致性问题计数 ==")
for k, v in issues.most_common():
    print(f"  {k:38s} {v}")
print("\n== 前 40 条明细 ==")
for qid, msg in detail[:40]:
    print("  -", qid, "|", msg)

# 该图被哪些记录引用
TARGET = "0b113ec9867be86283e979ca81877f558b4796e15b813f67612c6f30bf1195e7"
refs = []
for r in rows:
    md = r["meta_data"]
    if (r.get("img_url") or "").endswith(TARGET + ".png") or any((u or "").endswith(TARGET + ".png") for u in (md.get("img_urls") or [])):
        refs.append((md["id"], r.get("question", "")[:60]))
print("\n== 引用目标图的记录 ==", len(refs))
for x in refs:
    print("  -", x)
