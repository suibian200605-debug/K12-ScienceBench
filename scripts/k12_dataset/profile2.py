import numpy as np
from PIL import Image
V = r"C:\Users\27317\Desktop\K12-ScienceBench-第2组-v18-展示\02-处理好的数据"
def load(p):
    im = Image.open(p)
    if im.mode in ("RGBA","LA","P","PA"):
        im = im.convert("RGBA"); bg = Image.new("RGBA", im.size, (255,255,255,255)); im = Image.alpha_composite(bg, im)
    return im.convert("RGB")
name = "84943be68bd2bba42338aedead278128a6ed049b6b284082b857db2082298422.png"
a = np.asarray(load(V + r"\images\\" + name), dtype=np.int16)
lum = (a[...,0]*299 + a[...,1]*587 + a[...,2]*114)//1000
ink = lum < 140
print("尺寸", a.shape, "空行", int((ink.sum(1)==0).sum()), "ink/行 最小/中位/最大", int(ink.sum(1).min()), int(np.median(ink.sum(1))), int(ink.sum(1).max()))
for y in range(0, a.shape[0], 10):
    ri = int(ink[y:y+10].sum())
    print(f"y={y:4d} ink={ri:6d} " + "#"*min(70, ri//120))
