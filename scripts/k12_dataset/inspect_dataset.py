# -*- coding: utf-8 -*-
"""Step 1: 检查 K12-ScienceBench 第02组导出数据集（questions.jsonl / questions.json）。"""
import json, sys, hashlib, os
from collections import Counter, OrderedDict

BASE = r"C:\Users\27317\Desktop\K12-ScienceBench-第2组-v18-展示\02-处理好的数据"
JSONL = os.path.join(BASE, "questions.jsonl")
JSON = os.path.join(BASE, "questions.json")

def load_jsonl(p):
    rows = []
    with open(p, encoding="utf-8") as f:
        for i, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            rows.append((i, json.loads(line)))
    return rows

def sha_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for c in iter(lambda: f.read(1 << 20), b""):
            h.update(c)
    return h.hexdigest()

def main():
    rows = load_jsonl(JSONL)
    arr = json.load(open(JSON, encoding="utf-8"))
    print("== 文件 ==")
    print("questions.jsonl 记录数:", len(rows))
    print("questions.json  记录数:", len(arr), "| 类型:", type(arr).__name__)
    print("sha256 jsonl:", sha_file(JSONL))
    print("sha256 json :", sha_file(JSON))

    recs = [r for _, r in rows]
    # 字段集合
    keys = Counter()
    for r in recs:
        keys.update(r.keys())
    print("\n== 顶层字段（出现次数 / 总数 %d） ==" % len(recs))
    for k, v in keys.most_common():
        print(f"  {k:24s} {v:5d}  ({v/len(recs)*100:5.1f}%)")

    meta_keys = Counter()
    for r in recs:
        md = r.get("meta_data") or {}
        if isinstance(md, dict):
            meta_keys.update(md.keys())
    print("\n== meta_data 子字段（出现次数） ==")
    for k, v in meta_keys.most_common():
        print(f"  {k:34s} {v:5d}")

    # 类型与缺失
    print("\n== 字段类型 / 空值 ==")
    def tname(v):
        if v is None: return "null"
        if isinstance(v, bool): return "bool"
        if isinstance(v, int): return "int"
        if isinstance(v, float): return "float"
        if isinstance(v, str): return "str"
        if isinstance(v, list): return "list"
        if isinstance(v, dict): return "dict"
        return type(v).__name__
    for k in keys:
        tps = Counter(tname(r.get(k)) for r in recs)
        nulls = sum(1 for r in recs if r.get(k) in (None, "", [], {}))
        print(f"  {k:24s} types={dict(tps)} empty_or_null={nulls}")

    # id 唯一性 / 重复
    ids = [ (r.get("meta_data") or {}).get("id") for r in recs ]
    print("\n== 样本编号 ==")
    print("  id 非空:", sum(1 for i in ids if i), "/", len(ids))
    dup_ids = [k for k, v in Counter(ids).items() if v > 1]
    print("  重复 id:", len(dup_ids), dup_ids[:10])
    qs = Counter(r.get("question", "") for r in recs)
    dup_q = [k for k, v in qs.items() if v > 1]
    print("  重复题干:", len(dup_q))

    # 分类统计
    print("\n== 分布 ==")
    for f in ("question_type", "subject", "grade"):
        print(f"  {f}: {dict(Counter(str(r.get(f)) for r in recs))}")
    print("  figure_field_status:", dict(Counter(str((r.get('meta_data') or {}).get('figure_field_status')) for r in recs)))

    # 图片字段现状
    print("\n== 图片字段现状 ==")
    img = Counter()
    for r in recs:
        u = r.get("img_url")
        if u is None: img["img_url=null"] += 1
        elif u.startswith("images/figures/"): img["images/figures/*"] += 1
        elif u.startswith("images/options/"): img["images/options/*"] += 1
        elif u.startswith("images/"): img["images/*(其他)"] += 1
        else: img["其他:" + u[:30]] += 1
    for k, v in img.most_common():
        print(f"  {k:34s} {v}")

    # 指向文件是否存在
    missing = []
    for r in recs:
        u = r.get("img_url")
        if isinstance(u, str):
            p = os.path.join(BASE, u.replace("/", "\\"))
            if not os.path.exists(p):
                missing.append((u, r))
    print("  img_url 指向文件不存在的记录:", len(missing))
    for u, r in missing[:10]:
        print("   !", u, (r.get("meta_data") or {}).get("id"))

    # 与本题图相关的物理题检索（斜面 + 平抛）
    print("\n== 与附图同型（斜面/平抛/h、H、x）的候选记录 ==")
    hits = []
    for _, r in rows:
        q = r.get("question", "")
        sc = sum(1 for kw in ("斜面", "平抛", "水平飞出", "水平抛出", "光滑斜面") if kw in q)
        if sc:
            md = r.get("meta_data") or {}
            hits.append({
                "id": md.get("id"), "subject": r.get("subject"),
                "img_url": r.get("img_url"), "crop": md.get("question_crop_evidence"),
                "fig_status": md.get("figure_field_status"),
                "q": q[:160].replace("\n", " "),
                "answers": r.get("answers"),
                "source": r.get("source"),
            })
    print("  命中数:", len(hits))
    for h in hits[:40]:
        print("  -", json.dumps(h, ensure_ascii=False))

    json.dump({"records": len(recs), "fields": dict(keys),
               "img_url": dict(img), "missing_img_files": len(missing),
               "candidates": hits},
              open(os.path.join(os.path.dirname(__file__), "inspect_report.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)

if __name__ == "__main__":
    main()
