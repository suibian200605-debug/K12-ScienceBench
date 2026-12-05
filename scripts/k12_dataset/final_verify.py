import json, os, hashlib
V = r"C:\Users\27317\Desktop\K12-ScienceBench-第2组-v18-展示\02-处理好的数据"
BK = V + r"\_备份_20261205_批量裁图前"
def load(p): return json.loads(open(p, encoding="utf-8").read().strip().split("=",1)[1].strip().rstrip(";"))
new, old = load(V + r"\review-data.js"), load(BK + r"\review-data.js")
for k in ("rows","layout_pending","blocked","retired_duplicates"):
    print(f"{k}: {len(old[k])} -> {len(new[k])}")
ED_T={"img_url"}; ED_M={"img_urls","figure_field_status","figure_field_review_basis","figure_source_regions","figure_field_update"}
def prot(rec):
    t={k:v for k,v in rec.items() if k not in ED_T}
    t["meta_data"]={k:v for k,v in rec["meta_data"].items() if k not in ED_M}
    return hashlib.sha256(json.dumps(t,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()).hexdigest()
bad=[(k,a["meta_data"]["id"]) for k in ("rows","layout_pending","blocked") for a,b in zip(old[k],new[k]) if prot(a)!=prot(b)]
print("受保护字段被改:", len(bad), bad[:3])
allrec = new["rows"]+new["layout_pending"]+new["blocked"]
print("候选 %d，有配图 %d，无配图 %d" % (len(allrec), sum(1 for r in allrec if r.get("img_url")), sum(1 for r in allrec if not r.get("img_url"))))
print("rows 有图:", sum(1 for r in new["rows"] if r.get("img_url")), "/", len(new["rows"]))
miss=[r["img_url"] for r in allrec if r.get("img_url") and not os.path.exists(os.path.join(V, r["img_url"].replace("/",os.sep)))]
print("配图文件缺失:", len(miss))
jl=[json.loads(l) for l in open(V+r"\questions.jsonl",encoding="utf-8") if l.strip()]
print("jsonl==rows:", jl==new["rows"], "| json==rows:", json.load(open(V+r"\questions.json",encoding="utf-8"))==new["rows"])
