# -*- coding: utf-8 -*-
"""
batch_extract.py —— 把「整题截图」批量裁成题干配图，并写回原题图字段（v18 就地修订）

对每条 img_url 为空的记录：
  1. 取它的 question_crop_evidence（整题截图，可能多页）；
  2. 用 figdet3.analyze 找配图区域；
  3. 置信度规则通过 → 裁切、按 sha256 存 images/figures/、写 img_url / img_urls /
     figure_field_status / figure_source_regions / figure_field_update；
  4. 不通过 → 不改数据，登记到「待人工确认」清单（QC 页面 + CSV）。

置信度规则（全部满足才自动采纳）：
  a. 找到图形块；
  b. 裁切面积占比 ≤ 0.60；
  c. 高度 ≥ 60 px；宽高比 0.6–6；
  d. 裁切区域内「文字行（墨迹>0.12 行宽）」占比 ≤ 8%；
  e. 该图不触边（左右各留 ≥2% 才不算整页）。

用法：
  python batch_extract.py --dataset "<02-处理好的数据>" [--dry-run] [--limit N]
"""
import argparse
import csv
import hashlib
import json
import os
import sys

import numpy as np

import figdet3


def sha256_bytes(b):
    return hashlib.sha256(b).hexdigest()


def text_row_ratio(im, box):
    a = np.asarray(im, dtype=np.int32)
    W = im.size[0]
    lum = (a[..., 0] * 299 + a[..., 1] * 587 + a[..., 2] * 114) // 1000
    ink = lum < figdet3.INK_LUM
    x0, y0, x1, y1 = box
    sub = ink[y0:y1, x0:x1]
    if sub.size == 0:
        return 1.0
    r = sub.sum(1) / float(max(1, x1 - x0))
    return float((r > 0.12).mean())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", required=True)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--limit", type=int, default=0)
    a = ap.parse_args()
    ds = os.path.abspath(a.dataset)
    page_path = os.path.join(ds, "review-data.js")
    page = json.loads(open(page_path, encoding="utf-8").read().strip().split("=", 1)[1].strip().rstrip(";"))

    fig_dir = os.path.join(ds, "images", "figures")
    os.makedirs(fig_dir, exist_ok=True)

    DATE = "2026-12-05"
    stats = {"records_considered": 0, "accepted": 0, "no_figure": 0, "uncertain": 0, "changed_records": 0}
    rows_out = []
    qc = []
    done = 0

    for key in ("rows", "layout_pending", "blocked"):
        for rec in page.get(key) or []:
            md = rec.get("meta_data") or {}
            if rec.get("img_url") is not None:
                continue
            crops = [p for p in (md.get("question_crop_evidence") or []) if isinstance(p, str)]
            if not crops:
                continue
            stats["records_considered"] += 1
            if a.limit and done >= a.limit:
                break
            done += 1
            rid = md.get("id")
            best = None
            used = None
            for cp in crops:
                f = os.path.join(ds, cp.replace("/", os.sep))
                if not os.path.exists(f):
                    continue
                try:
                    bx = figdet3.analyze(f)
                except Exception as e:
                    bx = None
                    rows_out.append([rid, key, cp, "分析异常", str(e), "", "", ""])
                if not bx:
                    continue
                im = figdet3.load_rgb(f)
                tr = text_row_ratio(im, bx["box"])
                cand = {"crop": cp, "path": f, "det": bx, "text_ratio": round(tr, 4)}
                if best is None or cand["det"]["area_ratio"] > best["det"]["area_ratio"]:
                    best = cand
            if best is None:
                stats["no_figure"] += 1
                rows_out.append([rid, key, ",".join(crops), "未发现图形", "", "", "", ""])
                continue

            det = best["det"]
            W, H = figdet3.load_rgb(best["path"]).size
            x0, y0, x1, y1 = det["box"]
            ok = (det["area_ratio"] <= 0.60 and det["h"] >= 60 and 0.6 <= det["w"] / det["h"] <= 6
                  and best["text_ratio"] <= 0.08 and x0 > 0.02 * W and x1 < 0.98 * W)
            if not ok:
                stats["uncertain"] += 1
                qc.append({"id": rid, "array": key, "subject": rec.get("subject"),
                           "crop": best["crop"], "box": det["box"], "area_ratio": det["area_ratio"],
                           "text_ratio": best["text_ratio"], "reason": "置信度不足"})
                rows_out.append([rid, key, best["crop"], "待人工确认", json.dumps(det["box"]),
                                 det["area_ratio"], best["text_ratio"], ""])
                continue

            # 裁切 → 存盘 → 写字段
            im = figdet3.crop_image(best["path"], det["box"])
            buf = os.path.join(fig_dir, "_tmp.png")
            im.save(buf, "PNG", optimize=True)
            data = open(buf, "rb").read()
            os.remove(buf)
            sha = sha256_bytes(data)
            rel = "images/figures/%s.png" % sha
            dst = os.path.join(fig_dir, sha + ".png")
            if not a.dry_run and not os.path.exists(dst):
                with open(dst, "wb") as f:
                    f.write(data)
            if a.dry_run:
                pass
            else:
                rec["img_url"] = rel
                md["img_urls"] = [rel]
                md["figure_field_status"] = "verified_figure"
                md["figure_field_review_basis"] = (md.get("figure_field_review_basis") or "") + \
                    "；%s 由整题截图 %s 自动裁出（区域 %s，占页 %.1f%%）" % (DATE, best["crop"], det["box"], det["area_ratio"] * 100)
                regions = md.get("figure_source_regions")
                if not isinstance(regions, list):
                    regions = []
                regions = [r for r in regions if not (isinstance(r, dict) and r.get("sha256") == sha)]
                regions.append({
                    "path": rel, "sha256": sha, "type": "png_region_from_question_crop",
                    "derived_from": best["crop"],
                    "derived_from_sha256": os.path.basename(best["crop"]).rsplit(".", 1)[0],
                    "crop_box_in_source": det["box"],
                    "area_ratio_in_source": det["area_ratio"],
                    "source_sha256": md.get("source_sha256"),
                    "note": "自动裁切（figdet3），人工抽查用 QC 清单",
                })
                md["figure_source_regions"] = regions
                md["figure_field_update"] = {
                    "date": DATE, "action": "auto_crop_figure_from_question_crop",
                    "previous_img_url": None, "new_img_url": rel,
                    "derived_from": best["crop"], "crop_box_in_source": det["box"],
                    "kept_as_evidence": md.get("question_crop_evidence"),
                    "verification": "裁切区域通过置信度规则；原整题截图保留为复核证据",
                }
                stats["changed_records"] += 1
            stats["accepted"] += 1
            rows_out.append([rid, key, best["crop"], "已裁切入库", json.dumps(det["box"]),
                             det["area_ratio"], best["text_ratio"], rel])

    print(json.dumps(stats, ensure_ascii=False))
    if a.dry_run:
        return 0

    page["summary"].setdefault("figure_auto_extraction", {})
    page["summary"]["figure_auto_extraction"] = dict(stats, date=DATE, method="figdet3 行密度+长线判定",
                                                     qc_records=len(qc))
    with open(page_path, "w", encoding="utf-8", newline="\n") as f:
        f.write("window.courseReview = " + json.dumps(page, ensure_ascii=True, separators=(",", ":")) + ";")

    # 导出 575 条（rows）
    rows = page["rows"]
    with open(os.path.join(ds, "questions.jsonl"), "w", encoding="utf-8", newline="\n") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False, separators=(",", ":")) + "\n")
    with open(os.path.join(ds, "questions.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(rows, f, ensure_ascii=False, indent=2)
        f.write("\n")

    log_dir = os.path.join(os.path.dirname(ds), "03-修订记录")
    os.makedirs(log_dir, exist_ok=True)
    with open(os.path.join(log_dir, "批量裁图结果.csv"), "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["样本编号", "所在数组", "整题截图", "结果", "裁切框", "占页比", "文字行占比", "新图路径"])
        w.writerows(rows_out)
    json.dump(qc, open(os.path.join(log_dir, "待人工确认.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("写入完成；待人工确认 %d 条" % len(qc))
    return 0


if __name__ == "__main__":
    sys.exit(main())
