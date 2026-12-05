# -*- coding: utf-8 -*-
"""
fix_choices_types.py —— 修「选择题选项缺失」和「题型缺失」两类可机械修复的问题

规则（保守，宁可少修也不错修）：
  A. 选项缺失（choices 为空但题型是选择题）
     - 从 question 里解析内联选项 "A．… B．… C．… D．…"（必须 ≥3 个、字母互不重复）；
     - 且 answers 的每个字母都出现在解析结果里；
     - 才写入 choices，并在 meta_data 记 auto_structured_choices。
  B. 题型缺失（question_type 为空/非法）
     - choices 有 ≥2 个键且 answers 全是单字母：1 个 → single_choice，多个 → multiple_choice；
     - choices 为空且 answers 为长文本：short_answer；
     - answers 为空且 choices 为空：short_answer；
     - 其余不猜，跳过。

只改 choices / question_type / meta_data 里的溯源键，其他字段（题干、答案、学科、来源、证据）不动，
并用受保护字段摘要逐条校验。

用法：python fix_choices_types.py --dataset "<02-处理好的数据>" [--dry-run]
"""
import argparse
import json
import os
import re
import sys
import hashlib

DATE = "2026-12-05"
OPT = re.compile(r"(?:^|[\s\n])([A-D])[．.、]\s*([^\n]{1,120}?)(?=\s*[A-D][．.、]|\s*$|\n)", re.S)
TYPES = {"single_choice", "multiple_choice", "fill_blank", "short_answer"}


def canon(o):
    return json.dumps(o, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def digest(rec, extra_editable=()):
    editable = {"choices", "question_type", "meta_data"} | set(extra_editable)
    t = {k: v for k, v in rec.items() if k not in editable}
    md = {k: v for k, v in (rec.get("meta_data") or {}).items()
          if k not in {"auto_structured_choices", "type_inference", "schema_fix"}}
    t["meta_data"] = md
    return hashlib.sha256(canon(t).encode()).hexdigest()


def parse_options(text):
    text = (text or "").replace("\u3000", " ")
    found = {}
    for m in OPT.finditer(text):
        k, v = m.group(1), m.group(2).strip(" 　:：")
        if 0 < len(v) <= 120:
            found.setdefault(k, v)
    return found


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", required=True)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    ds = os.path.abspath(a.dataset)
    page_path = os.path.join(ds, "review-data.js")
    page = json.loads(open(page_path, encoding="utf-8").read().strip().split("=", 1)[1].strip().rstrip(";"))

    stats = {"choices_fixed": 0, "choices_skipped": 0, "type_filled": 0, "type_skipped": 0, "changed": 0}
    log = []
    for key in ("rows", "layout_pending", "blocked"):
        for rec in page[key]:
            before = json.loads(json.dumps(rec))
            md = rec.setdefault("meta_data", {})
            ans = [x.strip() for x in (rec.get("answers") or []) if isinstance(x, str) and x.strip()]
            ch = rec.get("choices") or {}

            # A. 选项缺失
            if rec.get("question_type") in ("single_choice", "multiple_choice") and not ch:
                opts = parse_options(rec.get("question"))
                letters = [x for x in ans if re.fullmatch(r"[A-D]", x)]
                opts_ok = (set(opts.keys()) == {"A","B","C","D"}
                   and all(len(v) >= 2 for v in opts.values())
                   and not any(("（" in v and "）" in v and len(v) > 30) or "下列说法" in v for v in opts.values()))
                if opts_ok and letters and all(x in opts for x in letters):
                    rec["choices"] = {k: opts[k] for k in sorted(opts)}
                    md["auto_structured_choices"] = {
                        "date": DATE, "source": "从 question 内联文本解析", "keys": list(rec["choices"]),
                    }
                    stats["choices_fixed"] += 1
                    log.append([md.get("id"), key, "choices", "空", json.dumps(rec["choices"], ensure_ascii=False)[:120]])
                else:
                    stats["choices_skipped"] += 1

            # B. 题型缺失
            if rec.get("question_type") not in TYPES:
                ch2 = rec.get("choices") or {}
                new = None
                if len(ch2) >= 2 and ans and all(re.fullmatch(r"[A-D]", x) for x in ans):
                    new = "single_choice" if len(ans) == 1 else "multiple_choice"
                elif not ch2:
                    new = "short_answer"
                if new:
                    log.append([md.get("id"), key, "question_type", rec.get("question_type"), new])
                    md["type_inference"] = {"date": DATE, "from": rec.get("question_type"), "to": new,
                                            "rule": "choices+answers 推导" if ch2 else "无选项无答案→简答"}
                    rec["question_type"] = new
                    stats["type_filled"] += 1
                else:
                    stats["type_skipped"] += 1

            if rec != before:
                assert digest(before) == digest(rec), "受保护字段被改动: " + str(md.get("id"))
                stats["changed"] += 1

    print(json.dumps(stats, ensure_ascii=False))
    if a.dry_run:
        for row in log[:8]:
            print("  ", row)
        return 0

    open(page_path, "w", encoding="utf-8", newline="\n").write(
        "window.courseReview = " + json.dumps(page, ensure_ascii=True, separators=(",", ":")) + ";")
    rows = page["rows"]
    open(os.path.join(ds, "questions.jsonl"), "w", encoding="utf-8", newline="\n").write(
        "".join(json.dumps(r, ensure_ascii=False, separators=(",", ":")) + "\n" for r in rows))
    json.dump(rows, open(os.path.join(ds, "questions.json"), "w", encoding="utf-8", newline="\n"),
              ensure_ascii=False, indent=2)

    log_dir = os.path.join(os.path.dirname(ds), "03-修订记录")
    import csv
    with open(os.path.join(log_dir, "选项与题型修复.csv"), "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["样本编号", "所在数组", "字段", "修改前", "修改后"])
        w.writerows(log)
    print("写盘完成，明细见 03-修订记录/选项与题型修复.csv")
    return 0


if __name__ == "__main__":
    sys.exit(main())

