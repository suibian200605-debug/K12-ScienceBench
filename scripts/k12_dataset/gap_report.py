# -*- coding: utf-8 -*-
"""
gap_report.py —— 导出「剩余数据缺口清单」：每条记录缺什么、能不能补、靠什么补

输出 03-修订记录/数据缺口清单.csv，列为：
  样本编号 / 所在数组 / 学科 / 题型 / 缺口类型 / 说明 / 可补来源
"""
import csv
import json
import os

V = r"C:\Users\27317\Desktop\K12-ScienceBench-第2组-v18-展示\02-处理好的数据"
OUT = r"C:\Users\27317\Desktop\K12-ScienceBench-第2组-v18-展示\03-修订记录\数据缺口清单.csv"
TYPES = {"single_choice", "multiple_choice", "fill_blank", "short_answer"}


def diagnose(rec):
    md = rec.get("meta_data") or {}
    gaps = []
    ans = [x for x in (rec.get("answers") or []) if isinstance(x, str) and x.strip()]
    ch = rec.get("choices") or {}
    if rec.get("question_type") not in TYPES:
        gaps.append(("题型缺失", "question_type 为空或非法", "看题干与选项结构判定：单选/多选/填空/简答"))
    if not ans:
        ev = md.get("answer_evidence") or []
        gaps.append(("答案为空", "answers 为空，无法自动评分",
                     "有答案证据图（%d 张），可人工转录" % len(ev) if ev else "无答案证据，需回原卷或答案页补"))
    if rec.get("question_type") in ("single_choice", "multiple_choice") and any(a not in ch for a in ans):
        gaps.append(("选项缺失", "答案是字母但 choices 里没有该选项",
                     "选项多为图形，可改为 choices 内嵌 Markdown 图片，或人工录入"))
    if rec.get("img_url") is None and not (md.get("question_crop_evidence")):
        gaps.append(("缺配图素材", "无题干配图且无整题截图", "需回原卷截图"))
    return gaps


def main():
    page = json.loads(open(os.path.join(V, "review-data.js"), encoding="utf-8").read().strip().split("=", 1)[1].strip().rstrip(";"))
    rows = []
    for key in ("rows", "layout_pending", "blocked"):
        for rec in page[key]:
            md = rec.get("meta_data") or {}
            gaps = diagnose(rec)
            if not gaps:
                continue
            for kind, why, how in gaps:
                rows.append([md.get("id"), key, rec.get("subject"), rec.get("question_type") or "null",
                             kind, why, how])
    with open(OUT, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["样本编号", "所在数组", "学科", "题型", "缺口类型", "说明", "可补来源"])
        w.writerows(rows)
    from collections import Counter
    print("缺口条目:", len(rows), "| 涉及记录:", len({r[0] for r in rows}))
    print("缺口类型分布:", dict(Counter(r[4] for r in rows)))
    print("写入:", OUT)


if __name__ == "__main__":
    main()
