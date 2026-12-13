"""Use dev only. Verify the two original bundles and strip all labels from the generator input."""
from pathlib import Path
import hashlib,zipfile,json,collections,argparse
def sha(b):return hashlib.sha256(b).hexdigest()
def ensure(cond,msg):
    if not cond:raise ValueError(msg)
def save(p,data):
    b=(json.dumps(data,ensure_ascii=False,sort_keys=True,indent=2)+"\n").encode()
    p.parent.mkdir(exist_ok=True,parents=True)
    if p.exists():ensure(p.read_bytes()==b,"Refusing to replace "+str(p))
    else:p.write_bytes(b)
    return sha(b)
def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--from-dir',type=Path,default=Path.home()/'Downloads')
    parser.add_argument('--data',type=Path,required=True)
    a=parser.parse_args()
    with zipfile.ZipFile(a.from_dir/'mT5微调数据.zip',metadata_encoding='utf-8') as m,zipfile.ZipFile(a.from_dir/'测试版.zip',metadata_encoding='utf-8') as z:
        src=z.read('测试版/dev.json')
        converted=m.read('mT5微调数据/dev.json')
        key_file=m.read('mT5微调数据/评分键/dev.json')
        ensure(sha(src)==json.loads(m.read('mT5微调数据/预处理统计.json'))["输入文件SHA256"]["dev"],"Source SHA mismatch")
    source=json.loads(src)
    mt={r['id']:r for r in json.loads(converted)}
    gold={r['id']:r for r in json.loads(key_file)}
    ensure(len(source)==len(gold)==len(mt)==len(json.loads(converted))==len(json.loads(key_file))==1000,'dev sizes')
    ids=set(r["id"] for r in source)
    ensure(ids==gold.keys()==mt.keys(),"different split IDs")
    blind=[];scoring=[]
    for s in source:
        uid=s['id']; k=gold[uid]; r=mt[uid]; t=s['question_type']
        ensure(t==k['question_type']==r['question_type'] and s['question'].strip() in r['prompt'],uid)
        ensure(json.loads(r['target'])['prediction']==k['canonical_prediction'],uid)
        if t=='fill_blank':ensure(len(k['accepted_per_blank'])==r['blank_count']==1,uid)
        else:
            ensure(list(s['choices'])==list("ABCD") and set(k['canonical_prediction'])==set(s['answers']) and set(s['answers'])<=set(s['choices']),uid)
            ensure(all(v.strip() in r['prompt'] for v in s['choices'].values()),uid)
        ensure('<|im_' not in r['prompt'] and '![' not in r['prompt'],uid)
        blind.append(dict(id=uid,question_type=t,question=s['question'],choices=s.get('choices') or {},stem_count=0,images=[]))
        scoring.append(dict(**k,subject=s['subject'],stage=s['school_stage'],choice_keys=list(s.get("choices") or {})))
    info={'split':'dev','size':len(blind),'types':dict(collections.Counter(x['question_type'] for x in blind)),
          'subjects':dict(collections.Counter(x['subject'] for x in scoring)),'source_sha256':sha(src),'mt_dev_sha256':sha(converted),
          'dev_key_sha256':sha(key_file),'blind_sha256':save(a.data/'blind'/'dev.json',blind),
          'grading_sha256':save(a.data/'grading'/'dev.json',scoring)}
    save(a.data/'audit.json',info)
    print(json.dumps(info,ensure_ascii=False))
if __name__=='__main__':main()
