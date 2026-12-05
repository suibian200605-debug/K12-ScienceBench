import json, os, random
from PIL import Image, ImageDraw
V = r"C:\Users\27317\Desktop\K12-ScienceBench-第2组-v18-展示\02-处理好的数据"
p = json.loads(open(V + r"\review-data.js", encoding="utf-8").read().strip().split("=",1)[1].strip().rstrip(";"))
auto = []
for key in ("rows","layout_pending","blocked"):
    for r in p[key]:
        md = r["meta_data"]; upd = md.get("figure_field_update") or {}
        if r.get("img_url") and upd.get("action","").startswith("auto_crop"):
            auto.append((key, r))
print("自动裁切记录:", len(auto))
random.seed(21)
cells=[]
for key, r in random.sample(auto, 12):
    md = r["meta_data"]
    src = md.get("question_crop_evidence") or []
    if not src: continue
    f = os.path.join(V, src[0].replace("/", os.sep))
    im = Image.open(f).convert("RGB")
    W,H = im.size
    b = None
    for reg in md.get("figure_source_regions") or []:
        if isinstance(reg, dict) and reg.get("crop_box_in_source"): b = reg["crop_box_in_source"]; break
    if b:
        d = ImageDraw.Draw(im); d.rectangle(b, outline=(216,56,43), width=max(3, W//300))
    im.thumbnail((430, 330))
    c = Image.new("RGB",(450,370),"white"); c.paste(im,(10,32))
    ImageDraw.Draw(c).text((10,8), f'{md["id"][:26]}', fill="black")
    cells.append(c)
cols=3; rws=(len(cells)+cols-1)//cols
sheet=Image.new("RGB",(450*cols,370*rws),"#f2f2f2")
for i,c in enumerate(cells): sheet.paste(c, ((i%cols)*450,(i//cols)*370))
sheet.save("qc_sample/detect_boxes.png"); print("saved", len(cells))
