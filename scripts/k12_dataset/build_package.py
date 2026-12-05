# -*- coding: utf-8 -*-
"""
build_package.py —— 生成 v19 修订包骨架

做法：
  1) 新建输出目录（不改动原始 v18 目录，一个字节都不写）；
  2) 大体积素材（01-原始数据、images/、evidence/）用 NTFS 硬链接挂进来，
     与原件共享同一份数据，既完整可浏览又不额外占空间；硬链接失败则退回复制；
  3) 小文件复制；questions.* / review-data.js / review-summary.json 由
     apply_figure_field.py 重新生成。

用法：
  python build_package.py
"""
import os
import shutil
import sys

SRC = r"C:\Users\27317\Desktop\K12-ScienceBench-第2组-v18-展示"
DST = r"C:\Users\27317\Desktop\K12-ScienceBench-第2组-v19-题图修订"
DATA = "02-处理好的数据"

HARDLINK_DIRS = [
    ("01-原始数据", "01-原始数据"),
    (DATA + r"\images", DATA + r"\images"),
    (DATA + r"\evidence", DATA + r"\evidence"),
]
COPY_FILES = [
    (DATA + r"\open.html", DATA + r"\open.html"),
    (DATA + r"\README.txt", DATA + r"\README.txt"),
    (DATA + r"\老师原版填写规范.md", DATA + r"\老师原版填写规范.md"),
    (DATA + r"\课程字段模板.json", DATA + r"\课程字段模板.json"),
    (DATA + r"\figure-field-audit.json", DATA + r"\figure-field-audit.json"),
    (DATA + r"\format-pending-index.json", DATA + r"\format-pending-index.json"),
]


def link_tree(src, dst):
    made = copied = skipped = 0
    for root, dirs, files in os.walk(src):
        rel = os.path.relpath(root, src)
        target_root = dst if rel == "." else os.path.join(dst, rel)
        os.makedirs(target_root, exist_ok=True)
        for name in files:
            s = os.path.join(root, name)
            d = os.path.join(target_root, name)
            if os.path.exists(d):
                skipped += 1
                continue
            try:
                os.link(s, d)
                made += 1
            except OSError:
                shutil.copy2(s, d)
                copied += 1
    return made, copied, skipped


def main():
    os.makedirs(DST, exist_ok=True)
    os.makedirs(os.path.join(DST, DATA), exist_ok=True)
    os.makedirs(os.path.join(DST, "03-修订记录"), exist_ok=True)

    for rel_src, rel_dst in HARDLINK_DIRS:
        s = os.path.join(SRC, rel_src)
        d = os.path.join(DST, rel_dst)
        if not os.path.isdir(s):
            print("跳过（不存在）:", s)
            continue
        made, copied, skipped = link_tree(s, d)
        print(f"素材目录 {rel_src}: 硬链接 {made} 个, 复制 {copied} 个, 已存在 {skipped} 个")

    for rel_src, rel_dst in COPY_FILES:
        s = os.path.join(SRC, rel_src)
        d = os.path.join(DST, rel_dst)
        if os.path.exists(s):
            shutil.copy2(s, d)
            print("复制:", rel_dst)
        else:
            print("缺失（跳过）:", rel_src)

    # 用户提供的题图，单独留档（不混入原始观测数据目录之外的任何位置）
    img_src = os.path.join(os.path.dirname(os.path.abspath(__file__)), "用户指定题图_0b113ec9.png")
    if os.path.exists(img_src):
        shutil.copy2(img_src, os.path.join(DST, "03-修订记录", "用户指定题图_0b113ec9.png"))
        print("留档用户题图 -> 03-修订记录\\用户指定题图_0b113ec9.png")
    print("包骨架完成:", DST)


if __name__ == "__main__":
    sys.exit(main())
