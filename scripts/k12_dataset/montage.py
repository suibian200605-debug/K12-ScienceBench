import csv, os, random
from PIL import Image, ImageDraw
V = r"C:\Users\27317\Desktop\K12-ScienceBench-第2组-v18-展示\02-处理好的数据"
LOG = r"C:\Users\27317\Desktop\K12-ScienceBench-第2组-v18-展示\03-修订记录"
rows = [r for r in csv.DictReader(open(os.path.join(LOG,"批量裁图结果.csv"), encoding="utf-8-sig")) if r["结果"]=="已裁切入库"]
random.seed(11)
pick = random.sample(rows, 12)
cells=[]
for r in pick:
    f = os.path.join(V, r["新图路径"].replace("/", os.sep))
    im = Image.open(f).convert("RGB")
    im.thumbnail((430, 300))
    cell = Image.new("RGB", (450, 340), "white")
    cell.paste(im, (10, 30))
    d = ImageDraw.Draw(cell)
    d.text((10, 8), f'{r["样本编号"][:26]} {r["所在数组"][:6]}', fill="black")
    cells.append(cell)
cols, rws = 3, 4
sheet = Image.new("RGB", (450*cols, 340*rws), "#f2f2f2")
for i, c in enumerate(cells[:12]):
    sheet.paste(c, ((i%cols)*450, (i//cols)*340))
sheet.save("qc_sample/accepted_sheet.png")
print("saved", len(cells))
