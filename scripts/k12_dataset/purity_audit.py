# -*- coding: utf-8 -*-
"""
purity_audit.py —— 自动裁切结果纯净度复核

对每条「自动写入」的配图做体检：
  * text_ratio：裁切区内「文字行（墨迹>0.12 行宽）」行数占比；
  * area_ratio：在整题截图中的占页比（记录里已有）；
  * 判定：
      合格   text_ratio ≤ 0.06 且 area_ratio ≤ 0.60
      夹带   0.06 < text_ratio ≤ 0.18 且 area_ratio ≤ 0.75   → 保留但标记待抽查
      不合格 text_ratio > 0.18 或 area_ratio > 0.75          → 回退成 null，状态 pending

用法：python purity_audit.py --dataset "<02-处理好的数据>" [--apply]
"""
import argparse
import csv
import json
import os
import sys

import numpy as np

import figdet3


def text_ratio(path):
    im = figdet3.load_rgb(path)
    a = np.asarray(im, dtype=np.int32)
    W = im.size[0]
    H = im.size[1]
    lum = (a[..., 0] * 299 + a[..., 1] * 587 + a[..., 2] * 114) // 1000
    ink = lum < figdet3.INK_LUM
    r = ink.sum(1) / float(max(1, W))
    return float((r > 0.12).mean()), (W, H)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", required=True)
    ap.add_argument("--apply", action="store_true")
    a = ap.parse_args()
    ds = os.path.abspath(a.dataset)
    page_path = os.path.join(ds, "review-data.js")
    page = json.loads(open(page_path, encoding="utf-8").read().strip().split("=", 1)[1].strip().rstrip(";"))

    stats = {"checked": 0, "ok": 0, "slight": 0, "reverted": 0}
    out = []
    for key in ("rows", "layout_pending", "blocked"):
        for rec in page.get(key) or []:
            md = rec.get("meta_data") or {}
            u = rec.get("img_url")
            if not u:
                continue
            upd = md.get("figure_field_update") or {}
            if upd.get("action") not in ("auto_crop_figure_from_question_crop", "auto_crop_figure_relaxed"):
                continue  # 只审自动裁的，人工/原有配图不动
            f = os.path.join(ds, u.replace("/", os.sep))
            if not os.path.exists(f):
                continue
            tr, size = text_ratio(f)
            area = 0.0
            for r in (md.get("figure_source_regions") or []):
                if isinstance(r, dict) and r.get("sha256") == os.path.basename(u).rsplit(".", 1)[0]:
                    area = float(r.get("area_ratio_in_source") or 0)
            stats["checked"] += 1
            if tr <= 0.06 and area <= 0.60:
                verdict = "合格"
                stats["ok"] += 1
            elif tr <= 0.18 and area <= 0.75:
                verdict = "夹带文字"
                stats["slight"] += 1
            else:
                verdict = "不合格-已回退"
                stats["reverted"] += 1
                if a.apply:
                    rec["img_url"] = None
                    md["img_urls"] = []
                    md["figure_field_status"] = "pending"
                    md["figure_field_review_basis"] = (md.get("figure_field_review_basis") or "") + \
                        "；2026-12-05 纯净度复核未过（文字行占比 %.0f%%，占页 %.0f%%），退回待核" % (tr * 100, area * 100)
                    md["figure_source_regions"] = [r for r in (md.get("figure_source_regions") or [])
                                                   if not (isinstance(r, dict) and r.get("sha256") == os.path.basename(u).rsplit(".", 1)[0])]
                    md.pop("figure_field_update", None)
            out.append([md.get("id"), key, u, f"{tr:.3f}", f"{area:.3f}", verdict])

    print(json.dumps(stats, ensure_ascii=False))
    if not a.apply:
        return 0
    open(page_path, "w", encoding="utf-8", newline="\n").write(
        "window.courseReview = " + json.dumps(page, ensure_ascii=True, separators=(",", ":")) + ";")
    rows = page["rows"]
    open(os.path.join(ds, "questions.jsonl"), "w", encoding="utf-8", newline="\n").write(
        "".join(json.dumps(r, ensure_ascii=False, separators=(",", ":")) + "\n" for r in rows))
    json.dump(rows, open(os.path.join(ds, "questions.json"), "w", encoding="utf-8", newline="\n"),
              ensure_ascii=False, indent=2)
    log_dir = os.path.join(os.path.dirname(ds), "03-修订记录")
    with open(os.path.join(log_dir, "裁图纯净度复核.csv"), "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["样本编号", "所在数组", "配图", "文字行占比", "占页比", "判定"])
        w.writerows(out)
    print("已按复核结果落盘")
    return 0


if __name__ == "__main__":
    sys.exit(main())
