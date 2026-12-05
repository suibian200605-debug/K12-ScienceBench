# -*- coding: utf-8 -*-
"""
apply_figure_field.py —— 按指定图片修订「原题图」字段（可复现）

对应要求：把题目的原题图字段（顶层 img_url，浏览页显示为「原题图」；
同一张图同时登记在 meta_data.img_urls）改成指定的题图文件。

原则：
  * 只允许改 6 个字段（见 EDITABLE_TOP / EDITABLE_META），其他字段一个字节都不动；
    脚本用「受保护字段摘要」逐条校验，任何越权修改都会直接报错退出。
  * 不删除样本、不改标签、不填数值、不改样本编号。
  * 原始文件只读，结果写入新目录（另存为新文件）。
  * 图片路径统一使用 /，只用 images/figures/<sha256>.png 形式，不用绝对路径或 ..

用法：
  python apply_figure_field.py \
      --src-dir  "...\\K12-ScienceBench-第2组-v18-展示\\02-处理好的数据" \
      --dst-dir  "...\\K12-ScienceBench-第2组-v19-题图修订\\02-处理好的数据" \
      --image    "用户指定题图_0b113ec9.png" \
      --ids      SCHOOL-87b088c8b07f-17 \
      --date     2026-12-05 \
      [--dry-run]

  --ids 省略时自动定位：凡 img_url 或 meta_data.img_urls 已引用该图片 sha256 的记录。
"""
import argparse
import csv
import hashlib
import json
import os
import shutil
import sys

EDITABLE_TOP = {"img_url"}
EDITABLE_META = {
    "img_urls",
    "figure_field_status",
    "figure_field_review_basis",
    "figure_source_regions",
    "figure_field_update",
}

JSONL_NAME = "questions.jsonl"
JSON_NAME = "questions.json"
PAGE_NAME = "review-data.js"
SUMMARY_NAME = "review-summary.json"


# ---------- 基础工具 ----------
def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def canon(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def protected_digest(record):
    """受保护字段（= 记录去掉可编辑字段）的规范化摘要。"""
    top = {k: v for k, v in record.items() if k not in EDITABLE_TOP}
    meta = {k: v for k, v in (record.get("meta_data") or {}).items() if k not in EDITABLE_META}
    top["meta_data"] = meta
    return hashlib.sha256(canon(top).encode("utf-8")).hexdigest()


def load_jsonl(path):
    rows, raw = [], []
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                raw.append(line.rstrip("\n"))
                rows.append(json.loads(line))
    return rows, raw


def image_size(path):
    try:
        from PIL import Image
        with Image.open(path) as im:
            return im.size[0], im.size[1]
    except Exception:
        return None, None


# ---------- 修订 ----------
def revise_record(rec, asset_rel, img_sha, img_path, date, src_dir):
    """只改允许的字段，返回 (新记录, 变更列表)。"""
    new = json.loads(json.dumps(rec))  # 深拷贝
    md = new.setdefault("meta_data", {})
    changes = []

    old_top = new.get("img_url")
    if old_top != asset_rel:
        new["img_url"] = asset_rel
        changes.append(("img_url", old_top, asset_rel))

    old_imgs = list(md.get("img_urls") or [])
    new_imgs = [asset_rel] + [u for u in old_imgs if u != asset_rel and u != old_top]
    if new_imgs != old_imgs:
        md["img_urls"] = new_imgs
        changes.append(("meta_data.img_urls", old_imgs, new_imgs))

    old_status = md.get("figure_field_status")
    if old_status != "verified_figure":
        md["figure_field_status"] = "verified_figure"
        changes.append(("meta_data.figure_field_status", old_status, "verified_figure"))

    basis_old = md.get("figure_field_review_basis")
    addendum = ("；%s 按用户指定题图锁定「原题图」字段，指定文件 sha256=%s，"
                "与库内 images/figures/%s.png 逐字节一致" % (date, img_sha, img_sha))
    if addendum not in (basis_old or ""):
        md["figure_field_review_basis"] = (basis_old or "") + addendum
        changes.append(("meta_data.figure_field_review_basis", basis_old, md["figure_field_review_basis"]))

    regions = md.get("figure_source_regions")
    if isinstance(regions, list):
        hit = [r for r in regions if isinstance(r, dict) and (r.get("sha256") == img_sha or r.get("path") == asset_rel)]
        if not hit:
            regions.append({
                "path": asset_rel,
                "sha256": img_sha,
                "type": "user_supplied_figure",
                "source_sha256": md.get("source_sha256"),
                "note": "用户指定题图，按 sha256 命名入库",
            })
            changes.append(("meta_data.figure_source_regions", "未登记该图", "追加 user_supplied_figure 登记"))
        else:
            for r in hit:
                if r.get("path") != asset_rel:
                    r["path"] = asset_rel
                    changes.append(("meta_data.figure_source_regions[].path", None, asset_rel))

    update = {
        "date": date,
        "action": "set_question_figure_field",
        "requested_image_sha256": img_sha,
        "requested_image_archive": "03-修订记录/用户指定题图_0b113ec9.png",
        "previous_img_url": old_top,
        "previous_figure_field_status": old_status,
        "new_img_url": asset_rel,
        "verification": "img_url、meta_data.img_urls、浏览页「原题图」三处同源同一文件；文件 sha256 校验一致",
        "untouched": ["id", "question", "choices", "answers", "grade", "subject", "source",
                      "source_url", "answer_evidence", "content_review", "solution_figure_regions"],
    }
    prev_update = md.get("figure_field_update")
    if prev_update != update:
        md["figure_field_update"] = update
        changes.append(("meta_data.figure_field_update", prev_update, update))
    return new, changes


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src-dir", required=True)
    ap.add_argument("--dst-dir", required=True)
    ap.add_argument("--image", required=True)
    ap.add_argument("--ids", default="", help="逗号分隔的样本编号；留空=自动按图片 sha256 定位")
    ap.add_argument("--date", default="2026-12-05")
    ap.add_argument("--log-dir", default="", help="变更日志/核对输出目录；留空=src-dir 的同级 03-修订记录")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    src_dir, dst_dir = os.path.abspath(args.src_dir), os.path.abspath(args.dst_dir)
    img_path = os.path.abspath(args.image)
    img_sha = sha256_file(img_path)
    w, h = image_size(img_path)
    asset_rel = "images/figures/%s.png" % img_sha

    rows, raw_lines = load_jsonl(os.path.join(src_dir, JSONL_NAME))
    rows_json = json.load(open(os.path.join(src_dir, JSON_NAME), encoding="utf-8"))
    assert len(rows) == len(rows_json) == len(raw_lines), "jsonl / json / 原始行数不一致"
    assert rows == rows_json, "questions.json 与 questions.jsonl 内容不一致"
    print("源数据集：%d 条记录，字段 %d 个" % (len(rows), len(rows[0])))

    # 目标记录
    if args.ids.strip():
        targets = [x.strip() for x in args.ids.split(",") if x.strip()]
    else:
        targets = []
        for r in rows:
            md = r.get("meta_data") or {}
            urls = list(md.get("img_urls") or []) + [r.get("img_url")]
            if any(isinstance(u, str) and u.endswith(img_sha + ".png") for u in urls):
                targets.append(md.get("id"))
    id_index = {(r.get("meta_data") or {}).get("id"): i for i, r in enumerate(rows)}
    missing = [t for t in targets if t not in id_index]
    assert not missing, "样本编号不存在: %s" % missing
    print("目标记录：%s" % targets)

    # 素材入库（sha256 命名，逐字节复制）
    if not args.dry_run:
        os.makedirs(os.path.join(dst_dir, "images", "figures"), exist_ok=True)
        dst_img = os.path.join(dst_dir, asset_rel.replace("/", os.sep))
        if not os.path.exists(dst_img) or sha256_file(dst_img) != img_sha:
            shutil.copy2(img_path, dst_img)
        assert sha256_file(dst_img) == img_sha, "入库图片 sha256 不一致"
        print("图片入库：%s" % asset_rel)

    new_rows = [json.loads(json.dumps(r)) for r in rows]
    log_rows, changed_ids = [], []
    for qid in targets:
        i = id_index[qid]
        new_rec, changes = revise_record(rows[i], asset_rel, img_sha, img_path, args.date, src_dir)
        new_rows[i] = new_rec
        if changes:
            changed_ids.append(qid)
        for field, before, after in changes:
            log_rows.append([qid, field,
                             canon(before) if not isinstance(before, str) else before,
                             canon(after) if not isinstance(after, str) else after])

    # 受保护字段校验
    bad = [qid for qid, i in ((q, id_index[q]) for q in targets)
           if protected_digest(rows[i]) != protected_digest(new_rows[i])]
    assert not bad, "受保护字段被改动: %s" % bad
    untouch_ok = all(protected_digest(rows[i]) == protected_digest(new_rows[i]) for i in range(len(rows)))
    print("受保护字段（编号/题干/选项/答案/年级/学科/来源及全部审核证据）逐条一致:", untouch_ok)

    report = {
        "source_dataset": src_dir,
        "output_dataset": dst_dir,
        "records_before": len(rows),
        "records_after": len(new_rows),
        "image": {"file": img_path, "sha256": img_sha, "width": w, "height": h,
                  "stored_as": asset_rel, "bytes": os.path.getsize(img_path)},
        "targets": targets,
        "records_with_field_changes": changed_ids,
        "records_unchanged": len(new_rows) - len(changed_ids),
        "protected_fields_identical": untouch_ok,
        "field_changes": len(log_rows),
        "dry_run": args.dry_run,
    }

    if args.dry_run:
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0

    # 写 jsonl：未改动的记录原样复用原始行文本，保证序列化零漂移
    os.makedirs(dst_dir, exist_ok=True)
    changed_set = set(changed_ids)
    with open(os.path.join(dst_dir, JSONL_NAME), "w", encoding="utf-8", newline="\n") as f:
        for i, rec in enumerate(new_rows):
            qid = (rec.get("meta_data") or {}).get("id")
            if qid in changed_set:
                f.write(json.dumps(rec, ensure_ascii=False, separators=(",", ":")) + "\n")
            else:
                f.write(raw_lines[i] + "\n")

    # 写 json（与原始文件同样的 indent=2 / ensure_ascii=False 风格）
    with open(os.path.join(dst_dir, JSON_NAME), "w", encoding="utf-8", newline="\n") as f:
        json.dump(new_rows, f, ensure_ascii=False, indent=2)
        f.write("\n")

    # 重建浏览页数据（rows 换成修订后的 575 条，其余候选/阻断/重复留档保持原样）
    src_page = os.path.join(src_dir, PAGE_NAME)
    if os.path.exists(src_page):
        body = open(src_page, encoding="utf-8").read().strip().split("=", 1)[1].strip().rstrip(";")
        page = json.loads(body)
        page["rows"] = new_rows
        page["summary"].setdefault("figure_field_revision", {})
        page["summary"]["figure_field_revision"] = {
            "date": args.date,
            "requested_image_sha256": img_sha,
            "stored_as": asset_rel,
            "targets": targets,
            "field": "img_url（浏览页显示为「原题图」）",
            "protected_fields_identical": untouch_ok,
        }
        with open(os.path.join(dst_dir, PAGE_NAME), "w", encoding="utf-8", newline="\n") as f:
            f.write("window.courseReview = " + json.dumps(page, ensure_ascii=True, separators=(",", ":")) + ";")
        print("浏览页数据已重建：%s" % PAGE_NAME)

    # 复核摘要
    src_sum = os.path.join(src_dir, SUMMARY_NAME)
    if os.path.exists(src_sum):
        summary = json.load(open(src_sum, encoding="utf-8"))
        summary["figure_field_revision"] = {
            "date": args.date,
            "target_records": targets,
            "records_changed": len(changed_ids),
            "records_unchanged": len(new_rows) - len(changed_ids),
            "field": "img_url",
            "stored_as": asset_rel,
            "image_sha256": img_sha,
            "protected_fields_identical": untouch_ok,
            "browse_page_rebuilt": True,
        }
        with open(os.path.join(dst_dir, SUMMARY_NAME), "w", encoding="utf-8", newline="\n") as f:
            json.dump(summary, f, ensure_ascii=False, indent=2)
            f.write("\n")

    # 变更日志
    log_dir = os.path.abspath(args.log_dir) if args.log_dir else os.path.join(os.path.dirname(dst_dir), "03-修订记录")
    os.makedirs(log_dir, exist_ok=True)
    with open(os.path.join(log_dir, "变更日志.csv"), "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["样本编号", "字段", "修改前", "修改后"])
        writer.writerows(log_rows)
    with open(os.path.join(log_dir, "修订核对.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
        f.write("\n")

    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
