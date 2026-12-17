"""Verify all public results without an API key or reference answers."""
from pathlib import Path
import argparse, json, re, sys
from collections import Counter
import publish_deepseek as pub
import run_deepseek as ds
import run_thinking as effort

check=ds.check

def audit(a):
    ds.imports(a)
    import score as sc
    import publish_r02 as grading
    pub.sc=sc
    pub.pub=grading
    root=a.release.resolve()
    manifest=sc.read(root/"manifest.json")
    check(manifest["blind_sha256"]==ds.qwen.INPUT and manifest["qwen_manifest_sha256"]==pub.QSHA,"identity")
    files=manifest["files"]
    for k,h in files.items():
        f=(root/k).resolve()
        check(f.is_relative_to(root) and sc.sha(f)==h,"digest "+k)
        text=f.read_text(encoding="utf8")
        check(not re.search(r'(?i)(?:[a-z]:[\\/]+users[\\/]+|-----BEGIN [A-Z ]*PRIVATE KEY|(?:sk-|ghp_|github_pat_)[a-z0-9_]{20,})',text),"private data")
        if f.suffix in (".json",".jsonl"):
            check(not re.search(r'"(?:answers|answer_key|question|choices|canonical_prediction|reasoning_content|source_page|attachment_url|source_files|img_url|question_text_candidate)"\s*:',text),"non-public field")
    check({p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()}==set(files)|{"manifest.json"},"extra file")
    check([s["name"] for s in manifest["runs"]]==pub.NAMES,"run list")
    other={}
    keys={}
    total=0
    for spec in manifest["runs"]:
        mode=spec["name"]
        conf=sc.read(root/spec["config"])
        expected=ds.record_config("disabled") if mode=="direct" else effort.cfg()
        check(all(conf[k]==v for k,v in expected.items()),"changed config")
        check([x["response"].strip().lower() for x in conf["vision_probe"]]==["red","blue"],"vision probe")
        recs=[]
        for j,f in enumerate(spec["parts"]):
            rows=ds.read_rows(root/f)
            check(0<len(rows)<=250 and (len(rows)==250 or j==len(spec["parts"])-1),"shard length")
            check(f==f"records/{mode}/{j*250+1:04d}-{j*250+len(rows):04d}.jsonl","shard naming")
            recs.extend(rows)
        n=len(recs)
        check(n==spec["records"]==len(set(x["id"] for x in recs)),"duplicates")
        total+=n
        raw={}
        pred={}
        metadata={}
        for x in recs:
            i=x["id"]
            check(x["model_id"]==ds.MODEL and x["run_id"]==conf["run_id"] and x["split"]=="test","ID")
            check(x["score"] in (0,1,None) and (x["score"]==1)==(x["loss_reason"] is None),"score")
            check(x["image_count"]>=0 and (x["image_count"]>0)==(x["modality"]=="图文"),"images")
            check(x["prompt_tokens"]>0 and 1<=x["attempts"]<=3 and x["generated_tokens"]<=ds.LIMITS[x["question_type"]],"transport")
            check(x["thought_present"]==(mode=="thinking") or not x["raw_output"],"mode")
            if x["score"] is not None:
                check(x["eligibility"]=="auto" and x["finish_reason"]=="stop","score ineligible")
                a0=[t.strip() for t in json.loads(x["raw_output"])["prediction"]]
                if x["question_type"]=="fill_blank":
                    a0=[t.strip() for t in re.split("[;；]","；".join(a0))]
                check(a0==x["prediction"],"wrong answer projection")
            metadata[i]={k:x[k] for k in ["subject","stage","question_type","image_type","figure_review","modality"]}
            metadata[i]["reason"]=None if x["eligibility"]=="auto" else x["eligibility"]
            if keys:check(keys[i]==metadata[i],"different metadata")
            raw[i]=dict(response=x["raw_output"],finish=x["finish_reason"],images=x["image_count"],attempts=x["attempts"])
            pred[i]=pub.project(x)
        if not spec["formal"]:
            check(n<3000 and mode=="thinking","missing submission")
            continue
        doc=sc.read(root/spec["formal"])
        cfg=doc["config"]
        check(doc["model_id"]==ds.MODEL and doc["run_id"]==conf["run_id"] and doc["split"]=="test","doc")
        check(all(cfg[k]==v for k,v in conf.items()) and cfg["count"]==n and n+spec["not_attempted"]==3000,"config")
        if n<3000:
            check(mode=="thinking" and cfg["status"]=="partial","partial")
            missing=sc.read(root/"records"/mode/"not-attempted.json")
            check(len(missing)==cfg["not_attempted"]==3000-n and missing==[i for i in keys if i not in pred],"missing IDs")
            for i in missing:
                check(keys[i]["question_type"]=="short_answer" and keys[i]["reason"],"unexpected gap")
                pred[i]=dict(id=i,prediction=None,score=None,loss_reason="not_attempted")
        check(cfg["key_sha256"]==pub.GOLD and cfg["scorer_sha256"]==sc.sha(Path(grading.__file__)) and
              cfg["rules_sha256"]==sc.sha(Path(sc.__file__)) and cfg["exporter_sha256"]==sc.sha(Path(pub.__file__)),"code")
        ordered=doc["predictions"]
        check(len(ordered)==3000 and pred=={p["id"]:p for p in ordered},"projection")
        if not keys:keys={p["id"]:metadata[p["id"]] for p in ordered}
        check([x["id"] for x in ordered]==list(keys),"order")
        check(sum(x["reason"] is None for x in keys.values())==2121,"scoring set")
        s=sc.evaluate(ordered,keys,raw)
        s.update(thinking_detected=sum(x["thought_present"] for x in recs),generated_tokens=sum(x["generated_tokens"] for x in recs))
        check(s==doc["summary"] and (n<3000 or s["raw_images"]==1745)
              and s["attempted"]==n and s["auto_scope"]["attempted"]==2121,"summary")
        check(spec["usage"]==cfg["usage"]==dict(input_tokens=sum(x["prompt_tokens"] for x in recs),
              cached_tokens=sum(x["cached_tokens"] for x in recs),output_tokens=s["generated_tokens"],thinking_detected=s["thinking_detected"]),"usage")
        check(spec["truncated"]==sum(x["finish_reason"]=="length" for x in recs)
              and spec["auto_truncated"]==sum(x["finish_reason"]=="length" and x["eligibility"]=="auto" for x in recs),"truncation counts")
        other[mode]={r["id"]:r for r in ordered}
    dev_count=0
    if "validation/summary.json" in files:
        dev=sc.read(root/"validation/summary.json")
        check(dev["blind_sha256"]==ds.DEV_SHA and dev["key_sha256"]==pub.DEVKEY,"validation")
        for run in dev["runs"]:
            rows=ds.read_rows(root/run["file"])
            check(len(rows)==len({x["id"] for x in rows})==32 and all(x["split"]=="dev" and x["id"] not in keys for x in rows),"validation IDs")
            check(sc.counts(rows)==run["summary"] and Counter(x["finish_reason"] for x in rows)==run["finish"],"validation summary")
            dev_count+=len(rows)
    cohorts=pub.read_baseline(a.qwen,keys)
    cohorts.update(other)
    comp=pub.comparison(cohorts,keys)
    check(sc.read(root/"comparison.json")==comp,"pairing")
    print("Verified",total,"formal rows,",dev_count,"dev rows,",len(cohorts),"configurations,",comp["common_n"],"jointly valid IDs.")

if __name__=="__main__":
    ap=argparse.ArgumentParser()
    for name in ("evaluation","evaluation_r02","validation"):
        ap.add_argument("--"+name,type=Path,default=pub.HERE.parent/name)
    ap.add_argument("--release",type=Path,default=pub.QROOT.parent/"deepseek-k12-r02")
    ap.add_argument("--qwen",type=Path,default=pub.QROOT)
    audit(ap.parse_args())

