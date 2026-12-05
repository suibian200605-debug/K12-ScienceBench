import json, os, hashlib, csv
V = r"C:\Users\27317\Desktop\K12-ScienceBench-第2组-v18-展示\02-处理好的数据"
BK = V + r"\_备份_20261205_批量裁图前"
LOG = r"C:\Users\27317\Desktop\K12-ScienceBench-第2组-v18-展示\03-修订记录"
def load(p): return json.loads(open(p, encoding="utf-8").read().strip().split("=",1)[1].strip().rstrip(";"))
new, old = load(V + r"\review-data.js"), load(BK + r"\review-data.js")
for k in ("rows","layout_pending","blocked","retired_duplicates"):
    print(f"{k}: {len(old[k])} -> {len(new[k])}")
ED_T={"img_url"}; ED_M={"img_urls","figure_field_status","figure_field_review_basis","figure_source_regions","figure_field_update"}
def prot(rec):
    t={k:v for k,v in rec.items() if k not in ED_T}
    t["meta_data"]={k:v for k,v in rec["meta_data"].items() if k not in ED_M}
    return hashlib.sha256(json.dumps(t,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()).hexdigest()
bad=[]; changed=0
for k in ("rows","layout_pending","blocked","retired_duplicates"):
    for a,b in zip(old[k], new[k]):
        if a!=b: changed+=1
        if prot(a)!=prot(b): bad.append((k,a["meta_data"]["id"]))
print("被改记录:", changed, "| 受保护字段被改:", len(bad))
allrec = new["rows"]+new["layout_pending"]+new["blocked"]
withfig = sum(1 for r in allrec if r.get("img_url"))
print("全部候选 %d 条，有配图 %d 条" % (len(allrec), withfig))
print("rows 有图:", sum(1 for r in new["rows"] if r.get("img_url")), "/", len(new["rows"]))
miss=[r["img_url"] for r in allrec if r.get("img_url") and not os.path.exists(os.path.join(V, r["img_url"].replace("/",os.sep)))]
print("img_url 文件缺失:", len(miss))
jl=[json.loads(l) for l in open(V+r"\questions.jsonl",encoding="utf-8") if l.strip()]
js=json.load(open(V+r"\questions.json",encoding="utf-8"))
print("jsonl==rows:", jl==new["rows"], "| json==rows:", js==new["rows"])
# 合并清单
def rd(p):
    return list(csv.DictReader(open(p, encoding="utf-8-sig"))) if os.path.exists(p) else []
a = rd(os.path.join(LOG,"批量裁图结果.csv")); b = rd(os.path.join(LOG,"批量裁图结果_第二轮.csv"))
print("第一轮", len(a), "第二轮", len(b))
with open(os.path.join(LOG,"裁图总清单.csv"),"w",encoding="utf-8-sig",newline="") as f:
    w = csv.writer(f); w.writerow(["样本编号","所在数组","整题截图","结果","裁切框","占页比","新图路径","轮次"])
    for r in a: w.writerow([r["样本编号"],r["所在数组"],r["整题截图"],r["结果"],r["裁切框"],r["占页比"],r.get("新图路径",""),"第1轮"])
    for r in b: w.writerow([r["样本编号"],r["所在数组"],r["整题截图"],r["结果"],r["裁切框"],r["占页比"],r.get("新图路径",""),"第2轮"])
print("合计清单已写")
