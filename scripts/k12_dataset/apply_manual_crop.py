# -*- coding: utf-8 -*-
"""
apply_manual_crop.py —— 人工修正某条记录的配图（按裁切框重裁，或直接指定一张图）

用法示例：
  # 1) 用整题截图 + 手调框重裁（框给像素坐标 x0,y0,x1,y1）
  python apply_manual_crop.py --dataset "<02-处理好的数据>" --id SCHOOL-xxxx-15 \
      --from-crop images/0a772f99….png --box 150,529,949,899

  # 2) 直接用一张已裁好的图（自己 PS/截图裁好后指过来）
  python apply_manual_crop.py --dataset "<02-处理好的数据>" --id SCHOOL-xxxx-15 \
      --image "D:\\裁好的图.png"

只改 img_url / meta_data.img_urls / figure_field_status / figure_field_review_basis /
figure_source_regions / figure_field_update，其余字段摘要校验不变。
"""
import argparse
import hashlib
import json
import os
import shutil
import sys

import figdet3

EDITABLE_TOP = {"img_url"}
EDITABLE_META = {"img_urls", "figure_field_status", "figure_field_review_basis",
                 "figure_source_regions", "figure_field_update"}
DATE = "2026-12-05"


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for c in iter(lambda: f.read(1 << 20), b""):
            h.update(c)
    return h.hexdigest()


def canon(o):
    return json.dumps(o, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def prot(rec):
    t = {k: v for k, v in rec.items() if k not in EDITABLE_TOP}
    t["meta_data"] = {k: v for k, v in rec["meta_data"].items() if k not in EDITABLE_META}
    return hashlib.sha256(canon(t).encode()).hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", required=True)
    ap.add_argument("--id", required=True)
    ap.add_argument("--image", default="")
    ap.add_argument("--from-crop", default="")
    ap.add_argument("--box", default="")
    a = ap.parse_args()
    ds = os.path.abspath(a.dataset)

    page_path = os.path.join(ds, "review-data.js")
    page = json.loads(open(page_path, encoding="utf-8").read().strip().split("=", 1)[1].strip().rstrip(";"))
    loc = None
    for key in ("rows", "layout_pending", "blocked", "retired_duplicates"):
        for i, r in enumerate(page.get(key) or []):
            if (r.get("meta_data") or {}).get("id") == a.id:
                loc = (key, i); break
        if loc:
            break
    assert loc, "找不到记录 " + a.id
    key, idx = loc
    rec = page[key][idx]
    before = json.loads(json.dumps(rec))

    fig_dir = os.path.join(ds, "images", "figures")
    os.makedirs(fig_dir, exist_ok=True)
    tmp = os.path.join(fig_dir, "_manual_tmp.png")

    if a.image:
        im = figdet3.load_rgb(os.path.abspath(a.image))
        derived = None
        box = None
    else:
        assert a.from_crop and a.box, "需要 --image，或 --from-crop 与 --box"
        src = os.path.join(ds, a.from_crop.replace("/", os.sep))
        assert os.path.exists(src), "原图不存在: " + src
        x0, y0, x1, y1 = [int(v) for v in a.box.split(",")]
        im = figdet3.crop_image(src, [x0, y0, x1, y1], margin=6)
        derived, box = a.from_crop, [x0, y0, x1, y1]

    im.save(tmp, "PNG", optimize=True)
    data = open(tmp, "rb").read()
    os.remove(tmp)
    h = hashlib.sha256(data).hexdigest()
    rel = "images/figures/%s.png" % h
    dst = os.path.join(fig_dir, h + ".png")
    if not os.path.exists(dst):
        open(dst, "wb").write(data)

    md = rec["meta_data"]
    rec["img_url"] = rel
    md["img_urls"] = [rel]
    md["figure_field_status"] = "verified_figure"
    md["figure_field_review_basis"] = (md.get("figure_field_review_basis") or "") + \
        "；%s 人工确认裁切（%s）" % (DATE, ("框 %s @ %s" % (box, derived)) if box else "外部裁好图")
    regions = md.get("figure_source_regions")
    if not isinstance(regions, list):
        regions = []
    regions = [r for r in regions if not (isinstance(r, dict) and r.get("sha256") == h)]
    regions.append({"path": rel, "sha256": h, "type": "manual_crop" if box else "manual_image",
                    "derived_from": derived, "crop_box_in_source": box,
                    "source_sha256": md.get("source_sha256")})
    md["figure_source_regions"] = regions
    md["figure_field_update"] = {"date": DATE, "action": "manual_crop_fix", "new_img_url": rel,
                                 "derived_from": derived, "crop_box_in_source": box,
                                 "kept_as_evidence": md.get("question_crop_evidence")}

    assert prot(before) == prot(rec), "受保护字段被改动，已中止"
    page[key][idx] = rec
    open(page_path, "w", encoding="utf-8", newline="\n").write(
        "window.courseReview = " + json.dumps(page, ensure_ascii=True, separators=(",", ":")) + ";")
    rows = page["rows"]
    open(os.path.join(ds, "questions.jsonl"), "w", encoding="utf-8", newline="\n").write(
        "".join(json.dumps(r, ensure_ascii=False, separators=(",", ":")) + "\n" for r in rows))
    json.dump(rows, open(os.path.join(ds, "questions.json"), "w", encoding="utf-8", newline="\n"),
              ensure_ascii=False, indent=2)
    print("已更新", a.id, "->", rel)
    return 0


if __name__ == "__main__":
    sys.exit(main())
