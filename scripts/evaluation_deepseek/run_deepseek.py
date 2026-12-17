"""Blind DeepSeek K12 runner. No scoring data, answer files or other model outputs are read."""
import argparse
from collections import Counter
import concurrent.futures as cf
from pathlib import Path
import hashlib, http.client, json, os, sys, time
import connection as api

HERE=Path(__file__).resolve().parent
RID="k12-r02-ds01"
MODEL=api.MODEL
DEV_SHA="450f2a5cf35f040c7737f2f2261af0437095a674bb0549e70ecf21636976351b"
PROMPT_SHA="4b90b054390dc76e5ab2368532c0a4966ad114919114bdac27c0c3fdd9cf6915"
LIMITS={"single_choice":3072,"multiple_choice":3072,"fill_blank":4096,"short_answer":4096,"untyped":3072}

def paths(p):
    for key in ("evaluation","validation","evaluation_r02"):
        p.add_argument("--"+key,type=Path,default=HERE.parent/key)
    p.add_argument("--out",required=True,type=Path)

def imports(a):
    global qwen,base,val
    sys.path[:0]=[str(getattr(a,d).resolve()) for d in ("evaluation","validation","evaluation_r02")]
    import run as base,run_r02 as qwen,validate as val
    qwen.old=base
    qwen.val=val

def check(ok,msg):
    if not ok: raise ValueError(msg)

def inputs(blind):
    rows,info=base.verify(blind)
    check(info["blind_sha256"]==qwen.INPUT,"Wrong question set")
    obj={q["id"]:[*qwen.params(q),q["images"]] for q in rows}
    serial=json.dumps(obj,ensure_ascii=False,sort_keys=True).encode()
    check(hashlib.sha256(serial).hexdigest()==PROMPT_SHA,"Prompt drift")
    return rows

def send(key,msg,limit,mode):
    body=dict(model=MODEL,messages=[dict(role="user",content=msg)],stream=False,max_tokens=limit,
              thinking=dict(type="enabled" if mode=="low" else "disabled"))
    if mode=="low": body["reasoning_effort"]="low"
    else: body["temperature"]=0
    if mode!="probe": body["response_format"]={"type":"json_object"}
    data=api.request(key,"/chat/completions",body)
    c=data["choices"][0]
    m=c["message"]
    u=data["usage"]
    t=m.get("content") or ""
    check(isinstance(t,str) and all(x not in t for x in ["<think>","</think>",key]),"Unexpected response channel")
    return dict(response=t,finish=c["finish_reason"],model=data["model"],
                generated=int(u["completion_tokens"]),prompt_tokens=int(u["prompt_tokens"]),
                cached=int(u.get("prompt_cache_hit_tokens",0)),thought_present=bool(m.get("reasoning_content")),
                reasoning_tokens=(u.get("completion_tokens_details") or {}).get("reasoning_tokens"),
                created=data.get("created"),system_fingerprint=data.get("system_fingerprint"))

def probes(key):
    orig=base.call
    def call(_,parts,*args):
        r=send(key,parts,16,"probe")
        return {k:r[k] for k in ("response","finish","model","generated","prompt_tokens")}
    base.call=call
    try: return base.probe(0)
    finally: base.call=orig

def one(key,q,root,mode):
    txt=qwen.params(q)[0]
    msg=qwen.parts(q,root,txt)
    check(isinstance(msg,str) if not q["images"] else len(msg)==1+2*len(q["images"]),"image count")
    start=time.monotonic()
    rec=dict(id=q["id"],time=val.now(),images=len(q["images"]))
    for attempt in (1,2,3):
        rec["attempts"]=attempt
        try:
            rec.update(send(key,msg,LIMITS[q["question_type"]],mode))
            rec["elapsed"]=round(time.monotonic()-start,3)
            return rec
        except (OSError,api.ServiceError,ValueError,KeyError,IndexError,http.client.HTTPException) as e:
            status=getattr(e,"status",None)
            rec.setdefault("errors",[]).append(str(status or type(e).__name__))
            if status in (400,401,402,403,404,413,422) or attempt==3: raise
            time.sleep(2**attempt)

def dev(key,a,rows):
    d=a.dev/"dev.json"
    check(val.digest(d)==DEV_SHA,"Wrong validation set")
    tests=val.get(d)
    check(len(tests)==32 and not ({q['id'] for q in tests}&{q['id'] for q in rows}),"validation overlap")
    for q in tests:
        for name in q["images"]:
            check(Path(name).name==name and val.digest(a.dev/"figures"/name)==name.split(".")[0],"validation image")
    probe=probes(key)
    dr=a.out/("validation-"+a.mode)
    dr.mkdir(exist_ok=True,parents=True)
    val.atomic(dr/"probes.json",probe)
    def ask(q):
        f=dr/(q["id"]+".json")
        if f.is_file():return val.get(f)
        rec=one(key,q,a.dev,a.mode)
        val.atomic(f,rec)
        return rec
    with cf.ThreadPoolExecutor(max_workers=16) as pool:
        results=list(pool.map(ask,tests))
    ok=0
    for rec in results:
        try:
            p=json.loads(rec["response"])["prediction"]
            ok+=int(isinstance(p,list) and len(p)>0 and all(isinstance(v,str) for v in p))
        except (ValueError,KeyError,TypeError): pass
    print("DEV",len(results),"valid JSON arrays",ok,Counter(r["finish"] for r in results),
          "response models",Counter(r["model"] for r in results),
          "avg. prompt/output",*[sum(x[k] for x in results)//len(results) for k in ("prompt_tokens","generated")],
          "mean duration",round(sum(x['elapsed'] for x in results)/len(results),1),flush=True)
    print("Balance after validation",api.balance(key),flush=True)
    if a.action=="interactive" and ok<len(results):
        print("Review development truncations and invalid output before proceeding.",flush=True)
    return probe

def record_config(mode):
    proto=dict(thinking=mode=="low",reasoning_effort="low" if mode=="low" else None,
               temperature=None if mode=="low" else 0,max_completion_tokens=LIMITS,
               image_order="text then indexed figures",image_format="base64, original",response_format="json_object",
               transport_attempts=3,tools=False,training="none")
    return dict(model_id=MODEL,run_id=RID,split="test",protocol=proto,blind_sha256=qwen.INPUT,prompt_sha256=PROMPT_SHA,
                endpoint=api.HOST+"/chat/completions",
                source_sha256={p.name:val.digest(p) for p in map(Path,[__file__,api.__file__,qwen.__file__,val.__file__,base.__file__])})

def save_line(f,r):
    f.write((json.dumps(r,ensure_ascii=False,separators=(",",":"))+"\n").encode())
    os.fsync(f.fileno())

def read_rows(file):
    if not file.exists():return []
    data=file.read_bytes()
    if not data.endswith(b"\n") and data:
        raise ValueError("Incomplete last line. Inspect raw file before resuming.")
    return list(map(json.loads,data.splitlines()))

def run(key,a,rows,probe):
    folder=a.out/"raw"/MODEL
    folder.mkdir(exist_ok=True,parents=True)
    out=folder/"raw.jsonl"
    config=folder/"run.json"
    done=folder/"complete.json"
    cfg=record_config(a.mode)
    if config.is_file():
        prev=val.get(config)
        check(all(prev[k]==v for k,v in cfg.items()),"Configuration changed")
    else:
        check(not out.exists(),"Missing run manifest")
        val.atomic(config,dict(**cfg,vision_probe=probe,frozen_at=val.now()))
    raw=read_rows(out)
    ids={q["id"] for q in rows}
    seen={r["id"] for r in raw}
    check(len(raw)==len(seen) and seen<=ids,"Unknown or repeated rows")
    if done.exists():
        check(seen==ids and val.get(done)["raw_sha256"]==val.digest(out),"completed run mismatch")
        print("Already complete")
        return
    todo=iter(sorted((q for q in rows if q["id"] not in seen),key=lambda q:hashlib.sha256(q["id"].encode()).digest()))
    start=time.monotonic()
    initial=len(raw)
    print("START",val.now(),len(raw),"of",len(rows),"workers",a.workers,flush=True)
    failures=[]
    with out.open("ab",buffering=0) as f,cf.ThreadPoolExecutor(max_workers=a.workers) as pool:
        jobs={}
        def add():
            if failures:return
            q=next(todo,None)
            if q:jobs[pool.submit(one,key,q,a.blind,a.mode)]=q["id"]
        for _ in range(a.workers):add()
        while jobs:
            ready,_=cf.wait(jobs,return_when=cf.FIRST_COMPLETED)
            for item in ready:
                uid=jobs.pop(item)
                try:r=item.result()
                except Exception as e:
                    failures.append((uid,type(e).__name__,getattr(e,"status",None)))
                    if len(failures)<=4:print("Stopped adding requests",failures[-1],flush=True)
                    continue
                check(r["id"]==uid and uid not in seen,"duplicate output")
                save_line(f,r)
                raw.append(r)
                seen.add(uid)
                if len(raw)==initial+1 or len(raw)%50==0 or len(raw)==len(rows):
                    status=dict(time=val.now(),done=len(raw),total=len(rows),qps=round((len(raw)-initial)/max(time.monotonic()-start,0.001),3),
                                returned=dict(Counter(x["model"] for x in raw)),finish=dict(Counter(x["finish"] for x in raw)),
                                usage={k:sum(x[k] for x in raw) for k in ("prompt_tokens","cached","generated")})
                    val.atomic(a.out/"progress.json",status)
                    print(status["time"],len(raw),status["qps"],status["finish"],status["usage"]["generated"],flush=True)
                add()
    check(not failures,"Transport failed on %s rows, resume with identical settings"%len(failures))
    check(seen==ids,"incomplete")
    val.atomic(done,dict(count=len(raw),finished_at=val.now(),raw_sha256=val.digest(out)))
    print("DONE",len(raw),val.now(),flush=True)
    print("Balance at finish",api.balance(key),flush=True)

def main():
    ap=argparse.ArgumentParser()
    paths(ap)
    ap.add_argument("--blind",type=Path,required=True)
    ap.add_argument("--dev",type=Path)
    ap.add_argument("--mode",choices=["low","disabled"],default="low")
    ap.add_argument("--workers",type=int,default=48)
    ap.add_argument("--action",choices=["check","dev","interactive","run"],required=True)
    a=ap.parse_args()
    imports(a)
    rows=inputs(a.blind)
    if a.action=="check":return
    key=api.token()
    print("Balance at start",api.balance(key),flush=True)
    if a.action in ("dev","interactive"):
        check(a.dev is not None,"Missing development set")
        probe=dev(key,a,rows)
        if a.action=="dev":return
        if input("Enter RUN for 3000 requests: ").strip()!="RUN":return
    else:probe=probes(key)
    run(key,a,rows,probe)

if __name__=="__main__":main()

