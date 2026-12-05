import numpy as np
from PIL import Image
V = r"C:\Users\27317\Desktop\K12-ScienceBench-第2组-v18-展示\02-处理好的数据"
for name in ("84943be68bd2bba42338aedead278128a6ed049b6b284082b857db2082298422.png",
             "6d581c080cb322bc27fcd35206366f9c209e6e0c0523f66eda9a8d7e87cb0015.png"):
    a = np.asarray(Image.open(V + r"\images\\" + name).convert("RGB"), dtype=np.int16)
    lum = (a[...,0]*299 + a[...,1]*587 + a[...,2]*114)//1000
    ink = lum < 140
    mx, mn = a.max(2), a.min(2)
    col = ((mx-mn) > 55) & (mx > 90) & (lum < 235)
    ri, rc = ink.sum(1), col.sum(1)
    print("==", name[:12], a.shape, "空行数:", int((ri==0).sum()), "最小 ink/行:", int(ri.min()), "彩色行数:", int((rc>1).sum()))
    for y in range(0, a.shape[0], 10):
        blk_i = ri[y:y+10].sum(); blk_c = rc[y:y+10].sum()
        print(f"  y={y:4d} ink={blk_i:6d} col={blk_c:5d} " + "#"*min(60, blk_i//200))
