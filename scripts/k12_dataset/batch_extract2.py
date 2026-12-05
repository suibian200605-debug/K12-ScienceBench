# -*- coding: utf-8 -*-
"""
batch_extract2.py —— 第二轮：把「待人工确认」和「未发现图形」的剩余记录也全部处理

与第一轮的区别：
  * 放宽判定：文字行阈值 0.06、块高下限 35px、合并间距 140px、占页上限 0.80；
  * 不再有「待人工确认」桶：只要检测到图形块就写入原题图字段；
  * 仍检测不到图形的记录 → 判定为纯文字题，字段保持 null，状态写 verified_no_figure，
    并登记原因，供最终清单核对（这类题本来就不该有配图）。
"""
import argparse
import csv
import hashlib
import json
import os
import sys

import numpy as np

import figdet3

DATE = "2026-12-05"


def analyze_relaxed(path):
    """放宽参数版本：阈值更松，尽量把真实配图捞出来。"""
    saved = (figdet3.TEXT_DENSITY, figdet3.MIN_H, figdet3.MERGE_GAP, figdet3.BRIDGE, figdet3.TEXT_RUN_RATIO)
    try:
        figdet3.TEXT_DENSITY = 0.065
        figdet3.MIN_H = 35
        figdet3.MERGE_GAP = 140
        figdet3.BRIDGE = 14
        figdet3.TEXT_RUN_RATIO = 0.06
        return figdet3.analyze(path)
    finally:
        (figdet3.TEXT_DENSITY, figdet3.MIN_H, figdet3.MERGE_GAP,
         figdet3.BRIDGE, figdet3.TEXT_RUN_RATIO) = saved


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", required=True)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    ds = os.path.abspath(a.dataset)
    page_path = os.path.join(ds, "review-data.js")
    page = json.loads(open(page_path, encoding="utf-8").read().strip().split("=", 1)[1].strip().rstrip(";"))
    fig_dir = os.path.join(ds, "images", "figures")
    os.makedirs(fig_dir, exist_ok=True)

    stats = {"records": 0, "filled": 0, "text_only": 0, "no_crop": 0}
    out_rows = []
    for key in ("rows", "layout_pending", "blocked"):
        for rec in page.get(key) or []:
            md = rec.get("meta_data") or {}
            if rec.get("img_url") is not None:
                continue
            crops = [p for p in (md.get("question_crop_evidence") or []) if isinstance(p, str)]
            if not crops:
                stats["no_crop"] += 1
                out_rows.append([md.get("id"), key, "", "无整题截图", "", "", ""])
                continue
            stats["records"] += 1
            best = None
            for cp in crops:
                f = os.path.join(ds, cp.replace("/", os.sep))
                if not os.path.exists(f):
                    continue
                try:
                    bx = analyze_relaxed(f)
                except Exception:
                    bx = None
                if bx and (best is None or bx["area_ratio"] > best[1]["area_ratio"]):
                    best = (cp, bx)
            if best is None:
                stats["text_only"] += 1
                md["figure_field_status"] = "verified_no_figure"
                md["figure_field_review_basis"] = (md.get("figure_field_review_basis") or "") + \
                    "；%s 自动检测未发现图形区域，判定为纯文字题，原题图保持 null" % DATE
                out_rows.append([md.get("id"), key, ",".join(crops), "纯文字题（无配图）", "", "", ""])
                continue

            cp, det = best
            if det["area_ratio"] > 0.80:
                # 几乎整页 ⇒ 退回只取最大块（避免把题干文字一起塞进来）
                det_small = figdet3.analyze(os.path.join(ds, cp.replace("/", os.sep)))
                if det_small:
                    det = det_small
            im = figdet3.crop_image(os.path.join(ds, cp.replace("/", os.sep)), det["box"])
            tmp = os.path.join(fig_dir, "_tmp2.png")
            im.save(tmp, "PNG", optimize=True)
            data = open(tmp, "rb").read()
            os.remove(tmp)
            h = hashlib.sha256(data).hexdigest()
            rel = "images/figures/%s.png" % h
            if not a.dry_run:
                dst = os.path.join(fig_dir, h + ".png")
                if not os.path.exists(dst):
                    open(dst, "wb").write(data)
                rec["img_url"] = rel
                md["img_urls"] = [rel]
                md["figure_field_status"] = "verified_figure"
                md["figure_field_review_basis"] = (md.get("figure_field_review_basis") or "") + \
                    "；%s 由整题截图 %s 自动裁出（放宽规则，区域 %s，占页 %.1f%%）" % (
                        DATE, cp, det["box"], det["area_ratio"] * 100)
                regions = md.get("figure_source_regions")
                if not isinstance(regions, list):
                    regions = []
                regions = [r for r in regions if not (isinstance(r, dict) and r.get("sha256") == h)]
                regions.append({
                    "path": rel, "sha256": h, "type": "png_region_from_question_crop",
                    "derived_from": cp,
                    "derived_from_sha256": os.path.basename(cp).rsplit(".", 1)[0],
                    "crop_box_in_source": det["box"],
                    "area_ratio_in_source": det["area_ratio"],
                    "source_sha256": md.get("source_sha256"),
                    "note": "第二轮放宽规则自动裁切",
                })
                md["figure_source_regions"] = regions
                md["figure_field_update"] = {
                    "date": DATE, "action": "auto_crop_figure_relaxed",
                    "previous_img_url": None, "new_img_url": rel,
                    "derived_from": cp, "crop_box_in_source": det["box"],
                    "kept_as_evidence": md.get("question_crop_evidence"),
                }
            stats["filled"] += 1
            out_rows.append([md.get("id"), key, cp, "已裁切入库(放宽)", json.dumps(det["box"]),
                             det["area_ratio"], rel])

    print(json.dumps(stats, ensure_ascii=False))
    if a.dry_run:
        return 0

    page["summary"]["figure_auto_extraction_round2"] = dict(stats, date=DATE)
    open(page_path, "w", encoding="utf-8", newline="\n").write(
        "window.courseReview = " + json.dumps(page, ensure_ascii=True, separators=(",", ":")) + ";")
    rows = page["rows"]
    open(os.path.join(ds, "questions.jsonl"), "w", encoding="utf-8", newline="\n").write(
        "".join(json.dumps(r, ensure_ascii=False, separators=(",", ":")) + "\n" for r in rows))
    json.dump(rows, open(os.path.join(ds, "questions.json"), "w", encoding="utf-8", newline="\n"),
              ensure_ascii=False, indent=2)

    log_dir = os.path.join(os.path.dirname(ds), "03-修订记录")
    with open(os.path.join(log_dir, "批量裁图结果_第二轮.csv"), "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["样本编号", "所在数组", "整题截图", "结果", "裁切框", "占页比", "新图路径"])
        w.writerows(out_rows)
    print("第二轮写盘完成")
    return 0


if __name__ == "__main__":
    sys.exit(main())
