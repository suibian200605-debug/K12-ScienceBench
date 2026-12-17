"""Run a separate low-effort split, under both the account and local yuan ceilings."""
from pathlib import Path
from datetime import datetime,timedelta,timezone
import argparse, concurrent.futures as cf, hashlib, time, json, math
from collections import Counter
import run_deepseek as ds
from run_deepseek import api,check,MODEL

RID="k12-r02-ds02"
TZ=timezone(timedelta(hours=8))
def cfg():
    obj=ds.record_config("low")
    obj["run_id"]=RID
    obj["source_sha256"][Path(__file__).name]=ds.val.digest(Path(__file__))
    obj["protocol"]["queue"]="single/multiple and fill, then untyped, then short answers; SHA-256 of ID within group"
    return obj

def cost(x):
    # Upper bound based on off-peak CNY prices, including cache hits at uncached rate.
    return x["prompt_tokens"]+4*x["generated"]

def fee_bound(q):
    return len(ds.qwen.params(q)[0].encode())+1024*len(q["images"])+512+4*ds.LIMITS[q["question_type"]]

def start(key,a,questions):
    folder=a.out/"raw"/MODEL
    folder.mkdir(parents=True,exist_ok=True)
    path=folder/"raw.jsonl"
    manifest=folder/"run.json"
    ready=folder/"complete.json"
    obj=cfg()
    if manifest.exists():
        current=ds.val.get(manifest)
        check(all(current[k]==v for k,v in obj.items()),"run changed")
    else:
        check(not path.exists(),"unidentified rows")
        probe=ds.probes(key)
        ds.val.atomic(manifest,dict(**obj,vision_probe=probe,frozen_at=ds.val.now()))
    rows=ds.read_rows(path)
    ids={q["id"] for q in questions}
    seen={x["id"] for x in rows}
    check(len(seen)==len(rows) and seen<=ids,"IDs")
    if ready.is_file():
        check(seen==ids and ds.val.get(ready)["raw_sha256"]==ds.val.digest(path),"digest")
        return
    def order(q):
        return ({"untyped":1,"short_answer":2}.get(q["question_type"],0),hashlib.sha256(q["id"].encode()).digest())
    queue=sorted((q for q in questions if q["id"] not in seen),key=order,reverse=True)
    spent=sum(cost(x) for x in rows)
    current_cny=dict(api.balance(key))["CNY"]
    # Private amount is never part of the release.
    ceiling=min(int(1e6*a.cap_cny), spent+int(1e6*(current_cny-0.08)))
    print("Initial available CNY",current_cny,"effective run limit",ceiling/1e6,flush=True)
    jobs={}
    reserved=0
    initial=len(seen)
    start=time.monotonic()
    errors=[]
    group=None
    def status():
        s=dict(time=ds.val.now(),done=len(rows),total=len(ids),qps=round((len(rows)-initial)/max(0.001,time.monotonic()-start),3),
               finish=dict(Counter(x["finish"] for x in rows)),usage={n:sum(r[n] for r in rows) for n in ("prompt_tokens","cached","generated")})
        ds.val.atomic(a.out/"progress.json",s)
        print(s['time'],s['done'],s['qps'],s['finish'],spent/1e6,flush=True)
    with path.open("ab",buffering=0) as out,cf.ThreadPoolExecutor(max_workers=a.workers) as pool:
        while queue or jobs:
            while queue and not errors and len(jobs)<a.workers:
                now=datetime.now(TZ)
                if now.weekday()<5 and ((8,55)<=(now.hour,now.minute)<(12,0) or (13,55)<=(now.hour,now.minute)<(18,0)):
                    break
                q=queue[-1]
                bound=fee_bound(q)
                if spent+reserved+bound>ceiling:break
                if group!=order(q)[0]:
                    if jobs:break
                    group=order(q)[0]
                    print("GROUP",group,"remaining requests",len(queue),flush=True)
                jobs[pool.submit(ds.one,key,q,a.blind,"low")]=(q["id"],bound)
                reserved+=bound
                queue.pop()
            if not jobs:break
            events,_=cf.wait(jobs,return_when=cf.FIRST_COMPLETED)
            for job in events:
                uid,bound=jobs.pop(job)
                reserved-=bound
                try:
                    x=job.result()
                except Exception as e:
                    errors.append((uid,type(e).__name__,getattr(e,"status",None)))
                    print("Request paused",errors[-1],flush=True)
                    continue
                check(x["id"]==uid and uid not in seen,"Duplicate")
                ds.save_line(out,x)
                rows.append(x)
                seen.add(uid)
                spent+=cost(x)+bound*(x["attempts"]-1)
                if len(rows)%50==0 or len(rows)==initial+1:status()
    status()
    if seen==ids:
        ds.val.atomic(ready,dict(count=len(rows),raw_sha256=ds.val.digest(path),finished_at=ds.val.now()))
        print("Complete",len(rows),flush=True)
    else:
        print("Paused at budget, time, or transport limit.",len(rows),errors[:2],flush=True)
    print("Balance at finish",api.balance(key),flush=True)

def main():
    ap=argparse.ArgumentParser()
    ds.paths(ap)
    ap.add_argument("--blind",type=Path,required=True)
    ap.add_argument("--cap-cny",type=float,required=True)
    ap.add_argument("--workers",type=int,default=56)
    a=ap.parse_args()
    check(math.isfinite(a.cap_cny) and a.cap_cny>0 and a.workers>0,"bad parameters")
    ds.imports(a)
    rows=ds.inputs(a.blind)
    start(api.token(),a,rows)

if __name__=="__main__":main()

