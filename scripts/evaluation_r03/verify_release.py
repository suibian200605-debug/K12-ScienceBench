"""Offline audit of public answer batches and paired metrics. No answer key needed."""
import argparse,json,sys,hashlib,re
from pathlib import Path
from run_r03 import RID
import publish_r03 as pub
def main():
    pub.setup()
    from run_r02 import HERE,INPUT
    ap=argparse.ArgumentParser()
    ap.add_argument('--release',type=Path,default=HERE.parents[1]/'results'/'qwen3.5-k12-r03')
    ap.add_argument('--r02',type=Path,default=HERE.parents[1]/'results'/'qwen3.5-k12-r02')
    for name in ('evaluation','validation'):ap.add_argument('--'+name,type=Path,default=HERE.parent/name)
    a=ap.parse_args()
    sys.path.insert(0,str(a.evaluation.resolve()))
    import score as sc
    pub.sc=sc
    check=sc.require;root=a.release
    m=sc.read(root/'manifest.json')
    check(m['run_id']==RID and m['blind_sha256']==INPUT and m['expected_per_model']==3000,'wrong split')
    files=m['files']
    for name,h in files.items():
        f=(root/name).resolve()
        check(f.is_relative_to(root.resolve()) and sc.sha(f)==h,'bad file '+name)
    ref=sc.read(root/'comparison.json')
    weights=sc.read(a.evaluation/'models.json')
    metrics={};completed=[];combined=[];count=0;ids=None
    check(len({m1['model']for m1 in m['models']})==len(m['models']),'model duplication')
    for spec in m['models']:
        size=spec['model'];c=sc.read(root/spec['config'])
        check(spec['config']in files and c['model_id']=='qwen3.5:'+size and c['run_id']==RID and
            c['blind_sha256']==INPUT and [c['model_sha256'],c['mmproj_sha256']]==weights[size],'config')
        for tag,path in [('runner',HERE/'run_r02.py'),('routing',HERE/'long.json'),('baseline',a.evaluation/'run.py'),
            ('prompt_code',a.validation/'validate.py'),('transport',a.validation/'engine.py')]:
            check(sc.sha(path)==c[tag+'_sha256'],'code '+tag)
        raw={};pred={};keys={}
        for j,name in enumerate(spec['parts']):
            check(name in files and name==f'records/{size}/{250*j+1:04d}-{250*j+250:04d}.jsonl',name)
            rows=[json.loads(s)for s in (root/name).read_bytes().splitlines()]
            check(len(rows)==250,'batch length')
            for r in rows:
                i=r['id']
                check(i not in raw and r['run_id']==RID and r['split']=='test' and r['model_id']==c['model_id'],'duplicate or wrong ID')
                check(r['prompt_tokens']+r['generated_tokens']<r['context_limit'] and 1<=r['attempts']<=3,'token count')
                check('reasoning_content' not in r and '<think>'not in r['raw_output']and '</think>'not in r['raw_output'],'leak')
                check(r['score']in (None,0,1)and(r['score']==1)==(r['loss_reason']is None),'status')
                if r['score']is not None:
                    check(r['eligibility']=='auto'and r['finish_reason']=='stop','invalid score')
                    ans=[s.strip()for s in json.loads(r['raw_output'])['prediction']]
                    if r['question_type']=='fill_blank':ans=[s.strip()for s in re.split('[；;]','；'.join(ans))]
                    check(ans==r['prediction'],'prediction mismatch')
                raw[i]=dict(response=r['raw_output'],images=r['image_count'],attempts=r['attempts'],finish=r['finish_reason'])
                pred[i]={k:r[k]for k in ('id','prediction','score','loss_reason')}
                keys[i]=dict(question_type=r['question_type'],stage=r['stage'],subject=r['subject'],modality=r['modality'],
                    reason=None if r['eligibility']=='auto'else r['eligibility'],image_type='',figure_review='')
        check(len(raw)==spec['records']<=3000,'count');count+=len(raw)
        if not spec['formal']:continue
        check(spec['formal']in files and len(raw)==3000,'formal file')
        doc=sc.read(root/spec['formal'])
        check(doc['run_id']==RID and doc['model_id']==c['model_id'] and doc['split']=='test'and
            all(doc['config'][k]==v for k,v in c.items()),'metadata')
        check(doc['config']['scorer_sha256']==sc.sha(Path(pub.__file__)) and doc['config']['parser_sha256']==sc.sha(HERE/'publish_r02.py') and doc['config']['rules_sha256']==sc.sha(a.evaluation/'score.py'),'scorer')
        ordered=doc['predictions']
        check(len(ordered)==len(pred)and {r['id']:r for r in ordered}==pred,'formal vs raw')
        if ids is None:ids=[r['id']for r in ordered]
        check([r['id']for r in ordered]==ids,'order')
        summary=sc.evaluate(ordered,keys,raw)
        def audit(s,ref):
            for k,v in s.items():
                if k in ('by_image_type','by_figure_review'):continue
                if k=='auto_scope':audit(v,ref[k]);continue
                check(v==ref[k],'summary '+k)
        audit(summary,doc['summary'])
        completed.append(size)
        metrics[size]=(ordered,keys)
        combined.append({r['id']for r in ordered if r['score']is not None})
        if size in ref['vs_r02']:
            base=a.r02/('Predictions_qwen3.5-'+size+'_k12-r02.json')
            old=sc.read(base)
            pair=pub.paired(old['predictions'],ordered,keys)
            pair['r02_file_sha256']=sc.sha(base)
            check(pair==ref['vs_r02'][size]and [p['id']for p in old['predictions']]==ids,'r02 comparison')
    common=set.intersection(*combined)if combined else set()
    check(ref['models']==completed and ref['common_n']==len(common),'model comparison')
    for size,(ordered,keys) in metrics.items():
        audit(sc.summary([r for r in ordered if r['id']in common],keys),ref['by_model'][size]['common'])
    print('Verified',count,'responses,',len(completed),'complete models,',len(common),'jointly valid IDs')
if __name__=='__main__':main()
