import json, os, hashlib
V = r"C:\Users\27317\Desktop\K12-ScienceBench-第2组-v18-展示\02-处理好的数据"
BK = V + r"\_备份_20261205_批量裁图前"
def load(p): return json.loads(open(p, encoding="utf-8").read().strip().split("=",1)[1].strip().rstrip(";"))
new, old = load(V + r"\review-data.js"), load(BK + r"\review-data.js")
for k in ("rows","layout_pending","blocked","retired_duplicates"):
    print(k, len(old[k]), "->", len(new[k]))
ED_T={"img_url"}; ED_M={"img_urls","figure_field_status","figure_field_review_basis","figure_source_regions","figure_field_update"}
def prot(rec):
    t={k:v for k,v in rec.items() if k not in ED_T}
    t["meta_data"]={k:v for k,v in rec["meta_data"].items() if k not in ED_M}
    return hashlib.sha256(json.dumps(t,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()).hexdigest()
bad=[]; changed=0
for k in ("rows","layout_pending","blocked","retired_duplicates"):
    for a,b in zip(old[k], new[k]):
        if a!=b: changed+=1
        if prot(a)!=prot(b): bad.append((k, a["meta_data"]["id"]))
print("被改记录数:", changed, "| 受保护字段被改:", len(bad), bad[:5])
rows = new["rows"]
print("rows 有图:", sum(1 for r in rows if r.get("img_url")), "/", len(rows))
missing=[r["img_url"] for r in rows if r.get("img_url") and not os.path.exists(os.path.join(V, r["img_url"].replace("/", os.sep)))]
print("rows img_url 文件缺失:", len(missing))
jl=[json.loads(l) for l in open(V+r"\questions.jsonl",encoding="utf-8") if l.strip()]
js=json.load(open(V+r"\questions.json",encoding="utf-8"))
print("jsonl==rows:", jl==rows, "| json==rows:", js==rows)
