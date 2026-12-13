"""Local, paired K12 figure validation. The runner does not open grading files."""
import argparse, concurrent.futures as cf, contextlib, hashlib, json, os, re, sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
SLOTS={'0.8b':8,'2b':8,'4b':5,'9b':2}
ORDERS=('last','first','none')
MODES={'r01':0,'r02off':0,'r02':256}

def prepare(q,root,mode,order):
    text,grammar,schema,limit=val.prompt(q,'r01' if mode=='r01' else 'r02',old)
    # The source, not the number of correct answers, determines the type.
    if q['question_type']=='multiple_choice':
        text=text.replace('多项选择题。','不定项选择题。')
    name=q['images'][0]
    t=[dict(type='text',text=text)]
    fig=[dict(type='text',text='\n图1\n'),old.part((root/'figures'/name).read_bytes(),name.split('.')[-1])]
    return {'last':t+fig,'first':fig+t,'none':t}[order],grammar,schema,limit

@contextlib.contextmanager
def serving(server,model,mm,slots,budget,log):
    base=engine.launch_args
    def launch(*args):
        return base(*args)+['--mmproj',str(mm),'--image-max-tokens','1024']
    engine.launch_args=launch
    try:
        with engine.serve(server,model,slots,budget,log) as port:yield port
    finally:engine.launch_args=base

def run_batch(a,rows,size,mode,order,shared,port):
    out=a.out/'raw'/size/(mode+'-'+order)
    out.mkdir(exist_ok=True,parents=True)
    config=out/'config.json';done=out/'complete.json';raw=out/'answers.jsonl'
    budget=MODES[mode]
    tasks={q['id']:prepare(q,a.data,mode,order)for q in rows}
    data=json.dumps(tasks,ensure_ascii=False,sort_keys=True).encode()
    info=dict(**shared,split='vision-dev',run_id='vision-dev-'+mode+'-'+order,model_id='qwen3.5:'+size,
        protocol=mode,image_order=order,prompt_sha256=hashlib.sha256(data).hexdigest(),seed=42,temperature=0,
        slots=SLOTS[size],ctx_per_slot=2048,image_max_tokens=1024,thought_budget=budget,thinking=bool(budget),
        max_completion_tokens=(12 if mode=='r01' else 64+budget),weights='Q4_K_M',projector='F16',training='none')
    if config.exists():
        val.ensure({k:v for k,v in val.get(config).items() if k!='frozen_at'}==info,'config changed')
    else:
        val.ensure(not raw.exists(),'missing config')
        val.atomic(config,dict(**info,frozen_at=val.now()))
    seen=set()
    if raw.exists():
        with raw.open('rb+')as f:
            for line in f:
                if not line.endswith(b'\n'):
                    f.truncate(f.tell()-len(line));break
                uid=json.loads(line)['id']
                val.ensure(uid in tasks and uid not in seen,uid)
                seen.add(uid)
    if done.exists():
        val.ensure(seen==set(tasks) and val.get(done)['raw_sha256']==val.digest(raw),'completed run changed')
        return
    todo=sorted((q for q in rows if q['id']not in seen),key=lambda q:hashlib.sha256(q['id'].encode()).digest())
    print(val.now(),size,mode,order,'start',len(todo),flush=True)
    with raw.open('ab',buffering=0)as f,cf.ThreadPoolExecutor(max_workers=SLOTS[size])as pool:
        jobs=[pool.submit(val.one,q,tasks[q['id']],port,budget) for q in todo]
        for job in cf.as_completed(jobs):
            r=job.result()
            val.ensure('response'in r,'transport failure: '+str(r.get('errors',[]))[:154])
            if not budget:val.ensure(not r['thought_present'],'unexpected reasoning')
            f.write((json.dumps(r,ensure_ascii=False)+'\n').encode());os.fsync(f.fileno())
            seen.add(r['id'])
    val.ensure(seen==set(tasks),'missing items')
    val.atomic(done,dict(raw_sha256=val.digest(raw),count=len(seen),finished_at=val.now()))
    print(val.now(),size,mode,order,'done',len(seen),flush=True)

def main():
    global val,engine,old
    ap=argparse.ArgumentParser()
    for name in ('data','out','blobs','projectors','server'):
        ap.add_argument('--'+name,type=Path,required=True)
    for name in ('evaluation','validation'):
        ap.add_argument('--'+name,type=Path,default=HERE.parent/name)
    ap.add_argument('--sizes',nargs='+',choices=SLOTS,default=list(SLOTS))
    a=ap.parse_args()
    sys.path[:0]=[str(a.evaluation.resolve()),str(a.validation.resolve())]
    import validate as val, engine, run as old
    src=a.data/'dev.json';rows=val.get(src)
    val.ensure(len(rows)==len({r['id']for r in rows})==32,'expected 32 unique inputs')
    for r in rows:
        val.ensure(set(r)=={'id','question_type','question','choices','stem_count','images'} and
            r['question_type'] in ('single_choice','multiple_choice') and list(r['choices'])==list('ABCD')
            and r['stem_count']==len(r['images'])==1,'blind data only')
        fn=r['images'][0]
        val.ensure(re.fullmatch(r'[a-f0-9]{64}\.(png|jpg)',fn) and val.digest(a.data/'figures'/fn)==fn[:64],fn)
    logs=a.out/'logs';logs.mkdir(parents=True,exist_ok=True)
    for size in a.sizes:
        h,m=old.MODELS[size]
        model=(a.blobs/('sha256-'+h)).resolve()
        mm=(a.projectors/('mmproj-'+size+'-F16.gguf')).resolve()
        val.ensure(val.digest(model)==h and val.digest(mm)==m,'weight digest')
        shared=dict(model_sha256=h,mmproj_sha256=m,engine_sha256=val.digest(a.server),blind_sha256=val.digest(src),
            runner_sha256=val.digest(Path(__file__)),prompt_code_sha256=val.digest(Path(val.__file__)),
            baseline_sha256=val.digest(Path(old.__file__)),transport_sha256=val.digest(Path(engine.__file__)))
        for budget in (0,256):
            groups=[(mode,order)for mode in MODES if MODES[mode]==budget for order in ORDERS]
            print(val.now(),size,'budget',budget,flush=True)
            with serving(a.server.resolve(),model,mm,SLOTS[size],budget,logs/(size+'-'+str(budget)+'.log')) as port:
                if not budget:old.probe(port)
                for mode,order in groups:run_batch(a,rows,size,mode,order,shared,port)
if __name__=='__main__':main()
