import numpy as np
from figdet2 import load_rgb
p = r"C:\Users\27317\Desktop\K12-ScienceBench-第2组-v18-展示\02-处理好的数据\images\84943be68bd2bba42338aedead278128a6ed049b6b284082b857db2082298422.png"
im = load_rgb(p); W, H = im.size
a = np.asarray(im, dtype=np.int32)
lum = (a[...,0]*299 + a[...,1]*587 + a[...,2]*114)//1000
ink = lum < 140
ri = ink.sum(1)
print("W,H", W, H, "| 有墨迹行数", int((ri>0).sum()))
print("行墨迹占比 分位: 50%%=%.4f 75%%=%.4f 90%%=%.4f max=%.4f" % tuple(np.percentile(ri[ri>0]/W, [50,75,90,100])))
# 逐 20 行打印
for y in range(0, H, 20):
    seg = ri[y:y+20]
    print(f"y={y:4d} mean_ratio={seg.mean()/W:.4f} max_ratio={seg.max()/W:.4f}")
