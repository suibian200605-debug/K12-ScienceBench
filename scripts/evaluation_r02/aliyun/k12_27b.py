"""Stage or run the existing r02 bundle on Ubuntu 22.04 PAI-DSW (Python 3.12)."""
import argparse, concurrent.futures as cf, fcntl, hashlib, json, lzma, os, re
import shutil, subprocess as sp, sys, time, zipfile
from pathlib import Path

SELF=Path(__file__).resolve()
P=SELF.parent
if not (P/'bundle.json').is_file(): P=P/'k12'
D=P/'packages'
W=P/'weights'
LOCAL=P/'compat'
R=P/'runtime'
LIB=LOCAL/'usr/lib/x86_64-linux-gnu'
LD=LIB/'ld-linux-x86-64.so.2'
MODELS=[
 ('Qwen3.5-27B-Q4_K_M.gguf',16740812704,'84b5f7f112156d63836a01a69dc3f11a6ba63b10a23b8ca7a7efaf52d5a2d806'),
 ('mmproj-F16.gguf',927607040,'458bc46d8f275866fde5d88c9c554d9d462a6e8e3a028090d9850e17ab6a1217')]
CUDA={
 'nvidia-cuda-runtime-cu12==12.8.90':'adade8dcbd0edf427b7204d480d6066d33902cab2a4707dcfc48a2d0fd44ab90',
 'nvidia-cublas-cu12==12.8.4.1':'8ac4e771d5a348c551b2a426eda6193c19aa630236b418086020df5ba9667142'}
URL='https://www.modelscope.cn/models/unsloth/Qwen3.5-27B-GGUF/resolve/master/'
MiB=1024**2
def log(*args): print(time.strftime('%H:%M:%S',time.gmtime()),*args,flush=True)
def digest(p):
    with p.open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()
def verify(test,message):
    if not test: raise RuntimeError(message)
def curl(path,url,*extra):
    cmd=['curl','-fsSL','--proto','=https','--proto-redir','=https','--connect-timeout','15',
         '--speed-limit','16384','--speed-time','90','--retry','2','--retry-delay','3',*extra,'-o',str(path),url]
    sp.run(cmd,check=True)
def get(p,url,expected):
    if p.exists() and digest(p)==expected:return
    temp=p.with_suffix('.tmp')
    curl(temp,url,'--max-time','360')
    verify(digest(temp)==expected,'bad checksum '+p.name)
    temp.replace(p)
def ubuntu():
    index='main/binary-amd64/Packages.xz'
    for source in ('https://mirrors.aliyun.com/ubuntu/','https://archive.ubuntu.com/ubuntu/'):
        try:
            dist=source+'dists/noble-updates/'
            release=D/'InRelease'
            if not release.is_file() or time.time()-release.stat().st_mtime>24*3600 or 'archive.ubuntu.com' in source:
                curl(release,dist+'InRelease','--max-time','90')
            sp.run(['gpgv','--keyring','/usr/share/keyrings/ubuntu-archive-keyring.gpg',release],check=True)
            signed=release.read_text()
            verify('Suite: noble-updates\n' in signed,'unexpected Ubuntu series')
            h=next(l.split()[0] for l in signed.splitlines() if l.endswith(' '+index) and len(l.split()[0])==64)
            get(D/'Packages.xz',dist+index,h)
            with lzma.open(D/'Packages.xz','rt') as f: pkgs=f.read().split('\n\n')
            paths=[]
            for pkg in ('libc6','libstdc++6','libgcc-s1','libgomp1'):
                item=next(x for x in pkgs if x.startswith('Package: '+pkg+'\n'))
                meta=dict(s.split(': ',1) for s in item.splitlines() if s and not s.startswith(' ') and ': ' in s)
                verify(meta['Architecture']=='amd64' and meta['Filename'].startswith('pool/'),'package metadata')
                file=D/(pkg+'.deb')
                get(file,source+meta['Filename'],meta['SHA256'])
                paths.append(file)
                log('verified',pkg,meta['Version'])
            return paths
        except Exception as exc: log('mirror',source,str(exc)[:170])
    raise RuntimeError('Ubuntu package verification failed')
def cuda():
    req=D/'requirements-cu12.txt'
    req.write_text(''.join(k+' --hash=sha256:'+v+'\n' for k,v in CUDA.items()))
    wheels={digest(f):f for f in D.glob('*.whl')}
    if not all(v in wheels for v in CUDA.values()):
        sp.run([sys.executable,'-m','pip','download','--disable-pip-version-check','--no-deps','--only-binary=:all:',
                '--progress-bar','off','--timeout','90','--require-hashes','--dest',D,'-r',req],check=True)
        wheels={digest(f):f for f in D.glob('*.whl')}
    files=[wheels[v] for v in CUDA.values()]
    log('CUDA 12.8 wheels verified')
    return files
def weights(name,size,sha):
    final=W/name
    if final.exists():
        verify(final.stat().st_size==size and digest(final)==sha,'existing model mismatch')
        log('verified',name)
        return
    partial=W/(name+'.part')
    parts=W/(name+'.chunks')
    parts.mkdir(exist_ok=True)
    start=partial.stat().st_size if partial.exists() else 0
    verify(start<=size,'oversize '+name)
    log('continuing',name,start,'of',size)
    def segment(bounds):
        a,b=bounds
        path=parts/str(a)
        if path.exists() and path.stat().st_size==b-a:return path
        tmp=parts/(str(a)+'.tmp')
        for turn in range(3):
            try:
                curl(tmp,URL+name,'--range',f'{a}-{b-1}','--max-filesize',str(b-a),'--max-time','900')
                verify(tmp.stat().st_size==b-a,'wrong range')
                tmp.replace(path)
                return path
            except (sp.CalledProcessError,RuntimeError):
                if turn==2:raise
                time.sleep(3)
    if start<size:
        step=64*MiB
        spans=[(i,min(i+step,size)) for i in range(start,size,step)]
        with cf.ThreadPoolExecutor(6 if size>1024*MiB else 2) as pool:
            chunks=list(pool.map(segment,spans))
        verify((partial.stat().st_size if partial.exists() else 0)==start,'another downloader active')
        join=W/(name+'.assembling')
        with join.open('wb') as dst:
            for part in ([partial] if start else [])+chunks:
                with part.open('rb') as src:shutil.copyfileobj(src,dst,MiB)
        verify(join.stat().st_size==size and digest(join)==sha,'hash mismatch '+name)
        join.replace(final)
    else:
        verify(digest(partial)==sha,'wrong digest '+name)
        partial.replace(final)
    log('verified',name)
def status():
    for key in ('queue','stage'):
        path=P/(key+'.lock')
        if path.exists():
            with path.open('a') as lock:
                try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
                except BlockingIOError:print(key,'active')
    for name,size,_ in MODELS:
        final=W/name
        partial=W/(name+'.part')
        n=partial.stat().st_size if partial.exists() else 0
        n+=sum(p.stat().st_size for p in (W/(name+'.chunks')).glob('*') if p.is_file())
        print(name,'ready' if final.exists() else f'{n/1e9:.3f}/{size/1e9:.3f} GB ({n/size:.1%})')
    for f in ['stage.log','job.log']:
        if (P/f).exists(): print(f,(P/f).read_text(errors='replace')[-560:])
    if (P/'run/progress.json').exists():print((P/'run/progress.json').read_text())
def stage():
    verify(shutil.disk_usage(P).free>40*1024**3 or all((W/n).exists() for n,_,_ in MODELS),'insufficient disk')
    with cf.ThreadPoolExecutor(4) as pool:
        tasks=[pool.submit(ubuntu),pool.submit(cuda)]+[pool.submit(weights,*r) for r in MODELS]
        errors=[]
        for job in cf.as_completed(tasks):
            try:job.result()
            except Exception as e:log('Failure:',str(e)[:300]);errors.append(e)
        if errors: raise errors[0]
    log('ALL FILES VERIFIED')
def setup(launcher):
    # Unpack only under the project. The system interpreter and loader stay unchanged.
    for deb in ubuntu():sp.run(['dpkg-deb','-x',deb,LOCAL],check=True)
    for whl in cuda():
        with zipfile.ZipFile(whl) as z:
            for info in z.infolist():
                if re.fullmatch(r'nvidia/[^/]+/lib/lib(cudart|cublas|cublasLt)\.so\.12',info.filename):
                    with z.open(info) as src,(LIB/Path(info.filename).name).open('wb') as dst:
                        shutil.copyfileobj(src,dst,MiB)
    launcher.libraries()
    for f in ['ld-linux-x86-64.so.2','libc.so.6','libstdc++.so.6','libcudart.so.12','libcublas.so.12','libcublasLt.so.12']:
        verify((LIB/f).is_file(),'missing '+f)
    for f in R.glob('*.so*'):
        if not (LIB/f.name).exists(): (LIB/f.name).symlink_to(f)
    # Make only the inference subprocess use the newer loader.
    wrapper=R/'start-llama'
    wrapper.write_text("""#!/usr/bin/env python3
import os,sys
from pathlib import Path
r=Path(__file__).resolve().parent
lib=r.parent/'compat/usr/lib/x86_64-linux-gnu'
ld=str(lib/'ld-linux-x86-64.so.2')
path=':'.join(filter(None,[str(lib),str(r),os.getenv('LD_LIBRARY_PATH')]))
os.chdir(r)
os.execv(ld,[ld,'--library-path',path,str(r/'llama-server'),*sys.argv[1:]])
""")
    wrapper.chmod(0o755)
    os.environ.pop('GGML_BACKEND_PATH',None)
    def probe():
        gpu=sp.check_output(['nvidia-smi','--query-gpu=name,memory.free','--format=csv,noheader,nounits'],text=True)
        name,mem=gpu.splitlines()[0].split(',')
        verify(int(mem)>=20000,'insufficient free GPU memory')
        info=sp.run([wrapper,'--list-devices'],stdout=sp.PIPE,stderr=sp.STDOUT,text=True,timeout=90)
        log(info.stdout[-1500:])
        verify(info.returncode==0 and 'CUDA0' in info.stdout,'GPU backend unavailable')
        return name,int(mem)
    launcher.BINARY=wrapper
    launcher.prereq=probe
    (P/'runtime-info.json').write_text(json.dumps({'server':digest(R/'llama-server'),'adapter':digest(wrapper),
        'loader':digest(LD),'compatibility_script':digest(Path(__file__).resolve())},indent=2))
def queue():
    # Reserve a single worker. Wait for the existing transfer without restarting it.
    with (P/'queue.lock').open('a') as token:
        try: fcntl.flock(token,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError: log('Already queued');return
        if (P/'results27-r02.zip').exists() and (P/'run/raw/27b/complete.json').exists():
            log('Already complete');return
        log('Waiting for download lock')
        with (P/'stage.lock').open('a') as pending:
            fcntl.flock(pending,fcntl.LOCK_EX)
        log('Checking downloaded files and preparing GPU')
        sp.run([sys.executable,'-u',SELF,'worker'],cwd=P,check=True)

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('action',choices=['stage','start','status','gpu','worker','download','queue'])
    a=ap.parse_args().action
    if a=='status':status();return
    verify((P/'bundle.json').exists(),'place script next to the extracted k12 folder')
    verify(digest(P/'launch.py')=='3c0ea6bdbd2d2a3a97866c09c0a80a87d3d67ed6850c06d0a9619c82545a4cd9','unexpected bundle')
    if a in ('start','stage'):
        for key in ('queue','stage') if a=='stage' else ('queue',):
            with (P/(key+'.lock')).open('a') as token:
                try:fcntl.flock(token,fcntl.LOCK_EX|fcntl.LOCK_NB)
                except BlockingIOError:log('Already active:',key);status();return
    D.mkdir(exist_ok=True);W.mkdir(exist_ok=True)
    if a=='queue':queue();return
    if a in ('start','stage'):
        target='download' if a=='stage' else 'queue'
        with (P/('stage.log' if a=='stage' else 'job.log')).open('ab') as out:
            task=sp.Popen([sys.executable,'-u',str(Path(__file__).resolve()),target],cwd=P,
                stdout=out,stderr=sp.STDOUT,stdin=sp.DEVNULL,start_new_session=True)
        print(target,task.pid)
        return
    with (P/'stage.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        if a=='download':stage();return
        sys.path.insert(0,str(P))
        verify(digest(P/'launch.py')=='3c0ea6bdbd2d2a3a97866c09c0a80a87d3d67ed6850c06d0a9619c82545a4cd9','launcher changed')
        import launch
        if a=='worker' and not all((W/n).exists() for n,_,_ in MODELS):stage()
        setup(launch)
        if a=='gpu':launch.prereq();return
        launch.worker(None)
if __name__=='__main__':main()
