# -*- coding: utf-8 -*-
"""
restore_reverted.py —— 把纯净度复核退回的配图「强制挂回」（如果你宁可要带少量题干的图，也不要空）

读取 03-修订记录/裁图纯净度复核.csv 中判定为「不合格-已回退」的条目，
把对应图片重新写回 img_url / img_urls / figure_source_regions / figure_field_update。

用法：python restore_reverted.py --dataset "<02-处理好的数据>" [--dry-run]
"""
import argparse
import csv
import hashlib
import json
import os
import sys

DATE = "2026-12-05"
LOG = r"C:\Users\27317\Desktop\K12-ScienceBench-第2组-v18-展示\03-修订记录\裁图纯净度复核.csv"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", required=True)
    ap.add_argument("--csv", default=LOG)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    ds = os.path.abspath(a.dataset)
    rows = [r for r in csv.DictReader(open(a.csv, encoding="utf-8-sig")) if r["判定"] == "不合格-已回退"]
    page_path = os.path.join(ds, "review-data.js")
    page = json.loads(open(page_path, encoding="utf-8").read().strip().split("=", 1)[1].strip().rstrip(";"))
    index = {}
    for key in ("rows", "layout_pending", "blocked"):
        for rec in page[key]:
            index[(rec.get("meta_data") or {}).get("id")] = rec
    n = 0
    for r in rows:
        rec = index.get(r["样本编号"])
        if not rec or rec.get("img_url"):
            continue
        rel = r["配图"]
        f = os.path.join(ds, rel.replace("/", os.sep))
        if not os.path.exists(f):
            continue
        md = rec["meta_data"]
        md["img_urls"] = [rel]
        rec["img_url"] = rel
        md["figure_field_status"] = "verified_figure"
        md["figure_field_review_basis"] = (md.get("figure_field_review_basis") or "") + \
            "；%s 按用户要求强制挂回自动裁切图（文字行占比 %s，占页 %s）" % (DATE, r["文字行占比"], r["占页比"])
        regions = [x for x in (md.get("figure_source_regions") or [])
                   if isinstance(x, dict) and x.get("sha256") != os.path.basename(rel).rsplit(".", 1)[0]]
        regions.append({"path": rel, "sha256": os.path.basename(rel).rsplit(".", 1)[0],
                        "type": "auto_crop_forced", "source_sha256": md.get("source_sha256"),
                        "text_ratio": r["文字行占比"], "area_ratio_in_source": r["占页比"]})
        md["figure_source_regions"] = regions
        md["figure_field_update"] = {"date": DATE, "action": "auto_crop_forced_restore",
                                     "new_img_url": rel,
                                     "kept_as_evidence": md.get("question_crop_evidence")}
        n += 1
    print("将挂回 %d 条" % n)
    if a.dry_run:
        return 0
    open(page_path, "w", encoding="utf-8", newline="\n").write(
        "window.courseReview = " + json.dumps(page, ensure_ascii=True, separators=(",", ":")) + ";")
    rows_out = page["rows"]
    open(os.path.join(ds, "questions.jsonl"), "w", encoding="utf-8", newline="\n").write(
        "".join(json.dumps(r, ensure_ascii=False, separators=(",", ":")) + "\n" for r in rows_out))
    json.dump(rows_out, open(os.path.join(ds, "questions.json"), "w", encoding="utf-8", newline="\n"),
              ensure_ascii=False, indent=2)
    print("已落盘")
    return 0


if __name__ == "__main__":
    sys.exit(main())
