"""Offline scoring and release for the two DeepSeek runs and independent development trials."""
from pathlib import Path
from collections import Counter
import argparse, json, hashlib, re
import run_deepseek as ds
import run_thinking as effort

HERE=Path(__file__).resolve().parent
QROOT=HERE.parents[1]/"results"/"qwen3.5-k12-r02"
QSHA="46ebe070f7bd645ea06a4ed99de51e9910410547aa7c8746bccb0857858cdc0e"
GOLD="00047bbe627929f9403fcb3962008f17b899e37fcd8b228879dc4980d2bf052f"
DEVKEY="018c3d32b812c9cb59b5352a533a7067dfac89f53f50acccbf77b40e1270859c"
SIZES=["0.8b","2b","4b","9b","27b"]
LABELS={**{s:"Qwen3.5-"+s.upper() for s in SIZES},"direct":"DeepSeek Flash 直接作答","thinking":"DeepSeek Flash 低强度思考"}
NAMES=["direct","thinking"]
MODEL=ds.MODEL
check=ds.check

def project(row):
    return {k:row[k] for k in ("id","prediction","score","loss_reason")}

def usage(rows):
    return dict(input_tokens=sum(x["prompt_tokens"] for x in rows),
                cached_tokens=sum(x["cached"] for x in rows),
                output_tokens=sum(x["generated"] for x in rows),
                thinking_detected=sum(x["thought_present"] for x in rows))

def make_record(k,r,rid,split):
    check(r["model"]==MODEL and 1<=r["attempts"]<=3 and r["prompt_tokens"]>0 and 0<=r["cached"]<=r["prompt_tokens"],"usage or service")
    check("reasoning_content" not in r and not re.search(r"</?think>",r["response"]),"private channel")
    check(0<=r["generated"]<=ds.LIMITS[k["question_type"]],"token limit")
    p=pub.score_record(k,r)
    record=dict(**p,model_id=MODEL,run_id=rid,split=split,stage=k["stage"],subject=k["subject"],
        question_type=k["question_type"],eligibility=k["reason"] or "auto",modality=k["modality"],
        image_count=r["images"],raw_output=r["response"],finish_reason=r["finish"],
        thought_present=r["thought_present"],attempts=r["attempts"],generated_tokens=r["generated"],
        prompt_tokens=r["prompt_tokens"],cached_tokens=r["cached"],reasoning_tokens=r["reasoning_tokens"],
        system_fingerprint=r["system_fingerprint"],created=r["created"])
    if split=="test":record.update(image_type=k["image_type"],figure_review=k["figure_review"])
    return record

def comparison(preds,keys):
    valid={name:{i for i,x in rows.items() if x["score"] is not None} for name,rows in preds.items()}
    common=set.intersection(*valid.values())
    def scores(name,ids):
        return sc.summary([x for i,x in preds[name].items() if i in ids],keys)
    def pair(left,right):
        ids=valid[left]&valid[right]
        wins=sum(preds[left][i]["score"]>preds[right][i]["score"] for i in ids)
        losses=sum(preds[left][i]["score"]<preds[right][i]["score"] for i in ids)
        return dict(left=left,right=right,common_n=len(ids),left_only_correct=wins,right_only_correct=losses,
                    by_model={k:scores(k,ids) for k in (left,right)})
    return dict(models=list(preds),common_n=len(common),common_ids_sha256=hashlib.sha256("\n".join(sorted(common)).encode()).hexdigest(),
                by_model={k:dict(missing_auto=2121-len(valid[k]),common=scores(k,common)) for k in preds},
                pairwise=[pair(k,"27b") for k in NAMES if k in preds]+([pair("thinking","direct")] if "thinking" in preds else []))

def metrics(name,s):
    rates=[s["by_type"][t]["accuracy"] for t in sc.TYPES]
    return "| "+LABELS[name]+" | "+str(s["correct"])+" / "+str(s["valid"])+" | "+" | ".join(
            ex.pc(v) for v in rates+[s["macro_by_type"],s["accuracy"]])+" |"

def read_baseline(qroot,keys):
    check(sc.sha(qroot/"manifest.json")==QSHA,"Different Qwen results")
    m=sc.read(qroot/"manifest.json")
    baseline={}
    for name in SIZES:
        f="Predictions_qwen3.5-"+name+"_k12-r02.json"
        check(sc.sha(qroot/f)==m["files"][f],"changed baseline file")
        x=sc.read(qroot/f)
        c=x["config"]
        check(c["blind_sha256"]==ds.qwen.INPUT and c["prompt_sha256"]==ds.PROMPT_SHA and c["key_sha256"]==GOLD,"unpaired baseline")
        check(sc.sha(Path(sc.__file__))==c["rules_sha256"] and sc.sha(Path(pub.__file__))==c["scorer_sha256"],"scorer drift")
        check([p["id"] for p in x["predictions"]]==list(keys),"baseline IDs")
        baseline[name]={p["id"]:p for p in x["predictions"]}
    return baseline

def publish(a):
    global sc,ex,pub
    ds.imports(a)
    import score as sc,export_records as ex,publish_r02 as pub
    pub.sc=sc
    out=a.out
    dest=out/"release"
    files={}
    def write(name,value):
        text=value if isinstance(value,str) else ex.dump(value)+"\n"
        ex.safe_write(dest/name,text,unchanged=True)
        files[name]=sc.sha(dest/name)
    def write_lines(name,records):
        write(name,"".join(ex.dump(x)+"\n" for x in records))
    audit=sc.read(a.work/"audit.json")
    gf=a.work/"grading"/"gold.json"
    check(sc.sha(gf)==GOLD==audit["key_sha256"],"scoring key")
    keys={k["id"]:k for k in sc.read(gf)}
    inputs={x["id"]:x for x in ds.inputs(a.work/"blind")}
    check(list(inputs)==list(keys) and sum(k["reason"] is None for k in keys.values())==2121,"key mapping")
    preds=read_baseline(a.qwen,keys)
    specs=[]
    dev=[]
    if a.dev:
        dp=a.dev/"grading"/"dev.json"
        dq=a.dev/"blind"/"dev.json"
        check(sc.sha(dp)==DEVKEY and sc.sha(dq)==ds.DEV_SHA,"dev set")
        vs={x["id"]:x for x in sc.read(dq)}
        ref=sc.read(dp)
        check(len(ref)==len(vs)==32 and not (set(vs)&set(inputs)),"dev overlap")
        for key,mode in zip(NAMES,["disabled","low"]):
            folder=out/("validation-"+mode)
            rows=[]
            items=[]
            for k in ref:
                r=sc.read(folder/(k["id"]+".json"))
                check(r["id"]==k["id"] and r["images"]==len(vs[k["id"]]["images"]),"dev identity")
                rows.append(r)
                items.append(make_record(dict(**k,reason=None,modality="图文",answers=k["canonical_prediction"]),
                                         r,"vision-dev-ds-"+key,"dev"))
            path="validation/"+key+".jsonl"
            write_lines(path,items)
            dev.append(dict(name=key,mode=mode,file=path,summary=sc.counts(items),usage=usage(rows),
                            finish=dict(Counter(x["finish"] for x in rows)),probe=sc.read(folder/"probes.json")))
        write("validation/summary.json",dict(blind_sha256=ds.DEV_SHA,key_sha256=DEVKEY,runs=dev))
    for key in NAMES:
        folder=(out if key=="direct" else out/"thinking")/"raw"/MODEL
        c=sc.read(folder/"run.json")
        frozen=ds.record_config("disabled") if key=="direct" else effort.cfg()
        check(all(c[k]==v for k,v in frozen.items()),"run config or code mismatch")
        check([x["response"].strip().lower() for x in c["vision_probe"]]==["red","blue"],"vision")
        path=folder/"raw.jsonl"
        ready=folder/"complete.json"
        rows=ds.read_rows(path)
        raw={x["id"]:x for x in rows}
        check(len(rows)==len(raw) and raw.keys()<=keys.keys(),"duplicate or unknown ID")
        check(all(len(inputs[i]["images"])==x["images"] for i,x in raw.items()),"incorrect image count")
        check(all(bool(x["thought_present"])==c["protocol"]["thinking"] or not x["response"] for x in rows),"thinking mismatch")
        records=[make_record(keys[x["id"]],x,c["run_id"],"test") for x in rows]
        parts=[]
        for j in range(0,len(rows),250):
            filename=f"records/{key}/{j+1:04d}-{min(len(rows),j+250):04d}.jsonl"
            write_lines(filename,records[j:j+250])
            parts.append(filename)
        config=f"records/{key}/run.json"
        write(config,c)
        spec=dict(truncated=sum(r["finish"]=="length" for r in rows),auto_truncated=sum(r["finish"]=="length" and keys[r["id"]]["reason"] is None for r in rows),name=key,run_id=c["run_id"],records=len(records),parts=parts,config=config,usage=usage(rows),formal=None)
        specs.append(spec)
        missing=[i for i in keys if i not in raw]
        if not ready.exists():
            check(a.partial and key=="thinking" and missing,"run is not complete")
            check(all(keys[i]["reason"] and keys[i]["question_type"]=="short_answer" for i in missing),
                  "Test incomplete outside short answers")
            done=dict(count=len(raw),raw_sha256=sc.sha(path),status="partial",not_attempted=len(missing))
            write(f"records/{key}/not-attempted.json",missing)
        else:
            done=sc.read(ready)
            check(done["count"]==len(raw)==3000 and sc.sha(path)==done["raw_sha256"],"raw digest")
            done.update(status="complete",not_attempted=0)
        spec["not_attempted"]=len(missing)
        by_id={x["id"]:project(x) for x in records}
        for uid in missing:
            by_id[uid]=pub.score_record(keys[uid],None)
        ordered=[by_id[i] for i in keys]
        s=sc.evaluate(ordered,keys,raw)
        s.update(thinking_detected=spec["usage"]["thinking_detected"],generated_tokens=spec["usage"]["output_tokens"])
        config_full=dict(**c,**done,repository_commit=audit["commit"],key_sha256=GOLD,rules_sha256=sc.sha(Path(sc.__file__)),
                         scorer_sha256=sc.sha(Path(pub.__file__)),exporter_sha256=sc.sha(Path(__file__)),
                         system_fingerprints=dict(Counter(x["system_fingerprint"] for x in rows)),usage=spec["usage"],
                         scoring="K12 r02 parser and r01 rules. Compare option sets and normalized ordered fill strings.")
        doc=dict(model_id=MODEL,model_version="DeepSeek-V4.1-Flash-1214",run_id=c["run_id"],split="test",
                 config=config_full,summary=s,predictions=ordered)
        spec["formal"]=f"Predictions_{MODEL}_{c['run_id']}.json"
        write(spec["formal"],doc)
        preds[key]={x["id"]:x for x in ordered}
        print(key,len(raw),s["valid"],s["correct"],s["auto_scope"]["macro_by_type"],s["accuracy"])
    comp=comparison(preds,keys)
    write("comparison.json",comp)
    write("README.md",report(specs,dev,comp,preds,keys))
    write(".gitattributes","*.json text eol=lf\n*.jsonl text eol=lf\n*.md text eol=lf\n")
    write("manifest.json",dict(blind_sha256=ds.qwen.INPUT,expected_per_run=3000,qwen_manifest_sha256=QSHA,runs=specs,files=dict(files)))

def report(specs,dev,comp,preds,keys):
    def score(name):
        return sc.summary([p for i,p in preds[name].items() if keys[i]["reason"] is None],keys)
    ds_names=[s for s in NAMES if s in preds]
    direct=score("direct")
    thinking=score("thinking")
    paired=next(x for x in comp["pairwise"] if x["left"]=="thinking" and x["right"]=="direct")
    lines=["# K12Benchmark · DeepSeek Flash 图文评测","",
        f"在 {direct['expected']:,} 道可自动评分题中，直接作答答对 {direct['correct']:,} 道，低强度思考答对 {thinking['correct']:,} 道。开启思考后多答对 {thinking['correct']-direct['correct']} 道，有效作答减少 {direct['valid']-thinking['valid']} 道。",
        f"在两轮均有有效作答的 {paired['common_n']:,} 道题上，准确率分别为 {ex.pc(paired['by_model']['direct']['accuracy'])} 和 {ex.pc(paired['by_model']['thinking']['accuracy'])}。","",
        "正式题库包含高中物理、化学、生物各 1,000 题，共 1,571 道图文题和 1,429 道纯文字题。两轮分别保存作答和评分，按题号与 [Qwen3.5 第二轮](../qwen3.5-k12-r02/README.md) 对齐。","",
        "[复现与核验](../../scripts/evaluation_deepseek/README.md) · [逐题记录](records/) · [配对统计](comparison.json) · [文件校验值](manifest.json)","",
        "## 作答与覆盖率","",
        "2,121 道题可以自动评分，包括单选 1,799 道、多选 247 道、填空 75 道。其余 879 道中，282 道简答题待人工评阅，597 道缺少题型、选项或参考答案。","",
        "| 模式 | 已返回 | 逐题记录 | 答卷 | 有效 / 应评 | 覆盖率 | 答对 / 应评 |",
        "|---|---:|---|---|---:|---:|---:|"]
    for spec in specs:
        n=spec["name"]
        line=f"| {LABELS[n]} | {spec['records']:,} | [JSONL](records/{n}/) | "
        if spec["formal"]:
            s=score(n)
            lines.append(line+f"[JSON]({spec['formal']}) | {s['valid']:,} / 2,121 | {ex.pc(s['coverage'])} | {s['correct']:,} / 2,121（{ex.pc(s['correct']/2121)}） |")
        else:
            lines.append(line+"尚未完成 | — | — | — |")
    for v in specs:
        if v["not_attempted"]:
            lines+=["",f"**思考模式尚有 [{v['not_attempted']} 道简答题](records/thinking/not-attempted.json) 未提交。** 这轮因 API 预算限制暂停。未提交题目的状态为 not_attempted，预测和得分均为 null。两轮均尝试了全部 2,121 道可自动评分题。"]
    hdr=["| 模型与设置 | 答对 / 有效 | 单选 | 多选 | 填空 | 题型宏平均 | 总体准确率 |",
         "|---|---:|---:|---:|---:|---:|---:|"]
    lines+=["","## 自动评分成绩","",
        "准确率按有效作答计算。题型宏平均给单选、多选、填空各三分之一权重。多选要求选项集合完全一致。填空按顺序进行严格文本匹配，参考答案中的小题编号、数学写法及单位都会影响结果。","",*hdr]
    for name in ["27b",*ds_names]:
        lines.append(metrics(name,score(name)))
    lines+=["","## 输出上限与异常作答","",
        "Qwen3.5 使用本地量化权重、256 token 思考预算和 JSON 结构约束。DeepSeek 使用官方 API 的 JSON 对象模式，直接作答时关闭思考并设温度为 0，思考时选择 low 且不传温度。选择题和题型缺失题的总生成上限为 3,072 token，填空和简答为 4,096 token。思考和作答共用上限。题面、配图顺序、提示词和评分程序相同，模型服务与推理条件有差异。","",
        "| 模式 | 可评分题中的无效作答 | 其中达到上限 | 全部返回中达到上限 | 图文答对 / 有效 | 纯文字答对 / 有效 |",
        "|---|---:|---:|---:|---:|---:|"]
    for n in ds_names:
        s=score(n)
        stat=next(q for q in specs if q["name"]==n)
        def rate(kind):
            v=s["by_modality"][kind]
            return f"{v['correct']} / {v['valid']}（{ex.pc(v['accuracy'])}）"
        lines.append(f"| {LABELS[n]} | {s['anomalies']} | {stat['auto_truncated']} | {stat['truncated']} | {rate('图文')} | {rate('纯文字')} |")
    lines+=["",
        "已达到输出上限的记录保留最终输出和结束标志。沿用原评分程序，空输出归入漏答，非空但被截断的输出归入格式异常。两者均不进入有效作答的分母。表中的“答对 / 应评”保留固定分母，便于观察漏答的影响。","",
        "## 共同有效题对比","",
        f"下表只统计所有配置均有有效作答的 {comp['common_n']:,} 道题。共同有效题可能更容易，需要结合各模式的覆盖率解读。","",*hdr]
    for name in comp["models"]:
        lines.append(metrics(name,comp["by_model"][name]["common"]))
    lines+=["","### 两两比较","",
        "| 配置 A | 配置 B | 共同有效题 | A 准确率 | B 准确率 | 仅 A 答对 | 仅 B 答对 |",
        "|---|---|---:|---:|---:|---:|---:|"]
    for pair in comp["pairwise"]:
        x,y=pair["left"],pair["right"]
        v=pair["by_model"]
        lines.append(f"| {LABELS[x]} | {LABELS[y]} | {pair['common_n']:,} | {ex.pc(v[x]['accuracy'])} | {ex.pc(v[y]['accuracy'])} | {pair['left_only_correct']} | {pair['right_only_correct']} |")
    if dev:
        lines+=["","## 独立图文验证","",
            "与正式集分开保存的 [32 道图文验证题](../qwen3.5-vision-dev/README.md) 仅覆盖物理和化学选择题。先用红蓝色块检查读图，再用这批题检查两种配置。验证题不计入正式成绩。","",
            "| 模式 | 答对 | 有效 | 达到上限 | 逐题记录 |","|---|---:|---:|---:|---|"]
        for v in dev:
            s=v["summary"]
            lines.append(f"| {LABELS[v['name']]} | {s['correct']} | {s['valid']} | {v['finish'].get('length',0)} | [JSONL]({v['file']}) |")
    lines+=["","## 运行记录","",
        "每份 JSONL 最多 250 条，按完成顺序编号。答卷按原题库顺序排列，使用 id 关联不同模型的同一道题。记录包含模型最终输出、解析结果、得分和异常标志。参考答案、API 密钥、账户信息和思考正文均未随结果发布。","",
        "运行日期为 2026 年 12 月 17 日。API 返回的名称为 deepseek-flash，[官方模型说明](https://api-docs.deepseek.com/zh-cn/quick_start/pricing/) 当日对应 DeepSeek-V4.1-Flash-1214。各条记录保留服务端返回的模型指纹。后续版本可能变化。",""]
    return "\n".join(lines)

def main():
    p=argparse.ArgumentParser()
    ds.paths(p)
    p.add_argument("--work",required=True,type=Path)
    p.add_argument("--qwen",type=Path,default=QROOT)
    p.add_argument("--dev",type=Path)
    p.add_argument("--partial",action="store_true",help="Keep unattempted short answers as null in a paused thinking run.")
    publish(p.parse_args())

if __name__=="__main__":main()

