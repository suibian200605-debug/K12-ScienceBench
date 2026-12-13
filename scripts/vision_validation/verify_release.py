"""Verify published results offline without access to private questions or grading keys."""
import argparse, collections, json, sys
from pathlib import Path
from run_vision import HERE, SLOTS, MODES, ORDERS
import score_vision

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--release',type=Path,default=HERE.parents[1]/'results'/'qwen3.5-vision-dev')
    ap.add_argument('--validation',type=Path,default=HERE.parent/'validation')
    ap.add_argument('--evaluation',type=Path,default=HERE.parent/'evaluation')
    a=ap.parse_args();root=a.release
    sys.path.insert(0,str(a.validation.resolve()))
    import score_dev as sc
    score_vision.sc=sc
    check=sc.check
    manifest=sc.read(root/'manifest.json')
    files=manifest['files']
    for f,h in files.items():
        check((root/f).resolve().is_relative_to(root.resolve()),'bad path')
        check(sc.sha(root/f)==h,'digest '+f)
    stats=sc.read(root/'comparison.json');data=stats['data']
    model_meta=sc.read(a.evaluation/'models.json')
    n=data['count']
    expected={s+'-'+m+'-'+o for s in SLOTS for m in MODES for o in ORDERS}
    check(n==32 and len(manifest['models'])==len(expected),'incomplete release')
    ids=None;totals=0;docs={};prompts={};labels={}
    for e in manifest['models']:
        check(e['formal']in files and e['details']in files,'file not indexed')
        doc=sc.read(root/e['formal']);config=doc['config'];summary=doc['summary']
        rows=doc['predictions']
        detail=[json.loads(s)for s in (root/e['details']).read_bytes().splitlines()]
        size=doc['model_id'].removeprefix('qwen3.5:');mode=config['protocol'];order=config['image_order']
        name=size+'-'+mode+'-'+order
        check(doc['model_id']==e['model']==config['model_id'] and doc['run_id']==e['run_id']==config['run_id']=='vision-dev-'+mode+'-'+order,name)
        check(doc['split']==config['split']==manifest['split']=='vision-dev' and name not in docs and name in expected,name)
        check([config['model_sha256'],config['mmproj_sha256']]==model_meta[size] and config['thought_budget']==MODES[mode],name)
        for k,f in [('runner',HERE/'run_vision.py'),('scorer',HERE/'score_vision.py'),('baseline',a.evaluation/'run.py'),
                    ('transport',a.validation/'engine.py'),('prompt_code',a.validation/'validate.py'),('rules',a.validation/'score_dev.py')]:
            check(config[k+'_sha256']==sc.sha(f),str(f))
        for k in ('blind_sha256','grading_sha256'):check(config[k]==data[k],name)
        h=config['prompt_sha256'];key=(mode=='r01',order)
        check(prompts.setdefault(key,h)==h,name)
        check(n==len(rows)==len(detail)==len(set(x['id']for x in rows))==e['records']==config['count'],name)
        this=[p['id']for p in rows]
        if ids is None:ids=this
        check(this==ids,'ID alignment')
        for p,r in zip(rows,detail):
            check(set(p)=={'id','prediction','score','loss_reason'} and all(r[k]==v for k,v in p.items()),name)
            check(r['run_id']==doc['run_id'] and r['model_id']==doc['model_id'] and r['split']==doc['split'],name)
            check(p['score'] in (0,1,None) and (p['score']==1)==(p['loss_reason'] is None),name)
            check('reasoning_content' not in r and '<think>' not in (r['raw_output'] or ''),name)
            tags={k:r[k]for k in ('subject','stage','question_type')}
            check(labels.setdefault(p['id'],tags)==tags,name)
            if p['score'] is not None:
                response=r['raw_output'].strip()
                if mode=='r01':opts=list(response)
                else:opts=json.loads(response)['prediction']
                check(opts==p['prediction'] and 0<len(opts)==len(set(opts)) and set(opts)<=set('ABCD'),name)
        aggregate=sc.summary(rows,labels)
        check(all(summary[k]==v for k,v in aggregate.items()),'summary '+name)
        check(summary['thinking_detected']==sum(bool(r['thinking_detected'])for r in detail),name)
        check(summary['multi_all_four']==sum(len(p['prediction']or [])==4 and p['score'] is not None for p in rows),name)
        check(summary['generated_tokens']==sum(r['generated_tokens']or 0 for r in detail),name)
        check(summary['finish_reason']==dict(collections.Counter(r['finish_reason']for r in detail)),name)
        check(all(stats['runs'][name][k]==summary[k]for k in stats['runs'][name]if not k.startswith('common_')),name)
        docs[name]=rows;totals+=len(rows)
    check(set(docs)==expected and len(set(prompts.values()))==6,'missing runs or prompt mismatch')
    joint=set.intersection(*({p['id']for p in rows if p['score'] is not None}for rows in docs.values()))
    check(stats['common_n']==len(joint) and len(stats['pairs'])==len(SLOTS)*18,'pair coverage')
    for name,rows in docs.items():
        correct=sum(r['score']for r in rows if r['id']in joint)
        check(stats['runs'][name]['common_correct']==correct and stats['runs'][name]['common_accuracy']==sc.div(correct,len(joint)),name)
    for name,v in stats['pairs'].items():
        size,pair=name.split('_',1);before,after=pair.split('_to_')
        check(v==score_vision.contrast(docs[size+'-'+before],docs[size+'-'+after]),name)
    print('Verified',len(docs),'runs,',totals,'records,',len(joint),'jointly valid IDs,',len(stats['pairs']),'paired comparisons.')
if __name__=='__main__':main()
