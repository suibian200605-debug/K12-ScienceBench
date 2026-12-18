#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 k12 工作集转成精简、扁平、可直接评测的 JSONL。

输出字段（全部扁平，无嵌套对象）：
  id, subject, grade, type, question, options, answer, images, answer_source, source, source_url

type: single | multiple | short | blank
options: 选择题为 {"A":..,"B":..,"C":..,"D":..}，其余为 null
answer:  选择题为选项字母数组；填空/简答为文本数组
images:  图片相对路径数组，无图为 []
"""
import json, os, re, csv, hashlib
from collections import Counter

ROOT = r"D:\杨文文"
SRC = os.path.join(ROOT, "audit")
OUT = os.path.join(ROOT, "release-lite")
CH = ["A", "B", "C", "D"]
TYPE_MAP = {"single_choice": "single", "multiple_choice": "multiple",
            "short_answer": "short", "fill_blank": "blank"}
opt_line = re.compile(r"(?m)^[ \t]*([A-D])[ \t]*[\.．、,，:：][ \t]*")
md_img = re.compile(r"!\[[^\]]*\]\([^)]*\)")

passed = json.load(open(os.path.join(SRC, "passed2287.json"), encoding="utf-8"))
blocked = json.load(open(os.path.join(SRC, "blocked713.json"), encoding="utf-8"))


def split_choices(q):
    hits = list(opt_line.finditer(q))
    letters = [h.group(1) for h in hits]
    for i in range(len(letters) - 3):
        if letters[i:i + 4] == CH:
            start = hits[i].start()
            end = hits[i + 4].start() if i + 4 < len(hits) else len(q)
            seg = q[start:end]
            sub = list(opt_line.finditer(seg))
            parts = {}
            for j, m in enumerate(sub):
                s = m.end()
                e = sub[j + 1].start() if j + 1 < len(sub) else len(seg)
                parts[m.group(1)] = seg[s:e].strip()
            if all(parts.get(k) for k in CH):
                return q[:start].rstrip(), {k: re.sub(r"\s*\n\s*", " ", parts[k]).strip() for k in CH}
    return None


def clean_text(s):
    s = md_img.sub("", s or "")
    s = re.sub(r"[ \t]+\n", "\n", s)
    return re.sub(r"\n{3,}", "\n\n", s).strip()


def convert(rec):
    md = rec.get("meta_data") or {}
    qtype = TYPE_MAP.get(rec.get("question_type"))
    q = rec.get("question") or ""
    choices = rec.get("choices") or {}
    answers = rec.get("answers") or []
    issues = []

    if qtype is None:
        sp = split_choices(q)
        if sp:
            q, choices = sp
            qtype = "single" if len(answers) <= 1 else "multiple"
            issues.append("type_from_option_lines")
        elif answers and all(str(a).strip() in CH for a in answers):
            qtype = "single" if len(answers) <= 1 else "multiple"
            issues.append("type_from_letter_answer")
        else:
            issues.append("type_unknown")

    if qtype in ("single", "multiple") and not all(k in choices for k in CH):
        sp = split_choices(q)
        if sp:
            q, choices = sp
            issues.append("options_from_stem")
        else:
            issues.append("options_missing")

    # 题干里重复的选项行去掉
    if qtype in ("single", "multiple") and all(k in choices for k in CH):
        norm = lambda s: re.sub(r"[\s\u3000]+", "", str(s or ""))
        kept = []
        for line in q.split("\n"):
            m = opt_line.match(line)
            if m and norm(line[m.end():]) == norm(choices.get(m.group(1))):
                continue
            kept.append(line)
        q = "\n".join(kept)

    q = clean_text(q)

    if not (isinstance(answers, list) and answers and all(isinstance(a, str) and a.strip() for a in answers)):
        issues.append("answer_missing")
    if md.get("content_hold"):
        issues.append("content_hold")
    if qtype in ("single", "multiple"):
        if not all(k in choices for k in CH):
            issues.append("options_missing")
        elif any(a not in CH for a in answers):
            issues.append("answer_not_in_options")

    grade = rec.get("grade")
    if not isinstance(grade, int):
        title = md.get("paper_title") or rec.get("source") or ""
        grade = 12 if md.get("paper_type") == "考试真题" and "高考" in title else None
        if grade is None:
            issues.append("grade_unknown")

    imgs = []
    for u in ([rec.get("img_url")] if rec.get("img_url") else []) + (md.get("img_urls") or []):
        if u and u not in imgs:
            imgs.append(u)

    paper = re.sub(r"，原题第\d+题$", "", rec.get("source") or "")
    qno = md.get("question_number")
    out = {
        "id": md.get("id"),
        "subject": rec.get("subject"),
        "grade": grade,
        "type": qtype,
        "question": q,
        "options": {k: choices[k] for k in CH} if qtype in ("single", "multiple") and all(k in choices for k in CH) else None,
        "answer": answers,
        "images": imgs,
        "answer_source": md.get("source_answer_status"),
        "source": f"{paper} ｜ 第{qno}题" if qno is not None else paper,
        "source_url": rec.get("source_url"),
    }
    hard = {"answer_missing", "options_missing", "type_unknown",
            "answer_not_in_options", "content_hold"}
    if grade is None:
        hard.add("grade_unknown")
    return out, sorted(set(issues)), bool(hard & set(issues))


os.makedirs(OUT, exist_ok=True)
ok, bad = [], []
stat = Counter()
for rec in passed + blocked:
    out, issues, reject = convert(rec)
    if reject or out["type"] is None:
        bad.append({"id": out["id"], "subject": out["subject"], "type": out["type"],
                    "issues": issues, "question": (out["question"] or "")[:120]})
        for i in issues:
            stat["reject:" + i] += 1
    else:
        ok.append(out)
        stat["ok"] += 1
        for i in issues:
            stat["note:" + i] += 1

with open(os.path.join(OUT, "questions.jsonl"), "w", encoding="utf-8", newline="\n") as f:
    for r in ok:
        f.write(json.dumps(r, ensure_ascii=False) + "\n")
with open(os.path.join(OUT, "problems.jsonl"), "w", encoding="utf-8", newline="\n") as f:
    for r in bad:
        f.write(json.dumps(r, ensure_ascii=False) + "\n")

cols = ["id", "subject", "grade", "type", "question", "options", "answer",
        "images", "answer_source", "source", "source_url"]
with open(os.path.join(OUT, "questions.csv"), "w", encoding="utf-8-sig", newline="") as f:
    w = csv.writer(f)
    w.writerow(cols)
    for r in ok:
        w.writerow([r["id"], r["subject"], r["grade"], r["type"], r["question"],
                    json.dumps(r["options"], ensure_ascii=False) if r["options"] else "",
                    "|".join(r["answer"]), "|".join(r["images"]),
                    r["answer_source"], r["source"], r["source_url"]])

meta = {
    "dataset": "K12-ScienceBench",
    "version": "2026-12-02",
    "records": len(ok),
    "rejected": len(bad),
    "by_subject": dict(Counter(r["subject"] for r in ok)),
    "by_grade": {str(k): v for k, v in Counter(r["grade"] for r in ok).items()},
    "by_type": dict(Counter(r["type"] for r in ok)),
    "with_images": sum(1 for r in ok if r["images"]),
    "reject_reasons": {k[7:]: v for k, v in stat.items() if k.startswith("reject:")},
    "notes": {k[5:]: v for k, v in stat.items() if k.startswith("note:")},
    "files": {},
}
for name in ("questions.jsonl", "problems.jsonl", "questions.csv"):
    p = os.path.join(OUT, name)
    meta["files"][name] = {"sha256": hashlib.sha256(open(p, "rb").read()).hexdigest(),
                           "bytes": os.path.getsize(p)}
json.dump(meta, open(os.path.join(OUT, "manifest.json"), "w", encoding="utf-8"),
          ensure_ascii=False, indent=2)
with open(os.path.join(OUT, "SHA256SUMS.txt"), "w", encoding="utf-8", newline="\n") as f:
    for n, v in meta["files"].items():
        f.write(f"{v['sha256']}  {n}\n")
print(json.dumps(meta, ensure_ascii=False, indent=2))
