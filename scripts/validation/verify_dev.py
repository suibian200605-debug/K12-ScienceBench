"""Independently match each response to its split ID, verify scores and matched comparison samples."""
from collections import Counter,defaultdict
from pathlib import Path
import argparse,json,hashlib,math,re,unicodedata
HERE=Path(__file__).resolve().parent
def read(p):return json.loads(p.read_bytes())
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def require(v,key):
    if not v:raise ValueError(key)
def norm(x):
    return re.sub(r'[\uff61-\uff9f]+',lambda m:unicodedata.normalize('NFKC',m.group(0)),
        ''.join(chr(ord(c)-0xfee0) if 65281<=ord(c)<=65374 else ' ' if c=='　' else c for c in x)).strip()
def ratio(x,y):return x/y if y else None
def counts(view,ps):
    total=len(ps);v=sum(p['score'] in (0,1) for p in ps);correct=sum(p['score']==1 for p in ps)
    fails=Counter(p['loss_reason'] for p in ps)
    for key,val in dict(expected=total,valid=v,attempted=total-fails['not_attempted'],correct=correct,incorrect=v-correct,
                        anomalies=total-v,coverage=ratio(v,total),accuracy=ratio(correct,v),anomaly_rate=ratio(total-v,total)).items():
        require(view[key]==val,key)
    for x,v in view['anomaly_by_reason'].items():require(v==fails[x],x)
def audit(view,ps,keys):
    counts(view,ps)
    for attr,fields in [('by_type',['question_type']),('by_subject',['subject']),('by_stage',['stage']),('by_stage_subject',['stage','subject'])]:
        g=defaultdict(list)
        for p in ps:g[' / '.join(keys[p['id']][k] for k in fields)].append(p)
        for key,xs in g.items():counts(view[attr][key],xs)
    sci=[x for x in ps if keys[x['id']]['subject'] in ('物理','化学','生物')]
    counts(view['science'],sci)
    counts(view['senior_science'],[x for x in sci if keys[x['id']]['stage']=='高中'])
    rates=[view['by_type'][k]['accuracy'] for k in ('single_choice','multiple_choice','fill_blank')]
    if None in rates:require(view['macro_by_type'] is None,'null macro')
    else:require(math.isclose(sum(rates)/3,view['macro_by_type'],abs_tol=1e-12),'macro')
def classify(k,r,mode):
    if 'response' not in r:return None,None,'request_failed'
    x=r['response'].strip()
    if r['finish']=='length':return None,None,'invalid_format'
    if not x:return None,None,'missing_prediction'
    if r['finish']!='stop':return None,None,'invalid_format'
    is_blank=k['question_type']=='fill_blank'
    if mode=='r01':p=[x] if is_blank else list(x)
    else:
        try:val=json.loads(x)
        except ValueError:return None,None,'parse_error'
        if type(val)!=dict or list(val)!=['prediction']:return None,None,'invalid_format'
        p=val['prediction']
    if p is None or p==[]:return None,None,'missing_prediction'
    if type(p)!=list or any(type(z)!=str for z in p):return None,None,'invalid_format'
    if all(not z.strip() for z in p):return None,None,'missing_prediction'
    if is_blank:
        if len(p)!=1:return None,None,'invalid_format'
        correct=any(norm(p[0])==norm(alt) for alt in k['accepted_per_blank'][0])
    else:
        if any(z not in k['choice_keys'] for z in p) or len(set(p))!=len(p):return None,None,'invalid_format'
        if k['question_type']=='single_choice' and len(p)!=1:return None,None,'invalid_format'
        correct=sorted(k['canonical_prediction'])==sorted(p)
    if correct:return p,1,None
    if k['question_type']!='multiple_choice':return p,0,'incorrect'
    missed=any(x not in p for x in k['canonical_prediction']);extra=any(x not in k['canonical_prediction'] for x in p)
    return p,0,'missing_and_extra_options' if missed and extra else 'missing_options' if missed else 'extra_options'
def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--data',type=Path,required=True);ap.add_argument('--out',type=Path,required=True)
    a=ap.parse_args();dest=a.out/'release'
    audit_data=read(dest/'data-audit.json');comp=read(dest/'comparison.json')
    require(digest(a.data/'grading'/'dev.json')==audit_data['grading_sha256'],'key changed')
    keys={k['id']:k for k in read(a.data/'grading'/'dev.json')}
    require(len(keys)==1000 and list(keys)==[q['id'] for q in read(a.data/'blind'/'dev.json')],'inputs')
    docs={};matched=set(keys);status=[]
    for run in comp['runs']:
        size,mode=run.split('-')
        folder=a.out/'raw'/size/mode
        f=dest/f'Predictions_qwen3.5-{size}_text-dev-{mode}.json'
        doc=read(f);ps=doc['predictions'];conf=doc['config']
        require(doc['model_id']=='qwen3.5:'+size and doc['run_id']=='text-dev-'+mode and doc['split']=='dev','identity')
        require(conf['blind_sha256']==audit_data['blind_sha256'] and conf['raw_sha256']==digest(folder/'answers.jsonl'),'result fingerprints')
        for name,field in [('score_dev.py','scorer_sha256'),('validate.py','runner_sha256'),('engine.py','transport_sha256')]:
            require(digest(HERE/name)==conf[field],name)
        raw_list=list(map(json.loads,(folder/'answers.jsonl').read_bytes().splitlines()))
        raw={r['id']:r for r in raw_list}
        parts=[]
        for path in sorted((dest/'records'/run).glob('*.jsonl')):
            rows=list(map(json.loads,path.read_bytes().splitlines()))
            require(len(rows)==500,'batch size')
            parts+=rows
        require(len(raw_list)==len(raw)==1000 and raw.keys()==keys.keys() and
                [r['id']for r in ps]==[r['id']for r in parts]==list(keys),'unique IDs')
        for p,item in zip(ps,parts):
            uid=p['id'];k=keys[uid];r=raw[uid]
            require(set(p)=={'id','prediction','score','loss_reason'},uid)
            require(all(p[z]==item[z] for z in p) and r.get('response')==item['raw_output'],uid)
            require(item['model_id']==doc['model_id'] and item['run_id']==doc['run_id'] and item['split']=='dev',uid)
            require(not {'answer_text','answers','canonical_prediction','accepted_per_blank','target','question','reasoning_content'}&item.keys(),uid)
            require((p['prediction'],p['score'],p['loss_reason'])==classify(k,r,mode),uid)
            require(r.get('prompt_tokens',0)+r.get('generated',0)<conf['ctx_per_slot'],'context overflow')
        require(doc['summary']['thinking_detected']==sum(r.get('thought_present',False) for r in raw_list),'thinking status')
        require(conf['thinking']==(mode=='r02'),'thinking option')
        audit(doc['summary'],ps,keys)
        docs[run]=ps
        matched&={p['id'] for p in ps if p['score'] is not None}
        require(comp['missing_by_run'][run]==sum(p['score'] is None for p in ps),'missing answers')
        status.append(dict(run=run,records=len(ps),raw_unique=len(raw),prediction_sha256=digest(f),passed=True))
    require(len(matched)==comp['common_n'],'global intersection')
    for run,ps in docs.items():audit(comp['all_common'][run],[p for p in ps if p['id'] in matched],keys)
    for size,pair in comp['pairs'].items():
        z=[(p,q)for p,q in zip(docs[size+'-r01'],docs[size+'-r02'])if None not in (p['score'],q['score'])]
        require(len(z)==pair['n'] and sum(a['score']==0 and b['score']==1 for a,b in z)==pair['wrong_to_right'] and
                sum(a['score']==1 and b['score']==0 for a,b in z)==pair['right_to_wrong'],'paired outcomes')
        for pos,mode in enumerate(('r01','r02')):audit(pair[mode],[t[pos]for t in z],keys)
    result=dict(verified=True,runs=status,common_n=len(matched),complete=comp['complete'])
    (dest/'checks.json').write_bytes((json.dumps(result,indent=2)+'\n').encode())
    print('Validated',len(docs),'runs,',len(matched),'common IDs,',len(docs)*1000,'total responses.')
if __name__=='__main__':main()
