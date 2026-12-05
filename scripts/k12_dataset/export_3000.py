# -*- coding: utf-8 -*-
"""
export_3000.py —— 把全量 3000 条候选导出成独立数据集目录

组成：rows(575) + layout_pending(1810) + blocked(615) = 3000，retired_duplicates(3) 不带出。
输出目录：
  <OUT>/questions.jsonl     每行一题（模板 10 字段，紧凑 JSON）
  <OUT>/questions.json      JSON 数组
  <OUT>/images/...          所有被引用图片（硬链接，改不到源文件）
  <OUT>/splits/             有图 / 无图 / 模板合规 子集
  <OUT>/README.md           字段说明与统计
  <OUT>/export_report.json  条数、模板校验、重复、图片缺失等

用法：python export_3000.py --src "<02-处理好的数据>" --out "<目标目录>"
"""
import argparse
import json
import os
import shutil
import sys
from collections import Counter

TEMPLATE_FIELDS = ["question_type", "question", "img_url", "choices", "answers",
                   "grade", "subject", "source", "source_url", "meta_data"]
TYPES = {"single_choice", "multiple_choice", "fill_blank", "short_answer"}
IMG_KEYS = ("img_url",)


def validate(rec, root):
    bad = []
    if rec.get("question_type") not in TYPES:
        bad.append("question_type 非法")
    for f in ("question", "subject", "source"):
        if not isinstance(rec.get(f), str) or not rec.get(f).strip():
            bad.append(f + " 为空")
    if not isinstance(rec.get("choices"), dict):
        bad.append("choices 非对象")
    ans = rec.get("answers")
    if not isinstance(ans, list) or not ans or not all(isinstance(x, str) and x.strip() for x in ans):
        bad.append("answers 非非空字符串数组")
    if rec.get("question_type") in ("single_choice", "multiple_choice") and isinstance(rec.get("choices"), dict):
        if rec["question_type"] == "single_choice" and len(ans or []) != 1:
            bad.append("单选题答案数≠1")
        for x in (ans or []):
            if x not in rec["choices"]:
                bad.append("答案不在 choices")
    g = rec.get("grade")
    if g is not None and not (isinstance(g, int) and 1 <= g <= 12):
        bad.append("grade 越界")
    u = rec.get("img_url")
    if u is not None:
        if not isinstance(u, str) or u.startswith("/") or ".." in u or "\\" in u:
            bad.append("img_url 路径不合规")
        elif not os.path.exists(os.path.join(root, u.replace("/", os.sep))):
            bad.append("img_url 文件缺失")
    if not isinstance(rec.get("meta_data"), dict):
        bad.append("meta_data 非对象")
    return bad


def collect_images(rec):
    md = rec.get("meta_data") or {}
    paths = []
    if isinstance(rec.get("img_url"), str):
        paths.append(rec["img_url"])
    for u in md.get("img_urls") or []:
        if isinstance(u, str):
            paths.append(u)
    for u in md.get("question_crop_evidence") or []:
        if isinstance(u, str):
            paths.append(u)
    for u in md.get("choice_figure_regions") or []:
        if isinstance(u, dict) and isinstance(u.get("path"), str):
            paths.append(u["path"])
    for u in md.get("solution_figure_regions") or []:
        if isinstance(u, dict) and isinstance(u.get("path"), str):
            paths.append(u["path"])
    for u in md.get("answer_evidence") or []:
        if isinstance(u, dict) and isinstance(u.get("path"), str):
            paths.append(u["path"])
    for u in md.get("choice_source_evidence") or []:
        if isinstance(u, dict) and isinstance(u.get("path"), str):
            paths.append(u["path"])
    for u in md.get("transcription_source_evidence") or []:
        if isinstance(u, dict) and isinstance(u.get("path"), str):
            paths.append(u["path"])
    return sorted(set(p for p in paths if p))


def link_image(src_root, out_root, rel):
    s = os.path.join(src_root, rel.replace("/", os.sep))
    d = os.path.join(out_root, rel.replace("/", os.sep))
    if not os.path.exists(s) or os.path.exists(d):
        return os.path.exists(d)
    os.makedirs(os.path.dirname(d), exist_ok=True)
    try:
        os.link(s, d)
    except OSError:
        shutil.copy2(s, d)
    return True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    src, out = os.path.abspath(a.src), os.path.abspath(a.out)

    page = json.loads(open(os.path.join(src, "review-data.js"), encoding="utf-8").read().strip().split("=", 1)[1].strip().rstrip(";"))
    recs = []
    for key in ("rows", "layout_pending", "blocked"):
        for r in page[key]:
            recs.append((key, r))

    os.makedirs(out, exist_ok=True)
    os.makedirs(os.path.join(out, "splits"), exist_ok=True)

    linked = missing = 0
    for _, r in recs:
        for p in collect_images(r):
            if link_image(src, out, p):
                linked += 1
            else:
                missing += 1

    # 只保留模板 10 字段（meta_data 内保留小组自定义信息）
    clean = []
    for _, r in recs:
        clean.append({k: r.get(k) for k in TEMPLATE_FIELDS})

    with open(os.path.join(out, "questions.jsonl"), "w", encoding="utf-8", newline="\n") as f:
        for r in clean:
            f.write(json.dumps(r, ensure_ascii=False, separators=(",", ":")) + "\n")
    with open(os.path.join(out, "questions.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(clean, f, ensure_ascii=False, indent=2)
        f.write("\n")

    issues = [(r["meta_data"]["id"], validate(r, out)) for r in clean]
    bad = [(i, v) for i, v in issues if v]
    ids = [r["meta_data"]["id"] for r in clean]
    dup_ids = [k for k, v in Counter(ids).items() if v > 1]
    dup_q = [k for k, v in Counter(r["question"] for r in clean).items() if v > 1]

    withfig = [r for r in clean if r.get("img_url")]
    nofig = [r for r in clean if not r.get("img_url")]
    valid = [r for r in clean if not validate(r, out)]

    def dump(name, rows):
        with open(os.path.join(out, "splits", name), "w", encoding="utf-8", newline="\n") as f:
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False, separators=(",", ":")) + "\n")

    dump("with_figures.jsonl", withfig)
    dump("text_only.jsonl", nofig)
    dump("template_valid.jsonl", valid)

    report = {
        "source": src,
        "records": len(clean),
        "by_array": dict(Counter(k for k, _ in recs)),
        "with_figures": len(withfig),
        "text_only": len(nofig),
        "template_valid": len(valid),
        "template_issue_records": len(bad),
        "template_issue_samples": [{"id": i, "issues": v} for i, v in bad[:15]],
        "template_issue_counter": dict(Counter(x for _, v in bad for x in v)),
        "duplicate_ids": dup_ids,
        "duplicate_question_groups": len(dup_q),
        "images_linked": linked,
        "images_missing": missing,
        "by_subject": dict(Counter(r["subject"] for r in clean)),
        "by_type": dict(Counter(r["question_type"] for r in clean)),
        "by_grade": dict(Counter(str(r["grade"]) for r in clean)),
    }
    json.dump(report, open(os.path.join(out, "export_report.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=2)

    readme = f"""# K12-ScienceBench 第02组 · 全量数据集（{len(clean)} 条）

生成日期：2026-12-05　来源：K12-ScienceBench-第2组-v18-展示 / 02-处理好的数据

## 构成
- 总条数：**{len(clean)}**（已核对导出 {len(page['rows'])} + 字段待核对 {len(page['layout_pending'])} + 必填待补 {len(page['blocked'])}）
- 有配图：**{len(withfig)}**　无配图：**{len(nofig)}**
- 模板完全合规：**{len(valid)}**　存在模板问题：{len(bad)}（明细见 export_report.json）

## 文件
| 文件 | 说明 |
| --- | --- |
| questions.jsonl | 每行一题，标准 JSON，UTF-8 |
| questions.json | 同一批数据的 JSON 数组 |
| images/ | 所有被引用的图片（题图、整题截图、答案证据），路径与字段一致 |
| splits/with_figures.jsonl | 有配图子集（{len(withfig)} 条） |
| splits/text_only.jsonl | 无配图（纯文字题，{len(nofig)} 条） |
| splits/template_valid.jsonl | 模板校验通过子集（{len(valid)} 条），建议评测优先用这份 |
| export_report.json | 条数、模板校验、重复、图片缺失统计 |

## 字段（10 个，与《数据集收集模板》一致）
question_type / question / img_url / choices / answers / grade / subject / source / source_url / meta_data

- `img_url`：题干配图相对路径（如 images/figures/<sha256>.png），无图填 null；
  `meta_data.img_urls` 保存全部题干配图（多图时以数组为准）。
- `meta_data.question_crop_evidence`：整题截图，仅供复核，不是配图。
- `answers`：选择题为选项编号数组；填空/简答为可接受的完整答案（候选之间是"或"）。
- `meta_data`：采集与审核信息（id、题号、来源、答案证据、图片来源区域、裁切溯源等）。

## 已知情况
- 配图中 {sum(1 for r in clean if (r['meta_data'].get('figure_field_update') or {}).get('action','').startswith('auto_crop'))} 条由整题截图自动裁切得到（另有 {sum(1 for r in clean if not (r['meta_data'].get('figure_field_update') or {}).get('action',''))} 条为人工/原卷独立配图）；
  自动裁切的质量以 `03-修订记录/裁图纯净度复核.csv` 为准，建议图像题评测只用「合格」子集。
- 重复样本编号 {len(dup_ids)} 个；题干重复 {len(dup_q)} 组（未删除，按"不擅自删样本"保留）。
- 图片缺失 {missing} 处。

## 快速自检
```python
import json
rows = [json.loads(l) for l in open("questions.jsonl", encoding="utf-8")]
print(len(rows), rows[0]["meta_data"]["id"], rows[0]["img_url"])
```
"""
    open(os.path.join(out, "README.md"), "w", encoding="utf-8").write(readme)
    print(json.dumps(report, ensure_ascii=False, indent=1)[:3000])
    return 0


if __name__ == "__main__":
    sys.exit(main())
