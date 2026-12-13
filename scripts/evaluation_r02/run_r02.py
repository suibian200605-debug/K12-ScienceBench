"""Blind K12-ScienceBench second round. Only read questions, media and model files."""
import argparse, concurrent.futures as cf, contextlib, hashlib, json, os, sys, time
from pathlib import Path
HERE=Path(__file__).resolve().parent
SLOTS={'0.8b':16,'2b':16,'4b':10,'9b':4,'27b':4}
BUDGET=256
CAP={'single_choice':64,'multiple_choice':64,'fill_blank':256,'short_answer':384,'untyped':128}
INPUT='7664b8dec5ae74231143ecbb9e1b5efbe3ba5970c7450815859c8c9da20db997'
RID='k12-r02'
def params(q):
    t=q['question_type']
    if t in ('single_choice','multiple_choice') and q['choices']:
        txt,_,schema,_=val.prompt(q,'r02',old)
    else:
        rules={'fill_blank':'填空题。按题目顺序依次提交各空的最终答案，每空一个字符串，保留必要的单位和数学符号，不附加题号或说明。',
               'short_answer':'简答题。按题目顺序提交各小问的简明结论，保留必要的单位和依据。每小问一个字符串。',
               'untyped':'根据题意给出简明答案。有选项时按字母顺序分项提交选项字母，其他情况按小问顺序提交简明答案。',
               'single_choice':'单项选择题。提交一个最符合题意的选项字母。','multiple_choice':'多项选择题。按字母顺序逐项提交所有符合题意的选项字母，不重复。'}
        txt='请独立完成下面的高中理科试题。先在思考阶段简短推理，核对题意、计算和结论。'+rules[t]+'\n'+q['question']
        if q['choices']:txt+='\n'+'\n'.join(k+'. '+v for k,v in q['choices'].items())
        txt+='\n最终仅输出一个 JSON 对象，字段 prediction 为字符串数组，不附加分析或代码块。'
        array={'type':'array','items':{'type':'string'},'minItems':1,'maxItems':32}
        schema={'type':'object','properties':{'prediction':array},'required':['prediction'],'additionalProperties':False}
    return txt,schema,CAP[t]
def parts(q,root,txt):
    if not q['images']:return txt
    msg=[dict(type='text',text=txt)]
    for n,fn in enumerate(q['images'],1):
        msg.extend([dict(type='text',text='\n图'+str(n)+'\n'),old.part((root/'figures'/fn).read_bytes(),fn.split('.')[-1])])
    return msg
@contextlib.contextmanager
def server(a,binary,model,mm,slots,ctx,budget,log):
    start=engine.launch_args
    def args(*args):
        cmd=start(*args)
        cmd[cmd.index('-c')+1]=str(ctx*slots)
        return cmd+['--mmproj',str(mm),'--image-max-tokens','1024']
    engine.launch_args=args
    try:
        with engine.serve(binary,model,slots,budget,log) as port:yield port
    finally:engine.launch_args=start
def one(q,root,port,ctx):
    text,schema,limit=params(q)
    msg=parts(q,root,text)
    r=dict(id=q['id'],time=val.now(),images=len(q['images']),ctx=ctx)
    start=time.monotonic()
    for attempt in (1,2,3):
        r['attempts']=attempt
        try:
            res=engine.call(port,msg,BUDGET,limit,schema=schema)
            val.ensure(res['prompt_tokens']+res['generated']<ctx,'context overflow')
            r.update(res);break
        except Exception as e:
            r.setdefault('errors',[]).append(type(e).__name__+':'+str(e)[:120])
            if attempt<3:time.sleep(2*attempt)
    r['elapsed']=round(time.monotonic()-start,4)
    return r
def resume(raw,ids):
    seen=set()
    if raw.exists():
        with raw.open('rb+') as f:
            for s in f:
                if not s.endswith(b'\n'):
                    f.truncate(f.tell()-len(s));break
                uid=json.loads(s)['id']
                val.ensure(uid in ids and uid not in seen,uid)
                seen.add(uid)
    return seen
def group(a,size,queue,ctx,slots,model,mm,folder,seen):
    if not queue:return
    print(val.now(),size,'start',len(queue),'ctx',ctx,'slots',slots,flush=True)
    with server(a,a.server.resolve(),model,mm,slots,ctx,BUDGET,a.out/'logs'/(size+'-'+str(ctx)+'.log')) as port:
        start=time.monotonic();initial=len(seen);done=0
        todo=iter(queue)
        with (folder/'raw.jsonl').open('ab',buffering=0) as f,cf.ThreadPoolExecutor(max_workers=slots)as pool:
            jobs=set()
            def add():
                q=next(todo,None)
                if q is not None:jobs.add(pool.submit(one,q,a.blind,port,ctx))
            for _ in range(slots):add()
            while jobs:
                ready,jobs=cf.wait(jobs,return_when=cf.FIRST_COMPLETED)
                for item in ready:
                    r=item.result()
                    if 'response' not in r:raise RuntimeError(r['id']+' transport failure '+str(r.get('errors'))[:260])
                    val.ensure(r['id'] not in seen,'duplicate output')
                    f.write((json.dumps(r,ensure_ascii=False,separators=(',',':'))+'\n').encode())
                    os.fsync(f.fileno())
                    seen.add(r['id']);done+=1
                    if done==1 or len(seen)%50==0 or done==len(queue):
                        status=dict(time=val.now(),model=size,ctx=ctx,done=len(seen),total=3000,
                                    qps=round((len(seen)-initial)/max(0.001,time.monotonic()-start),4))
                        val.atomic(a.out/'progress.json',status)
                        print(*status.values(),flush=True)
                    add()
def run(a,size,rows,prompt_sha):
    folder=a.out/'raw'/size;folder.mkdir(parents=True,exist_ok=True)
    raw=folder/'raw.jsonl';config=folder/'run.json';done=folder/'complete.json'
    long=set(val.get(HERE/'long.json'))
    ids={q['id']for q in rows}
    val.ensure(len(long)==45 and long<=ids,'length routing')
    weight,proj=old.MODELS[size]
    model=(a.blobs/('sha256-'+weight)).resolve() if not a.model else a.model.resolve()
    mm=(a.projectors/('mmproj-'+size+'-F16.gguf')).resolve() if not a.mmproj else a.mmproj.resolve()
    val.ensure(val.digest(model)==weight and val.digest(mm)==proj,'model digest mismatch')
    slots=a.slots or SLOTS[size]
    protocol=dict(temperature=0,seed=42,enable_thinking=True,thought_budget=BUDGET,
        max_completion_tokens={t:BUDGET+c for t,c in CAP.items()},ctx=8192,short_ctx=2048,short_slots=slots,
        long_slots=1,image_max_tokens=1024,image_order='text then indexed figures',format='JSON prediction array',
        training='none',weights='Q4_K_M',projector='F16',transport_attempts=3)
    info=dict(run_id=RID,split='test',model_id='qwen3.5:'+size,protocol=protocol,model_sha256=weight,mmproj_sha256=proj,
        blind_sha256=INPUT,prompt_sha256=prompt_sha,engine_sha256=val.digest(a.server),runner_sha256=val.digest(Path(__file__)),
        transport_sha256=val.digest(Path(engine.__file__)),baseline_sha256=val.digest(Path(old.__file__)),
        prompt_code_sha256=val.digest(Path(val.__file__)),routing_sha256=val.digest(HERE/'long.json'))
    if config.exists():
        prev=val.get(config)
        val.ensure({k:v for k,v in prev.items() if k not in ('frozen_at','vision_probe')}==info,'config changed')
    else:
        val.ensure(not raw.exists(),'missing config')
        with server(a,a.server.resolve(),model,mm,1,2048,0,a.out/'logs'/(size+'-probe.log')) as port:probe=old.probe(port)
        val.atomic(config,dict(**info,vision_probe=probe,frozen_at=val.now()))
    seen=resume(raw,ids)
    if done.exists():
        val.ensure(seen==ids and val.get(done)['raw_sha256']==val.digest(raw),'completed run changed')
        return
    # The 45 long requests use the full 8192-token context. No truncation.
    for full,ctx,n in [(False,2048,slots),(True,8192,1)]:
        todo=[q for q in rows if q['id'] not in seen and (q['id']in long)==full]
        todo.sort(key=lambda q:hashlib.sha256(q['id'].encode()).digest())
        group(a,size,todo,ctx,n,model,mm,folder,seen)
    val.ensure(ids==seen,'incomplete')
    val.atomic(done,dict(count=len(seen),finished_at=val.now(),raw_sha256=val.digest(raw)))
    print(val.now(),size,'DONE',len(seen),flush=True)
def main():
    global val,engine,old
    ap=argparse.ArgumentParser()
    for name in ('out','blind','server'):ap.add_argument('--'+name,required=True,type=Path)
    for name in ('model','mmproj','blobs','projectors'):ap.add_argument('--'+name,type=Path)
    for name in ('evaluation','validation'):ap.add_argument('--'+name,type=Path,default=HERE.parent/name)
    ap.add_argument('--sizes',nargs='+',default=['0.8b','2b','4b','9b'],choices=SLOTS)
    ap.add_argument('--slots',type=int)
    a=ap.parse_args()
    sys.path[:0]=[str(a.evaluation.resolve()),str(a.validation.resolve())]
    import validate as val,engine,run as old
    val.ensure((a.model and a.mmproj and len(a.sizes)==1) or (a.blobs and a.projectors),'set model paths')
    (a.out/'logs').mkdir(parents=True,exist_ok=True)
    rows,meta=old.verify(a.blind)
    val.ensure(INPUT==meta['blind_sha256'],'unexpected split')
    serial=json.dumps({q['id']:[*params(q),q['images']]for q in rows},ensure_ascii=False,sort_keys=True).encode()
    prompt_sha=hashlib.sha256(serial).hexdigest()
    for size in a.sizes:run(a,size,rows,prompt_sha)
if __name__=='__main__':main()
