"""Grade a complete K12-ScienceBench run, retaining one row per repository ID.
The top-level counts cover 3000 rows. The auto_scope comparison covers only the
repository's template-valid single, multiple, and fill items.
"""
from collections import Counter,defaultdict
import argparse,hashlib,json,re,unicodedata
from pathlib import Path
from statistics import mean
HERE=Path(__file__).resolve().parent
TYPES=("single_choice","multiple_choice","fill_blank")
FAIL=("missing_prediction","not_attempted","request_failed","parse_error","invalid_format")
HOLD=("unknown_type","missing_choices","no_key","invalid_source","manual_review")
SCORING="K12-3000 r01. Single legal key, exact multi set, full fill candidate after width folding and trim. No mathematical equivalence or tolerance. Incomplete generations are format errors. Short answers require manual review."
def require(ok,msg):
    if not ok:raise ValueError(msg)
def read(p):
    return json.loads(p.read_bytes())
def sha(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def save(p,obj):
    p.parent.mkdir(parents=True,exist_ok=True)
    tmp=p.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+"\n",encoding="utf8")
    tmp.replace(p)
def norm(s):
    s=re.sub(r"[\uff01-\uff5e]",lambda m:chr(ord(m[0])-65248),s.replace("\u3000"," "))
    return re.sub(r"[\uff61-\uff9f]+",lambda m:unicodedata.normalize("NFKC",m[0]),s).strip()
def grade(key,raw):
    row=dict(id=key["id"],prediction=None,score=None,loss_reason=None)
    def end(reason=None,ans=None,score=None):
        return dict(row,prediction=ans,score=score,loss_reason=reason)
    if raw is None:return end("not_attempted")
    if "response" not in raw:return end("request_failed")
    text=raw["response"]
    if not isinstance(text,str):return end("parse_error")
    text=text.strip()
    if not text:return end("missing_prediction")
    t=key["question_type"]
    if raw.get("finish")!="stop":return end("invalid_format")
    if t in TYPES[:2]:
        if not re.fullmatch("[A-Z]+",text):return end("invalid_format")
        a=list(text)
        if len(a)!=len(set(a)) or (t==TYPES[0] and len(a)!=1):return end("invalid_format")
        if key["choice_keys"] and not set(a)<=set(key["choice_keys"]):return end("invalid_format")
    elif t=="fill_blank":
        a=[s.strip() for s in re.split("[；;]",text)]
        if not all(a):return end("invalid_format")
    else:a=[text]
    if key["reason"]:return end(key["reason"],a)
    if t==TYPES[2]:
        good=any(norm("；".join(a))==norm(y) for y in key["answers"])
        return end(None if good else "incorrect",a,int(good))
    gold=set(key["answers"])
    missing=gold-set(a);extra=set(a)-gold
    if not missing and not extra:return end(None,a,1)
    if t==TYPES[0]:return end("incorrect",a,0)
    return end("missing_and_extra_options" if missing and extra else "missing_options" if missing else "extra_options",a,0)

def div(a,b):
    return a/b if b else None
def counts(items):
    n=len(items)
    loss=Counter(p["loss_reason"] for p in items)
    valid=sum(p["score"] is not None for p in items)
    correct=sum(p["score"]==1 for p in items)
    errors={k:loss[k] for k in FAIL}
    anomalies=sum(errors.values())
    held={k:loss[k] for k in HOLD}
    require(n==valid+anomalies+sum(held.values()),"Missing classification")
    return dict(expected=n,attempted=n-loss["not_attempted"],valid=valid,correct=correct,incorrect=valid-correct,
        anomalies=anomalies,coverage=div(valid,n),anomaly_rate=div(anomalies,n),accuracy=div(correct,valid),
        anomaly_by_reason=errors,unscored=sum(held.values()),unscored_by_reason=held)
def subset(rows,keys):
    parts=defaultdict(list)
    for p in rows:parts[keys[p["id"]]["question_type"]].append(p)
    types={t:counts(parts[t]) for t in TYPES}
    rates=[x["accuracy"] for x in types.values()]
    return dict(**counts(rows),by_type=types,macro_by_type=mean(rates) if None not in rates else None)
def summary(rows,keys):
    def group(fields):
        g=defaultdict(list)
        for p in rows:
            k=keys[p["id"]];g[" / ".join(k[f] for f in fields)].append(p)
        return {k:counts(xs) for k,xs in g.items()}
    s=subset(rows,keys)
    s.update(by_stage=group(["stage"]),by_subject=group(["subject"]),by_stage_subject=group(["stage","subject"]),
        by_modality=group(["modality"]),by_image_type=group(["image_type"]),by_figure_review=group(["figure_review"]),
        by_subject_type=group(["subject","question_type"]),by_modality_type=group(["modality","question_type"]))
    by_type=group(["question_type"])
    s["by_type"].update(by_type)
    return s
def evaluate(rows,keys,raw):
    auto=[p for p in rows if keys[p["id"]]["reason"] is None]
    scope=summary(auto,keys)
    s=summary(rows,keys)
    require(s["correct"]==scope["correct"] and s["valid"]==scope["valid"],"excluded record was graded")
    s.update(auto_scope=scope,scoring_eligibility=dict(Counter(k["reason"] or "auto" for k in keys.values())),
        requests_returned=sum("response" in r for r in raw.values()),
        finish_reasons=dict(Counter(r.get("finish","request_failed") for r in raw.values())),
        raw_images=sum(r["images"] for r in raw.values()),retries=sum(r["attempts"]-1 for r in raw.values()),
        multi_loss=dict(Counter(p["loss_reason"] or "correct" for p in auto if keys[p["id"]]["question_type"]=="multiple_choice")),
        choice_only=counts([p for p in auto if keys[p["id"]]["question_type"] in TYPES[:2]]))
    return s
def get_raw(folder,keys,questions,model,info):
    meta=read(folder/"run.json")
    ready=read(folder/"complete.json")
    file=folder/"raw.jsonl"
    require(ready["count"]==len(keys) and ready["raw_sha256"]==sha(file),"bad raw digest")
    require(meta["model_id"]=="qwen3.5:"+model and meta["blind_sha256"]==info["blind_sha256"],"Wrong model or input")
    require(meta["runner_sha256"]==sha(HERE/"run.py"),"inference script changed")
    require([meta["model_sha256"],meta["mmproj_sha256"]]==read(HERE/"models.json")[model],"weight digest mismatch")
    require([x["response"].strip().lower() for x in meta["vision_probe"]]==["red","blue"],"vision probe")
    records=[json.loads(line) for line in file.read_bytes().splitlines()]
    raw={r["id"]:r for r in records}
    require(len(raw)==len(records) and raw.keys()==keys.keys(),"incomplete run or duplicate IDs")
    for q in questions:
        r=raw[q["id"]]
        require(r["images"]==len(q["images"]) and 1<=r["attempts"]<=3,"image count or attempts mismatch")
        if "response" in r:
            require(r["prompt_tokens"]>0 and r["prompt_tokens"]+r["generated"]<meta["protocol"]["ctx"],"overflow")
    return raw,meta,ready
def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--work",required=True,type=Path)
    ap.add_argument("--out",required=True,type=Path)
    ap.add_argument("--sizes",nargs="+",default=["0.8b","2b","4b","9b"])
    a=ap.parse_args()
    info=read(a.work/"audit.json")
    qfile=a.work/"blind"/"questions.json"
    kfile=a.work/"grading"/"gold.json"
    require(sha(qfile)==info["blind_sha256"] and sha(kfile)==info["key_sha256"],"Original inputs changed")
    questions=read(qfile)
    keys={k["id"]:k for k in read(kfile)}
    require(len(keys)==len(questions)==3000 and list(keys)==[q["id"] for q in questions],"IDs")
    docs=[];valid_sets=[]
    save(a.out/"dataset-audit.json",info)
    for model in a.sizes:
        folder=a.out/"raw"/model
        if not (folder/"complete.json").is_file():continue
        raw,meta,ready=get_raw(folder,keys,questions,model,info)
        preds=[grade(k,raw[uid]) for uid,k in keys.items()]
        s=evaluate(preds,keys,raw)
        doc=dict(model_id=meta["model_id"],model_version="sha256:"+meta["model_sha256"],run_id=meta["run_id"],split="test",
            config={**meta,**ready,"scoring":SCORING,"scorer_sha256":sha(Path(__file__)),"key_sha256":info["key_sha256"],"repository_commit":info["commit"]},
            summary=s,predictions=preds)
        f="Predictions_qwen3.5-"+model+"_k12-r01.json"
        save(a.out/"predictions"/f,doc)
        docs.append((model,doc,f))
        valid_sets.append({p["id"] for p in preds if p["score"] is not None})
        print(model,s["attempted"],s["valid"],s["correct"],s["macro_by_type"],s["accuracy"],flush=True)
    if not docs:return
    common=set.intersection(*valid_sets)
    comp=dict(split="test",all_complete=len(docs)==len(a.sizes),models_expected=a.sizes,common_n=len(common),
        common_by_type=dict(Counter(keys[uid]["question_type"] for uid in common)),models=[])
    for model,doc,f in docs:
        s=doc["summary"];subset_rows=[p for p in doc["predictions"] if p["id"] in common]
        comp["models"].append(dict(model=model,file=f,summary=s,missing_full=len(keys)-s["valid"],
            missing_auto=s["auto_scope"]["expected"]-s["valid"],valid_excluded_from_common=s["valid"]-len(common),
            common=summary(subset_rows,keys)))
    save(a.out/"comparison.json",comp)
    save(a.out/"review-index.json",[dict(id=x["id"],subject=x["subject"],question_type=x["question_type"],
        reason=x["reason"],image_type=x["image_type"],figure_review=x["figure_review"]) for x in keys.values() if x["reason"]])
if __name__=="__main__":main()
