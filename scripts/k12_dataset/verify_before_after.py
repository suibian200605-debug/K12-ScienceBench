# -*- coding: utf-8 -*-
"""
verify_before_after.py —— 修订前后核对（行数 / 字段 / 关键统计 / 模板合规 / 受保护字段）

用法：
  python verify_before_after.py --before "<v18 目录>" --after "<v19 目录>"
输出：
  控制台摘要 + 修订前后核对.json
"""
import argparse
import json
import os
import hashlib
from collections import Counter

EDITABLE_TOP = {"img_url"}
EDITABLE_META = {"img_urls", "figure_field_status", "figure_field_review_basis",
                 "figure_source_regions", "figure_field_update"}
TYPES = {"single_choice", "multiple_choice", "fill_blank", "short_answer"}


def canon(o):
    return json.dumps(o, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def load(dirpath):
    jl = [json.loads(l) for l in open(os.path.join(dirpath, "questions.jsonl"), encoding="utf-8") if l.strip()]
    js = json.load(open(os.path.join(dirpath, "questions.json"), encoding="utf-8"))
    return jl, js


def protected_digest(rec):
    top = {k: v for k, v in rec.items() if k not in EDITABLE_TOP}
    top["meta_data"] = {k: v for k, v in (rec.get("meta_data") or {}).items() if k not in EDITABLE_META}
    return hashlib.sha256(canon(top).encode("utf-8")).hexdigest()


def template_issues(rec, dirpath):
    """按《数据集收集模板》README 的填写规则做校验。"""
    bad = []
    if set(rec.keys()) != {"question_type", "question", "img_url", "choices", "answers",
                           "grade", "subject", "source", "source_url", "meta_data"}:
        bad.append("顶层字段集合与模板不一致")
    if rec.get("question_type") not in TYPES:
        bad.append("question_type 非法")
    for f in ("question", "subject", "source"):
        if not isinstance(rec.get(f), str) or not rec.get(f).strip():
            bad.append(f"{f} 为空")
    if not isinstance(rec.get("choices"), dict):
        bad.append("choices 非对象")
    ans = rec.get("answers")
    if not isinstance(ans, list) or not ans or not all(isinstance(a, str) and a.strip() for a in ans):
        bad.append("answers 非非空字符串数组")
    if rec.get("question_type") in ("single_choice", "multiple_choice") and isinstance(rec.get("choices"), dict):
        if rec["question_type"] == "single_choice" and len(ans or []) != 1:
            bad.append("单选题答案个数不为 1")
        for a in ans or []:
            if a not in rec["choices"]:
                bad.append("答案选项不在 choices 中")
    g = rec.get("grade")
    if g is not None and not (isinstance(g, int) and 1 <= g <= 12):
        bad.append("grade 越界")
    u = rec.get("img_url")
    if u is not None:
        if not isinstance(u, str) or u.startswith("/") or ".." in u or "\\" in u:
            bad.append("img_url 路径不合规")
        elif not os.path.exists(os.path.join(dirpath, u.replace("/", os.sep))):
            bad.append("img_url 文件缺失")
    if not isinstance(rec.get("meta_data"), dict):
        bad.append("meta_data 非对象")
    return bad


def stats(rows, dirpath):
    return {
        "记录数": len(rows),
        "顶层字段": sorted(rows[0].keys()),
        "题型分布": dict(Counter(r.get("question_type") for r in rows)),
        "学科分布": dict(Counter(r.get("subject") for r in rows)),
        "年级为空": sum(1 for r in rows if r.get("grade") is None),
        "img_url 非空": sum(1 for r in rows if r.get("img_url")),
        "img_url 为 null": sum(1 for r in rows if r.get("img_url") is None),
        "选项为空(填空/简答)": sum(1 for r in rows if not r.get("choices")),
        "answers 条目总数": sum(len(r.get("answers") or []) for r in rows),
        "样本编号数": len({(r.get('meta_data') or {}).get('id') for r in rows}),
        "重复编号": sum(1 for k, v in Counter((r.get('meta_data') or {}).get('id') for r in rows).items() if v > 1),
        "重复题干": sum(1 for k, v in Counter(r.get("question") for r in rows).items() if v > 1),
        "模板校验问题数": sum(len(template_issues(r, dirpath)) for r in rows),
        "模板校验问题样例": [f"{(r.get('meta_data') or {}).get('id')}: {i}"
                     for r in rows for i in template_issues(r, dirpath)][:10],
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--before", required=True)
    ap.add_argument("--after", required=True)
    ap.add_argument("--before-assets", default="", help="修订前图片根目录（默认同 --before，备份目录可指向原目录）")
    ap.add_argument("--after-assets", default="", help="修订后图片根目录（默认同 --after）")
    ap.add_argument("--out", default="修订前后核对.json")
    a = ap.parse_args()
    before_assets = os.path.abspath(a.before_assets) if a.before_assets else a.before
    after_assets = os.path.abspath(a.after_assets) if a.after_assets else a.after

    b_rows, b_json = load(a.before)
    n_rows, n_json = load(a.after)

    b_ids = [(r.get("meta_data") or {}).get("id") for r in b_rows]
    n_ids = [(r.get("meta_data") or {}).get("id") for r in n_rows]

    diffs = []
    for rb, rn in zip(b_rows, n_rows):
        qid = (rb.get("meta_data") or {}).get("id")
        for k in sorted(set(rb) | set(rn)):
            if k == "meta_data":
                continue
            if canon(rb.get(k)) != canon(rn.get(k)):
                diffs.append({"id": qid, "field": k, "before": rb.get(k), "after": rn.get(k)})
        mb, mn = rb.get("meta_data") or {}, rn.get("meta_data") or {}
        for k in sorted(set(mb) | set(mn)):
            if canon(mb.get(k)) != canon(mn.get(k)):
                diffs.append({"id": qid, "field": "meta_data." + k, "before": mb.get(k), "after": mn.get(k)})

    protected_bad = [b_ids[i] for i in range(len(b_rows)) if protected_digest(b_rows[i]) != protected_digest(n_rows[i])]

    report = {
        "before_dir": os.path.abspath(a.before),
        "after_dir": os.path.abspath(a.after),
        "行数": {"修订前 jsonl": len(b_rows), "修订后 jsonl": len(n_rows),
                 "修订前 json": len(b_json), "修订后 json": len(n_json),
                 "行数一致": len(b_rows) == len(n_rows) == len(b_json) == len(n_json)},
        "样本编号序列完全一致": b_ids == n_ids,
        "字段名一致": sorted(b_rows[0].keys()) == sorted(n_rows[0].keys()),
        "受保护字段被改动的记录": protected_bad,
        "关键统计": {"修订前": stats(b_rows, before_assets), "修订后": stats(n_rows, after_assets)},
        "字段级差异条数": len(diffs),
        "字段级差异": diffs,
    }
    json.dump(report, open(a.out, "w", encoding="utf-8"), ensure_ascii=False, indent=2)

    print("行数一致:", report["行数"])
    print("样本编号序列完全一致:", report["样本编号序列完全一致"])
    print("字段名一致:", report["字段名一致"])
    print("受保护字段被改动的记录:", protected_bad)
    print("字段级差异条数:", len(diffs))
    for d in diffs:
        print("  -", d["id"], d["field"], "|", str(d["before"])[:80], "->", str(d["after"])[:80])
    print("\n关键统计（修订前 / 修订后）：")
    for k in report["关键统计"]["修订前"]:
        vb = report["关键统计"]["修订前"][k]
        va = report["关键统计"]["修订后"][k]
        same = "一致" if canon(vb) == canon(va) else "★不同"
        print(f"  {k:16s} {str(vb)[:70]:70s} | {str(va)[:70]:70s} [{same}]")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

