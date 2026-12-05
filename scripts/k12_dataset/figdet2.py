# -*- coding: utf-8 -*-
"""
figdet2.py —— 整题截图 → 题干配图裁切（行密度分类版）

判定思路（针对白底黑字试卷截图）：
  * 文字行：墨迹按行占比高（> TEXT_DENSITY）且行内无长横线（max run < 0.10W）
    —— 正文字形密集、笔画短；
  * 图形行：有墨迹但不是文字行（长线条、圆弧、箭头、刻度等），或有彩色像素（照片/彩图）；
  * 图形块 = 连续图形行，高度 ≥ MIN_H；被短文字（坐标标注"甲/H/x"等）切开的块，
    间隙 ≤ LABEL_GAP 时合并；
  * 取最大块，再吸收竖向间距 ≤ MERGE_GAP 的其它块（甲/乙并列或上下排布）。

输出 dict 或 None。
"""
import numpy as np
from PIL import Image

INK_LUM = 140
TEXT_DENSITY = 0.030
TEXT_RUN_RATIO = 0.10
COLOR_DIFF = 55
COLOR_LUM = 215
COLOR_MIN = 190
MIN_H = 50
LABEL_GAP = 60
MERGE_GAP = 100
MARGIN = 8
MIN_W, MIN_H_BOX = 40, 30


def load_rgb(path):
    im = Image.open(path)
    if im.mode in ("RGBA", "LA", "P", "PA"):
        im = im.convert("RGBA")
        bg = Image.new("RGBA", im.size, (255, 255, 255, 255))
        im = Image.alpha_composite(bg, im)
    return im.convert("RGB")


def row_max_run(mask):
    """逐行最长连续 True 长度（向量化，一次算完整个掩膜）。"""
    h, w = mask.shape
    pad = np.zeros((h, w + 2), dtype=np.int8)
    pad[:, 1:-1] = mask
    d = np.diff(pad, axis=1)
    out = np.zeros(h, dtype=np.int32)
    starts_all = np.flatnonzero(d.ravel() == 1)
    ends_all = np.flatnonzero(d.ravel() == -1)
    if starts_all.size:
        # 每行的起止配对：d 展平后，起点后紧跟对应终点
        rows = starts_all // (w + 2)
        lengths = ends_all - starts_all
        np.maximum.at(out, rows, lengths)
    return out


def analyze(path):
    im = load_rgb(path)
    W, H = im.size
    a = np.asarray(im, dtype=np.int32)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    mx, mn = a.max(2), a.min(2)
    lum = (r * 299 + g * 587 + b * 114) // 1000
    ink = lum < INK_LUM
    colored = ((mx - mn) > COLOR_DIFF) & (lum < COLOR_LUM) & (mn < COLOR_MIN)

    row_ink = ink.sum(1) / float(W)
    row_col = colored.sum(1)
    row_run = row_max_run(ink)

    text_row = (row_ink > TEXT_DENSITY) & (row_run < TEXT_RUN_RATIO * W)
    graphic_row = ((row_ink > 0) | (row_col > 1)) & ~text_row

    # 图形块
    blocks, s = [], None
    for y in range(H):
        if graphic_row[y] and s is None:
            s = y
        elif not graphic_row[y] and s is not None:
            blocks.append([s, y])
            s = None
    if s is not None:
        blocks.append([s, H])

    # 小块先合并（例如被文字标注切开的同一幅图）
    merged = []
    for bd in blocks:
        if merged and bd[0] - merged[-1][1] <= LABEL_GAP and (bd[1] - bd[0]) < 0.25 * H:
            merged[-1][1] = bd[1]
        else:
            merged.append(bd)
    blocks = [bd for bd in merged if bd[1] - bd[0] >= MIN_H]
    if not blocks:
        return None

    def bbox(y0, y1):
        cols = np.flatnonzero(ink[y0:y1].sum(0) > 0)
        cc = np.flatnonzero(colored[y0:y1].sum(0) > 0)
        xs = np.concatenate([cols, cc]) if cc.size else cols
        if xs.size == 0:
            return None
        return [int(xs.min()), y0, int(xs.max()) + 1, y1]

    cands = []
    for y0, y1 in blocks:
        bx = bbox(y0, y1)
        if not bx:
            continue
        w, h = bx[2] - bx[0], bx[3] - bx[1]
        if w < MIN_W:
            continue
        cands.append({"box": bx, "area": w * h, "w": w, "h": h})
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
            cy0, cy1 = c["box"][1], c["box"][3]
            gap = cy0 - y1 if cy0 > y1 else y0 - cy1
            if gap <= MERGE_GAP and c["area"] >= 0.08 * primary["area"]:
                x0, x1 = min(x0, c["box"][0]), max(x1, c["box"][2])
                y0, y1 = min(y0, cy0), max(y1, cy1)
                absorbed.add(id(c))
                changed = True

    area_ratio = ((x1 - x0) * (y1 - y0)) / float(W * H)
    return {
        "box": [x0, y0, x1, y1], "w": x1 - x0, "h": y1 - y0,
        "area_ratio": round(area_ratio, 4),
        "likely_whole_page": area_ratio > 0.90,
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
