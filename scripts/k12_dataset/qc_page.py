# -*- coding: utf-8 -*-
"""
qc_page.py —— 生成裁图核对页（HTML，本地直接打开）

读取 03-修订记录/批量裁图结果.csv，把每条「整题截图 + 自动裁切框（红框）」和
「裁切结果」并排显示，支持按结果筛选、按样本编号搜索，便于人工快速核对/定位返工。
"""
import csv
import html
import os

import figdet3

V = r"C:\Users\27317\Desktop\K12-ScienceBench-第2组-v18-展示\02-处理好的数据"
LOG = r"C:\Users\27317\Desktop\K12-ScienceBench-第2组-v18-展示\03-修订记录"
CSV_PATH = os.path.join(LOG, "批量裁图结果.csv")
OUT = os.path.join(LOG, "裁图核对页.html")

rows = list(csv.DictReader(open(CSV_PATH, encoding="utf-8-sig")))
sizes = {}


def size(rel):
    if rel not in sizes:
        f = os.path.join(V, rel.replace("/", os.sep))
        try:
            sizes[rel] = figdet3.load_rgb(f).size
        except Exception:
            sizes[rel] = (1, 1)
    return sizes[rel]


def figure_block(r):
    rid = r["样本编号"]
    res = r["结果"]
    crop = r["整题截图"].split(",")[0].strip()
    box = r["裁切框"]
    W, H = size(crop) if crop else (1, 1)
    src = "02-处理好的数据/" + crop if crop else ""
    overlay = ""
    if box and box.startswith("["):
        import json
        b = json.loads(box)
        x0, y0, x1, y1 = b
        overlay = (f'<div class="box" style="left:{x0/W*100:.3f}%;top:{y0/H*100:.3f}%;'
                   f'width:{(x1-x0)/W*100:.3f}%;height:{(y1-y0)/H*100:.3f}%"></div>')
    out_rel = r["新图路径"].strip()
    out = ""
    if out_rel:
        out = f'<figure><img src="02-处理好的数据/{html.escape(out_rel)}" loading="lazy"><figcaption>裁切结果</figcaption></figure>'
    reason = ""
    if res == "未发现图形":
        reason = "判定为纯文字题（无配图），img_url 保持 null"
    elif res == "待人工确认":
        reason = f'置信度不足（占页 {r["占页比"]}，文字行比 {r["文字行占比"]}）→ 需人工确认'
    elif res == "已裁切入库":
        reason = f'已写入原题图字段（占页 {r["占页比"]}）'
    elif res == "分析异常":
        reason = "读取/分析异常：" + html.escape(r.get("裁切框", ""))
    return f'''
<article data-res="{html.escape(res)}" data-id="{html.escape(rid)}">
  <h3>{html.escape(rid)} · {html.escape(r["所在数组"])} · <span class="tag { 'ok' if res=='已裁切入库' else ('no' if res=='未发现图形' else 'warn') }">{html.escape(res)}</span></h3>
  <p class="muted">{reason}</p>
  <div class="pair">
    <figure><div class="wrap"><img src="{html.escape(src)}" loading="lazy">{overlay}</div><figcaption>整题截图 + 识别框</figcaption></figure>
    {out}
  </div>
</article>'''


counts = {}
for r in rows:
    counts[r["结果"]] = counts.get(r["结果"], 0) + 1

body = "\n".join(figure_block(r) for r in rows[:1500])
summary = "　".join(f"{k}: {v}" for k, v in counts.items())

doc = f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<title>裁图核对页 · K12-ScienceBench 第02组</title>
<style>
 body{{font-family:system-ui,sans-serif;max-width:1100px;margin:auto;padding:24px;color:#182630;background:#f5f7f9}}
 header{{position:sticky;top:0;background:#fff;border:1px solid #dbe1e6;border-radius:8px;padding:14px;margin-bottom:16px;z-index:5}}
 h1{{font-size:1.3rem;margin:0 0 6px}} .muted{{color:#5a6b78;font-size:.9rem}}
 article{{background:#fff;border:1px solid #dbe1e6;border-radius:8px;padding:14px;margin:12px 0}}
 h3{{font-size:.98rem;margin:0 0 4px}} .tag{{font-size:.78rem;padding:1px 6px;border-radius:4px}}
 .tag.ok{{background:#e3f6e8;color:#1a6b33}} .tag.no{{background:#eef1f3;color:#4a5a66}} .tag.warn{{background:#fdf1d8;color:#8a5a00}}
 .pair{{display:grid;grid-template-columns:1fr 1fr;gap:14px;align-items:start}}
 .wrap{{position:relative;display:inline-block;max-width:100%}} .wrap img{{max-width:100%;display:block;border:1px solid #edf0f2}}
 .box{{position:absolute;border:2px solid #d8382b;box-shadow:0 0 0 1px #fff inset;pointer-events:none}}
 figure{{margin:0}} figcaption{{font-size:.8rem;color:#5a6b78;margin-top:4px}}
 figure img{{max-width:100%;border:1px solid #edf0f2}}
 input,select{{font:inherit;padding:6px;border:1px solid #98a8b4;border-radius:5px}}
</style></head><body>
<header>
 <h1>裁图核对页 · 第02组「原题图」自动裁切结果</h1>
 <p class="muted">{summary}</p>
 <p><label>结果 <select id="f"><option value="">全部</option>
 <option>已裁切入库</option><option>待人工确认</option><option>未发现图形</option><option>分析异常</option></select></label>
 <label>样本编号 <input id="q" placeholder="输入编号片段"></label>
 <span class="muted" id="n"></span></p>
</header>
<main>{body}</main>
<script>
const f=document.getElementById('f'),q=document.getElementById('q'),n=document.getElementById('n');
function run(){{let c=0;document.querySelectorAll('article').forEach(a=>{{
  const ok=(!f.value||a.dataset.res===f.value)&&(!q.value||a.dataset.id.toLowerCase().includes(q.value.toLowerCase()));
  a.style.display=ok?'':'none'; if(ok)c++;}}); n.textContent=c+' 条';}}
f.oninput=run; q.oninput=run; run();
</script></body></html>"""
open(OUT, "w", encoding="utf-8").write(doc)
print("生成:", OUT, "条数:", len(rows), counts)
