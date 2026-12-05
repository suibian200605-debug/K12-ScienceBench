# -*- coding: utf-8 -*-
"""gen_tables.py —— 导出修订后的「题图字段清单」CSV，供逐条核对。"""
import csv
import hashlib
import json
import os

AFTER = r"C:\Users\27317\Desktop\K12-ScienceBench-第2组-v19-题图修订\02-处理好的数据"
OUT = r"C:\Users\27317\Desktop\K12-ScienceBench-第2组-v19-题图修订\03-修订记录\题图字段清单_修订后.csv"

rows = [json.loads(l) for l in open(os.path.join(AFTER, "questions.jsonl"), encoding="utf-8") if l.strip()]


def fhash(p):
    try:
        h = hashlib.sha256()
        with open(p, "rb") as f:
            for c in iter(lambda: f.read(1 << 20), b""):
                h.update(c)
        return h.hexdigest()[:16]
    except Exception:
        return ""


with open(OUT, "w", encoding="utf-8-sig", newline="") as f:
    w = csv.writer(f)
    w.writerow(["样本编号", "学科", "题号", "题型", "题干前 40 字", "原题图字段 img_url",
                "img_urls 数量", "题图状态", "文件存在", "图片 sha256 前 16 位"])
    for r in rows:
        md = r.get("meta_data") or {}
        u = r.get("img_url")
        exists = os.path.exists(os.path.join(AFTER, u.replace("/", os.sep))) if isinstance(u, str) else ""
        w.writerow([md.get("id"), r.get("subject"), md.get("question_number"), r.get("question_type"),
                    (r.get("question") or "")[:40].replace("\n", " "), u if u else "null",
                    len(md.get("img_urls") or []), md.get("figure_field_status"),
                    exists, fhash(os.path.join(AFTER, u.replace("/", os.sep))) if isinstance(u, str) else ""])
print("已生成:", OUT, "行数:", len(rows))
