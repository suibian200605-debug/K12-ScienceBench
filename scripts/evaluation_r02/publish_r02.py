"""Grade the frozen r02 run and export per-question 250-ID batches for GitHub."""
import argparse, json, hashlib, re, sys
from pathlib import Path
from collections import Counter
from run_r02 import INPUT, HERE, SLOTS, BUDGET, RID, CAP
BATCH=250
def score_record(k,r):
    def rejected(msg):return dict(id=k['id'],prediction=None,score=None,loss_reason=msg)
    if r is None:return rejected('not_attempted')
    if 'response' not in r:return rejected('request_failed')
    s=r['response']
    if not isinstance(s,str):return rejected('parse_error')
    if not s.strip():return rejected('missing_prediction')
    if r['finish']!='stop':return rejected('invalid_format')
    try:obj=json.loads(s)
    except ValueError:return rejected('parse_error')
    if not isinstance(obj,dict) or set(obj)!={'prediction'}:return rejected('invalid_format')
    arr=obj['prediction']
    if arr is None or arr==[]:return rejected('missing_prediction')
    if not isinstance(arr,list) or not all(isinstance(v,str)for v in arr):return rejected('invalid_format')
    arr=[v.strip()for v in arr]
    if not any(arr):return rejected('missing_prediction')
    if not all(arr):return rejected('invalid_format')
    if k['question_type']in sc.TYPES[:2]:
        if any(not re.fullmatch('[A-Z]',v) for v in arr):return rejected('invalid_format')
        value=''.join(arr)
    else:value='；'.join(arr)
    p=sc.grade(k,dict(response=value,finish='stop'))
    if p['prediction'] is not None and k['question_type']not in sc.TYPES:p['prediction']=arr
    return p

def paired(before,after,keys):
    left={p['id']:p for p in before if p['score']is not None}
    right={p['id']:p for p in after if p['score']is not None}
    ids=sorted(left.keys()&right.keys())
    def summary(d):
        sub=[d[i]for i in ids]
        return dict(**sc.subset(sub,keys),missing_auto=2121-len(d),valid_excluded=len(d)-len(ids))
    return dict(common_n=len(ids),r01=summary(left),r02=summary(right),
        wrong_to_right=sum(left[i]['score']<right[i]['score']for i in ids),
        right_to_wrong=sum(left[i]['score']>right[i]['score']for i in ids))

def pc(v):return '—' if v is None else f'{v:.2%}'
def main():
    global sc
    ap=argparse.ArgumentParser()
    ap.add_argument('--work',required=True,type=Path)
    ap.add_argument('--out',required=True,type=Path)
    ap.add_argument('--r01',type=Path,default=HERE.parents[1]/'results'/'qwen3.5-k12-r01')
    for d in ('evaluation','validation'):ap.add_argument('--'+d,type=Path,default=HERE.parent/d)
    a=ap.parse_args()
    sys.path[:0]=[str(a.evaluation.resolve()),str(a.validation.resolve())]
    import score as sc,export_records as ex,run as old,validate as val,engine,run_r02 as runner
    runner.val=val;runner.old=old
    check=sc.require
    info=sc.read(a.work/'audit.json')
    kfile=a.work/'grading'/'gold.json'
    qfile=a.work/'blind'/'questions.json'
    check(sc.sha(kfile)==info['key_sha256']and sc.sha(qfile)==info['blind_sha256']==INPUT,'data digests')
    keys={z['id']:z for z in sc.read(kfile)}
    questions={z['id']:z for z in sc.read(qfile)}
    check(len(keys)==len(questions)==len(sc.read(kfile))==len(sc.read(qfile))==3000 and list(keys)==list(questions),'ID mismatch')
    check(sum(z['reason']is None for z in keys.values())==2121,'scope')
    serial=json.dumps({q['id']:[*runner.params(q),q['images']]for q in questions.values()},ensure_ascii=False,sort_keys=True).encode()
    prompt=hashlib.sha256(serial).hexdigest()
    root=a.out/'release'
    files={}
    def write(path,data,frozen=False):
        text=data if isinstance(data,str)else ex.dump(data)+'\n'
        ex.safe_write(root/path,text,unchanged=frozen)
        files[path]=sc.sha(root/path)
    long=set(sc.read(HERE/'long.json'))
    models=[];docs={};pairs={};table=[];summaries=[];contrast=[]
    for size in SLOTS:
        folder=a.out/'raw'/size
        if not (folder/'raw.jsonl').exists():continue
        c=sc.read(folder/'run.json')
        check(c['run_id']==RID and c['split']=='test'and c['model_id']=='qwen3.5:'+size,'identity')
        check(c['blind_sha256']==INPUT and c['prompt_sha256']==prompt and c['protocol']['thought_budget']==BUDGET,'protocol')
        check([c['model_sha256'],c['mmproj_sha256']]==old.MODELS[size],'weight hash')
        check([x['response'].strip().lower()for x in c['vision_probe']]==['red','blue'],'probe')
        for tag,path in [('runner',HERE/'run_r02.py'),('routing',HERE/'long.json'),('baseline',Path(old.__file__)),
                ('prompt_code',Path(val.__file__)),('transport',Path(engine.__file__))]:
            check(sc.sha(path)==c[tag+'_sha256'],'code '+tag)
        ready=folder/'complete.json';f=folder/'raw.jsonl'
        complete=ready.exists()
        rows=[json.loads(l) for l in f.read_bytes().splitlines(keepends=True) if l.endswith(b'\n')]
        n=len(rows)//BATCH*BATCH
        if not n:continue
        seen=set()
        for r in rows:
            i=r['id']
            check(i in keys and i not in seen,'duplicate or unknown ID')
            seen.add(i);q=questions[i]
            check(r['images']==len(q['images'])and 1<=r['attempts']<=3,'request audit')
            check(r['ctx']==(8192 if i in long else 2048)and r['prompt_tokens']+r['generated']<r['ctx'],'overflow')
            check(r['generated']<=BUDGET+CAP[q['question_type']],'token budget')
            check('reasoning_content'not in r and '<think>'not in r['response']and '</think>'not in r['response'],'output channel')
        raw={r['id']:r for r in rows[:n]}
        pred={i:score_record(keys[i],r)for i,r in raw.items()}
        parts=[]
        for lo in range(0,n,BATCH):
            group=[]
            for r in rows[lo:lo+BATCH]:
                i=r['id'];k=keys[i]
                record=dict(**pred[i],model_id=c['model_id'],run_id=RID,split='test',stage=k['stage'],subject=k['subject'],
                    question_type=k['question_type'],eligibility=k['reason']or'auto',modality=k['modality'],image_count=r['images'],
                    raw_output=r['response'],finish_reason=r['finish'],thought_present=r['thought_present'],
                    attempts=r['attempts'],generated_tokens=r['generated'],prompt_tokens=r['prompt_tokens'],context_limit=r['ctx'])
                group.append(ex.dump(record)+'\n')
            path=f'records/{size}/{lo+1:04d}-{lo+BATCH:04d}.jsonl'
            write(path,''.join(group),True)
            parts.append(path)
        cfg=f'records/{size}/run.json'
        write(cfg,c,True)
        link='运行中';formal=None
        if complete:
            done=sc.read(ready)
            check(done['count']==n==3000 and done['raw_sha256']==sc.sha(f),'raw digest')
            ordered=[pred[i]for i in keys]
            s=sc.evaluate(ordered,keys,raw)
            s.update(thinking_detected=sum(x['thought_present']for x in rows),generated_tokens=sum(x['generated']for x in rows))
            config=dict(**c,**done,scoring='Parse JSON prediction array, then apply K12 r01 scoring. Exact option sets, strict ordered fill matching.',
              rules_sha256=sc.sha(Path(sc.__file__)),scorer_sha256=sc.sha(Path(__file__)),key_sha256=info['key_sha256'],repository_commit=info['commit'])
            doc=dict(model_id=c['model_id'],model_version='sha256:'+c['model_sha256'],run_id=RID,split='test',
                config=config,summary=s,predictions=ordered)
            formal='Predictions_qwen3.5-'+size+'_'+RID+'.json'
            write(formal,doc,True)
            docs[size]=doc;scope=s['auto_scope']
            link='[下载答卷]('+formal+')'
            summaries.append('| '+size.upper()+' | '+str(s['correct'])+' / '+str(s['valid'])+' | '+pc(scope['coverage'])+' | '+
                ' | '.join(pc(scope['by_type'][t]['accuracy'])for t in sc.TYPES)+' | '+pc(scope['macro_by_type'])+' | '+pc(scope['accuracy'])+' |')
            first=a.r01/('Predictions_qwen3.5-'+size+'_k12-r01.json')
            if size!='27b' or first.exists():
                prev=sc.read(first)
                check(prev['config']['blind_sha256']==INPUT and prev['config']['key_sha256']==info['key_sha256']and
                    prev['model_id']==c['model_id']and prev['run_id']=='k12-r01' and [x['id'] for x in prev['predictions']]==list(keys),'baseline')
                pair=paired(prev['predictions'],ordered,keys)
                pair['r01_file_sha256']=sc.sha(first);pairs[size]=pair
                contrast.append('| '+size.upper()+' | '+str(pair['common_n'])+' | '+' | '.join(pc(pair[r][field]) for field in ('accuracy','macro_by_type')for r in ('r01','r02'))+
                    ' | '+str(pair['wrong_to_right'])+' / '+str(pair['right_to_wrong'])+' |')
        models.append(dict(model=size,records=n,config=cfg,parts=parts,formal=formal))
        table.append(f'| {size.upper()} | {n} / 3000 | [逐题记录](records/{size}/) | {link} |')
        print(size,n,formal,flush=True)
    check(models,'no complete batches')
    valid=[{x['id']for x in doc['predictions']if x['score']is not None}for doc in docs.values()]
    common=set.intersection(*valid)if valid else set()
    comparison=dict(run_id=RID,models=list(docs),common_n=len(common),by_model={},vs_r01=pairs)
    for size,doc in docs.items():
        comparison['by_model'][size]=dict(missing_auto=2121-doc['summary']['valid'],common=sc.summary([x for x in doc['predictions']if x['id']in common],keys))
    write('comparison.json',comparison)
    lines=['# K12Benchmark · 3,000 题第二轮评测','','[运行与评分说明](../../scripts/evaluation_r02/README.md) · [第一轮](../qwen3.5-k12-r01/README.md) · [图文验证](../qwen3.5-vision-dev/README.md) · [文件校验值](manifest.json)','',
        '本轮在相同的 3,000 个题号上使用 Qwen3.5 Q4_K_M、F16 视觉投影、题后配图、JSON 数组输出及 256 token 思考预算。权重没有微调。各模型对同一批题独立推理。首轮与本轮同时改变了提示词、输出约束和思考设置，差异只能解释为整套配置的变化。','',
        '## 已归档答卷','','按推理完成顺序每 250 条写入一份 JSONL。完整的 Predictions 文件按原题顺序排列，两者记录相同作答。按 id 与题库的 meta_data.id 对齐。只有完成 3,000 题的模型进入汇总。','',
        '| 模型 | 已归档题数 | 逐题最终输出与评分 | 结果文件 |','|---|---:|---|---|',*table,'']
    if '27b'not in docs:lines.extend(['27B 尚无完整回传结果，未列入成绩。',''])
    if summaries:
        lines.extend(['## 可自动评分范围','','2,121 题可自动评分，包括 1,799 道单选、247 道多选和 75 道填空。另 879 题保留输出与待核信息。表中覆盖率分母为 2,121，准确率分母为有效作答数。三题型等权计算宏平均，填空严格匹配。','',
            '| 模型 | 正确 / 有效 | 覆盖率 | 单选 | 多选 | 填空 | 题型宏平均 | 总体准确率 |','|---|---:|---:|---:|---:|---:|---:|---:|',*summaries,''])
    if contrast:
        lines.extend(['## 同一模型与首轮对照','','各行只比较该模型两轮均可有效评分的同一批题。分母可能因模型而异。所有完成模型在本轮有 '+str(len(common))+' 道共同有效题，详见[配对统计](comparison.json)。','',
            '| 模型 | 共同题数 | 首轮总体 | 本轮总体 | 首轮宏平均 | 本轮宏平均 | 错变对 / 对变错 |','|---|---:|---:|---:|---:|---:|---:|',*contrast,''])
    lines.extend(['受原题 OCR、配图和评分键质量限制，自动评分不能替代人工复核。部分填空参考文本带有小题编号。输出达到生成上限的记录保留原文并标记异常。',''])
    write('README.md','\n'.join(lines))
    write('.gitattributes','*.json text eol=lf\n*.jsonl text eol=lf\n*.md text eol=lf\n')
    manifest=dict(run_id=RID,expected_per_model=3000,blind_sha256=INPUT,models=models,files=dict(files))
    write('manifest.json',manifest)
if __name__=='__main__':main()
