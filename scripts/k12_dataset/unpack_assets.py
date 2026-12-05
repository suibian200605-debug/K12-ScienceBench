# -*- coding: utf-8 -*-
"""
unpack_assets.py —— 把发布页下载的分卷解压到 dataset/ 并校验

用法（假设四个/十个 zip 与 dataset/ 同级）：
    python unpack_assets.py --dataset <仓库根目录>

会做三件事：
  1. 解压 K12-ScienceBench-screenshots-*.zip 与 K12-ScienceBench-evidence-*.zip 到 dataset/；
  2. 用 dataset/SHA256SUMS-figures.txt 校验 1,582 张题图；
  3. 打印抽样检查：随机 5 条记录的 img_url / question_crop_evidence / answer_evidence 是否都能打开。
"""
import argparse
import glob
import hashlib
import json
import os
import random
import sys
import zipfile


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for c in iter(lambda: f.read(1 << 20), b""):
            h.update(c)
    return h.hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", required=True, help="仓库根目录（含 dataset/）")
    a = ap.parse_args()
    root = os.path.abspath(a.dataset)
    dst = os.path.join(root, "dataset")

    zips = sorted(glob.glob(os.path.join(root, "K12-ScienceBench-screenshots-*.zip")) +
                  glob.glob(os.path.join(root, "K12-ScienceBench-evidence-*.zip")))
    if not zips:
        print("没找到分卷 zip，请把发布页的分卷下载到", root)
        return 1
    for z in zips:
        with zipfile.ZipFile(z) as f:
            f.extractall(dst)
        print("解压", os.path.basename(z))

    man = os.path.join(dst, "SHA256SUMS-figures.txt")
    bad = 0
    if os.path.exists(man):
        for line in open(man, encoding="utf-8"):
            line = line.strip()
            if not line:
                continue
            want, rel = line.split("  ", 1)
            p = os.path.join(dst, rel.replace("/", os.sep))
            if not os.path.exists(p) or sha256(p) != want:
                bad += 1
        print("题图校验：%d 张，失败 %d" % (sum(1 for _ in open(man, encoding="utf-8")), bad))

    rows_path = os.path.join(dst, "questions.jsonl")
    if not os.path.exists(rows_path):
        print("（当前目录没有 dataset/questions.jsonl，跳过抽样检查；把仓库 dataset/ 一并放过来即可）")
        return 0 if bad == 0 else 2
    rows = [json.loads(l) for l in open(rows_path, encoding="utf-8")]
    random.seed(0)
    for r in random.sample(rows, 5):
        md = r["meta_data"]
        checks = []
        if r.get("img_url"):
            checks.append(("img_url", r["img_url"]))
        if md.get("question_crop_evidence"):
            checks.append(("crop", md["question_crop_evidence"][0]))
        if md.get("answer_evidence"):
            checks.append(("answer", md["answer_evidence"][0]["path"]))
        res = " ".join("%s=%s" % (k, "OK" if os.path.exists(os.path.join(dst, v.replace("/", os.sep))) else "MISSING")
                       for k, v in checks)
        print(" ", md["id"], res)
    return 0


if __name__ == "__main__":
    sys.exit(main())
