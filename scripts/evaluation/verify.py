"""Independent cross-checks for the report. Does not call inference or grading."""
import argparse, hashlib, json, re, unicodedata
from collections import Counter,defaultdict
from pathlib import Path
def read(p):
    return json.loads(p.read_bytes())
def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def require(x,why):
    if not x:raise ValueError(why)
def fold(s):
    s=re.sub(r"[｡-ﾟ]+",lambda m:unicodedata.normalize("NFKC",m.group()),s)
    return "".join(chr(ord(c)-0xfee0) if "！"<=c<="～" else " " if c=="　" else c for c in s).strip()
def same(a,b):
    return a==b if a is None or b is None else abs(a-b)<1e-12
def frac(a,b):return a/b if b else None
def part(s,ps):
    n=len(ps);c=sum(p["score"]==1 for p in ps);v=sum(p["score"]!=None for p in ps)
    reasons=Counter(p["loss_reason"] for p in ps)
    fields={"expected":n,"attempted":n-reasons["not_attempted"],"valid":v,"correct":c,"incorrect":v-c,"accuracy":frac(c,v),"coverage":frac(v,n)}
    for k,val in fields.items():require(same(s[k],val),k)
    for k in ("anomaly","unscored"):
        num=0
        for label,num1 in s[k+"_by_reason"].items():
            require(num1==reasons[label],label)
            num+=num1
        require(s["anomalies" if k=="anomaly" else k]==num,k)
    require(s["anomalies"]+s["unscored"]+v==n,"statuses")
    require(same(s["anomaly_rate"],frac(s["anomalies"],n)),"anomaly rate")
def check_summary(s,ps,keys):
    part(s,ps)
    for k,cols in {"type":["question_type"],"stage":["stage"],"subject":["subject"],"stage_subject":["stage","subject"],
        "modality":["modality"],"image_type":["image_type"],"figure_review":["figure_review"],
        "subject_type":["subject","question_type"],"modality_type":["modality","question_type"]}.items():
        g=defaultdict(list)
        for p in ps:g[" / ".join(keys[p["id"]][c] for c in cols)].append(p)
        for label,items in g.items():part(s["by_"+k][label],items)
    ratios=[s["by_type"][t]["accuracy"] for t in ("single_choice","multiple_choice","fill_blank")]
    require(same(s["macro_by_type"],None if None in ratios else sum(ratios)/3),"macro")
def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--work",type=Path,required=True)
    ap.add_argument("--out",type=Path,required=True)
    a=ap.parse_args()
    info=read(a.out/"dataset-audit.json")
    compare=read(a.out/"comparison.json")
    q=a.work/"blind"/"questions.json";g=a.work/"grading"/"gold.json"
    require(digest(q)==info["blind_sha256"] and digest(g)==info["key_sha256"],"changed sources")
    keys={r["id"]:r for r in read(g)}
    inputs=read(q)
    require(len(inputs)==len(keys)==3000 and [x["id"] for x in inputs]==list(keys),"input IDs")
    figures={name for x in inputs for name in x["images"]}
    require(len(figures)==info["unique_images"],"figures")
    for name in figures:require(digest(a.work/"blind"/"figures"/name)==name.split(".")[0],"img hash")
    auto={k for k,v in keys.items() if v["reason"] is None}
    require(len(auto)==2121 and sum(x["template_valid"] for x in keys.values())==2403,"eligibility")
    docs=[];results=[]
    for entry in compare["models"]:
        model=entry["model"]
        f=a.out/"predictions"/entry["file"]
        doc=read(f)
        ps=doc["predictions"]
        require(len(ps)==len(keys) and [p["id"] for p in ps]==list(keys),"prediction IDs")
        rawfile=a.out/"raw"/model/"raw.jsonl"
        rawdata=[json.loads(s) for s in rawfile.read_bytes().splitlines()]
        raw={r["id"]:r for r in rawdata}
        require(len(rawdata)==3000 and raw.keys()==keys.keys() and digest(rawfile)==doc["config"]["raw_sha256"],"raw ID/hash")
        require(doc["model_id"]=="qwen3.5:"+model and doc["split"]=="test" and doc["run_id"]=="k12-r01","model")
        require(doc["config"]["scorer_sha256"]==digest(Path(__file__).with_name("score.py")),"scorer hash")
        require(doc["config"]["runner_sha256"]==digest(Path(__file__).with_name("run.py")),"runner hash")
        require(doc["summary"]==entry["summary"],"summary mismatch")
        for p,x in zip(ps,inputs):
            uid=p["id"];k=keys[uid];r=raw[uid];pred=p["prediction"];score=p["score"]
            require(set(p)=={"id","prediction","score","loss_reason"} and score in (0,1,None),uid)
            require(r["images"]==len(x["images"]),uid)
            t=k["question_type"]
            if pred is None:
                require(score is None and p["loss_reason"] in ("missing_prediction","request_failed","parse_error","invalid_format"),uid)
                if "response" not in r:require(p["loss_reason"]=="request_failed",uid)
                elif not r["response"].strip():require(p["loss_reason"]=="missing_prediction",uid)
                elif r["finish"]=="length":require(p["loss_reason"]=="invalid_format",uid)
                else:
                    s=r["response"].strip()
                    if t=="fill_blank":require(any(not v.strip() for v in re.split("[；;]",s)),uid)
                    elif t.endswith("_choice"):
                        require(not re.fullmatch("[A-Z]+",s) or len(s)!=len(set(s)) or
                            (bool(k["choice_keys"]) and not set(s)<=set(k["choice_keys"])) or (t=="single_choice" and len(s)!=1),uid)
                    else:raise ValueError(uid)
                continue
            require(isinstance(pred,list) and all(isinstance(z,str) and z.strip() for z in pred),uid)
            txt=r["response"].strip()
            require(r["finish"]=="stop",uid)
            if t.endswith("_choice"):require("".join(pred)==txt and len(pred)==len(set(pred)),uid)
            elif t=="fill_blank":require(pred==[v.strip() for v in txt.replace(";","；").split("；")],uid)
            else:require(pred==[txt],uid)
            if k["reason"]:
                require(score is None and p["loss_reason"]==k["reason"],uid)
                continue
            if t.endswith("_choice"):
                require(set(pred)<=set(k["choice_keys"]) and (t!="single_choice" or len(pred)==1),uid)
                correct=sorted(pred)==sorted(k["answers"])
            else:correct=fold(";".join(pred)) in list(map(fold,k["answers"]))
            require(score==int(correct) and (p["loss_reason"] is None)==correct,uid)
        check_summary(doc["summary"],ps,keys)
        check_summary(doc["summary"]["auto_scope"],[p for p in ps if p["id"] in auto],keys)
        results.append(dict(model=model,unique_ids=len(raw),attempted=doc["summary"]["attempted"],
            images=sum(x["images"] for x in rawdata),returned=sum("response" in x for x in rawdata),
            elapsed_inference_seconds=round(sum(x["elapsed"] for x in rawdata),3),generated_tokens=sum(x.get("generated",0) for x in rawdata),
            max_prompt_tokens=max(x.get("prompt_tokens",0) for x in rawdata),raw_sha256=digest(rawfile),file_sha256=digest(f)))
        docs.append(ps)
    common={p["id"] for p in docs[0] if p["score"]!=None}
    for ps in docs[1:]:common.intersection_update(p["id"] for p in ps if p["score"]!=None)
    require(len(common)==compare["common_n"],"common sample size")
    for entry,ps in zip(compare["models"],docs):
        check_summary(entry["common"],[p for p in ps if p["id"] in common],keys)
        require(entry["missing_auto"]==sum(p["id"] in auto and p["score"] is None for p in ps),"missing")
    result=dict(verified=True,complete=compare["all_complete"],ids=len(keys),common_n=len(common),images_verified=len(figures),models=results)
    (a.out/"checks.json").write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf8")
    print("Cross-checked",len(docs),"models,",len(common),"joint IDs. Complete:",compare["all_complete"])
if __name__=="__main__":main()
