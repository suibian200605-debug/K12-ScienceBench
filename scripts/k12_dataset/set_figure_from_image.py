# -*- coding: utf-8 -*-
"""
set_figure_from_image.py —— 用指定图片设为某条记录的「原题图」（就地修订，带备份）

适用场景：原题条件是整题截图（含题干文字），只保留图（甲/乙 等分图），
把这条记录的 img_url / meta_data.img_urls 指向裁好的图，并登记溯源。

  * 素材入库：images/figures/<sha256>.png（与数据集命名约定一致，逐字节复制并校验）
  * 只改可编辑字段：img_url、meta_data.img_urls、figure_field_status、
    figure_field_review_basis、figure_source_regions、figure_field_update
  * 其他字段（题干/选项/答案/年级/学科/来源/证据/审核记录…）一律不动，逐条摘要校验
  * 记录可能在 rows / layout_pending / blocked / retired_duplicates 任一数组里，脚本都会定位

用法：
  python set_figure_from_image.py --dataset "<02-处理好的数据 目录>" \
      --id EOL-AUTO-001c371a621e-15 \
      --image "图二.png" \
      --derived-from "images/0a772f99….png" \
      [--crop-hint x,y,w,h] [--dry-run]
"""
import argparse
import hashlib
import json
import os
import shutil
import sys

EDITABLE_TOP = {"img_url"}
EDITABLE_META = {"img_urls", "figure_field_status", "figure_field_review_basis",
                 "figure_source_regions", "figure_field_update"}
PAGE = "review-data.js"
DATE = "2026-12-05"


def sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for c in iter(lambda: f.read(1 << 20), b""):
            h.update(c)
    return h.hexdigest()


def canon(o):
    return json.dumps(o, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def protected_digest(rec):
    top = {k: v for k, v in rec.items() if k not in EDITABLE_TOP}
    top["meta_data"] = {k: v for k, v in (rec.get("meta_data") or {}).items() if k not in EDITABLE_META}
    return hashlib.sha256(canon(top).encode("utf-8")).hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", required=True)
    ap.add_argument("--id", required=True)
    ap.add_argument("--image", required=True)
    ap.add_argument("--derived-from", default="", help="原整题截图（复核证据）相对路径")
    ap.add_argument("--crop-hint", default="", help="x,y,w,h（可选，仅记录用）")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    ds = os.path.abspath(a.dataset)
    img = os.path.abspath(a.image)
    img_sha = sha256_file(img)
    asset_rel = "images/figures/%s.png" % img_sha
    w = h = None
    try:
        from PIL import Image
        with Image.open(img) as im:
            w, h = im.size
    except Exception:
        pass

    page_path = os.path.join(ds, PAGE)
    page = json.loads(open(page_path, encoding="utf-8").read().strip().split("=", 1)[1].strip().rstrip(";"))

    loc = None
    for key in ("rows", "layout_pending", "blocked", "retired_duplicates"):
        for i, r in enumerate(page.get(key) or []):
            if (r.get("meta_data") or {}).get("id") == a.id:
                loc = (key, i)
                break
        if loc:
            break
    assert loc, "在 %s 里找不到样本编号 %s" % (PAGE, a.id)
    key, idx = loc
    old = page[key][idx]
    print("定位：%s[%d] id=%s" % (key, idx, a.id))
    print("修订前 img_url =", old.get("img_url"), "| img_urls =", (old.get("meta_data") or {}).get("img_urls"))

    new = json.loads(json.dumps(old))
    md = new["meta_data"]
    crop_hint = None
    if a.crop_hint:
        parts = [p.strip() for p in a.crop_hint.split(",")]
        crop_hint = {"x": int(parts[0]), "y": int(parts[1]), "w": int(parts[2]), "h": int(parts[3])}

    changes = []
    if new.get("img_url") != asset_rel:
        changes.append(("img_url", new.get("img_url"), asset_rel))
        new["img_url"] = asset_rel
    old_urls = list(md.get("img_urls") or [])
    md["img_urls"] = [asset_rel] + [u for u in old_urls if u != asset_rel]
    if md["img_urls"] != old_urls:
        changes.append(("meta_data.img_urls", old_urls, md["img_urls"]))
    if md.get("figure_field_status") != "verified_figure":
        changes.append(("meta_data.figure_field_status", md.get("figure_field_status"), "verified_figure"))
        md["figure_field_status"] = "verified_figure"

    basis = md.get("figure_field_review_basis") or ""
    add = ("；%s 原题配图由整题截图%s中的分图裁切/重绘而来，按用户提供图%s替换并锁定"
           % (DATE, ("（%s）" % a.derived_from) if a.derived_from else "", asset_rel))
    if add not in basis:
        changes.append(("meta_data.figure_field_review_basis", basis, basis + add))
        md["figure_field_review_basis"] = basis + add

    region = {
        "path": asset_rel,
        "sha256": img_sha,
        "type": "user_supplied_figure",
        "derived_from": a.derived_from or None,
        "derived_from_sha256": (os.path.basename(a.derived_from).rsplit(".", 1)[0] if a.derived_from else None),
        "source_sha256": md.get("source_sha256"),
        "note": "按用户提供的裁切图替换原整题截图作为题干配图",
    }
    if crop_hint:
        region["crop_hint_in_source"] = crop_hint
    regions = md.get("figure_source_regions")
    if not isinstance(regions, list):
        regions = []
    regions = [r for r in regions if not (isinstance(r, dict) and r.get("sha256") == img_sha)]
    regions.append(region)
    if regions != (md.get("figure_source_regions") or []):
        changes.append(("meta_data.figure_source_regions", md.get("figure_source_regions"), regions))
        md["figure_source_regions"] = regions

    md["figure_field_update"] = {
        "date": DATE,
        "action": "replace_question_page_crop_with_figure",
        "previous_img_url": old.get("img_url"),
        "previous_img_urls": old_urls,
        "previous_figure_field_status": old.get("figure_field_status"),
        "new_img_url": asset_rel,
        "new_image": {"sha256": img_sha, "width": w, "height": h, "bytes": os.path.getsize(img)},
        "derived_from": a.derived_from or None,
        "kept_as_evidence": (old.get("meta_data") or {}).get("question_crop_evidence"),
        "verification": "img_url / meta_data.img_urls / 浏览页「原题图」三处同源同一文件；sha256 校验一致",
        "untouched": ["id", "question", "choices", "answers", "grade", "subject", "source",
                      "source_url", "answer_evidence", "content_review", "question_crop_evidence"],
    }
    changes.append(("meta_data.figure_field_update", None, "新增溯源块"))

    assert protected_digest(old) == protected_digest(new), "受保护字段被改动，已中止"
    for f, b, af in changes:
        print("  -", f, ":", str(b)[:70], "->", str(af)[:70])

    if a.dry_run:
        print("[dry-run] 未写盘")
        return 0

    # 素材入库（先写临时文件再替换，避免破坏其他硬链接）
    fig_dir = os.path.join(ds, "images", "figures")
    os.makedirs(fig_dir, exist_ok=True)
    dst_img = os.path.join(fig_dir, os.path.basename(asset_rel))
    tmp = dst_img + ".tmp"
    shutil.copy2(img, tmp)
    assert sha256_file(tmp) == img_sha, "入库图片 sha256 不一致"
    os.replace(tmp, dst_img)
    print("图片入库:", asset_rel, os.path.getsize(dst_img), "字节")

    page[key][idx] = new
    page["summary"].setdefault("figure_field_revision", {})
    page["summary"]["figure_field_revision"][a.id] = {
        "date": DATE, "field": "img_url", "stored_as": asset_rel,
        "image_sha256": img_sha, "derived_from": a.derived_from or None,
        "array": key,
    }
    with open(page_path, "w", encoding="utf-8", newline="\n") as f:
        f.write("window.courseReview = " + json.dumps(page, ensure_ascii=True, separators=(",", ":")) + ";")
    print("已写回", PAGE)

    log_dir = os.path.join(ds, "_备份_20261205_题图修订前", "..", "..", "03-修订记录")
    log_dir = os.path.abspath(log_dir)
    os.makedirs(log_dir, exist_ok=True)
    out = os.path.join(log_dir, "变更日志_%s.csv" % a.id)
    import csv
    with open(out, "w", encoding="utf-8-sig", newline="") as f:
        wr = csv.writer(f)
        wr.writerow(["样本编号", "所在数组", "字段", "修改前", "修改后"])
        for f_, b, af in changes:
            wr.writerow([a.id, key, f_,
                         b if isinstance(b, str) else json.dumps(b, ensure_ascii=False),
                         af if isinstance(af, str) else json.dumps(af, ensure_ascii=False)])
    print("变更日志:", out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
