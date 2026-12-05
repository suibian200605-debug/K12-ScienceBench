import json, os, random
import figdet3
from batch_extract import text_row_ratio
V = r"C:\Users\27317\Desktop\K12-ScienceBench-第2组-v18-展示\02-处理好的数据"
p = json.loads(open(V + r"\review-data.js", encoding="utf-8").read().strip().split("=",1)[1].strip().rstrip(";"))
cands = []
for key in ("rows","layout_pending","blocked"):
    for r in p[key]:
        md = r.get("meta_data") or {}
        if r.get("img_url") is None and (md.get("question_crop_evidence") or []):
            cands.append((key, r, md["question_crop_evidence"]))
print("总待处理", len(cands))
random.seed(7); sample = random.sample(cands, 120)
res = {"accept":0, "uncertain":0, "none":0}
accepted = []
for key, r, crops in sample:
    best = None
    for cp in crops:
        f = os.path.join(V, cp.replace("/", os.sep))
        if not os.path.exists(f): continue
        bx = figdet3.analyze(f)
        if not bx: continue
        im = figdet3.load_rgb(f); tr = text_row_ratio(im, bx["box"])
        c = {"crop":cp,"path":f,"det":bx,"tr":round(tr,4)}
        if best is None or bx["area_ratio"] > best["det"]["area_ratio"]: best = c
    if best is None: res["none"] += 1; continue
    det, W, H = best["det"], *figdet3.load_rgb(best["path"]).size
    x0,y0,x1,y1 = det["box"]
    ok = det["area_ratio"]<=0.70 and det["h"]>=60 and 0.6<=det["w"]/det["h"]<=6 and best["tr"]<=0.15 and x0>0.02*W and x1<0.98*W
    if ok:
        res["accept"] += 1; accepted.append((r["meta_data"]["id"], r.get("subject"), best["crop"], det))
    else:
        res["uncertain"] += 1
print("样本 120 条结果:", res)
os.makedirs("qc_sample", exist_ok=True)
for i,(rid, subj, cp, det) in enumerate(accepted[:8]):
    im = figdet3.crop_image(os.path.join(V, cp.replace("/", os.sep)), det["box"])
    im.thumbnail((700, 700))
    im.save(f"qc_sample/accepted_{i}_{rid}.png")
    print("  accepted", rid, subj, det["box"], det["area_ratio"])
