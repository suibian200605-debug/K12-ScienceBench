# -*- coding: utf-8 -*-
"""
qc_page2.py —— 用「当前数据集状态」生成配图核对页（HTML）

每条记录一行卡片：左边整题截图，右边现在的原题图（没有就写「无配图」）。
可按 有图/无图/学科 筛选、按样本编号搜索。
"""
import json
import os

V = r"C:\Users\27317\Desktop\K12-ScienceBench-第2组-v18-展示\02-处理好的数据"
OUT = r"C:\Users\27317\Desktop\K12-ScienceBench-第2组-v18-展示\03-修订记录\配图核对页.html"

page = json.loads(open(os.path.join(V, "review-data.js"), encoding="utf-8").read().strip().split("=", 1)[1].strip().rstrip(";"))

cards, counts = [], {"有图": 0, "无图": 0}
for key in ("rows", "layout_pending", "blocked"):
    for rec in page[key]:
        md = rec["meta_data"]
        u = rec.get("img_url")
        crop = (md.get("question_crop_evidence") or [None])[0]
        state = "有图" if u else "无图"
        counts[state] += 1
        right = (f'<figure><img src="../02-处理好的数据/{u}" loading="lazy"><figcaption>现在���原题图</figcaption></figure>'
                 if u else '<p class="none">无配图（img_url = null）</p>')
        left = (f'<figure><img src="../02-处理好的数据/{crop}" loading="lazy"><figcaption>整题截图</figcaption></figure>'
                if crop else '<p class="none">无整题截图</p>')
        cards.append(f'''<article data-state="{state}" data-sub="{rec.get("subject","")}" data-id="{md.get("id","")}">
<h3>{md.get("id")} · {rec.get("subject")} · {key}</h3>
<p class="muted">{(rec.get("question") or "")[:80].replace("<", "&lt;")}</p>
<div class="pair">{left}{right}</div></article>''')

doc = f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><title>配图核对页</title>
<style>
 body{{font-family:system-ui,sans-serif;max-width:1150px;margin:auto;padding:22px;background:#f5f7f9;color:#182630}}
 header{{position:sticky;top:0;background:#fff;border:1px solid #dbe1e6;border-radius:8px;padding:12px;margin-bottom:14px;z-index:9}}
 h1{{font-size:1.2rem;margin:0 0 6px}} .muted{{color:#5a6b78;font-size:.86rem}}
 article{{background:#fff;border:1px solid #dbe1e6;border-radius:8px;padding:12px;margin:10px 0}}
 h3{{font-size:.95rem;margin:0 0 4px}}
 .pair{{display:grid;grid-template-columns:1fr 1fr;gap:12px}}
 figure{{margin:0}} img{{max-width:100%;border:1px solid #edf0f2;display:block}}
 figcaption{{font-size:.78rem;color:#5a6b78;margin-top:3px}}
 .none{{color:#8a5a00;background:#fdf6e6;padding:8px;border-radius:6px;font-size:.86rem}}
 input,select{{font:inherit;padding:5px;border:1px solid #98a8b4;border-radius:5px}}
</style></head><body>
<header><h1>配图核对页 · 第02组（{counts['有图']} 有图 / {counts['无图']} 无图）</h1>
<p><label>状态 <select id="s"><option value="">全部</option><option>有图</option><option>无图</option></select></label>
<label>学科 <select id="k"><option value="">全部</option><option>物理</option><option>化学</option><option>生物</option></select></label>
<label>编号 <input id="q" placeholder="SCHOOL-xxxx"></label> <span class="muted" id="n"></span></p></header>
<main>{''.join(cards)}</main>
<script>
const s=document.getElementById('s'),k=document.getElementById('k'),q=document.getElementById('q'),n=document.getElementById('n');
function run(){{let c=0;document.querySelectorAll('article').forEach(a=>{{
 const ok=(!s.value||a.dataset.state===s.value)&&(!k.value||a.dataset.sub===k.value)&&(!q.value||a.dataset.id.toLowerCase().includes(q.value.toLowerCase()));
 a.style.display=ok?'':'none'; if(ok)c++;}});n.textContent=c+' 条';}}
s.oninput=run;k.oninput=run;q.oninput=run;run();
</script></body></html>"""
open(OUT, "w", encoding="utf-8").write(doc)
print("生成:", OUT, counts)
