# -*- coding: utf-8 -*-
"""
apply_transcribed_answers.py —— 把「AI 读取答案证据图转录」的答案写回记录

输入 JSON：{ "<样本编号>": {"answer": "整题答案文本", "image": "evidence/answers/xxx.jpg"} }
写回：answers / meta_data.answer_transcription / source_answer_status
其余字段不动（受保护字段摘要断言）。
"""
import argparse
import hashlib
import json
import os
import sys

DATE = "2026-12-05"
PROTECTED_SKIP = {"answers", "meta_data"}


def canon(o):
    return json.dumps(o, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def digest(rec):
    t = {k: v for k, v in rec.items() if k not in PROTECTED_SKIP}
    md = {k: v for k, v in (rec.get("meta_data") or {}).items()
          if k not in {"answer_transcription", "source_answer_status", "schema_errors"}}
    t["meta_data"] = md
    return hashlib.sha256(canon(t).encode()).hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", required=True)
    ap.add_argument("--answers", required=True, help="JSON 文件：id -> {answer, image}")
    a = ap.parse_args()
    ds = os.path.abspath(a.dataset)
    patch = json.load(open(a.answers, encoding="utf-8-sig"))
    page_path = os.path.join(ds, "review-data.js")
    page = json.loads(open(page_path, encoding="utf-8").read().strip().split("=", 1)[1].strip().rstrip(";"))

    n = 0
    for key in ("rows", "layout_pending", "blocked"):
        for rec in page[key]:
            md = rec.get("meta_data") or {}
            rid = md.get("id")
            if rid not in patch:
                continue
            before = json.loads(json.dumps(rec))
            item = patch[rid]
            rec["answers"] = [item["answer"]]
            md["answer_transcription"] = {
                "date": DATE, "source_image": item["image"],
                "method": "读取答案证据图人工/AI 转录，按小问顺序合并为整题答案",
                "needs_human_check": True,
            }
            md["source_answer_status"] = "已按答案证据图转录（待教师复核）"
            md.pop("schema_errors", None)
            assert digest(before) == digest(rec), "受保护字段被改动: " + rid
            print("写入", rid)
            n += 1

    print("共写入", n, "条")
    open(page_path, "w", encoding="utf-8", newline="\n").write(
        "window.courseReview = " + json.dumps(page, ensure_ascii=True, separators=(",", ":")) + ";")
    rows = page["rows"]
    open(os.path.join(ds, "questions.jsonl"), "w", encoding="utf-8", newline="\n").write(
        "".join(json.dumps(r, ensure_ascii=False, separators=(",", ":")) + "\n" for r in rows))
    json.dump(rows, open(os.path.join(ds, "questions.json"), "w", encoding="utf-8", newline="\n"),
              ensure_ascii=False, indent=2)
    return 0


if __name__ == "__main__":
    sys.exit(main())

