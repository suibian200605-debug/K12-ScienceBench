p = r"C:\Users\27317\Desktop\K12-ScienceBench-repo\README.md"
s = open(p, encoding="utf-8").read()
s = s.replace("| 模板完全合规 | 2,400（其余 600 条：414 条答案为空、99 条题型与答案均缺、83 条选项缺失、4 条题型待定） |",
              "| 模板完全合规 | 2,403（其余 597 条：详见 [docs/数据缺口清单.csv](docs/数据缺口清单.csv)） |")
s = s.replace("评测建议：先跑 `dataset/splits/template_valid.jsonl`（2,400 条）", "评测建议：先跑 `dataset/splits/template_valid.jsonl`（2,403 条）")
s = s.replace("另从题干内联文本修复 15 条选择题选项 |", "另从题干内联文本修复 15 条选择题选项，并从答案证据图转录补齐 4 条简答答案 |")
open(p, "w", encoding="utf-8", newline="\n").write(s)
