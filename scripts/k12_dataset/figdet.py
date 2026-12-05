# -*- coding: utf-8 -*-
"""
figdet.py —— 从「整题截图」中自动裁出题干配图（numpy + Pillow，无 OpenCV 依赖）

针对本数据集截图特征：白底黑字正文 + 线稿/彩色照片插图 + 浅蓝斜水印。

步骤：
  1. 铺白底转 RGB（这些 PNG 多为带 alpha 的截图，透明区必须先铺白）；
  2. 墨迹掩膜 lum<140；彩色掩膜 = 通道差>55 且 亮度<215 且 最小通道<190（排除浅蓝水印）；
  3. 按行切条带（行间空白 ≥GAP 断开），再合并小间距；
  4. 判定「图形条带」：高 ≥ max(1.8×字高中位数, 55)，或有彩色像素，或有长横线(>0.30W)；
  5. 相邻图形条带间距 ≤MERGE 合并成组，取面积最大者为基准，再吸收竖向间距 ≤MERGE_GAP 的组；
  6. 以墨迹/彩色外接框裁切，留 MARGIN 白边。

返回 dict 或 None（无图形）。
"""
import numpy as np
from PIL import Image

GAP = 4
MERGE = 30
MERGE_GAP = 120
MARGIN = 8
INK_LUM = 140
COLOR_DIFF = 55
COLOR_LUM = 215
COLOR_MIN = 190
LONG_RUN_RATIO = 0.30
MIN_H = 55
TEXT_H_MAX = 60
MIN_W, MIN_H_BOX = 40, 30


def load_rgb(path):
    im = Image.open(path)
    if im.mode in ("RGBA", "LA", "P", "PA"):
        im = im.convert("RGBA")
        bg = Image.new("RGBA", im.size, (255, 255, 255, 255))
        im = Image.alpha_composite(bg, im)
    return im.convert("RGB")


def _max_run_per_row(mask):
    if mask.size == 0:
        return np.zeros(mask.shape[0], dtype=np.int32)
    h, w = mask.shape
    pad = np.zeros((h, w + 2), dtype=np.int8)
    pad[:, 1:-1] = mask
    d = np.diff(pad, axis=1)
    out = np.zeros(h, dtype=np.int32)
    for i in range(h):
        rows = d[i]
        starts = np.flatnonzero(rows == 1)
        ends = np.flatnonzero(rows == -1)
        if starts.size:
            out[i] = int((ends - starts).max())
    return out


def masks(im):
    a = np.asarray(im, dtype=np.int32)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    mx, mn = a.max(2), a.min(2)
    lum = (r * 299 + g * 587 + b * 114) // 1000
    ink = lum < INK_LUM
    colored = ((mx - mn) > COLOR_DIFF) & (lum < COLOR_LUM) & (mn < COLOR_MIN)
    return ink, colored, lum


def analyze(path):
    im = load_rgb(path)
    W, H = im.size
    ink, colored, _ = masks(im)

    active = (ink.sum(1) > 0) | (colored.sum(1) > 1)
    bands, s = [], None
    for y in range(H):
        if active[y] and s is None:
            s = y
        elif not active[y] and s is not None:
            bands.append((s, y))
            s = None
    if s is not None:
        bands.append((s, H))

    merged = []
    for bd in bands:
        if merged and bd[0] - merged[-1][1] <= GAP:
            merged[-1] = (merged[-1][0], bd[1])
        else:
            merged.append(bd)
    bands = merged
    if not bands:
        return None

    heights = [y1 - y0 for y0, y1 in bands]
    text_like = [h for h in heights if h <= TEXT_H_MAX]
    h_med = float(np.median(text_like)) if text_like else 30.0

    flags = []
    for y0, y1 in bands:
        bh = y1 - y0
        sl_ink, sl_col = ink[y0:y1], colored[y0:y1]
        col_ratio = float(sl_col.sum()) / max(1, bh * W)
        reason = []
        if bh >= max(1.8 * h_med, MIN_H):
            reason.append("height")
        if col_ratio > 0.002:
            reason.append("color")
        if not reason and bh >= 20:
            mr = int(_max_run_per_row(sl_ink).max()) if sl_ink.size else 0
            if mr > LONG_RUN_RATIO * W:
                reason.append("long_line")
        if reason:
            flags.append({"y0": y0, "y1": y1, "reason": reason})
    if not flags:
        return None

    groups = []
    for f in flags:
        if groups and f["y0"] - groups[-1]["y1"] <= MERGE:
            groups[-1]["y1"] = f["y1"]
            groups[-1]["reason"] = sorted(set(groups[-1]["reason"]) | set(f["reason"]))
        else:
            groups.append({"y0": f["y0"], "y1": f["y1"], "reason": list(f["reason"])})

    boxes = []
    for g in groups:
        y0, y1 = g["y0"], g["y1"]
        cols = np.flatnonzero(ink[y0:y1].sum(0) > 0)
        cc = np.flatnonzero(colored[y0:y1].sum(0) > 0)
        xs = np.concatenate([cols, cc]) if cc.size else cols
        if xs.size == 0:
            continue
        x0, x1 = int(xs.min()), int(xs.max()) + 1
        w, h = x1 - x0, y1 - y0
        if w < MIN_W or h < MIN_H_BOX:
            continue
        boxes.append({"box": [x0, y0, x1, y1], "w": w, "h": h,
                      "area": w * h, "reason": g["reason"]})
    if not boxes:
        return None

    primary = max(boxes, key=lambda b: b["area"])
    x0, y0, x1, y1 = primary["box"]
    reason = set(primary["reason"])
    absorbed = {id(primary)}
    changed = True
    while changed:
        changed = False
        for b in boxes:
            if id(b) in absorbed:
                continue
            by0, by1 = b["box"][1], b["box"][3]
            gap = by0 - y1 if by0 > y1 else y0 - by1
            if gap <= MERGE_GAP and b["area"] >= 0.10 * primary["area"]:
                x0, x1 = min(x0, b["box"][0]), max(x1, b["box"][2])
                y0, y1 = min(y0, by0), max(y1, by1)
                reason |= set(b["reason"])
                absorbed.add(id(b))
                changed = True

    area_ratio = ((x1 - x0) * (y1 - y0)) / float(W * H)
    return {
        "box": [x0, y0, x1, y1],
        "w": x1 - x0, "h": y1 - y0,
        "area_ratio": round(area_ratio, 4),
        "reason": sorted(reason),
        "likely_whole_page": area_ratio > 0.90,
        "likely_table": ("long_line" in reason and area_ratio > 0.55),
    }


def crop_image(path, box, margin=MARGIN):
    im = load_rgb(path)
    W, H = im.size
    x0, y0, x1, y1 = box
    return im.crop((max(0, x0 - margin), max(0, y0 - margin),
                    min(W, x1 + margin), min(H, y1 + margin)))


if __name__ == "__main__":
    import sys
    for p in sys.argv[1:]:
        print(p)
        print("   ", analyze(p))
