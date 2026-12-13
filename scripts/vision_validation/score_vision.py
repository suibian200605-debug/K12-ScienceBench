"""Score all 36 local runs separately, then compute matched contrasts."""
from pathlib import Path
import argparse, collections, json, re, sys
from run_vision import HERE, MODES, ORDERS, SLOTS, prepare

def contrast(a,b):
    left={x['id']:x for x in a if x['score'] is not None}
    right={x['id']:x for x in b if x['score'] is not None}
    ids=sorted(left.keys() & right.keys())
    pairs=[(left[i],right[i])for i in ids]
    wins=sum(x['score']<y['score'] for x,y in pairs)
    losses=sum(x['score']>y['score'] for x,y in pairs)
    return dict(common=len(ids),missing_a=len(a)-len(left),missing_b=len(b)-len(right),
        correct_a=sum(x['score']for x,_ in pairs),correct_b=sum(y['score']for _,y in pairs),
        changed=sum(set(x['prediction'])!=set(y['prediction'])for x,y in pairs),
        wrong_to_right=wins,right_to_wrong=losses,delta=sc.div(wins-losses,len(ids)))

def score(out,folder,keys,meta,size,mode,order):
    f=folder/'answers.jsonl'
    c=sc.read(folder/'config.json');done=sc.read(folder/'complete.json')
    run=mode+'-'+order
    sc.check(done['raw_sha256']==sc.sha(f) and done['count']==len(keys),'raw digest')
    sc.check(c['model_id']=='qwen3.5:'+size and c['run_id']=='vision-dev-'+run and c['protocol']==mode and
             c['image_order']==order and c['thought_budget']==MODES[mode] and c['split']=='vision-dev','config')
    sc.check(c['runner_sha256']==sc.sha(HERE/'run_vision.py') and c['blind_sha256']==meta['blind_sha256'],'data changed')
    sc.check(c['transport_sha256']==sc.sha(Path(engine.__file__)) and c['prompt_code_sha256']==sc.sha(Path(val.__file__)) and
             c['baseline_sha256']==sc.sha(Path(old.__file__)),'inference code changed')
    sc.check([c['model_sha256'],c['mmproj_sha256']]==old.MODELS[size],'weight IDs')
    rows=[json.loads(z) for z in f.read_bytes().splitlines()]
    by_id={z['id']:z for z in rows}
    sc.check(len(rows)==len(keys) and by_id.keys()==keys.keys(),'ID mismatch')
    preds=[];records=[]
    for i,k in keys.items():
        r=by_id[i]
        sc.check('reasoning_content' not in r and '<think>' not in r.get('response','') and
                 r.get('generated',0)+r.get('prompt_tokens',0)<c['ctx_per_slot'] and 1<=r['attempts']<=3,'request')
        sc.check(r.get('generated',0)<=c['max_completion_tokens'],'generation cap')
        p=sc.mark(k,r,mode)
        preds.append(p)
        line=dict(**p,run_id=c['run_id'],model_id=c['model_id'],split=c['split'],subject=k['subject'],stage=k['stage'],
            question_type=k['question_type'],raw_output=r.get('response'),finish_reason=r.get('finish','request_failed'),
            attempts=r['attempts'],generated_tokens=r.get('generated'),prompt_tokens=r.get('prompt_tokens'),thinking_detected=r.get('thought_present'))
        records.append(json.dumps(line,ensure_ascii=False,separators=(',',':'))+'\n')
    s=sc.summary(preds,keys)
    multi=[p for p in preds if keys[p['id']]['question_type']=='multiple_choice' and p['score'] is not None]
    s.update(thinking_detected=sum(bool(r.get('thought_present'))for r in rows),
        multi_all_four=sum(len(p['prediction'])==4 for p in multi),
        generated_tokens=sum(r.get('generated',0)for r in rows),
        finish_reason=dict(collections.Counter(r.get('finish','request_failed')for r in rows)))
    config=dict(**c,**done,scorer_sha256=sc.sha(Path(__file__)),rules_sha256=sc.sha(Path(sc.__file__)),grading_sha256=meta['grading_sha256'])
    doc=dict(model_id=c['model_id'],model_version='sha256:'+c['model_sha256'],run_id=c['run_id'],split=c['split'],
             config=config,summary=s,predictions=preds)
    name=size+'-'+run
    formal='Predictions_qwen3.5-'+size+'_'+c['run_id']+'.json'
    sc.write(out/formal,doc)
    raw='records/'+name+'.jsonl'
    (out/raw).write_bytes(''.join(records).encode())
    return doc,dict(model=c['model_id'],run_id=c['run_id'],records=len(preds),formal=formal,details=raw)

def main():
    global sc,engine,old,val
    ap=argparse.ArgumentParser()
    ap.add_argument('--data',required=True,type=Path);ap.add_argument('--out',required=True,type=Path)
    for name in ('validation','evaluation'):ap.add_argument('--'+name,type=Path,default=HERE.parent/name)
    ap.add_argument('--sizes',nargs='+',choices=SLOTS,default=list(SLOTS))
    a=ap.parse_args()
    sys.path[:0]=[str(a.evaluation.resolve()),str(a.validation.resolve())]
    import score_dev as sc,engine,run as old,validate as val,run_vision as vis
    vis.old=old;vis.val=val
    inp=a.data/'blind'/'dev.json';gold=a.data/'grading'/'dev.json'
    inputs=sc.read(inp);keys={z['id']:z for z in sc.read(gold)}
    sc.check(len(keys)==len(sc.read(gold))==32 and list(keys)==[q['id']for q in inputs],'input IDs')
    for q in inputs:
        k=keys[q['id']]; ans=k['canonical_prediction'];fig=q['images'][0]
        sc.check(k['question_type']==q['question_type'] and k['choice_keys']==list(q['choices']) and
            ans==sorted(set(ans)) and ans and set(ans)<=set(k['choice_keys']) and
            (len(ans)==1 or k['question_type']=='multiple_choice'),'grading mismatch')
        sc.check(sc.sha(inp.parent/'figures'/fig)==fig[:64],'image changed')
    meta=dict(blind_sha256=sc.sha(inp),grading_sha256=sc.sha(gold),count=len(keys),
        source_papers=len({i.rsplit('-',1)[0]for i in keys}),unique_images=len({q['images'][0]for q in inputs}),
        by_subject=dict(collections.Counter(k['subject'] for k in keys.values())),
        by_type=dict(collections.Counter(k['question_type'] for k in keys.values())))
    out=a.out/'release';(out/'records').mkdir(parents=True,exist_ok=True)
    manifest=[];runs={};comparisons={};hashes={};docs={}
    for size in a.sizes:
        group={}
        for m in MODES:
            for order in ORDERS:
                run=m+'-'+order;name=size+'-'+run
                folder=a.out/'raw'/size/run
                doc,entry=score(out,folder,keys,meta,size,m,order)
                prompts={q['id']:prepare(q,inp.parent,m,order)for q in inputs}
                import hashlib
                h=hashlib.sha256(json.dumps(prompts,ensure_ascii=False,sort_keys=True).encode()).hexdigest()
                shared=('r01'if m=='r01'else 'r02')+'-'+order
                sc.check(hashes.setdefault(shared,h)==h==doc['config']['prompt_sha256'],'changed prompt')
                manifest.append(entry);group[run]=docs[name]=doc['predictions']
                s=doc['summary']
                runs[name]={k:s[k]for k in ('expected','correct','valid','accuracy','thinking_detected','anomalies','multi_all_four','single_choice_letters','generated_tokens')}
                print(name,s['valid'],s['correct'],s['thinking_detected'],s['multi_all_four'],s['single_choice_letters'].get('A',0))
        for m in MODES:
            for a1,b1 in [('last','first'),('none','last'),('none','first')]:
                before=m+'-'+a1;after=m+'-'+b1
                comparisons[size+'_'+before+'_to_'+after]=contrast(group[before],group[after])
        for order in ORDERS:
            for a1,b1 in [('r02off','r02'),('r01','r02off'),('r01','r02')]:
                before=a1+'-'+order;after=b1+'-'+order
                comparisons[size+'_'+before+'_to_'+after]=contrast(group[before],group[after])
    valid=[{p['id']for p in rows if p['score'] is not None}for rows in docs.values()]
    joint=set.intersection(*valid)
    for name,rows in docs.items():
        runs[name]['common_correct']=sum(p['score']for p in rows if p['id'] in joint)
        runs[name]['common_accuracy']=sc.div(runs[name]['common_correct'],len(joint))
    sc.write(out/'comparison.json',dict(data=meta,common_n=len(joint),runs=runs,pairs=comparisons))
    files=['comparison.json']+[e[t]for e in manifest for t in ('formal','details')]
    sc.write(out/'manifest.json',dict(split='vision-dev',models=manifest,files={p:sc.sha(out/p)for p in files}))
if __name__=='__main__':main()
