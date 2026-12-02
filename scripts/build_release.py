#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
K12-ScienceBench v2 发布包构建器
目标：把 k12/ 里的工作记录（2287 通过 + 713 待补）转成与
  · Educational-LLM-Benchmark-science-data-collection-3000/data/questions.jsonl
  · EduMathBench-dataset-v0.4-collection/questions.jsonl
完全同构的十字段模板，并补齐 meta_data 的模板子块（source/exam/position/content/answer/assets/quality/extensions）。

不臆造事实：答案、题型、年级只做"有依据的迁移"，依据写入 extensions.*_basis；无法确定的一律进 problems.jsonl。
"""
import json, os, re, hashlib, csv
from collections import Counter

ROOT = r"D:\杨文文"
SRC = os.path.join(ROOT, "audit")
OUT = os.path.join(ROOT, "release-v2")
CH = ["A", "B", "C", "D"]
ALLOWED_TYPES = {"single_choice", "multiple_choice", "short_answer", "fill_blank"}

passed = json.load(open(os.path.join(SRC, "passed2287.json"), encoding="utf-8"))
blocked = json.load(open(os.path.join(SRC, "blocked713.json"), encoding="utf-8"))

opt_line = re.compile(r"(?m)^[ \t]*([A-D])[ \t]*[\.．、,，:：][ \t]*")


def split_choices(q):
    """从题干按 A→D 顺序切选项；不满足 A/B/C/D 顺序或出现空项则放弃。"""
    hits = list(opt_line.finditer(q))
    if len(hits) < 4:
        return None
    letters = [h.group(1) for h in hits]
    # 取第一个 A 起始、连续 A,B,C,D 的窗口
    for i in range(len(letters) - 3):
        if letters[i:i + 4] == CH:
            start = hits[i].start()
            end = hits[i + 4].start() if i + 4 < len(hits) else len(q)
            seg = q[start:end]
            parts = {}
            sub = list(opt_line.finditer(seg))
            for j, m in enumerate(sub):
                s = m.end()
                e = sub[j + 1].start() if j + 1 < len(sub) else len(seg)
                parts[m.group(1)] = seg[s:e].strip()
            if all(parts.get(k) for k in CH):
                head = q[:start].rstrip()
                return head, {k: re.sub(r"\s*\n\s*", " ", parts[k]).strip() for k in CH}
    return None


def asset_sha(path):
    p = os.path.join(ROOT, "k12", path.replace("/", os.sep))
    if not os.path.isfile(p):
        return None
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


REF_ALGO = lambda payload: hashlib.sha256(
    json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(", ", ": ")).encode("utf-8")
).hexdigest()


def grade_of(rec):
    """年级：保留已标值；高考真题按'高考=高三年级'迁移并记录依据。"""
    g = rec.get("grade")
    md = rec.get("meta_data") or {}
    if isinstance(g, int):
        return g, "existing_value"
    title = (md.get("paper_title") or rec.get("source") or "")
    if md.get("paper_type") == "考试真题" and "高考" in title:
        return 12, "gaokao_paper_implies_senior_year_3"
    return None, "unconfirmed"


def build(rec, issues, kind):
    md = rec.get("meta_data") or {}
    qtype = rec.get("question_type")
    q = rec.get("question") or ""
    choices = rec.get("choices") or {}
    answers = rec.get("answers") or []

    # —— 可修项：题型未定 / 选择题选项缺失 ——
    if qtype not in ALLOWED_TYPES:
        sp = split_choices(q)
        if sp:
            head, ch = sp
            q, choices = head, ch
            single = len(answers) <= 1
            qtype = "single_choice" if single else "multiple_choice"
            issues.append("type_inferred_from_option_lines")
        elif answers and all(str(a).strip() in CH for a in answers):
            qtype = "single_choice" if len(answers) <= 1 else "multiple_choice"
            issues.append("type_inferred_from_letter_answer")
        else:
            issues.append("type_undetermined")
            qtype = None
    if qtype in ("single_choice", "multiple_choice") and not all(k in choices for k in CH):
        sp = split_choices(q)
        if sp:
            q, choices = sp
            issues.append("choices_split_from_stem")
        else:
            issues.append("choices_incomplete")
    # 选项已抽出但题干里还留着同样的 A./B./C./D. 行 → 逐行去重（该行文本与对应选项一致才删）
    if qtype in ("single_choice", "multiple_choice") and all(k in (choices or {}) for k in CH):
        norm = lambda s: re.sub(r"[\s\u3000]+", "", str(s or ""))
        kept, dropped = [], 0
        for line in q.split("\n"):
            m = opt_line.match(line)
            if m and norm(line[m.end():]) == norm(choices.get(m.group(1))):
                dropped += 1
                continue
            kept.append(line)
        if dropped:
            q = "\n".join(kept).strip()
            issues.append("duplicate_option_block_removed")

    # 题干仍带选项行：选择题=OCR 选项文本与 choices 不一致；非选择题=含小题式选项，题型待复判
    if opt_line.search(q or "") and qtype in ALLOWED_TYPES:
        issues.append("stem_option_lines_unmatched" if qtype in ("single_choice", "multiple_choice")
                      else "stem_contains_subquestion_options")

    # —— 硬阻断 ——
    if not (isinstance(answers, list) and answers and all(isinstance(a, str) and a.strip() for a in answers)):
        issues.append("answer_missing")
    if md.get("content_hold"):
        issues.append("content_hold")
    if qtype in ("single_choice", "multiple_choice"):
        if not all(k in (choices or {}) and str(choices.get(k, "")).strip() for k in CH):
            issues.append("choices_incomplete")
        elif answers and any(a not in CH for a in answers):
            issues.append("answer_option_not_in_choices")
        if qtype == "single_choice" and len(answers) > 1:
            issues.append("single_choice_with_multi_answer")

    grade, grade_basis = grade_of(rec)
    if grade is None:
        issues.append("grade_unconfirmed")

    imgs = []
    for u in ([rec.get("img_url")] if rec.get("img_url") else []) + (md.get("img_urls") or []):
        if u and u not in imgs:
            imgs.append(u)
    img_shas = []
    for u in imgs:
        s = asset_sha(u)
        if s is None:
            issues.append("image_file_missing")
        img_shas.append(s or "")

    # 参照组 3000 条顶层 grade 全为整数（7/8/9），因此年级未确认不进严格集
    hard = {"answer_missing", "choices_incomplete", "type_undetermined",
            "answer_option_not_in_choices", "content_hold", "image_file_missing",
            "grade_unconfirmed"}

    assets = [{
        "asset_id": f"{md.get('id')}-q-{i+1}",
        "path": u,
        "type": "image",
        "role": "stem",
        "choice_id": None,
        "caption": None,
        "alt_text": None,
    } for i, u in enumerate(imgs)]

    qno = md.get("question_number")
    paper = re.sub(r"，原题第\d+题$", "", rec.get("source") or "")
    meta = {
        "id": md.get("id"),
        "previous_schema_version": "k12.stage-20261128",
        "source": {
            "name": (md.get("source_files") or [{}])[0].get("source_page") or rec.get("source_url"),
            "type": "website",
            "url": rec.get("source_url"),
            "file_path": ((md.get("source_files") or [{}])[0].get("path")),
            "page_numbers": [],
            "original_question_id": str(qno) if qno is not None else None,
            "collected_at": md.get("fetched_at"),
            "license": None,
            "attribution": None,
            "resource_name": paper,
        },
        "exam": {
            "name": paper,
            "year": int(re.search(r"(20\d{2})年", paper).group(1)) if re.search(r"(20\d{2})年", paper) else None,
            "date": None,
            "exam_type": md.get("paper_type"),
            "paper_code": None,
            "paper_version": None,
            "province": None,
            "city": None,
            "region": md.get("region"),
            "education_stage": md.get("stage"),
            "grade": f"高{grade // 10}年级" if grade in (10, 11, 12) else None,
            "subject": rec.get("subject"),
            "curriculum_standard": None,
            "textbook_version": None,
            "language": "zh-CN",
            "session": None,
            "duration_minutes": None,
            "total_score": None,
        },
        "position": {
            "section": None,
            "question_number": str(qno) if qno is not None else None,
            "subquestion_number": None,
            "parent_id": None,
            "group_id": md.get("id"),
        },
        "content": {
            "knowledge_points": [],
            "competencies": [],
            "difficulty": None,
            "difficulty_basis": "未做难度标定（教师审核前不填）",
            "score": None,
            "estimated_time_seconds": None,
            "tags": [rec.get("subject"), md.get("paper_type")],
        },
        "answer": {
            "explanation": None,
            "answer_source": md.get("source_answer_status"),
            "scoring_rubric": None,
            "answer_slots": [],
        },
        "assets": assets,
        "quality": {
            "status": "ai_checked" if md.get("ai_full_review_passed") else "needs_review",
            "transcription_method": "ocr" if md.get("text_transcription_reviewed") is False else "mixed",
            "has_ocr": True,
            "ocr_confidence": None,
            "reviewed_by": "AI" if md.get("ai_full_review_passed") else None,
            "reviewed_at": md.get("review_date"),
            "issues": sorted(set(issues)),
        },
        "provenance": {
            "created_at": md.get("fetched_at"),
            "updated_at": md.get("review_date"),
            "annotator": md.get("group_name"),
            "original_text": None,
            "transformations": ["转换为课程十字段模板", "补齐模板 meta_data 子块"],
        },
        "img_urls": imgs,
        "extensions": {
            "schema_version": "k12_science.evaluation.v1",
            "subject": {"物理": "physics", "化学": "chemistry", "生物": "biology"}.get(rec.get("subject")),
            "group_name": md.get("group_name"),
            "question_type_basis": md.get("question_type_basis"),
            "grade_basis": grade_basis,
            "paper_type": md.get("paper_type"),
            "region": md.get("region"),
            "stage": md.get("stage"),
            "answer_provenance": {
                "type": "source_document_answer" if md.get("source_answer_status", "").startswith("已核对")
                        else "source_page_extraction",
                "source_answer_status": md.get("source_answer_status"),
                "evidence": md.get("answer_evidence"),
                "requires_review": not bool(md.get("ai_full_review_passed")),
            },
            "ai_full_review_passed": bool(md.get("ai_full_review_passed")),
            "teacher_reviewed": bool(md.get("teacher_reviewed")),
            "content_hold": bool(md.get("content_hold")),
            "review_method": md.get("review_method"),
            "review_note": md.get("review_note"),
            "input_note": md.get("input_note"),
            "source_files": md.get("source_files"),
            "source_sha256": md.get("source_sha256"),
            "attachment_url": md.get("attachment_url"),
            "fetched_at": md.get("fetched_at"),
            "license_status": md.get("license_status"),
            "risk_flags": sorted(set(issues)),
            "content_hash": REF_ALGO([q, choices, img_shas]),
            "split": None,
            "has_image": bool(imgs),
        },
    }
    return {
        "question_type": qtype,
        "question": q,
        "img_url": rec.get("img_url"),
        "choices": choices if qtype in ("single_choice", "multiple_choice") else {},
        "answers": answers,
        "grade": grade,
        "subject": rec.get("subject"),
        "source": (f"{paper} ｜ 题号 {qno}" if qno is not None else paper),
        "source_url": rec.get("source_url"),
        "meta_data": meta,
    }, issues, hard


os.makedirs(OUT, exist_ok=True)
ok, bad = [], []
stats = Counter()

for rec, kind in [(r, "passed") for r in passed] + [(r, "blocked") for r in blocked]:
    issues = []
    out, issues, hard = build(rec, issues, kind)
    if hard & set(issues) or out["question_type"] is None:
        bad.append({"id": out["meta_data"]["id"], "issues": sorted(set(issues)),
                    "record": out})
        stats["rejected:" + ",".join(sorted(set(issues) & hard))] += 1
    else:
        ok.append(out)
        stats["accepted"] += 1
        for i in set(issues):
            stats["warn:" + i] += 1

with open(os.path.join(OUT, "questions.jsonl"), "w", encoding="utf-8", newline="\n") as f:
    for r in ok:
        f.write(json.dumps(r, ensure_ascii=False) + "\n")

with open(os.path.join(OUT, "problems.jsonl"), "w", encoding="utf-8", newline="\n") as f:
    for r in bad:
        f.write(json.dumps(r, ensure_ascii=False) + "\n")

# CSV：扁平字段，嵌套对象以 JSON 字符串承载（与旧包一致的处理，但列与模板对齐）
cols = ["id", "subject", "grade", "question_type", "question", "choices", "answers",
        "img_url", "source", "source_url", "quality_status", "issues", "content_hash"]
with open(os.path.join(OUT, "questions.csv"), "w", encoding="utf-8-sig", newline="") as f:
    w = csv.writer(f)
    w.writerow(cols)
    for r in ok:
        m = r["meta_data"]
        w.writerow([m["id"], r["subject"], r["grade"], r["question_type"], r["question"],
                    json.dumps(r["choices"], ensure_ascii=False),
                    json.dumps(r["answers"], ensure_ascii=False),
                    r["img_url"], r["source"], r["source_url"],
                    m["quality"]["status"], json.dumps(m["quality"]["issues"], ensure_ascii=False),
                    m["extensions"]["content_hash"]])

manifest = {
    "dataset": "K12-ScienceBench",
    "schema": "k12_science.evaluation.v1 (十字段模板 + meta_data)",
    "reference_schemas": [
        "Educational-LLM-Benchmark-science-data-collection-3000/data/questions.jsonl",
        "EduMathBench-dataset-v0.4-collection/questions.jsonl",
    ],
    "counts": {
        "released": len(ok),
        "rejected": len(bad),
        "input_working_records": len(passed) + len(blocked),
        "by_subject": dict(Counter(r["subject"] for r in ok)),
        "by_type": dict(Counter(r["question_type"] for r in ok)),
        "ai_checked": sum(1 for r in ok if r["meta_data"]["quality"]["status"] == "ai_checked"),
        "needs_review": sum(1 for r in ok if r["meta_data"]["quality"]["status"] == "needs_review"),
        "grade_null": sum(1 for r in ok if r["grade"] is None),
        "with_image": sum(1 for r in ok if r["img_url"]),
    },
    "reject_reasons": {k: v for k, v in sorted(stats.items()) if k.startswith("rejected")},
    "warn_reasons": {k: v for k, v in sorted(stats.items()) if k.startswith("warn")},
    "files": {},
}
for name in ("questions.jsonl", "problems.jsonl", "questions.csv"):
    p = os.path.join(OUT, name)
    manifest["files"][name] = {
        "sha256": hashlib.sha256(open(p, "rb").read()).hexdigest(),
        "bytes": os.path.getsize(p),
    }
json.dump(manifest, open(os.path.join(OUT, "manifest.json"), "w", encoding="utf-8"),
          ensure_ascii=False, indent=2)
with open(os.path.join(OUT, "SHA256SUMS.txt"), "w", encoding="utf-8", newline="\n") as f:
    for n, v in manifest["files"].items():
        f.write(f"{v['sha256']}  {n}\n")

print(json.dumps(manifest, ensure_ascii=False, indent=2))
