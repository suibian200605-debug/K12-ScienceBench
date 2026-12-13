"""Grade the text validation split only. All rates are stored as fractions."""
import argparse,collections,hashlib,json,re,statistics,unicodedata
from pathlib import Path
HERE=Path(__file__).resolve().parent
TYPES=("single_choice","multiple_choice","fill_blank")
FAIL=("not_attempted","request_failed","missing_prediction","parse_error","invalid_format")
SIZES=("0.8b","2b","4b","9b")
MODES=("r01","r02")
SCIENCE=("物理","化学","生物")
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def read(p):return json.loads(p.read_bytes())
def check(ok,why):
    if not ok:raise ValueError(why)
def write(p,obj):
    p.parent.mkdir(parents=True,exist_ok=True)
    b=(json.dumps(obj,ensure_ascii=False,separators=(",",":"))+"\n").encode()
    if p.exists() and p.read_bytes()==b:return
    tmp=p.with_suffix(".tmp")
    tmp.write_bytes(b)
    tmp.replace(p)
def norm(v):
    v=re.sub("[！-～]",lambda m:chr(ord(m.group())-65248),v.replace("　"," "))
    return re.sub("[｡-ﾟ]+",lambda m:unicodedata.normalize("NFKC",m.group()),v).strip()
def mark(k,r,mode):
    def result(reason=None,pred=None,score=None):
        return dict(id=k['id'],prediction=pred,score=score,loss_reason=reason)
    if r is None:return result("not_attempted")
    if "response" not in r:return result("request_failed")
    t=k["question_type"];s=r["response"].strip()
    if r.get("finish")=="length":return result("invalid_format")
    if not s:return result("missing_prediction")
    if r.get("finish")!="stop":return result("invalid_format")
    if mode=="r01":p=list(s) if t in TYPES[:2] else [s]
    else:
        try:obj=json.loads(s)
        except (TypeError,ValueError):return result("parse_error")
        if not isinstance(obj,dict) or set(obj)!={"prediction"}:return result("invalid_format")
        p=obj["prediction"]
    if p is None or p==[]:return result("missing_prediction")
    if not isinstance(p,list) or not all(isinstance(a,str) for a in p):return result("invalid_format")
    if all(not a.strip() for a in p):return result("missing_prediction")
    if any(not a.strip() for a in p):return result("invalid_format")
    if t=="fill_blank":
        accepted=k["accepted_per_blank"]
        if len(p)!=len(accepted):return result("invalid_format")
        correct=all(norm(a) in [norm(v) for v in alts] for a,alts in zip(p,accepted))
        return result(None if correct else "incorrect",p,int(correct))
    if len(set(p))!=len(p) or not set(p)<=set(k["choice_keys"]) or (t=="single_choice" and len(p)!=1):
        return result("invalid_format")
    actual=set(p);expected=set(k["canonical_prediction"])
    if actual==expected:return result(None,p,1)
    if t=="single_choice":return result("incorrect",p,0)
    reason="missing_options" if actual<expected else "extra_options" if actual>expected else "missing_and_extra_options"
    return result(reason,p,0)
def div(n,d):return n/d if d else None
def counts(rows):
    n=len(rows);valid=sum(p["score"] is not None for p in rows);c=sum(p["score"]==1 for p in rows)
    reasons=collections.Counter(p["loss_reason"] for p in rows)
    anom={k:reasons[k] for k in FAIL}
    check(sum(anom.values())==n-valid,"status mismatch")
    return dict(expected=n,attempted=n-reasons['not_attempted'],valid=valid,correct=c,incorrect=valid-c,
        anomalies=n-valid,coverage=div(valid,n),anomaly_rate=div(n-valid,n),accuracy=div(c,valid),anomaly_by_reason=anom)
def summary(rows,keys):
    def field(key,p):return keys[p['id']][key]
    def by(*names):
        buckets=collections.defaultdict(list)
        for p in rows:buckets[" / ".join(field(n,p) for n in names)].append(p)
        return {k:counts(v) for k,v in buckets.items()}
    types={t:counts([p for p in rows if field("question_type",p)==t])for t in TYPES}
    rates=[v["accuracy"]for v in types.values()]
    sci=[p for p in rows if field("subject",p) in SCIENCE]
    return dict(**counts(rows),by_type=types,macro_by_type=None if None in rates else statistics.mean(rates),
        by_stage=by("stage"),by_subject=by("subject"),by_stage_subject=by("stage","subject"),
        science=counts(sci),senior_science=counts([p for p in sci if field("stage",p)=="高中"]),
        single_choice_letters=dict(collections.Counter(p["prediction"][0] for p in rows if p["score"] is not None and field("question_type",p)==TYPES[0])),
        multi_loss=dict(collections.Counter(p["loss_reason"] or "correct" for p in rows if field("question_type",p)==TYPES[1])))
def checked_data(data):
    audit=read(data/"audit.json")
    f=data/"grading"/"dev.json";inputs=data/"blind"/"dev.json"
    check(sha(f)==audit["grading_sha256"] and sha(inputs)==audit["blind_sha256"],"split mismatch")
    keys={k["id"]:k for k in read(f)}
    check(len(keys)==1000 and list(keys)==[q["id"] for q in read(inputs)],"IDs")
    return audit,keys
def raw_inputs(folder,keys,audit):
    f=folder/"answers.jsonl";done=read(folder/"complete.json");c=read(folder/"config.json")
    check(sha(f)==done["raw_sha256"] and done["count"]==1000,"raw digest")
    check(c["split"]=="dev" and c["blind_sha256"]==audit["blind_sha256"],"wrong split")
    check(sha(HERE/"validate.py")==c["runner_sha256"] and sha(HERE/"engine.py")==c["transport_sha256"],"runner changed")
    data=[json.loads(l)for l in f.read_bytes().splitlines()]
    raw={r["id"]:r for r in data}
    check(len(data)==len(raw)==1000 and raw.keys()==keys.keys(),"unknown ID or missing rows")
    for r in data:
        check(1<=r["attempts"]<=3 and r.get("prompt_tokens",0)+r.get("generated",0)<2048,"request audit")
        check("reasoning_content" not in r and "<think>" not in r.get("response",""),"unseparated output")
    return raw,dict(**c,**done,scorer_sha256=sha(Path(__file__)),grading_sha256=audit["grading_sha256"],
        scoring="Single legal key, exact multiple choice set, trim and width-normalized per-blank exact match on accepted_per_blank. No extra tolerances.")
def compare(docs,keys):
    valid={name:{p["id"] for p in doc["predictions"] if p["score"] is not None}for name,doc in docs.items()}
    shared=set.intersection(*valid.values())
    group={name:summary([r for r in doc["predictions"] if r["id"] in shared],keys) for name,doc in docs.items()}
    pairs={}
    for size in SIZES:
        n1,n2=size+'-r01',size+'-r02'
        if not {n1,n2}<=docs.keys():continue
        common=valid[n1]&valid[n2]
        a,b=([r for r in docs[n]["predictions"] if r["id"] in common]for n in (n1,n2))
        check([x["id"]for x in a]==[y["id"] for y in b],"paired ID mismatch")
        up=sum(x["score"]<y["score"]for x,y in zip(a,b));down=sum(x["score"]>y["score"] for x,y in zip(a,b))
        pairs[size]=dict(n=len(common),r01=summary(a,keys),r02=summary(b,keys),wrong_to_right=up,right_to_wrong=down,
            unpaired_r01=len(valid[n1])-len(common),unpaired_r02=len(valid[n2])-len(common),delta=div(up-down,len(a)))
    return dict(split="dev",runs=list(docs),complete=len(docs)==8,common_n=len(shared),all_common=group,pairs=pairs,
        missing_by_run={name:1000-len(v)for name,v in valid.items()})
def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--data",type=Path,required=True);ap.add_argument("--out",type=Path,required=True)
    a=ap.parse_args()
    audit,keys=checked_data(a.data);docs={}
    dest=a.out/"release"
    write(dest/"data-audit.json",audit)
    for size in SIZES:
        for mode in MODES:
            folder=a.out/"raw"/size/mode
            if not (folder/"complete.json").is_file():continue
            raw,conf=raw_inputs(folder,keys,audit)
            check(conf["run_id"]=="text-dev-"+mode and conf["model_id"]=="qwen3.5:"+size,"wrong model")
            preds=[mark(k,raw[i],mode) for i,k in keys.items()]
            s=summary(preds,keys)
            s.update(responses=sum("response"in r for r in raw.values()),thinking_detected=sum(bool(r.get("thought_present"))for r in raw.values()),
                generated_tokens=sum(r.get("generated",0)for r in raw.values()),
                finish_reason=dict(collections.Counter(r.get("finish","request_failed") for r in raw.values())))
            doc=dict(model_id=conf["model_id"],model_version="sha256:"+conf["model_sha256"],run_id=conf["run_id"],
                split="dev",config=conf,summary=s,predictions=preds)
            name=size+'-'+mode
            docs[name]=doc
            write(dest/("Predictions_qwen3.5-"+size+"_"+conf["run_id"]+".json"),doc)
            parts=[]
            for p in preds:
                r=raw[p["id"]];key=keys[p["id"]]
                line=dict(**p,model_id=conf["model_id"],run_id=conf["run_id"],split="dev",subject=key["subject"],stage=key["stage"],
                    question_type=key["question_type"],raw_output=r.get("response"),finish_reason=r.get("finish","request_failed"),
                    attempts=r["attempts"],generated_tokens=r.get("generated"),prompt_tokens=r.get("prompt_tokens"),thinking_detected=r.get("thought_present"))
                text=json.dumps(line,ensure_ascii=False,separators=(",",":"))
                check(not re.search(r"(?i)(?:[a-z]:[\\/]+users[\\/]+|-----BEGIN [A-Z ]*PRIVATE KEY|(?:sk-|ghp_|github_pat_)[a-z0-9_]{20,})",text),"private data in answer")
                parts.append(text+"\n")
            for lo in (0,500):
                f=dest/"records"/name/f"{lo+1:04d}-{lo+500:04d}.jsonl"
                f.parent.mkdir(parents=True,exist_ok=True)
                f.write_bytes("".join(parts[lo:lo+500]).encode())
            print(name,s["valid"],s["correct"],s["macro_by_type"],s["thinking_detected"],s["finish_reason"])
    if docs:write(dest/"comparison.json",compare(docs,keys))
if __name__=="__main__":main()
