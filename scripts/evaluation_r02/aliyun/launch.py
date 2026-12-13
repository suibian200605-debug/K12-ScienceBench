"""PAI-DSW launcher. Uses public files, a loopback-only server and a local work directory."""
from pathlib import Path
import argparse, datetime, tarfile, hashlib, json, os, platform, shutil, subprocess, sys, time, zipfile
ROOT=Path(__file__).resolve().parent
os.chdir(ROOT)
RUN=ROOT/'run'
WEIGHTS=ROOT/'weights'
BINARY=ROOT/'runtime'/'llama-server'
RETURN=ROOT/'results27-r02.zip'
EV=ROOT/'scripts/evaluation'
R2=ROOT/'scripts/evaluation_r02'
LOG=ROOT/'job.log'
FLAG=ROOT/'job.json'
LANG='Qwen3.5-27B-Q4_K_M.gguf'
VISION='mmproj-F16.gguf'
PY=sys.executable
def read(p):return json.loads(p.read_bytes())
def now():return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds')
def sha(p):
    with p.open('rb')as fp:return hashlib.file_digest(fp,'sha256').hexdigest()
def need(test,reason):
    if not test:raise RuntimeError(reason)
def setflag(**kv):
    temp=FLAG.with_suffix('.tmp')
    temp.write_text(json.dumps(dict(**kv,utc=now()),ensure_ascii=False)+'\n',encoding='utf8')
    temp.replace(FLAG)
def check_files():
    need(sys.version_info>=(3,11),'请选 Python 3.11 或以上的 GPU 镜像，建议 Python 3.12。')
    sys.path.insert(0,str(EV))
    import run
    rows,meta=run.verify(ROOT/'blind')
    expected=read(ROOT/'bundle.json')
    need(expected['input']==meta['blind_sha256'],'盲测数据不匹配')
    for rel,expected_sha in expected['sha256'].items():
        p=ROOT/rel
        need(p.is_file()and sha(p)==expected_sha,'文件缺失或损坏 '+rel)
    need(len(rows)==3000 and len(set(read(R2/'long.json')))==45,'题目数量不匹配')
    print('程序、题号和配图校验通过。',flush=True)
ARCHIVE=ROOT/'llama-b12478-bin-ubuntu-cuda-12.8-x64.tar.gz'
SERVER_SHA='c5919700352b7a6e95a4061820498bf4fe7955ea9adde933027cf351028b95da'
def libraries():
    need(sha(ARCHIVE)==SERVER_SHA,'推理程序摘要不匹配。')
    BINARY.parent.mkdir(exist_ok=True)
    with tarfile.open(ARCHIVE,'r:gz')as z:
        prefix='llama-b12478/'
        for m in z:
            if not m.isfile()or not m.name.startswith(prefix):continue
            name=m.name[len(prefix):]
            if Path(name).name!=name or not (name in ('llama-server','LICENSE') or name.startswith('lib')and '.so'in name):continue
            path=BINARY.parent/name
            with z.extractfile(m)as data,path.open('wb')as target:shutil.copyfileobj(data,target)
        for m in z.getmembers():
            if not m.issym():continue
            name=Path(m.name).name
            need(m.name==prefix+name and Path(m.linkname).name==m.linkname and name.startswith('lib'),'程序包链接不符合预期')
            link=BINARY.parent/name
            if link.is_symlink():need(os.readlink(link)==m.linkname,'运行库链接变化')
            else:link.symlink_to(m.linkname)
    need(BINARY.is_file()and(BINARY.parent/'libggml-cuda.so').exists(),'未找到 CUDA 运行文件')
    BINARY.chmod(0o755)
def prereq():
    need(platform.system()=='Linux'and platform.machine()=='x86_64','仅适用于 Linux x86_64 GPU 实例。')
    libc=platform.libc_ver()[1]
    need(libc and tuple(map(int,libc.split('.')[:2]))>=(2,38),'系统过旧，请改用 Ubuntu 24.04 镜像。')
    libraries()
    for exe in ('curl','nvidia-smi'):need(shutil.which(exe),f'缺少 {exe}，请使用带 CUDA 和 GPU 的 PyTorch 镜像。')
    gpu=subprocess.check_output(['nvidia-smi','--query-gpu=name,memory.total,memory.free,driver_version','--format=csv,noheader,nounits'],text=True).splitlines()
    need(gpu,'没有可见 GPU。')
    name,total,free,driver=[x.strip()for x in gpu[0].split(',')]
    print('GPU',name,total,'MiB，空闲',free,'MiB，驱动',driver,flush=True)
    need(int(total)>=22000 and int(free)>=20000,'请选独享的 24 GB 或更大的单卡，并关闭其他占用显存的进程。')
    # The server links CUDA 12. Prefer the toolkit and libraries already present in the image.
    import site
    roots=[Path(p)for p in site.getsitepackages()]+[Path(site.getusersitepackages())]
    dirs=[BINARY.parent,Path('/usr/local/cuda/lib64'),Path(sys.prefix)/'lib']+[p for root in roots for p in root.glob('nvidia/*/lib')]
    runtime=ROOT/'cuda12'
    previous=os.getenv('LD_LIBRARY_PATH','')
    def link_cuda():
        priority=list(runtime.glob('nvidia/*/lib'))
        os.environ['LD_LIBRARY_PATH']=':'.join([str(p)for p in priority+dirs if p.is_dir()]+[s for s in previous.split(':')if s])
        return subprocess.run(['ldd',str(BINARY.parent/'libggml-cuda.so')],text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT).stdout
    libs=link_cuda()
    if any('not found' in ln and ('libcudart.so.12' in ln or 'libcublas' in ln) for ln in libs.splitlines()):
        print('当前镜像缺少 CUDA 12 动态库，向项目子目录安装固定版本的 NVIDIA 运行库。',flush=True)
        subprocess.run([PY,'-m','pip','install','--target',str(runtime),'--no-deps','--only-binary=:all:',
            '--no-cache-dir','--disable-pip-version-check','nvidia-cuda-runtime-cu12==12.8.90','nvidia-cublas-cu12==12.8.4.1'],check=True)
        libs=link_cuda()
    need('not found' not in libs,'GPU 动态库缺失 '+str([ln for ln in libs.splitlines()if 'not found'in ln]))
    os.environ.pop('GGML_BACKEND_PATH',None)
    r=subprocess.run([str(BINARY),'--list-devices'],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=60)
    print(r.stdout[-1000:],flush=True)
    need(not r.returncode and 'CUDA0' in r.stdout,'未检测到 CUDA 后端。请核对 Ubuntu 系统、CUDA 12.8 库和显卡驱动。')
    caps=subprocess.run([str(BINARY),'--help'],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=60)
    need(caps.returncode==0 and all(x in caps.stdout for x in ['--reasoning-budget','--mmproj','--image-max-tokens','--chat-template-kwargs','--fit-target']),'推理程序与本轮参数不兼容。')
    return name,int(free)
def urls(name):
    return ['https://www.modelscope.cn/models/unsloth/Qwen3.5-27B-GGUF/resolve/master/'+name,
        'https://huggingface.co/unsloth/Qwen3.5-27B-GGUF/resolve/main/'+name]
def download(filename,length,checksum):
    dst=WEIGHTS/filename
    if dst.is_file():
        need(dst.stat().st_size==length and sha(dst)==checksum,'已有文件摘要不匹配，需核对 '+filename)
        print('复用已核验文件',filename,flush=True);return dst
    part=WEIGHTS/(filename+'.part')
    if part.exists():need(part.stat().st_size<=length,'下载缓存异常 '+str(part))
    required=length-(part.stat().st_size if part.exists()else 0)
    need(shutil.disk_usage(WEIGHTS).free>required+3*1024**3,'磁盘可用空间不足。')
    for url in urls(filename):
        print('下载',filename,'来源',url.split('/')[2],flush=True)
        if not part.exists()or part.stat().st_size<length:
            cmd=['curl','-fsSL','--proto','=https','--proto-redir','=https','--connect-timeout','20',
                 '--speed-limit','16384','--speed-time','90','--max-time','3600','--retry','2','--retry-delay','4',
                 '--continue-at','-','--output',str(part),url]
            subprocess.run(cmd,check=False)
        if part.exists() and part.stat().st_size==length:
            if sha(part)==checksum:
                part.replace(dst);print('SHA-256 通过',filename,flush=True);return dst
            part.rename(WEIGHTS/(filename+'.mismatch-'+str(time.time_ns())))
    raise RuntimeError('下载未完成。再次启动可续传，也可把校验通过的 '+filename+' 放入 weights 目录。')
def package():
    subprocess.run([PY,'-B',str(R2/'server27.py'),'return','--out',str(RUN),'--archive',str(RETURN)],check=True)
    with zipfile.ZipFile(RETURN) as z:
        need(not z.testzip()and set(z.namelist())=={'run.json','complete.json','raw.jsonl'},'结果包损坏')
        raw=[json.loads(x)for x in z.read('raw.jsonl').splitlines()]
        need(len(raw)==3000 and {r['id']for r in raw}=={q['id']for q in read(ROOT/'blind/questions.json')},'结果 ID 有误')
    print('3,000 道作答已核验，请下载 results27-r02.zip，确认下载成功后在 DSW 控制台停止实例。',flush=True)
def worker(given):
    import fcntl
    lock=(ROOT/'job.lock').open('a')
    try:fcntl.flock(lock.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
    except BlockingIOError:print('任务已经在运行。',flush=True);return
    def stage(text):setflag(pid=os.getpid(),stage=text)
    try:
        stage('校验程序和盲测题')
        print('开始',now(),flush=True)
        check_files()
        if not (RUN/'raw/27b/complete.json').exists():
            stage('检查 GPU 和 CUDA')
            name,free=prereq()
            WEIGHTS.mkdir(exist_ok=True)
            cfg=RUN/'raw/27b/run.json'
            if cfg.exists():
                slots=read(cfg)['protocol']['short_slots']
                need(not given or given==slots,'续跑并发度须与首批一致。')
            else:slots=given or (4 if free>=21500 else 2)
            h1,h2=read(EV/'models.json')['27b']
            stage('下载并校验视觉投影')
            vision=download(VISION,927607040,h2)
            stage('下载并校验 27B 语言权重')
            language=download(LANG,16740812704,h1)
            stage('读图检查与 3,000 题推理')
            print(now(),name,'并发',slots,flush=True)
            cmd=[PY,'-B','-u',str(R2/'run_r02.py'),'--blind',str(ROOT/'blind'),'--out',str(RUN),
                 '--sizes','27b','--server',str(BINARY),'--model',str(language),'--mmproj',str(vision),'--slots',str(slots)]
            subprocess.run(cmd,check=True)
        stage('核对并打包')
        package()
        setflag(pid=os.getpid(),stage='完成',result=RETURN.name,sha256=sha(RETURN))
    except BaseException as e:
        setflag(pid=os.getpid(),stage='失败',detail=str(e)[:500])
        print('任务失败，请尽快检查日志或停止 DSW，避免空转计费。',flush=True)
        raise
def status():
    if not FLAG.exists():print('还没有启动。');return
    info=read(FLAG)
    print(info['stage'],info['utc'],'UTC')
    if info['stage']=='完成':
        print('请下载',info['result'],'并及时停止 DSW。SHA-256',info['sha256']);return
    if info['stage']=='失败':print(info.get('detail',''),'请查看 job.log，及时停止空闲实例。');return
    for p in WEIGHTS.glob('*.part'):print('正在下载',p.name,round(p.stat().st_size/(1024**3),2),'GiB')
    if (RUN/'progress.json').exists():
        cur=read(RUN/'progress.json')
        raw=RUN/'raw/27b/raw.jsonl'
        n=raw.read_bytes().count(b'\n')if raw.exists()else cur['done']
        print(n,'/ 3000，当前阶段约',cur['qps'],'题/秒。')
        if n>=100 and n<2955 and cur['qps']>0:print('常规题预计还需',round((2955-n)/cur['qps']/3600,2),'小时，另有 45 道长题。')
    if not Path('/proc/'+str(info['pid'])).exists():print('进程已结束，请检查 job.log 或重新启动。')
def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('operation',nargs='?',choices=('start','worker','status','check','gpu'),default='start')
    ap.add_argument('--slots',type=int,choices=(1,2,4,8))
    a=ap.parse_args()
    if a.operation=='check':check_files();return
    if a.operation=='gpu':check_files();prereq();return
    if a.operation=='status':status();return
    need(platform.system()=='Linux','请在 PAI-DSW Linux 终端执行启动命令。')
    if a.operation=='worker':worker(a.slots);return
    if FLAG.exists()and read(FLAG)['stage']=='完成' and RETURN.exists():status();return
    cmd=[PY,'-B','-u',str(Path(__file__).resolve()),'worker']
    if a.slots:cmd+=['--slots',str(a.slots)]
    with LOG.open('ab')as pipe:
        proc=subprocess.Popen(cmd,stdin=subprocess.DEVNULL,stdout=pipe,stderr=subprocess.STDOUT,start_new_session=True)
    time.sleep(2)
    if proc.poll()not in (None,0):print(LOG.read_text(encoding='utf8',errors='replace')[-1400:]);sys.exit(1)
    status()
    print('用 python3 launch.py status 检查进度，用 tail -n 30 job.log 看日志。关闭网页不会停止实例计费。')
if __name__=='__main__':main()
