"""Re-run the frozen blind evaluation on the existing DSW runtime. No downloads or setup."""
from pathlib import Path
import fcntl,hashlib,json,os,subprocess,sys,zipfile,datetime
P=Path("/mnt/workspace/k12")
O=P/"run03"
R=O/"raw/27b"
def sha(f):
    with f.open("rb") as s:return hashlib.file_digest(s,"sha256").hexdigest()
def load(f):return json.loads(f.read_bytes())
def start():
    O.mkdir(exist_ok=True)
    lock=(O/"job.lock").open("a")
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    runner=P/"scripts/evaluation_r02/run_r02.py"
    server=P/"runtime/start-llama"
    assert sha(runner)=="11a3621dc340b1b88ccb3a75247a7ab672d7b664cb9da0c46d1d742326e0f560"
    assert sha(server)=="be04f7ad54386247dde0b1dd2959f20d55972da812868934cfa07313533d8325"
    assert sha(P/"blind/questions.json")=="7664b8dec5ae74231143ecbb9e1b5efbe3ba5970c7450815859c8c9da20db997"
    env=os.environ.copy()
    env.pop("GGML_BACKEND_PATH",None)
    cmd=[sys.executable,"-B","-u","-c","import run_r02 as r; r.RID='k12-r03'; r.main()",
        "--blind",str(P/"blind"),"--out",str(O),"--sizes","27b","--slots","4","--server",str(server),
        "--model",str(P/"weights/Qwen3.5-27B-Q4_K_M.gguf"),"--mmproj",str(P/"weights/mmproj-F16.gguf")]
    print("RUN",datetime.datetime.now(datetime.timezone.utc).isoformat(),flush=True)
    subprocess.run(cmd,env=env,cwd=runner.parent,check=True)
    assert load(R/"run.json")["run_id"]=="k12-r03"
    assert load(R/"complete.json")["raw_sha256"]==sha(R/"raw.jsonl")
    rows=list(map(json.loads,(R/"raw.jsonl").read_bytes().splitlines()))
    assert len(rows)==3000 and {x["id"] for x in rows}=={x["id"] for x in load(P/"blind/questions.json")}
    dest=P.parent/"results27-r03.zip"
    with zipfile.ZipFile(dest.with_suffix(".tmp"),"w",zipfile.ZIP_DEFLATED) as z:
        for name in ["run.json","raw.jsonl","complete.json"]:z.write(R/name,name)
    with zipfile.ZipFile(dest.with_suffix(".tmp")) as z:assert z.testzip() is None
    dest.with_suffix(".tmp").replace(dest)
    print("DONE",len(rows),dest.name,sha(dest),flush=True)
if __name__=="__main__":start()
