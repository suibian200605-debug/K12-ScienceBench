"""Build a private review pack and a public, answer-free index. Network access is not required."""
import argparse,collections,html,json,re
from pathlib import Path
import review as rv
from review import check
from crops import get,needs_crop
LABEL={"original":"库内参考与评分要点","provisional":"临时参考答案","pending":"待复核"}
WHY={"original":"库内已有答案，题面与参考通过模型复核","provisional":"独立作答与至少一份旧答卷均通过复核",
"figure":"题面提到的图未附，或需人工看图判卷",
"hold":"原数据已标记暂缓","crop_risk":"原图疑有答案提示、编号不符或不清晰","options":"需校录和核对选项",
"input":"题面疑缺信息或混题","evidence":"原卷答案截图待核对","key":"库内参考或评分要点待复核","type":"题型或选项映射待核",
"consensus":"独立作答与候选答案未充分互证","uncertain":"模型判断不够确定","structure":"结论或评分要点不完整"}
CHOICE=("single_choice","multiple_choice")
def letters(arr):
    if not isinstance(arr,list) or not arr or any(not isinstance(x,str) for x in arr):return []
    s=re.sub(r"[\s,，、;；]+","","".join(arr)).upper()
    return sorted(s) if re.fullmatch("[A-D]+",s) and len(s)==len(set(s)) else []
def seq(arr):
    return isinstance(arr,list) and bool(arr) and all(isinstance(x,str) and x.strip() for x in arr)
def decide(q,k,m,a,v,c,prior):
    i=q["id"];t=v.get("type");ref=v.get("reference")
    if m["content_hold"]:return "hold"
    if c is not None and (c.get("leak") is not False or c.get("number_match") is not True or c.get("readable") is not True):return "crop_risk"
    if k["reason"]=="missing_choices":return "options"
    if v.get("input_complete") is not True or re.search("指数缺失|倾角误作|题面.*混入|题面.*与参考.*冲突|图甲、图丙未附",str(v.get("issue"))):return "input"
    if not k["answers"] and m["answer_evidence"]:return "evidence"
    if not q["images"] and re.search("如图|图中|图甲|图乙|下图|下表|如表|图所示",q["question"]):return "figure"
    if re.search("图像略|按原卷参考答案|画出原卷参考答案|选项图见原卷|画出 U|画出排球|定性画出|作出f 随|画出两个",q["question"]+rv.enc(k["answers"])):return "figure"
    if re.search("CH;CH2OH",q["question"]):return "input"
    if v.get("confidence")!="high":return "uncertain"
    if not seq(ref) or not seq(v.get("points")) or t not in (*CHOICE,"short_answer","fill_blank"):return "structure"
    if k["answers"]:
        if k["reason"]!="manual_review" or t in CHOICE:return "type"
        if v.get("source_match") is not True:return "key"
        return "original"
    if a.get("usable") is not True or not seq(a.get("answer")):return "consensus"
    mat=v.get("matches",[])
    if not isinstance(mat,list) or "A" not in mat:return "consensus"
    peers=[prior[name][i] for letter,name in (("B","direct"),("C","thinking")) if letter in mat and seq(prior[name][i])]
    if not peers:return "consensus"
    if t in CHOICE:
        if a["type"]!=t or v.get("options_complete") is not True or set(q["choices"])!=set("ABCD") or not all(x.strip() for x in q["choices"].values()):return "type"
        key=letters(ref)
        if not key or (t=="single_choice" and len(key)!=1) or letters(a["answer"])!=key or not any(letters(y)==key for y in peers):return "consensus"
    elif q["choices"] or k["question_type"]!=t or a["type"]!=t:return "type"
    if re.search("缺失|笔误|待核|混入|串题|无法确定|无法判断|题面不全|无法作答|信息不足",str(v.get("issue"))+rv.enc(ref)):return "input"
    return "provisional"
def write(f,s):
    f.parent.mkdir(parents=True,exist_ok=True)
    f.write_bytes((s.rstrip()+"\n").encode("utf8"))
def lines(f,data):write(f,"\n".join(map(rv.enc,data)))
def main():
    p=argparse.ArgumentParser();rv.args(p);args=p.parse_args()
    qs,keys,meta=rv.load(args);prior=rv.past(args,qs.keys())
    out=args.out/"review";pub=args.out/"release"
    records=[];pubdata=[];how=collections.Counter();ncheck=0
    for i,q in qs.items():
        k=keys[i];m=meta[i]
        a,h=get(args,"solve",i);v,g=get(args,"review",i)
        check(a and v and a.get("usable") in (True,False) and v.get("input_complete") in (True,False),i+" invalid result")
        how.update([h,g])
        c=None
        if needs_crop(k,m,v):
            c,j=get(args,"crop",i);how.update([j]);ncheck+=1
            check(bool(c),i+" no crop record")
        why=decide(q,k,m,a,v,c,prior)
        status=why if why in ("original","provisional") else "pending"
        proposed=k["answers"] if status=="original" else (letters(v["reference"]) if v["type"] in CHOICE else v["reference"]) if status=="provisional" else []
        check(status=="pending" or (seq(proposed) and bool(k["answers"])==(status=="original")),"decision conflict "+i)
        scan=not k["answers"] and bool(m["answer_evidence"])
        clean=c is not None and c.get("leak") is False and c.get("number_match") is True and c.get("readable") is True
        opt=bool(clean and k["reason"]=="missing_choices" and c.get("confidence")=="high" and c.get("options_complete") and c.get("agrees_with_key") and letters(c.get("answer"))==letters(k["answers"]) and not m["content_hold"])
        row=dict(id=i,subject=k["subject"],reason=k["reason"],status=status,decision=why,reviewed_type=v["type"],has_key=bool(k["answers"]),
                 has_answer_scan=scan,blind_usable=a["usable"],review_complete=v["input_complete"],confidence=v["confidence"],
                 crop_checked=c is not None,option_recovery_candidate=opt,
                 scan_candidate=bool(scan and v.get("evidence_complete") and seq(v.get("reference"))),
                 solve_parse=h,review_parse=g,main_score_included=False)
        pubdata.append(row)
        records.append(dict(**row,reason_zh=WHY[why],reference=proposed,points=v.get("points") if proposed else [],
            question_type=k["question_type"],source_status=m["source_answer_status"],source_answers=k["answers"],
            solve=a,review=v,crop=c,answer_evidence=[e["path"] for e in m["answer_evidence"]],question_crops=m["question_crop_evidence"]))
    check(len({x["id"] for x in records})==len(records)==879,"review coverage")
    check(ncheck==645 and sum(how.values())==879*2+ncheck,"stage coverage")
    def counts(rows,field="status"):return dict(collections.Counter(x[field] for x in rows))
    groups={why:[x for x in records if x["status"]==why] for why in LABEL}
    for name,rows in groups.items():lines(out/(name+".jsonl"),rows)
    lines(out/"all_879.jsonl",records)
    lines(out/"options_83.jsonl",[x for x in records if x["reason"]=="missing_choices"])
    lines(out/"scans_35.jsonl",[x for x in records if x["has_answer_scan"]])
    for name,rows in groups.items():lines(pub/(name+".jsonl"),[x for x in pubdata if x["status"]==name])
    stats=dict(model=rv.api.MODEL,scope=879,main_score_change=0,questions_sha256=rv.QSHA,original_gold_sha256=rv.KSHA,
         stages=dict(solve=879,review=879,review_retry=how['retry'],crop=ncheck),parse=dict(how),counts=counts(records),decision=counts(records,"decision"),
         subjects={s:counts([x for x in records if x["subject"]==s]) for s in sorted(counts(records,"subject"))},
         reasons={r:counts([x for x in records if x["reason"]==r]) for r in sorted(counts(records,"reason"))},
         options_candidates=sum(x["option_recovery_candidate"] for x in records),scan_candidates=sum(x["scan_candidate"] for x in records))
    write(pub/"summary.json",json.dumps(stats,ensure_ascii=False,indent=2))
    doc=["# K12-ScienceBench · 879 题补充复核","",
        "对原 3,000 题中未计入自动评分的 879 题逐题核查。原有 2,121 题的评分范围保持不变。这里的数量表示参考答案整理进度，不代表模型答对题数。","",
        "| 原先未计分的原因 | 库内参考可供补评 | 临时参考 | 待核 | 合计 |","|---|---:|---:|---:|---:|"]
    for key,name in (("manual_review","简答题需人工评判"),("missing_choices","缺结构化选项"),("unknown_type","题型未标明"),("no_key","无参考答案"),("all","合计")):
        vals=stats["counts"] if key=="all" else stats["reasons"][key]
        doc.append("| "+name+" | "+" | ".join(str(vals.get(k,0)) for k in LABEL)+" | "+str(sum(vals.values()))+" |")
    doc.extend(["","## 如何使用","",
        "* [库内参考清单](original.jsonl)保留原答案。模型认为题面完整、参考与题面匹配，已整理得分要点。主观题仍需独立判卷。",
        "* [临时参考清单](provisional.jsonl)只作探索性补评。新盲答与至少一份既有盲答均通过同一模型的逐问复核。选择题另验四项与字母集合。相同模型可能重复犯错，尚未经教师确认。",
        "* [待核清单](pending.jsonl)保留原 ID。缺图文、缺选项、原答案证据未确认或复核不一致等题不判分，也不计作错题。",
        "* [汇总和各类计数](summary.json)可按科目、原始缺口和处理结果交叉检查。三个清单互斥，每个原始 ID 仅出现一次。","",
        "## 复核过程","",
        "1. DeepSeek Flash 读取原盲测输入，逐题独立作答。首次请求不含参考答案，也没有其他模型的回复。",
        "2. 另一次请求核查题面和候选答案。候选来自本次盲答及 DeepSeek 早先的直接、思考两轮已完成答卷。复核时使用 370 题的库内答案。另有 35 题提供了原答案截图，其余 474 题缺少原答案依据。未使用 Qwen 答卷构造参考。",
        f"3. 另查 {ncheck} 题的原卷题面截图。83 道缺选项题中 {stats['options_candidates']} 道有可进一步校录的线索。35 道附答案截图的题中 {stats['scan_candidates']} 道有模型认为完整的转录候选。两类线索均保留待核，不直接加入评分。",
        f"4. 有 {how['suffix']} 份回复只去除了 JSON 对象末尾的额外逗号或格式标记，另有 {how['retry']} 条复核回复重新请求。原始回复单独保存。",
        "","## 待核原因","","| 标记 | 说明 | 题数 |","|---|---|---:|"])
    for key,n in sorted(stats["decision"].items()):
        if key not in LABEL:doc.append(f"| {key} | {WHY[key]} | {n} |")
    doc.extend(["","公开文件仅含题号、分类和核查标记。答案、评分细则、原卷图片和模型复核原文保留在本地。相关处理程序见 [review_879](../../scripts/review_879/)。"])
    write(pub/"README.md","\n".join(doc))
    write(pub/"manifest.json",json.dumps({f.name:rv.sha(f) for f in sorted(pub.iterdir()) if f.is_file() and f.name!="manifest.json"},indent=2))
    browser(out,records,stats)
    print(json.dumps(stats,ensure_ascii=False))

def browser(out,records,stats):
    esc=html.escape
    def block(title,items):
        return "" if not items else "<h4>"+title+"</h4><div>"+"<br>".join(esc(str(y)) for y in items)+"</div>"
    doc=['''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>879 题复核清单</title>
<style>body{background:#f4f6f8;color:#142839;max-width:1080px;margin:28px auto;padding:0 18px 30px;font:16px/1.7 "Microsoft YaHei",sans-serif}h1{margin:5px 0;font-size:28px}h4{margin:12px 0 0}header{position:sticky;top:0;background:#f4f6f8;padding:10px 0;z-index:2}input,select{padding:9px;border:1px solid #acbbc5;border-radius:6px;background:white;font-size:15px;margin:4px}details{margin:7px 0;background:white;border-left:4px solid #137467;padding:12px;overflow-wrap:anywhere}details.provisional{border-color:#4464be}details.pending{border-color:#b77325}summary{cursor:pointer}b{color:#14665b}small{color:#525f6c}article{padding:12px}em{font-style:normal;color:#854217}div{white-space:pre-wrap}strong{display:inline-block;min-width:260px}</style>
<small>K12-ScienceBench　 /　仅内部使用，含参考答案</small><h1>879 题补充复核</h1>
<p>点击题号查看参考、评分要点与复核疑点。临时答案由同一模型多次作答、复核生成，仍需教师确认。全部条目均在原 2,121 题主评分之外。</p>
<header><select id="cat"><option value="">全部 879 题</option>''']
    for key,name in LABEL.items():
        doc.append(f'<option value="{key}">{name} · {stats["counts"].get(key,0)}</option>')
    doc.append('</select><select id="sub"><option value="">全部学科</option><option>物理</option><option>化学</option><option>生物</option></select><input id="query" placeholder="输入题号或关键字"><b id="n"></b></header>')
    for x in sorted(records,key=lambda x:(x["status"],x["decision"],x["id"])):
        key=x["status"];v=x["review"]
        doc.append(f'<details class="{key}" data-s="{esc(x["subject"])}"><summary><strong>{esc(x["id"])}</strong>　{esc(x["subject"])}　{LABEL[key]}　<small>{WHY[x["decision"]]}</small></summary><article>')
        doc.append(block("原始标记",[x["reason"]+" · "+x["source_status"]]))
        doc.append(block("有效范围内的参考 · "+LABEL[key],x["reference"])+block("补评要点草案",x["points"]))
        if key=="pending":
            doc.append(block("库内记录 · 待核",x["source_answers"])+block("复核候选 · 禁止直接计分",v.get("reference")))
        doc.append(block("独立作答",x["solve"].get("answer"))+block("复核备注",[v.get("issue") or "无"]))
        if x["crop"]:
            doc.append(block("原卷核查备注",[x["crop"].get("issue") or "无"]))
        doc.append(block("原答案证据",x["answer_evidence"])+block("原卷题面",x["question_crops"])+"</article></details>")
    doc.append('''<script>const by=id=>document.getElementById(id),rows=Array.from(document.querySelectorAll('details'));function filter(){let count=0;for(const el of rows){el.hidden=!!((by('cat').value && by('cat').value!==el.className)||(by('sub').value && by('sub').value!==el.dataset.s)||!el.textContent.toLowerCase().includes(by('query').value.trim().toLowerCase()));if(!el.hidden)count++}by('n').textContent=' '+count+' 题'}document.addEventListener('input',filter);filter()</script></html>''')
    write(out/"review_879.html","\n".join(doc))
if __name__=="__main__":main()
