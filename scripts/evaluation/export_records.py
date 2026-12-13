"""Export shareable per-question predictions in immutable 250-ID batches.
Reads an append-only local run and never copies the original question, key, or evidence.
Finish via publish.py before releasing the per-model formal submission.
"""
import argparse, json, re
from pathlib import Path
from score import grade,require,read,sha
HERE=Path(__file__).resolve().parent
SIZES=["0.8b","2b","4b","9b","27b"]
BATCH=250
def dump(x):
    return json.dumps(x,ensure_ascii=False,separators=(",",":"))
def safe_write(f,text,unchanged=False):
    data=text.encode("utf-8")
    if re.search(r"(?i)(?:[a-z]:[\\/]+users[\\/]+|-----BEGIN [A-Z ]*PRIVATE KEY|(?:sk-|ghp_|github_pat_)[a-z0-9_]{20,})",text):
        raise ValueError("Unexpected private material in "+str(f))
    if f.exists() and unchanged:
        require(f.read_bytes()==data,"Existing batch changed "+str(f))
        return
    f.parent.mkdir(parents=True,exist_ok=True)
    tmp=f.with_suffix(".tmp")
    tmp.write_bytes(data)
    tmp.replace(f)
def pc(x):return "—" if x is None else f"{x:.2%}"
def make(a):
    src=a.out/"raw"
    dest=a.dest
    audit=read(a.work/"audit.json")
    require(sha(a.work/"grading"/"gold.json")==audit["key_sha256"],"scoring key has changed")
    keys={k["id"]:k for k in read(a.work/"grading"/"gold.json")}
    require(len(keys)==3000,"expected 3,000 IDs")
    lines=["# Qwen3.5 · 第 02 组 3,000 题逐题评测","",
    "仓库版本 ["+audit["commit"][:7]+"](https://github.com/suibian200605-debug/K12-ScienceBench/tree/"+audit["commit"]+")。每个模型使用相同的 3,000 个原题 ID。每完成 250 题可导出一个独立 JSONL 文件，按推理顺序编号。最终的 Predictions 文件按原始数据顺序排列。两者均可用 id 与 dataset/questions.jsonl 中的 meta_data.id 对齐。","",
    "## 已保存的作答","", "| 模型 | 已上传 ID | 题目总数 | 逐题原始输出及评分 | 正式答卷 |","|---|---:|---:|---|---|"]
    rows=[];status=[]
    meta_models=read(HERE/"models.json")
    for size in SIZES:
        folder=src/size
        if not (folder/"raw.jsonl").is_file() or not (folder/"run.json").is_file():continue
        config=read(folder/"run.json")
        require(config["blind_sha256"]==audit["blind_sha256"] and config["runner_sha256"]==sha(HERE/"run.py"),"Input or runner mismatch")
        require(config["model_id"]=="qwen3.5:"+size and [config["model_sha256"],config["mmproj_sha256"]]==meta_models[size],"model hash mismatch")
        with (folder/"raw.jsonl").open("rb") as stream:
            records=[json.loads(b) for b in stream if b.endswith(b"\n")]
        seen=set()
        for record in records:
            uid=record["id"]
            require(uid in keys and uid not in seen,"unrecognized or duplicate ID")
            seen.add(uid)
        n=len(records)//BATCH*BATCH
        if not n:continue
        res=[];batches=[]
        for beg in range(0,n,BATCH):
            batch=[]
            for r in records[beg:beg+BATCH]:
                uid=r["id"];key=keys[uid];p=grade(key,r);res.append(p)
                fields={"model_id":config["model_id"],"run_id":config["run_id"],"split":"test","id":uid,"subject":key["subject"],
                  "question_type":key["question_type"],"image_count":r["images"],"eligibility":key["reason"] or "auto",
                  "raw_output":r.get("response"),"finish_reason":r.get("finish","request_failed"),"prediction":p["prediction"],
                  "score":p["score"],"loss_reason":p["loss_reason"],"attempts":r["attempts"],"prompt_tokens":r.get("prompt_tokens"),
                  "generated_tokens":r.get("generated"),"elapsed_seconds":r["elapsed"]}
                batch.append(dump(fields)+"\n")
            name=f"records/{size}/{beg+1:04d}-{beg+BATCH:04d}.jsonl"
            safe_write(dest/name,"".join(batch),unchanged=True)
            batches.append(dict(file=name,count=BATCH,sha256=sha(dest/name)))
        safe_write(dest/"records"/size/"run.json",json.dumps(config,ensure_ascii=False,indent=2)+"\n",unchanged=True)
        name=f"Predictions_qwen3.5-{size}_k12-r01.json"
        official=a.out/"predictions"/name
        validated=None
        if n==3000 and official.is_file() and (a.out/"checks.json").is_file():
            valid_file=next((m for m in read(a.out/"checks.json")["models"] if m["model"]==size),None)
            if valid_file and valid_file["file_sha256"]==sha(official):
                doc=read(official)
                index={p["id"]:p for p in res}
                require([index[k] for k in keys]==doc["predictions"],"per-ID export differs from scored submission")
                require(doc["config"]["raw_sha256"]==sha(folder/"raw.jsonl"),"raw result mismatch")
                safe_write(dest/name,dump(doc)+"\n",unchanged=True)
                validated=name
                s=doc["summary"]["auto_scope"]
                rows.append("| "+" | ".join([size.upper(),*[pc(s["by_type"][t]["accuracy"]) for t in ("single_choice","multiple_choice","fill_blank")],pc(s["macro_by_type"]),pc(s["accuracy"]),str(s["valid"]),pc(s["coverage"])])+" |")
        link="[逐题文件](records/"+size+"/)"
        formal="[JSON]("+validated+")" if validated else "运行或校验中"
        lines.append(f"| {size.upper()} | {n:,} | 3,000 | {link} | {formal} |")
        status.append(dict(model=size,records=n,formal=validated,formal_sha256=sha(dest/validated) if validated else None,parts=batches))
    if rows:
        lines+=["","## 已完成模型的自动评分","",
            "| 模型 | 单选 | 多选 | 填空 | 题型宏平均 | 总体准确率 | 有效数 | 有效覆盖率 |","|---|---:|---:|---:|---:|---:|---:|---:|"]+rows
        comparison=read(a.out/"comparison.json")
        formal_ids=[m["model"] for m in status if m["formal"]]
        if [e["model"] for e in comparison["models"]]==formal_ids:
            safe_write(dest/"comparison.json",dump(comparison)+"\n")
            lines+=["","共同有效样本为 "+format(comparison["common_n"],",")+" 题，按所有已完成模型的有效 ID 取交集。[完整统计](comparison.json) 提供缺失数、异常分类、学科、题型和图文分组。","",
            "| 模型 | 共同有效宏平均 | 共同有效总体准确率 | 各自应评题缺失 |","|---|---:|---:|---:|"]
            for m in comparison["models"]:
                lines.append("| "+m["model"].upper()+" | "+pc(m["common"]["macro_by_type"])+" | "+pc(m["common"]["accuracy"])+" | "+str(m["missing_auto"])+" |")
    lines+=["","## 阅读逐题记录","",
        "- raw_output 保留模型原始输出，包括生成被截断的文字。prediction 为可提交的预测数组。score 的 1 和 0 分别表示正确和答错，null 表示没有有效评分。loss_reason 为失分或异常原因，eligibility 保留原题的可评分性。",
        "- 2,121 道可自动评分题包含 1,799 道单选、247 道多选和 75 道填空。另有 282 道简答待评和 597 道数据待核。即使请求失败或题库缺少字段，也保留这道题的记录。",
        "- 主成绩按三类题型的有效得分率等权平均。上表覆盖率按 2,121 题计算。填空采用规范化后整题严格匹配，参考答案中的题号、换行等可能使语义等价答案失分。没有有效作答时该项显示为“—”。",
        "- 原始输入、参考答案和审核证据均未复制到本结果目录。文件完整性见 [manifest.json](manifest.json)，复现步骤见 [评测程序](../../scripts/evaluation/README.md)。",
        "- 本轮直接使用部署的 Qwen3.5 权重。27B 使用单独服务器，只有取得实际返回后才列入本页。"]
    safe_write(dest/"README.md","\n".join(lines)+"\n")
    safe_write(dest/"manifest.json",json.dumps(dict(run_id="k12-r01",expected_per_model=len(keys),blind_sha256=audit["blind_sha256"],
        scorer_sha256=sha(HERE/"score.py"),models=status),ensure_ascii=False,indent=2)+"\n")
    safe_write(dest/"dataset-audit.json",json.dumps(audit,ensure_ascii=False,indent=2)+"\n")
    print([(m["model"],m["records"],bool(m["formal"])) for m in status])
if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("--work",type=Path,required=True)
    ap.add_argument("--out",type=Path,required=True)
    ap.add_argument("--dest",type=Path,required=True)
    make(ap.parse_args())
