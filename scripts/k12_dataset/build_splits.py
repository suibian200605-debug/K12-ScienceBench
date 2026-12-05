# -*- coding: utf-8 -*-
"""
build_splits.py —— 为「本地 AI 测试」切分可信子集

输出到 03-修订记录/子集/：
  eval_with_figures_trusted.jsonl   图像题可信集：原有独立配图(人工核过) + 纯净度复核=合格的自动裁图
  eval_with_figures_all.jsonl       全部有配图（含夹带少量文字的自动裁图，做压力测试用）
  eval_text_only.jsonl              纯文字题（img_url = null）
  split_summary.json                各集合条数与学科分布

用法：python build_splits.py --dataset "<02-处理好的数据>"
"""
import argparse
import csv
import json
import os
import sys
from collections import Counter


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", required=True)
    ap.add_argument("--audit-csv", default="")
    a = ap.parse_args()
    ds = os.path.abspath(a.dataset)
    log_dir = os.path.join(os.path.dirname(ds), "03-修订记录")
    audit_csv = a.audit_csv or os.path.join(log_dir, "裁图纯净度复核.csv")
    out_dir = os.path.join(log_dir, "子集")
    os.makedirs(out_dir, exist_ok=True)

    ok_ids = set()
    if os.path.exists(audit_csv):
        for r in csv.DictReader(open(audit_csv, encoding="utf-8-sig")):
            if r["判定"] == "合格":
                ok_ids.add(r["样本编号"])

    page = json.loads(open(os.path.join(ds, "review-data.js"), encoding="utf-8").read().strip().split("=", 1)[1].strip().rstrip(";"))
    recs = []
    for key in ("rows", "layout_pending", "blocked"):
        for r in page[key]:
            recs.append((key, r))

    trusted, withfig, text_only = [], [], []
    for key, r in recs:
        md = r["meta_data"]
        rid = md.get("id")
        if not r.get("img_url"):
            text_only.append((key, r)); continue
        withfig.append((key, r))
        action = (md.get("figure_field_update") or {}).get("action", "")
        if not action.startswith("auto_crop") or rid in ok_ids:
            trusted.append((key, r))

    def dump(name, items):
        with open(os.path.join(out_dir, name), "w", encoding="utf-8") as f:
            for _, r in items:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")

    dump("eval_with_figures_trusted.jsonl", trusted)
    dump("eval_with_figures_all.jsonl", withfig)
    dump("eval_text_only.jsonl", text_only)

    summary = {
        "dataset": ds,
        "trusted_with_figures": len(trusted),
        "all_with_figures": len(withfig),
        "text_only": len(text_only),
        "trusted_by_subject": dict(Counter(r["subject"] for _, r in trusted)),
        "with_figures_by_subject": dict(Counter(r["subject"] for _, r in withfig)),
        "text_only_by_subject": dict(Counter(r["subject"] for _, r in text_only)),
        "trusted_by_array": dict(Counter(k for k, _ in trusted)),
    }
    json.dump(summary, open(os.path.join(out_dir, "split_summary.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
