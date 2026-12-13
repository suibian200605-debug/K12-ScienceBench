"""Paired validation on the separate text dev split. This file never opens answer keys."""
import argparse,concurrent.futures as cf,datetime,sys,json,time,os,hashlib,subprocess
from pathlib import Path
from engine import call,serve
HERE=Path(__file__).resolve().parent
SLOTS={"0.8b":16,"2b":16,"4b":12,"9b":4}
BUDGET={"r01":0,"r02":256}
def now():return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
def digest(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def get(p):return json.loads(p.read_bytes())
def ensure(ok,hint):
    if not ok:raise ValueError(hint)
def atomic(p,obj):
    temp=p.with_suffix(".tmp")
    temp.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    temp.replace(p)
def prompt(q,mode,old):
    t=q['question_type']
    if mode=='r01':
        text,constraint=old.instruction(q)
        return text,constraint,None,old.PROTOCOL["max_tokens"][t]
    common="请独立完成下面的试题。先在思考阶段进行简短推理，注意题目要求选正确还是错误的一项。优先完成必要的计算或判断，核对结果与选项的对应关系，避免复述题目。"
    instructions={
      'single_choice':"单项选择题。核对四个选项，只提交一个最符合题意的选项字母。",
      'multiple_choice':"多项选择题。逐项判断，检查漏选和错选。仅提交所有符合题意的选项字母，每项单独一个元素，按字母顺序排列，不重复。",
      'fill_blank':"填空题，共一空。只提交一个最终答案字符串，不要附加题号、答案前缀或句末标点，保留必要的单位和数学符号。"}
    text=common+instructions[t]+"\n"+q["question"]
    if q["choices"]:text+="\n"+"\n".join(k+". "+v for k,v in q["choices"].items())
    text+="\n最终仅输出一个 JSON 对象，字段 prediction 为字符串数组，不附加分析或代码块。"
    item={"type":"string"}
    if q["choices"]:item["enum"]=list(q["choices"])
    array={"type":"array","items":item,"minItems":1,"maxItems":4 if t=="multiple_choice" else 1}
    schema={"type":"object","properties":{"prediction":array},"required":["prediction"],"additionalProperties":False}
    return text,None,schema,160 if t=="fill_blank" else 64
def one(q,params,port,budget):
    text,grammar,schema,limit=params
    rec={"id":q["id"],"time":now()}
    start=time.monotonic()
    for attempt in (1,2,3):
        rec["attempts"]=attempt
        try:
            res=call(port,text,budget,limit,grammar=grammar,schema=schema)
            ensure(res["prompt_tokens"]+res["generated"]<2048,"context overflow")
            rec.update(res)
            break
        except Exception as e:
            rec.setdefault("errors",[]).append(type(e).__name__+":"+str(e)[:105])
            if attempt<3:time.sleep(attempt*2)
    rec["elapsed"]=round(time.monotonic()-start,4)
    return rec
def run(a,old,size,mode,rows,shared,model):
    folder=a.out/"raw"/size/mode
    folder.mkdir(parents=True,exist_ok=True)
    raw=folder/"answers.jsonl"
    config=folder/"config.json"
    finished=folder/"complete.json"
    budget=BUDGET[mode]
    slots=SLOTS[size]
    requests={q["id"]:prompt(q,mode,old) for q in rows}
    ident=dict(**shared,split="dev",run_id="text-dev-"+mode,temperature=0,seed=42,model_id="qwen3.5:"+size,thought_budget=budget,
        thinking=bool(budget),slots=slots,ctx_per_slot=2048,weights="Q4_K_M",training="none",media="text only",
        prompt_sha256=hashlib.sha256(json.dumps(requests,ensure_ascii=False,sort_keys=True).encode()).hexdigest(),
        output_mode="letters or plain answer" if mode=="r01" else "JSON schema prediction array following thinking",
        max_completion_tokens={"single_choice":12,"multiple_choice":12,"fill_blank":256} if mode=="r01" else {"single_choice":320,"multiple_choice":320,"fill_blank":416})
    if config.exists():
        prev=get(config)
        ensure({k:v for k,v in prev.items() if k!="frozen_at"}==ident,"config changed")
    else:
        ensure(not raw.exists(),"Missing run manifest")
        atomic(config,dict(**ident,frozen_at=now()))
    seen=set()
    if raw.exists():
        with raw.open('rb+') as f:
            for line in f:
                if not line.endswith(b'\n'):
                    f.truncate(f.tell()-len(line));break
                uid=json.loads(line)["id"]
                ensure(uid in requests and uid not in seen,uid)
                seen.add(uid)
    if finished.exists():
        ensure(len(seen)==1000 and get(finished)["raw_sha256"]==digest(raw),"completed run changed")
        return
    todo=[q for q in rows if q["id"] not in seen]
    todo.sort(key=lambda x:hashlib.sha256(x["id"].encode()).digest())
    print(now(),size,mode,"starting",len(seen),len(rows),flush=True)
    if todo:
        with serve(a.server.resolve(),model,slots,budget,a.logs/(size+'-'+mode+'.log')) as port:
            start=time.monotonic();initial=len(seen);error_streak=0
            with raw.open('ab') as f,cf.ThreadPoolExecutor(slots) as pool:
                iterator=iter(todo)
                waiting=set()
                def add():
                    q=next(iterator,None)
                    if q:waiting.add(pool.submit(one,q,requests[q["id"]],port,budget))
                for _ in range(slots):add()
                while waiting:
                    done,waiting=cf.wait(waiting,return_when=cf.FIRST_COMPLETED)
                    for job in done:
                        record=job.result()
                        error_streak=error_streak+1 if "response" not in record else 0
                        if error_streak>=3:raise RuntimeError("repeated server error")
                        f.write((json.dumps(record,ensure_ascii=False,separators=(",",":"))+"\n").encode())
                        f.flush()
                        seen.add(record["id"])
                        if len(seen)%50==0 or len(seen)==initial+1:
                            os.fsync(f.fileno())
                            status=dict(time=now(),model=size,mode=mode,done=len(seen),total=len(rows),
                                    qps=round((len(seen)-initial)/max(.001,time.monotonic()-start),3))
                            atomic(a.out/"progress.json",status)
                            print(*status.values(),flush=True)
                        add()
    ensure(seen==set(requests),"Missing IDs")
    atomic(finished,dict(finished_at=now(),count=len(seen),raw_sha256=digest(raw)))
    print(now(),size,mode,"DONE",len(seen),flush=True)
def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--data",type=Path,required=True)
    ap.add_argument("--out",type=Path,required=True)
    ap.add_argument("--logs",type=Path,required=True)
    ap.add_argument("--blobs",type=Path,required=True)
    ap.add_argument("--server",type=Path,required=True)
    ap.add_argument("--baseline",type=Path,default=HERE.parent/"evaluation")
    ap.add_argument("--sizes",nargs="+",choices=SLOTS,default=list(SLOTS))
    a=ap.parse_args()
    a.logs.mkdir(exist_ok=True,parents=True)
    sys.path.insert(0,str(a.baseline.resolve()))
    import run as old
    p=a.data/"blind"/"dev.json"; rows=get(p)
    sha=digest(p)
    ensure(sha==get(a.data/"audit.json")["blind_sha256"] and len(rows)==len({q["id"]for q in rows})==1000,"blind ID validation")
    ensure(all(set(q)=={"id","question_type","question","stem_count","images","choices"} and not q["images"] for q in rows),"unexpected input fields")
    binary_sha=digest(a.server)
    for size in a.sizes:
        weight=old.MODELS[size][0]; model=(a.blobs/("sha256-"+weight)).resolve()
        ensure(digest(model)==weight,"weight digest changed")
        shared=dict(model_sha256=weight,engine_sha256=binary_sha,runner_sha256=digest(Path(__file__)),
            transport_sha256=digest(HERE/"engine.py"),blind_sha256=sha,baseline_sha256=digest(Path(old.__file__)))
        for mode in BUDGET:run(a,old,size,mode,rows,shared,model)
if __name__=="__main__":main()
