# -*- coding: utf-8 -*-
"""
figdet3.py —— 整题截图 → 题干配图裁切（行密度 + 长线条版，v3）

关键判定：
  * 文字行：墨迹占行宽 > TEXT_DENSITY(0.05)，或墨迹占比中等但无长横线且行高很小；
  * 图形行：有墨迹/彩色但不是文字行；
  * 图形块：连续图形行（允许跨过 ≤ BRIDGE 行空白），块高 ≥ MIN_H；
  * 只做「同 x 区间、竖向间隙 ≤ MERGE_GAP」的块合并（甲/乙上下排布），不再链式吞并正文。
"""
import numpy as np
from PIL import Image

INK_LUM = 140
TEXT_DENSITY = 0.05
TEXT_RUN_RATIO = 0.08
COLOR_DIFF = 55
COLOR_LUM = 215
COLOR_MIN = 190
MIN_H = 45
BRIDGE = 10
MERGE_GAP = 90
MIN_W, MIN_H_BOX = 40, 30
MARGIN = 8


def load_rgb(path):
    im = Image.open(path)
    if im.mode in ("RGBA", "LA", "P", "PA"):
        im = im.convert("RGBA")
        bg = Image.new("RGBA", im.size, (255, 255, 255, 255))
        im = Image.alpha_composite(bg, im)
    return im.convert("RGB")


def row_max_run(mask):
    h, w = mask.shape
    pad = np.zeros((h, w + 2), dtype=np.int8)
    pad[:, 1:-1] = mask
    d = np.diff(pad, axis=1)
    out = np.zeros(h, dtype=np.int32)
    s = np.flatnonzero(d.ravel() == 1)
    e = np.flatnonzero(d.ravel() == -1)
    if s.size:
        np.maximum.at(out, s // (w + 2), e - s)
    return out


def analyze(path, debug=False):
    im = load_rgb(path)
    W, H = im.size
    a = np.asarray(im, dtype=np.int32)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    mx, mn = a.max(2), a.min(2)
    lum = (r * 299 + g * 587 + b * 114) // 1000
    ink = lum < INK_LUM
    colored = ((mx - mn) > COLOR_DIFF) & (lum < COLOR_LUM) & (mn < COLOR_MIN)

    ratio = ink.sum(1) / float(W)
    col = colored.sum(1)
    run = row_max_run(ink)

    text_row = (ratio > TEXT_DENSITY) & (run < TEXT_RUN_RATIO * W)
    has = (ratio > 0) | (col > 1)
    graphic = has & ~text_row

    # 连续图形行（允许桥接少量空白）
    blocks, y = [], 0
    while y < H:
        if graphic[y]:
            y0 = y
            gap = 0
            while y < H:
                if graphic[y]:
                    gap = 0
                else:
                    gap += 1
                    if gap > BRIDGE:
                        break
                y += 1
            y1 = y - gap
            if y1 > y0:
                blocks.append([y0, y1])
        else:
            y += 1

    def bbox(y0, y1):
        cols = np.flatnonzero(ink[y0:y1].sum(0) > 0)
        cc = np.flatnonzero(colored[y0:y1].sum(0) > 0)
        xs = np.concatenate([cols, cc]) if cc.size else cols
        if xs.size == 0:
            return None
        return [int(xs.min()), y0, int(xs.max()) + 1, y1]

    cands = []
    for y0, y1 in blocks:
        if y1 - y0 < MIN_H:
            continue
        bx = bbox(y0, y1)
        if not bx:
            continue
        w, h = bx[2] - bx[0], bx[3] - bx[1]
        if w < MIN_W:
            continue
        cands.append({"box": bx, "w": w, "h": h, "area": w * h})
    if debug:
        print("  blocks:", blocks)
        print("  cands:", cands)
    if not cands:
        return None

    primary = max(cands, key=lambda c: c["area"])
    x0, y0, x1, y1 = primary["box"]
    absorbed = {id(primary)}
    changed = True
    while changed:
        changed = False
        for c in cands:
            if id(c) in absorbed:
                continue
            cx0, cy0, cx1, cy1 = c["box"]
            gap = cy0 - y1 if cy0 > y1 else y0 - cy1
            overlap = min(x1, cx1) - max(x0, cx0)
            if gap <= MERGE_GAP and overlap > 0.3 * min(x1 - x0, cx1 - cx0):
                x0, x1 = min(x0, cx0), max(x1, cx1)
                y0, y1 = min(y0, cy0), max(y1, cy1)
                absorbed.add(id(c))
                changed = True

    area_ratio = ((x1 - x0) * (y1 - y0)) / float(W * H)
    return {"box": [x0, y0, x1, y1], "w": x1 - x0, "h": y1 - y0,
            "area_ratio": round(area_ratio, 4),
            "likely_whole_page": area_ratio > 0.90}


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
