import csv, json, os
from collections import Counter
LOG = r"C:\Users\27317\Desktop\K12-ScienceBench-第2组-v18-展示\03-修订记录"
rows = list(csv.DictReader(open(os.path.join(LOG, "批量裁图结果.csv"), encoding="utf-8-sig")))
c = Counter((r["所在数组"], r["结果"]) for r in rows)
for k, v in sorted(c.items()):
    print(k, v)
# rows 里仍为 null 的样例（含其整题截图）
V = r"C:\Users\27317\Desktop\K12-ScienceBench-第2组-v18-展示\02-处理好的数据"
p = json.loads(open(V + r"\review-data.js", encoding="utf-8").read().strip().split("=",1)[1].strip().rstrip(";"))
nulls = [r for r in p["rows"] if not r.get("img_url")]
print("\nrows 仍无图的记录数:", len(nulls))
import random; random.seed(3)
for r in random.sample(nulls, 6):
    md = r["meta_data"]
    print(" -", md["id"], r["subject"], md["question_crop_evidence"], (r["question"] or "")[:50].replace("\n"," "))
json.dump([r["meta_data"]["id"] for r in nulls], open("rows_null_ids.json","w"), ensure_ascii=False)
