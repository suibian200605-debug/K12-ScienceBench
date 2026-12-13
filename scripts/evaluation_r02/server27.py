"""Package only blind inputs for a 27B host, and validate its return bundle."""
import argparse, hashlib, json, sys, zipfile, tempfile
from pathlib import Path
from run_r02 import HERE, INPUT, RID
NAMES=('run.json','raw.jsonl','complete.json')
HOW="""K12-ScienceBench | Qwen3.5 27B | k12-r02

包内含 3,000 道盲测题、1,739 张独立配图和推理程序。评分键留在本地。仅在获准使用的服务器上解压，在解压后的根目录运行以下命令。需要 Python 3.11+ 和支持 Qwen3.5 多模态、JSON Schema 及独立思考通道的 llama-server。

1. 检查数据完整性
python3 scripts/evaluation/run.py --blind blind --check

2. 准备权重。语言模型为 Qwen3.5-27B-Q4_K_M.gguf，视觉投影为对应的 F16 mmproj，按 scripts/evaluation/models.json 校验 SHA-256。投影可通过以下命令下载，也可使用已有的对应文件。
python3 scripts/evaluation/download_mmproj.py --out vision --sizes 27b

3. 替换实际路径后启动。程序仅监听 127.0.0.1。若需要减少并发，可在第一次运行时指定 --slots 1。继续运行时参数保持一致。
python3 scripts/evaluation_r02/run_r02.py --blind blind --out run --sizes 27b --server /path/to/llama-server --model /path/to/Qwen3.5-27B-Q4_K_M.gguf --mmproj vision/mmproj-27b-F16.gguf

4. 完成后生成回传包。只需回传 results27-r02.zip。
python3 scripts/evaluation_r02/server27.py return --out run
"""
def digest(p):
    with p.open('rb')as f:return hashlib.file_digest(f,'sha256').hexdigest()
def read(p):return json.loads(p.read_bytes())
def ensure(ok,s):
    if not ok:raise ValueError(s)
def verify(folder,ev,val):
    cfg=read(folder/'run.json'); end=read(folder/'complete.json')
    ensure(cfg['run_id']==RID and cfg['model_id']=='qwen3.5:27b' and cfg['blind_sha256']==INPUT,'wrong run')
    ensure([cfg['model_sha256'],cfg['mmproj_sha256']]==read(ev/'models.json')['27b'],'weight mismatch')
    for k,p in [('runner',HERE/'run_r02.py'),('routing',HERE/'long.json'),('transport',val/'engine.py'),
                ('prompt_code',val/'validate.py'),('baseline',ev/'run.py')]:
        ensure(cfg[k+'_sha256']==digest(p),'changed '+k)
    ensure(end['count']==3000 and end['raw_sha256']==digest(folder/'raw.jsonl'),'digest mismatch')
    rows=[json.loads(s)for s in (folder/'raw.jsonl').read_bytes().splitlines()]
    ensure(len(rows)==len({x['id']for x in rows})==3000,'incomplete')
    ensure(all('reasoning_content'not in r and '<think>'not in r.get('response','')for r in rows),'unseparated output')
    return {x['id']for x in rows}
def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('action',choices=('pack','return','import'))
    ap.add_argument('--out',type=Path,required=True)
    ap.add_argument('--blind',type=Path,default=Path('blind'))
    for d in ('evaluation','validation'):ap.add_argument('--'+d,type=Path,default=HERE.parent/d)
    ap.add_argument('--archive',type=Path,default=Path('results27-r02.zip'))
    a=ap.parse_args()
    a.out.mkdir(parents=True,exist_ok=True)
    if a.action=='pack':
        sys.path.insert(0,str(a.evaluation.resolve()))
        from run import verify as verify_data
        rows,meta=verify_data(a.blind)
        ensure(meta['blind_sha256']==INPUT,'wrong inputs')
        pkg=a.out/'Qwen3.5-27B-K12-3000-r02-blind.zip'
        files={'blind/'+f:a.blind/f for f in ('input.json','questions.json')}
        for q in rows:
            for f in q['images']:files['blind/figures/'+f]=a.blind/'figures'/f
        for dest,src,names in [('evaluation',a.evaluation,['models.json','run.py','download_mmproj.py']),
            ('validation',a.validation,['engine.py','validate.py']),('evaluation_r02',HERE,['run_r02.py','long.json','server27.py'])]:
            for f in names:files['scripts/'+dest+'/'+f]=src/f
        with zipfile.ZipFile(pkg,'w',zipfile.ZIP_DEFLATED,compresslevel=2)as z:
            z.writestr('README.txt',HOW)
            for name,f in files.items():z.write(f,name)
        with zipfile.ZipFile(pkg)as z:
            ensure(not z.testzip()and set(z.namelist())==set(files)|{'README.txt'},'corrupt archive')
            for name,f in files.items():ensure(hashlib.sha256(z.read(name)).hexdigest()==digest(f),name)
        print(pkg,pkg.stat().st_size,digest(pkg));return
    path=a.out/'raw'/'27b'
    if a.action=='return':
        verify(path,a.evaluation,a.validation)
        with zipfile.ZipFile(a.archive,'w',zipfile.ZIP_DEFLATED)as z:
            for f in NAMES:z.write(path/f,f)
        print(a.archive,digest(a.archive));return
    path.parent.mkdir(parents=True,exist_ok=True)
    ensure(not path.exists(),'27b output already exists')
    with tempfile.TemporaryDirectory(dir=path.parent)as d:
        stage=Path(d)/'27b';stage.mkdir()
        with zipfile.ZipFile(a.archive)as z:
            ensure(sorted(z.namelist())==sorted(NAMES)and sum(f.file_size for f in z.infolist())<128*1024**2,'unexpected archive')
            for f in NAMES:(stage/f).write_bytes(z.read(f))
        ids=verify(stage,a.evaluation,a.validation)
        ensure(digest(a.blind/'questions.json')==INPUT and ids=={q['id']for q in read(a.blind/'questions.json')},'IDs')
        stage.rename(path)
    print('Imported',path)
if __name__=='__main__':main()
