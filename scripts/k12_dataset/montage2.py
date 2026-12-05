import csv, os, random, json
import numpy as np
from PIL import Image, ImageDraw
V = r"C:\Users\27317\Desktop\K12-ScienceBench-第2组-v18-展示\02-处理好的数据"
LOG = r"C:\Users\27317\Desktop\K12-ScienceBench-第2组-v18-展示\03-修订记录"
rows = list(csv.DictReader(open(os.path.join(LOG,"裁图总清单.csv"), encoding="utf-8-sig")))
filled = [r for r in rows if r["结果"].startswith("已裁切")]
ar = [float(r["占页比"]) for r in filled if r["占页比"]]
print("已裁切", len(filled), "| 占页比 分位 50/75/90/max:", [round(x,3) for x in np.percentile(ar,[50,75,90,100])])
# 大占页（可能含题干文字）
big = sorted([r for r in filled if r["占页比"] and float(r["占页比"])>0.5], key=lambda r:-float(r["占页比"]))[:6]
random.seed(5); sample = random.sample([r for r in filled if r["轮次"]=="第2轮"], 8)
def cell(r):
    im = Image.open(os.path.join(V, r["新图路径"].replace("/", os.sep))).convert("RGB")
    im.thumbnail((430,300))
    c = Image.new("RGB",(450,345),"white"); c.paste(im,(10,32))
    d = ImageDraw.Draw(c); d.text((10,8), f'{r["样本编号"][:24]} 占页{r["占页比"]}', fill="black")
    return c
cells = [cell(r) for r in sample + big]
sheet = Image.new("RGB",(450*3, 345*((len(cells)+2)//3)), "#f2f2f2")
for i,c in enumerate(cells):
    sheet.paste(c, ((i%3)*450, (i//3)*345))
sheet.save("qc_sample/round2_sheet.png")
print("saved", len(cells), "| 其中>50%占页:", len(big))
for r in big: print("  BIG", r["样本编号"], r["占页比"], r["新图路径"][:40])
