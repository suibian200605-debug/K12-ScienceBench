"""Offline, answer-free overview plus a separate local reviewer for all responses."""
import argparse, json, html, os, shutil
from pathlib import Path

def read(p):return json.loads(p.read_bytes())
def pc(x):return "—" if x is None else f"{x:.2%}"
def esc(x):return html.escape(str(x))
def ratio(s):return f'{s["correct"]:,} / {s["valid"]:,}　{pc(s["accuracy"])}'
def compact(x):return json.dumps(x,ensure_ascii=False,separators=(",",":")).replace("<","\\u003c").replace(">","\\u003e").replace("&","\\u0026")
def table(cols,rows,high=-1):
    return '<div class="scroll"><table><thead><tr>'+''.join('<th>'+esc(x)+'</th>' for x in cols)+'</tr></thead><tbody>'+''.join('<tr>'+''.join(('<td class="em">' if i==high else '<td>')+esc(v)+'</td>' for i,v in enumerate(row))+'</tr>' for row in rows)+'</tbody></table></div>'
def panel(title,body,note="",fold=False):
    inside=('<p class="note">'+note+'</p>' if note else '')+body
    return '<section>'+('<details><summary>'+title+'</summary>'+inside+'</details>' if fold else '<h2>'+title+'</h2>'+inside)+'</section>'
START="""<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>K12-ScienceBench · Qwen3.5</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#f0f3f6;color:#162c43;font:15px/1.65 system-ui,"Microsoft YaHei",sans-serif}main{max-width:1200px;padding:20px;margin:auto}header{background:#122f49;color:white;border-radius:16px;padding:28px 32px}small{color:#91e0d2;letter-spacing:2px;font-weight:bold}h1{margin:12px 0 6px;font-size:clamp(24px,4vw,34px);line-height:1.35}h2,summary{margin:0 0 8px;font-size:19px;font-weight:700}section{padding:20px 24px;background:white;border:1px solid #dde4ea;border-radius:14px;margin:16px 0}
a{color:#006b68;text-underline-offset:4px}header a{color:#acfbec}p{margin:6px 0 12px}summary{cursor:pointer}details:not([open]) summary{margin:0}table{width:100%;border-collapse:collapse;white-space:nowrap;font-variant-numeric:tabular-nums;text-align:right}tr:not(:last-child){border-bottom:1px solid #e7ebef}th,td{padding:10px 12px}th{font-size:13px;background:#edf3f7;color:#395776}td:first-child,th:first-child{text-align:left}.em{background:#e3f6ef;color:#006355;font-weight:700}.note{color:#52677b;font-size:14px}.scroll{overflow:auto}article{display:grid;grid-template-columns:repeat(auto-fit,minmax(175px,1fr));gap:10px;margin:18px 0}article div{padding:15px;background:#f0f5f8;border-radius:10px}article strong{display:block;font-size:28px}i{display:block;background:#008673;height:7px;border-radius:5px;margin:8px 0}code{word-break:break-all}select,input,button{color:#122f49;font:inherit;padding:7px 10px;border:1px solid #b5c3cc;border-radius:8px;background:white;margin:4px;max-width:98%}button{cursor:pointer;color:white;background:#006e68}button:disabled{opacity:.4}pre{white-space:pre-wrap;overflow-wrap:anywhere;font:inherit}img{max-width:100%;max-height:430px;object-fit:contain}h3{font-size:17px}aside{background:#fff6e7;border-left:4px solid #d49531;padding:12px 16px;border-radius:4px}footer{font-size:13px;color:#536677;padding:12px}header p{color:#dce7f0} @media(max-width:550px){main{padding:10px}section,header{padding:16px}td,th{padding:8px;font-size:13px}}@media print{details{display:block}section{break-inside:avoid}.scroll{overflow:visible}table{font-size:10px}td,th{padding:3px}}
</style><main>"""
TYPES={"single_choice":"单选","multiple_choice":"多选","fill_blank":"填空","short_answer":"简答","untyped":"题型未标注"}
def report(out,comp,info):
    models=comp["models"]
    titles=[m["model"].upper() for m in models]
    sets=[m["summary"]["auto_scope"] for m in models]
    complete=comp["all_complete"]
    page=START+'<header><small>K12-SCIENCEBENCH　/　第 02 组　/　R01</small><h1>Qwen3.5 高中理科图文评测</h1>'
    page+='<p>物理、化学、生物各 1,000 题　·　1,571 道图文题　·　1,429 道纯文字题</p><a href="review.html">逐题查看作答与原始输出 ↗</a></header>'
    if not complete:page+='<p>本页为阶段结果，目前已完成 '+str(len(models))+' 个模型。共同有效样本会随其他模型完成而更新。</p>'
    if complete and all(s["macro_by_type"] is not None for s in sets):
        best=max(range(len(sets)),key=lambda i:sets[i]["macro_by_type"])
        top=max(range(len(sets)),key=lambda i:sets[i]["accuracy"])
        page+='<section><h2>自动评分结果</h2><p>题型宏平均最高的是 <b>'+titles[best]+'</b>，达到 '+pc(sets[best]["macro_by_type"])+'。总体准确率最高的是 '+titles[top]+'，为 '+pc(sets[top]["accuracy"])+'。</p>'
        page+='<article>'+''.join('<div>Qwen3.5 · '+t+'<strong>'+pc(s["macro_by_type"])+'</strong><i style="width:'+pc(s["macro_by_type"])+'"></i>题型宏平均</div>' for t,s in zip(titles,sets))+'</article></section>'
    page+=panel("3,000 个原始 ID 的去向",table(["处理方式","题数","范围"],[
        ["自动评分","2,121","1,799 单选　/　247 多选　/　75 填空"],
        ["简答待评","282","有参考答案，尚无统一主观题评分细则"],
        ["数据待核","597","103 题型未标注　/　83 缺选项　/　411 其余缺答案"]]),
        "每个模型都在全量题目上推理。仓库模板通过 2,403 题。自动评分以其中的三类客观题为范围，按有效作答计算。原始记录中共有 509 题缺答案，其中 98 题同时缺题型，计数时优先归入题型未标注。")
    heads=["模型","单选","多选","填空","题型宏平均","总体准确率","正确 / 有效","有效覆盖率"]
    def performance(s):
        return [pc(s["by_type"][k]["accuracy"]) for k in list(TYPES)[:3]]+[pc(s["macro_by_type"]),pc(s["accuracy"]),f'{s["correct"]:,} / {s["valid"]:,}',pc(s["coverage"])]
    page+=panel("主成绩 · 每个模型应评 2,121 题",table(heads,[[t]+performance(s) for t,s in zip(titles,sets)],4),
        "主成绩是单选准确率、多选集合完全匹配率、填空规范化完全匹配率的算术平均。覆盖率以 2,121 题为分母。总体准确率为正确数除以有效作答数。")
    counts=comp["common_by_type"]
    page+=panel("相同题目上的比较 · 共同有效 "+format(comp["common_n"],",")+" 题",
        table(heads[:-1]+["各自缺失","有效但未入共同集"],[[t]+performance(m["common"])[:-1]+[m["missing_auto"],m["valid_excluded_from_common"]] for t,m in zip(titles,models)],4),
        "、".join(TYPES[k]+" "+str(counts.get(k,0))+" 题" for k in list(TYPES)[:3])+"。只保留所有参评模型均有有效作答的相同 ID。各自缺失指应评 2,121 题中未形成有效评分的数量。")
    page+=panel("全量推理覆盖",table(["模型","应测","尝试","收到返回","图片引用","达到长度上限","请求失败","有分数 / 全量"],[
        [t,s["expected"],s["attempted"],s["requests_returned"],s["raw_images"],s["finish_reasons"].get("length",0),s["anomaly_by_reason"]["request_failed"],pc(s["coverage"])] for t,s in zip(titles,[m["summary"] for m in models])]),"达到生成长度上限的原文保留在逐题页面，标为格式不合规。未标注类型、无法评分和简答待评的原题始终保留在全量输入中。")
    page+=panel("题型明细",table(["模型","题型","应评","尝试","有效","正确","答错","异常","覆盖率","得分率"],
        [[t,TYPES[k],v["expected"],v["attempted"],v["valid"],v["correct"],v["incorrect"],v["anomalies"],pc(v["coverage"]),pc(v["accuracy"])] for t,s in zip(titles,sets) for k,v in s["by_type"].items()]),
        "填空按题库中的完整候选答案严格匹配。75 道可评分填空题里，59 道的参考文本含有“（1）”等题号。题号、换行、单位或表达形式不同均可能失分，建议结合原始输出复核。")
    page+=panel("选择题补充指标",table(["模型","应评","有效","正确","选择题准确率","多选仅漏选","多选仅多选","多选两者兼有"],
        [[t,c["expected"],c["valid"],c["correct"],pc(c["accuracy"]),m.get("missing_options",0),m.get("extra_options",0),m.get("missing_and_extra_options",0)]for t,s in zip(titles,[x["summary"] for x in models]) for c,m in [(s["choice_only"],s["multi_loss"])] ]),"选择题共 2,046 题。这个补充指标可与仓库早期选择题评测对照。")
    for key,title,note,fold in [
        ("by_subject","分学科","每格显示正确数 / 有效数及准确率。",False),
        ("by_modality","按实际输入区分图文题与纯文字题","有选项图的题也计入图文题。两组题型和难度不同，分数差异不能直接解释为视觉能力的影响。",False),
        ("by_modality_type","图文输入与题型","",True),("by_subject_type","学科与题型","",True),
        ("by_figure_review","按仓库裁图复核状态","“不合格-已回退”表示题干裁图已退回，可能仍有选项图。641 道裁图夹带文字的题保留原状，尚需复核。",True)]:
        cats=sorted(sets[0][key].keys())
        page+=panel(title,table(["分组","应评"]+titles,[[next((c.replace(k,v) for k,v in TYPES.items() if k in c),c),sets[0][key][c]["expected"]]+[ratio(s[key][c]) for s in sets] for c in cats]),note,fold)
    page+=panel("可自动评分题目的异常分布",table(["模型","漏答","未尝试","请求失败","无法解析","格式不合规","异常率"],[[t]+list(s["anomaly_by_reason"].values())+[pc(s["anomaly_rate"])] for t,s in zip(titles,sets)]))
    page+=panel("评测方法与限制","""<p>仓库 dataset/questions.jsonl 的 3,000 个 ID 与第 2 组 v19 浏览页完全一致。使用仓库修订后的题干配图、选项和答案。从 v19 读取仓库中引用的 157 张选项图，以内容指纹去重后共 1,739 张。整题截图、答案证据、评分键和审核信息均未传给模型。</p>
    <p>使用原有 Qwen3.5 Q4_K_M 权重配合 F16 视觉投影，采用 llama.cpp 本地推理，未微调。关闭思考，贪心解码，种子 42，每题单独请求。选择题限制输出合法选项字母，多选按集合完全一致判分。填空按顺序处理分号，统一全半角和首尾空白。未采用未公布的数值容差、数学等价或单位换算。</p>
    <p>某题型无有效答案时得分率及宏平均显示为“—”。简答题不套用文字相似度。数据缺口、裁图质量、参考答案排版和输出长度上限均会影响结果。此前的文字验证题库未计入本轮。</p>""")
    page+=panel("逐题结果与核验","<p>"+"　".join('<a href="predictions/'+m["file"]+'">'+t+' JSON</a>' for t,m in zip(titles,models))+'</p><p><a href="comparison.json">完整统计</a>　<a href="review-index.json">879 道待评与待核题</a>　<a href="dataset-audit.json">数据核对</a>　<a href="checks.json">独立校验</a></p>')
    page+='<footer>第 02 组 · K12-ScienceBench　/　仓库版本 '+esc(info["commit"][:10])+'　/　k12-r01</footer></main></html>'
    (out/"report.html").write_text(page,encoding="utf8")
def review(work,out,comp):
    d=out/"review-figures"
    d.mkdir(exist_ok=True)
    keys=read(work/"grading"/"gold.json")
    questions=read(work/"blind"/"questions.json")
    answers=[]
    for m in comp["models"]:
        ps=read(out/"predictions"/m["file"])["predictions"]
        raw={r["id"]:r for r in map(json.loads,(out/"raw"/m["model"]/"raw.jsonl").read_bytes().splitlines())}
        answers.append([[p["score"],p["loss_reason"],raw[p["id"]].get("response",""),raw[p["id"]].get("finish","request_failed")] for p in ps])
    for q,k in zip(questions,keys):
        if q["id"]!=k["id"]:raise ValueError("IDs differ")
        for name in q["images"]:
            if not (d/name).exists():
                src=work/"blind"/"figures"/name
                try:os.link(src,d/name)
                except OSError:shutil.copyfile(src,d/name)
        q.update(subject=k["subject"],review=k["reason"] or "auto",gold=k["answers"],fig=k["figure_review"])
    names=[m["model"].upper() for m in comp["models"]]
    source=START+"""<header><small>第 02 组　/　3,000 题</small><h1>逐题复核</h1><a href="report.html">返回评测报告</a></header>
<section><input id="term" placeholder="搜索 ID 或题干"><select id="subject"><option value="">全部学科</option><option>物理</option><option>化学</option><option>生物</option></select><select id="type"><option value="">全部题型</option></select><select id="scope">
<option value="">全部状态</option><option value="auto">自动评分</option><option value="manual_review">简答待评</option><option value="pending">数据待核</option><option value="bad">自动评分异常</option><option value="diff">模型得分不同</option><option value="length">生成达到上限</option></select><select id="visual">
<option value="">全部输入</option><option value="img">有图</option><option value="none">无图</option><option value="txt">裁图夹带文字</option></select>
<div><button id="back">上一题</button><span id="count"></span><button id="next">下一题</button></div></section>
<section id="question"></section><section id="answers"></section>
<footer>仅供本地复核。包括使用的参考答案，不要上传到推理服务器。原始输出可能包含未完成的内容，请结合停止原因判断。</footer></main><script>"""
    source+="const Q="+compact(questions)+",A="+compact(answers)+",N="+compact(names)+",T="+compact(TYPES)+";\n"
    source+=r"""
const $=id=>document.getElementById(id);
const loss={missing_prediction:"漏答",not_attempted:"未尝试",request_failed:"请求失败",invalid_format:"格式不合规",parse_error:"无法解析",missing_options:"漏选",extra_options:"多选",missing_and_extra_options:"既漏选又多选",incorrect:"答错",unknown_type:"题型待核",missing_choices:"缺选项",no_key:"无评分键",invalid_source:"数据待核",manual_review:"简答待评",auto:"自动评分"};
function add(p,tag,s){let e=document.createElement(tag);e.textContent=s;p.appendChild(e);return e}
for(const [v,t] of Object.entries(T))add($('type'),'option',t).value=v;
let subset=[],index=0;
function render(){
 let q=$('question'),a=$('answers'); q.replaceChildren(); a.replaceChildren();
 $('count').textContent=(subset.length?index+1:0)+' / '+subset.length;
 $('back').disabled=index<=0;$('next').disabled=index>=subset.length-1;
 if(!subset.length){add(q,'p','没有符合当前筛选条件的题目。');return}
 const i=subset[index],r=Q[i];add(q,'h2',r.subject+' · '+T[r.question_type]+'　'+r.id);
 add(q,'p',loss[r.review]+'　／　'+r.images.length+' 张图　／　仓库裁图记录为“'+r.fig+'”').className='note';
 add(q,'pre',r.question);
 for(const [k,t] of Object.entries(r.choices))add(q,'pre',k+'. '+t);
 r.images.forEach((im,j)=>{let t='图'+(j+1)+(j<r.stem_count?'　题干':'　选项');add(q,'h3',t);let img=add(q,'img','');img.src='review-figures/'+im;img.alt=t;img.loading='lazy'});
 let d=add(q,'details','');add(d,'summary','查看参考答案');add(d,'pre',r.gold.join('　')||'原记录无答案');
 for(let m=0;m<N.length;m++){let [sc,why,txt,end]=A[m][i];
 add(a,'h3',N[m]+'　'+(sc===1?'正确':loss[why]||why)+(end==='length'?'　· 达到长度上限':''));
 add(a,'pre',txt||'无可显示输出')}
}
function select(){
 let term=$('term').value.trim().toLowerCase(),s=$('subject').value,t=$('type').value,h=$('scope').value,v=$('visual').value;
 index=0;subset=[];
 Q.forEach((q,i)=>{
 if((s&&s!==q.subject)||(t&&t!==q.question_type)||(term&&!(q.id+' '+q.question).toLowerCase().includes(term)))return;
 if((v==='img'&&!q.images.length)||(v==='none'&&q.images.length)||(v==='txt'&&q.fig!=='夹带文字'))return;
 if(h==='pending'){if(['manual_review','auto'].includes(q.review))return}
 else if(h==='bad'){if(q.review!=='auto'||!A.some(a=>a[i][0]===null))return}
 else if(h==='diff'){if(!A.some(a=>a[i][0]===1)||!A.some(a=>a[i][0]===0))return}
 else if(h==='length'){if(!A.some(a=>a[i][3]==='length'))return}
 else if(h&&h!==q.review)return;
 subset.push(i)});
 render()
}
for(const id of ['term','subject','type','scope','visual'])$(id).oninput=select;
$('back').onclick=()=>{if(index>0){index--;render()}};
$('next').onclick=()=>{if(index<subset.length-1){index++;render()}};
select();
</script></html>"""
    (out/"review.html").write_text(source,encoding="utf8")
def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--work",type=Path,required=True)
    ap.add_argument("--out",type=Path,required=True)
    a=ap.parse_args()
    comp=read(a.out/"comparison.json")
    report(a.out,comp,read(a.work/"audit.json"))
    review(a.work,a.out,comp)
    print("Report and local question browser generated.")
if __name__=="__main__":main()
